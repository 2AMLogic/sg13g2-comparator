"""Contracts of the #609 campaign inputs, offset statistics and span intersection."""

import contextlib
import copy
import io
import json
import sys
import unittest
from itertools import product
from pathlib import Path
from statistics import NormalDist
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import run_cm_window
from kltsim import (
    build,
    cm_window,
    cm_window_report as replay,
    cmdecision,
    kickback_init_probe as init,
)
from kltsim.benches import PROCESSES, SUPPLIES_V, TEMPERATURES_C
from kltsim.tests.test_cmdecision import _corner as decision_corner


class WindowInputs(unittest.TestCase):
    def test_initial_grid_and_refinement(self):
        self.assertEqual(cm_window.INITIAL_UV, tuple(range(525000, 675001, 25000)))
        cond = cm_window.condition(568750)
        self.assertEqual(cond.vcm_v(), 0.56875)
        for uv in (518750, 681250, 575001):
            with self.assertRaises(ValueError):
                cm_window.condition(uv)

    def test_three_rows_at_an_interior_voltage(self):
        files = dict(cm_window.inputs(Path("stage"), 575000))
        parts = {
            p.name: json.loads(b)
            for p, b in files.items()
            if p.name.endswith(".request.json")
        }
        self.assertEqual(len(parts), 8)  # five MC parts, smoke, regeneration, kickback
        for name, req in parts.items():
            body = files[Path("stage") / req["netlist"]].decode()
            self.assertIn(".param vcm_delta=-0.025\n", body)
            self.assertEqual(req["_condition"]["vcm_v"], 0.575)
            self.assertEqual(req["_condition"]["issue"], 609)
            if name == "offset-control.request.json":
                self.assertEqual(req["monte_carlo"]["n"], 4)
                self.assertEqual(
                    req["corners"]["process"], ["mos_tt_mismatch", "mos_tt"]
                )
            elif name.startswith("offset_mc."):
                self.assertEqual(req["monte_carlo"]["n"], 256)
                self.assertEqual(req["monte_carlo"]["seed"], 20261203)
                self.assertEqual(req["analysis"]["args"], "100p 990n 0 20p")
                self.assertEqual(req["corners"]["temperature_c"], [-40, 27, 125])
            else:
                self.assertEqual(len(req["corners"]["process"]), 5)
                self.assertEqual(len(req["corners"]["supply_v"]["vsup"]), 3)
        self.assertIn(
            init.init_supplement().encode(), files[Path("stage/kickback.body.spice")]
        )
        self.assertIn(
            "c_t_half",
            {m["name"] for m in parts["kickback.request.json"]["measurements"]},
        )

    def test_temperature_bisection_hashes_remain_separate(self):
        files = dict(cm_window.inputs(Path("stage"), 581250, intermediate=True))
        req = json.loads(files[Path("stage") / cmdecision.REQUEST_NAME])
        self.assertEqual(req["corners"]["temperature_c"], [-6.5, 76])
        self.assertEqual(req["_condition"]["vcm_v"], 0.58125)


class OffsetBounds(unittest.TestCase):
    def test_central_bin_inversion(self):
        # All successes gives the exact lower bound alpha**(1/n).
        from kltsim.cm_window_report import offset_upper_mv

        expected = 18 / NormalDist().inv_cdf((1 + 0.05 ** (1 / 256)) / 2)
        self.assertAlmostEqual(offset_upper_mv(256, 0.05), expected)
        self.assertIsNone(offset_upper_mv(0, 0.05))
        self.assertGreater(
            offset_upper_mv(220, 0.05 / 1875), offset_upper_mv(220, 0.05)
        )
        self.assertGreater(offset_upper_mv(219, 0.05), offset_upper_mv(220, 0.05))

    def test_staircase_requires_a_single_unambiguous_transition(self):
        from kltsim.cm_window_report import bin_midpoint

        self.assertEqual(bin_midpoint([0] * 16 + [1] * 17), -1.5)
        for levels in (
            [0] * 33,
            [1] * 33,
            [0] * 15 + [0.5] + [1] * 17,
            [0] * 14 + [1, 0] + [1] * 17,
        ):
            with self.assertRaises(ValueError):
                bin_midpoint(levels)

    def test_missing_parts_are_reported_for_each_cell(self):
        from kltsim.cm_window_report import point_table

        with TemporaryDirectory() as tmp:
            table = point_table(Path(tmp), 575000)
        self.assertEqual(len(table), 45)
        for row in table:
            for name in ("offset", "decision", "residue"):
                self.assertIn("missing", row[name]["problem"])


class SpanIntersection(unittest.TestCase):
    def test_missing_interior_cell_splits_certified_rectangles(self):
        from itertools import product
        from kltsim.benches import PROCESSES, SUPPLIES_V, TEMPERATURES_C
        from kltsim.cm_window_report import intersect

        points, bounds = [], []
        voltages = cm_window.INITIAL_UV
        for uv, p, v, t in product(voltages, PROCESSES, SUPPLIES_V, TEMPERATURES_C):
            points.append(
                {
                    "vcm_uv": uv,
                    "process": p,
                    "supply_v": v,
                    "temperature_c": t,
                    "offset": {"numeric_gate": True, "margin_mv": 1},
                    "decision": {"numeric_gate": True, "margin_ns": 1},
                    "residue": {"numeric_gate": True, "margin_uv": 1},
                }
            )
        for (a, b), p, v, (c, d), row in product(
            zip(voltages, voltages[1:]),
            PROCESSES,
            SUPPLIES_V,
            zip(TEMPERATURES_C, TEMPERATURES_C[1:]),
            ("offset", "decision", "residue"),
        ):
            bounds.append(
                dict(
                    vcm_uv=[a, b],
                    temperature_c=[c, d],
                    process=p,
                    supply_v=v,
                    row=row,
                    per_volt=1,
                    per_degree=0.001,
                    error=0.02,
                    source="fixture",
                )
            )
        self.assertEqual(
            intersect(points, voltages, bounds)["components_uv"], [[525000, 675000]]
        )
        points.remove(next(x for x in points if x["vcm_uv"] == 600000))
        self.assertEqual(
            intersect(points, voltages, bounds)["components_uv"],
            [[525000, 575000], [625000, 675000]],
        )
        self.assertEqual(intersect(points, voltages, [])["components_uv"], [])


def passing_points(voltages, value, margin):
    points = []
    for uv, p, v, t in product(voltages, PROCESSES, SUPPLIES_V, TEMPERATURES_C):
        cell = {
            "numeric_gate": True,
            "margin_mv": margin,
            "margin_ns": margin,
            "margin_uv": margin,
        }
        for row, name in (
            ("offset", "corrected_3sigma_mv"),
            ("decision", "td_od50_ns"),
            ("residue", "card_uv"),
        ):
            cell[name] = value(uv, t, row)
        cell["from_samples_uv"] = cell["card_uv"]
        points.append(
            {
                "vcm_uv": uv,
                "process": p,
                "supply_v": v,
                "temperature_c": t,
                "offset": {**cell, "usable": 256},
                "decision": dict(cell),
                "residue": dict(cell),
            }
        )
    return points


class SpanFeasibility(unittest.TestCase):
    voltages = (575000, 600000)

    def rectangle(self, rectangles, row, temp=(27, 125)):
        return next(
            r
            for r in rectangles
            if (r["process"], r["supply_v"], r["temperature_c"], r["row"])
            == ("tt", 1.08, list(temp), row)
        )

    def test_opposite_vertices_can_rule_out_an_enclosure(self):
        # (0.2, 0.7, 0.7, 1.2) ns in (lo V, hi V) × (27 °C, 125 °C) order.
        points = passing_points(
            self.voltages,
            lambda uv, t, row: 0.2 + 0.5 * (uv == 600000) + 0.5 * (t == 125),
            0.3,
        )
        r = self.rectangle(replay.feasibility(points, self.voltages), "decision")
        self.assertAlmostEqual(r["change_across_voltage"], 0.5)
        self.assertAlmostEqual(r["change_across_temperature"], 0.5)
        self.assertAlmostEqual(r["floor"], 0.5)
        self.assertAlmostEqual(r["headroom_over_floor"], 0.6)
        self.assertEqual(r["status"], "infeasible for any valid enclosure")

    def test_zero_error_secants_can_cost_more_than_the_vertex_floor(self):
        # A constant response of 0.45 ns fits the checkerboard with E = 0.25 ns.
        points = passing_points(
            self.voltages,
            lambda uv, t, row: 0.7 if (uv == 600000) != (t == 125) else 0.2,
            0.3,
        )
        r = self.rectangle(replay.feasibility(points, self.voltages), "decision")
        self.assertAlmostEqual(r["floor"], 0.25)
        self.assertEqual(r["status"], "enclosure unavailable")
        bounds = replay.hypothetical_enclosures(points, self.voltages)
        result = replay.intersect(points, self.voltages, bounds)
        ruled_out = self.rectangle(result["spans"][0]["limiting_rectangles"], "decision")
        self.assertEqual(ruled_out["error"], 0)
        self.assertAlmostEqual(ruled_out["excursion"], 0.5)

    def test_voltage_bisection_can_clear_a_voltage_driven_floor(self):
        def assess(voltages):
            points = passing_points(
                voltages, lambda uv, t, row: 0.6 + 0.65 * (uv - 575000) / 25000, 1,
            )
            for p in points:
                decision = p["decision"]
                decision["margin_ns"] = 1.5 - decision["td_od50_ns"]
            return [
                r for r in replay.feasibility(points, voltages)
                if r["row"] == "decision" and r["process"] == "tt"
                and r["supply_v"] == 1.08 and r["temperature_c"] == [27, 125]
            ]

        coarse, = assess(self.voltages)
        self.assertGreater(coarse["floor"], coarse["min_headroom"])
        refined = assess((575000, 587500, 600000))
        self.assertEqual(len(refined), 2)
        for r in refined:
            self.assertAlmostEqual(r["floor"], 0.1625)
            self.assertLess(r["floor"], r["min_headroom"])

    def test_residue_uses_the_larger_of_card_and_samples(self):
        def value(uv, t, row):
            if row == "residue":
                return 80.0 if uv == 600000 else 20.0
            return 1.0

        points = passing_points(self.voltages, value, 15.0)
        for p in points:
            p["residue"]["from_samples_uv"] = p["residue"]["card_uv"] + 4.0
        r = self.rectangle(replay.feasibility(points, self.voltages), "residue")
        self.assertAlmostEqual(r["change_across_voltage"], 60.0)
        self.assertAlmostEqual(r["floor"], 30.0)
        self.assertEqual(r["status"], "infeasible for any valid enclosure")

    def test_offset_floor_is_only_a_point_estimate_for_grouped_draws(self):
        # Equal latent scales can yield different midpoint spreads when the
        # means straddle a staircase boundary. Both observed histograms pass.
        cells = []
        for positives in (128, 48):
            draws = [offset_draw(i, 3, 17 if i < positives else 16) for i in range(256)]
            cell = replay._offset(draws, 575000, 3)
            self.assertTrue(cell["numeric_gate"])
            cells.append(cell)
        points = passing_points(self.voltages, lambda uv, t, row: 1.0, 1.0)
        for p in points:
            p["offset"] = dict(cells[p["temperature_c"] == 125])
        r = self.rectangle(replay.feasibility(points, self.voltages), "offset")
        self.assertGreater(r["floor"], 0)
        for field in ("floor_lower_bound_mv", "floor_confidence", "infeasible_at_confidence"):
            self.assertNotIn(field, r)
        # At a binding margin the machine-readable verdict must carry the qualifier.
        for p in points:
            p["offset"]["margin_mv"] = r["floor"]
        at_limit = self.rectangle(replay.feasibility(points, self.voltages), "offset")
        self.assertEqual(at_limit["status"], "infeasible at the offset point estimate")

    def test_vertex_gap_and_secant_hypothetical(self):
        points = passing_points(self.voltages, lambda uv, t, row: 1.0, 1.0)
        rectangles = replay.feasibility(points, self.voltages)
        self.assertEqual(len(rectangles), 90)
        self.assertTrue(all(r["status"] == "enclosure unavailable" for r in rectangles))
        bounds = replay.hypothetical_enclosures(points, self.voltages)
        self.assertEqual(len(bounds), 90)
        self.assertEqual(
            replay.intersect(points, self.voltages, bounds)["components_uv"], [[575000, 600000]]
        )
        scaled = replay.hypothetical_enclosures(points, self.voltages, scale=3.0)
        self.assertEqual(
            replay.intersect(points, self.voltages, scaled)["components_uv"], [[575000, 600000]]
        )
        with self.assertRaises(ValueError):
            replay.hypothetical_enclosures(points, self.voltages, scale=0.5)
        points.remove(next(p for p in points if p["vcm_uv"] == 600000 and p["process"] == "ff"))
        rectangles = replay.feasibility(points, self.voltages)
        cut = [r for r in rectangles if r["status"].startswith("vertex")]
        self.assertEqual(len(cut), 3)
        self.assertTrue(
            all(
                r["process"] == "ff"
                and r["supply_v"] == 1.08
                and r["temperature_c"] == [-40, 27]
                for r in cut
            )
        )
        with self.assertRaisesRegex(ValueError, "duplicate"):
            replay.feasibility(points + [points[0]], self.voltages)

    def test_assess_subcommand_reads_a_stored_report(self):
        points = passing_points(self.voltages, lambda uv, t, row: 1.0, 1.0)
        with TemporaryDirectory() as tmp:
            stored = Path(tmp) / "points-and-spans.json"
            stored.write_text(json.dumps({"points": points}))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = run_cm_window.main(
                    ["assess", "--report", str(stored), "--hypothetical", "1"]
                )
            self.assertEqual(code, 0)
            result = json.loads(out.getvalue())
            self.assertEqual(len(result["rectangles"]), 90)
            self.assertEqual(result["hypothetical"]["error"], 0)
            self.assertEqual(
                result["hypothetical"]["components_uv"], [[575000, 600000]]
            )
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(
                io.StringIO()
            ):
                with self.assertRaises(SystemExit):
                    run_cm_window.main(["assess", "--report", str(Path(tmp) / "absent")])

    def test_assess_recognizes_only_the_enclosures_in_the_report(self):
        voltages = cm_window.INITIAL_UV
        points = passing_points(voltages, lambda uv, t, row: 1.0, 1.0)
        bounds = replay.hypothetical_enclosures(points, voltages)
        missing = bounds.pop()

        def points_at_voltage(root, uv):
            return [p for p in points if p["vcm_uv"] == uv]

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "constant-response.txt"
            source.write_text("Fixture response is constant over voltage and temperature.")
            digest = build.sha256_file(source)
            for bound in bounds:
                bound.update(source=source.name, source_sha256=digest)
            with patch.object(replay, "point_table", points_at_voltage):
                report = replay.report(root, bounds)
            self.assertEqual(report["components_uv"], [[voltages[0], voltages[-2]]])
            stored = root / "points-and-spans.json"
            stored.write_text(json.dumps(report))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(run_cm_window.main(["assess", "--report", str(stored)]), 0)
        rectangles = json.loads(out.getvalue())["rectangles"]
        self.assertEqual(len(rectangles), len(bounds) + 1)
        identity = ("vcm_uv", "temperature_c", "process", "supply_v", "row")
        for rectangle in rectangles:
            omitted = all(rectangle[k] == missing[k] for k in identity)
            expected = "enclosure unavailable" if omitted else "enclosure supplied"
            self.assertEqual(rectangle["status"], expected, rectangle)


def offset_draw(i, corner_index, n_low, section="mos_ss_mismatch", temp=-40):
    levels = [0] * n_low + [1] * (33 - n_low)
    values = {
        "vcm_meas": (0.575, "V"),
        "temp_meas": (temp, "C"),
        "vdd_meas": (1.2, "V"),
        "lowcount": (n_low, "levels"),
        "vos_mv": (-48 + (n_low - 0.5) * 3, "mV"),
    }
    values.update({f"rung{k}": (v, "V/V") for k, v in enumerate(levels)})
    return {
        "process": section,
        "supply_v": {"vsup": 1.2},
        "temperature_c": temp,
        "monte_carlo": {"sample_index": i, **replay._planned_seeds(corner_index, i)},
        "status": "pass",
        "measurements": [
            {"name": k, "value": v, "unit": u, "status": "pass"}
            for k, (v, u) in values.items()
        ],
    }


def offset_population(corner_index=3, temp=-40, scale=1.0):
    return [
        offset_draw(
            i,
            corner_index,
            round(16.5 + scale * NormalDist().inv_cdf((i + 0.5) / 256)),
            temp=temp,
        )
        for i in range(256)
    ]


def offset_controls():
    mismatch = [offset_draw(i, 0, 16 + i % 2, "mos_tt_mismatch", 27) for i in range(4)]
    nominal = [offset_draw(i, 1, 16, "mos_tt", 27) for i in range(4)]
    return mismatch + nominal


class PointGates(unittest.TestCase):
    def test_incomplete_and_duplicate_offset_samples(self):
        corners = offset_population()
        measured = replay._offset(corners, 575000, 3)
        self.assertTrue(measured["numeric_gate"], measured)
        self.assertEqual(measured["usable"], 256)
        for c in corners[:57]:
            c["status"] = "error"
        incomplete = replay._offset(corners, 575000, 3)
        self.assertFalse(incomplete["numeric_gate"])
        self.assertEqual(incomplete["usable"], 199)
        self.assertEqual(len(incomplete["excluded"]), 57)
        corners[-1]["monte_carlo"]["seed"] = corners[0]["monte_carlo"]["seed"]
        with self.assertRaisesRegex(ValueError, "distinct"):
            replay._offset(corners, 575000, 3)

    def test_bad_or_missing_enclosure_derivation(self):
        from kltsim.cm_window_report import report

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "proof.md").write_text("changed proof")
            with self.assertRaisesRegex(ValueError, "mismatched enclosure"):
                report(root, [{"source": "proof.md", "source_sha256": "0" * 64}])

    def test_residue_requires_stimulus_edges_and_sample_agreement(self):
        from kltsim.cm_window_report import _residue

        cards = {
            m["name"]: {
                "name": m["name"],
                "unit": m["unit"],
                "value": 0,
                "status": "pass",
            }
            for m in init.observables("init")
        }
        for name, unit, value in [
            ("temp_meas", "C", -40),
            ("vdd_meas", "V", 1.2),
            ("vcm_meas", "V", 0.575),
            ("bd0", "V", 0.001),
            ("bd1", "V", 0.001),
            ("cd0", "V", 0.1),
            ("cd1", "V", 0.10001),
            ("kick_sigdep_uv", "uV", 10),
            *((n, "V/V", 1) for n in init.GATES),
        ]:
            cards[name] = dict(name=name, unit=unit, value=value, status="pass")
        for name, value in [
            ("init_ctl_1n", 1),
            ("b_vd_strobe", 0.001),
            ("c_vd_strobe", 0.1),
            *((f"{br}_t_half", 31e-9) for br in "abc"),
        ]:
            cards[name]["value"] = value
        corner = dict(
            supply_v={"vsup": 1.2},
            temperature_c=-40,
            measurements=list(cards.values()),
            status="pass",
        )
        self.assertTrue(_residue(corner, 575000)["numeric_gate"])
        for name, value, reason in [
            ("b_vd_strobe", 0.00055, "stimulus"),
            ("b_t_half", 29e-9, "transitions"),
            ("init_ctl_55n", 1, "release"),
            ("kick_sigdep_uv", 12, "disagreement"),
        ]:
            old = cards[name]["value"]
            cards[name]["value"] = value
            with self.assertRaisesRegex(ValueError, reason):
                _residue(corner, 575000)
            cards[name]["value"] = old
        recovery = {
            "severity": "info",
            "code": "dc_homotopy_recovery",
            "recovered_via": "dynamic_gmin_stepping",
            "message": "DC operating point recovered via dynamic gmin stepping",
        }
        # klt 0.10's post-grading homotopy narration is reported with the
        # graded cell; the measured stimulus, release and gate rules decide.
        corner["diagnostics"] = [recovery]
        graded = _residue(corner, 575000)
        self.assertTrue(graded["numeric_gate"])
        self.assertEqual(graded["diagnostics"], [recovery])
        corner["diagnostics"].append({"severity": "info", "code": "batch_job_retry"})
        with self.assertRaisesRegex(ValueError, "untrusted kickback diagnostic"):
            _residue(corner, 575000)


class ReportReplay(unittest.TestCase):
    uv = 575000

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / cm_window.condition(self.uv).name / "graded"
        build.commit_inputs(cm_window.inputs(self.out, self.uv))

    def worker(self):
        return {
            "job_id": "klt-sim-test",
            "runner_models_lib_sha256": cm_window.MODEL_SHA,
            "models_lib_comparison": {"status": "match"},
            "worker_environment": {
                "capture": "ok",
                "simulator": {
                    "version_banner": "** ngspice-47 : Circuit level simulation\n",
                    "version_probe": "ok",
                },
                "pdk": {
                    "variant": "ihp-sg13g2",
                    "stamp_scope": "executed",
                    "models_staged": False,
                    "stamp_scheme": "store-version-sha256",
                    "stamp_text": "store:0.3.0",
                    "stamp_sha256": build.sha256_bytes(b"0.3.0"),
                },
                "pdk_stamp_comparison": {"status": "match"},
            },
        }

    def write_part(self, tag, corners, remote, out=None):
        out = out or self.out
        request = out / f"{tag}.request.json"
        req = json.loads(request.read_bytes())
        netlist_sha = build.sha256_file(out / req["netlist"])
        env = {
            "netlist_sha256": netlist_sha,
            "engine": "ngspice",
            "engine_version": "47",
            "models_lib_sha256_scope": "client",
            "models_lib_sha256": cm_window.MODEL_SHA,
            "remote": remote,
            "monte_carlo": req.get("monte_carlo"),
        }
        envelope = out / f"{tag}.envelope.json"
        envelope.write_text(
            json.dumps(
                {
                    "provenance": {
                        "input": {"content_hash": "sha256:" + netlist_sha},
                        "pdk": {"name": "ihp-sg13g2", "version": "fetched:0.3.0"},
                    },
                    "corners": corners,
                    "environment": env,
                }
            )
        )
        (out / f"{tag}.invocation.json").write_text(
            json.dumps(
                {
                    "tag": tag,
                    "issue": 609,
                    "vcm_uv": self.uv,
                    "stratum": out.name,
                    "exit_code": 0,
                    "request_sha256": build.sha256_file(request),
                    "envelope_sha256": build.sha256_file(envelope),
                }
            )
        )

    def cell(self, name, temp=-40):
        return next(
            row[name]
            for row in replay.report(self.root, [])["points"]
            if (row["vcm_uv"], row["process"], row["supply_v"], row["temperature_c"])
            == (self.uv, "ss", 1.2, temp)
        )

    def test_worker_evidence_precedes_decision_grading(self):
        corners = [decision_corner(("ss", 1.2, -40), vcm=0.575)]

        def check(remote):
            self.write_part("regeneration", corners, remote)
            return self.cell("decision")

        self.assertTrue(check(self.worker())["numeric_gate"])
        sources = self.worker()
        capture = sources["worker_environment"]
        capture["pdk"].update(stamp_scheme="sources-sha256", stamp_text="0.3.0")
        capture["pdk_stamp_comparison"] = {
            "status": "not_comparable",
            "reason": "client_stamp_unavailable",
        }
        self.assertTrue(check(sources)["numeric_gate"])
        # A klt 0.10 runner on a flat-layout install: no stamp to hash, and
        # the executed tree's own store marker is the release record.
        flat = self.worker()
        capture = flat["worker_environment"]
        capture["pdk"].update(
            stamp_scheme=None, stamp_text=None, stamp_sha256=None,
            install={"sha256": "8427eaeb" * 8, "version": "0.3.0", "via": None,
                     "synced": None},
            store_layout="flat",
        )
        capture["pdk_stamp_comparison"] = {
            "status": "not_comparable",
            "reason": "worker_stamp_unavailable",
        }
        self.assertTrue(check(flat)["numeric_gate"])
        for path, value in [
            (("worker_environment", "pdk", "install", "version"), "0.4.0"),
            (("worker_environment", "pdk", "install", "version"), None),
            (("worker_environment", "pdk", "install", "sha256"), "8427eaeb"),
            (("worker_environment", "pdk", "install", "sha256"), None),
            (("worker_environment", "pdk", "install"), None),
            (("worker_environment", "pdk", "stamp_sha256"), build.sha256_bytes(b"0.3.0")),
            (("worker_environment", "pdk", "store_layout"), None),
            (("worker_environment", "pdk", "store_layout"), "versioned"),
            (("worker_environment", "pdk_stamp_comparison"), {"status": "match"}),
            (("worker_environment", "pdk_stamp_comparison", "status"), "mismatch"),
            (("worker_environment", "pdk_stamp_comparison"),
             {"status": "not_comparable", "reason": "client_stamp_unavailable"}),
        ]:
            with self.subTest(path=path, value=value):
                job = copy.deepcopy(flat)
                obj = job
                for key in path[:-1]:
                    obj = obj[key]
                obj[path[-1]] = value
                result = check(job)
                self.assertFalse(result["numeric_gate"])
                self.assertNotIn("td_od50_ns", result)
        for path, value in [
            (("runner_models_lib_sha256",), "0" * 64),
            (("runner_models_lib_sha256",), None),
            (("models_lib_comparison", "status"), "mismatch"),
            (("worker_environment", "pdk_stamp_comparison", "status"), "mismatch"),
            (("worker_environment", "pdk", "variant"), "sky130A"),
            (("worker_environment", "pdk", "stamp_text"), "store:0.4.0"),
            (("worker_environment", "pdk", "stamp_sha256"), None),
            (("worker_environment", "pdk", "stamp_scope"), "image"),
            (("worker_environment", "pdk", "models_staged"), True),
            (
                ("worker_environment", "pdk_stamp_comparison"),
                {"status": "not_comparable", "reason": "worker_stamp_unavailable"},
            ),
            (("worker_environment",), None),
            (("worker_environment", "simulator"), None),
            (("worker_environment", "simulator", "version_probe"), "failed"),
            (("worker_environment", "simulator", "version_banner"), None),
            (
                ("worker_environment", "simulator", "version_banner"),
                "** ngspice-46 : Circuit level simulation\n",
            ),
            (
                ("worker_environment", "simulator", "version_banner"),
                "** ngspice-470 : Circuit level simulation\n",
            ),
        ]:
            with self.subTest(path=path, value=value):
                job = self.worker()
                obj = job
                for key in path[:-1]:
                    obj = obj[key]
                obj[path[-1]] = value
                result = check(job)
                self.assertFalse(result["numeric_gate"])
                self.assertNotIn("td_od50_ns", result)
        shard = self.worker()
        shard["job_id"] += "-2"
        fleet = {
            "fleet": [self.worker(), shard],
            "job_ids": ["klt-sim-test", shard["job_id"]],
        }
        self.assertTrue(check(fleet)["numeric_gate"])
        fleet["job_ids"].append("missing-job")
        self.assertFalse(check(fleet)["numeric_gate"])
        fleet["job_ids"].pop()
        # klt reports the last shard's version for the aggregate; a stale
        # version-46 worker must still withhold qualification (aggregate 47).
        old = self.worker()
        old["job_id"] = "klt-sim-old"
        old["worker_environment"]["simulator"]["version_banner"] = "** ngspice-46 : x\n"
        mixed = {
            "fleet": [old, self.worker()],
            "job_ids": ["klt-sim-old", "klt-sim-test"],
        }
        self.assertFalse(check(mixed)["numeric_gate"])
        del shard["runner_models_lib_sha256"]
        self.assertFalse(check(fleet)["numeric_gate"])

    def test_planned_offset_and_control_seeds_through_report(self):
        controls = offset_controls()
        self.write_part("offset-control", controls, self.worker())
        tag = "offset_mc.mos_ss_mismatch"
        corners = offset_population()
        # Golden values from the pinned klt 0.9.2 expansion, independent of replay.
        self.assertEqual(corners[0]["monte_carlo"]["seed"], 1181175733)
        seeds = ",".join(str(c["monte_carlo"]["seed"]) for c in corners)
        self.assertEqual(
            build.sha256_bytes(seeds.encode("ascii")),
            "c04dc981ef99cdf910bdc1701180990cf95455c9f2bfab539e8324630b596e78",
        )
        self.assertEqual(
            [controls[i]["monte_carlo"]["seed"] for i in (0, 4)],
            [1648052483, 1508373300],
        )
        self.write_part(tag, corners[::-1], self.worker())
        self.assertTrue(self.cell("offset")["numeric_gate"])

        # Exchange only the reported ngspice seeds, preserving 256 distinct values.
        m0, m1 = (c["monte_carlo"] for c in corners[:2])
        m0["seed"], m1["seed"] = m1["seed"], m0["seed"]
        self.write_part(tag, corners, self.worker())
        self.assertIn("planned seed", self.cell("offset")["problem"])
        m0["seed"], m1["seed"] = m1["seed"], m0["seed"]
        self.write_part(tag, corners, self.worker())

        # The two control sections are distinct base corners of one request.
        controls[4]["monte_carlo"] = controls[0]["monte_carlo"]
        self.write_part("offset-control", controls, self.worker())
        result = self.cell("offset")
        self.assertFalse(result["numeric_gate"])
        self.assertIn("planned seed", result["problem"])

    def test_refinement_uses_its_own_seed_block(self):
        out = self.out.parent / "intermediate"
        build.commit_inputs(cm_window.inputs(out, self.uv, intermediate=True))
        controls = offset_controls()
        self.write_part("offset-control", controls, self.worker(), out)
        tag = "offset_mc.mos_ss_mismatch"
        # Two temperatures per supply put 1.2 V / -6.5 C at index 2 instead of 3.
        corners = offset_population(2, -6.5)
        self.assertEqual(corners[0]["monte_carlo"]["seed"], 99335199)
        self.write_part(tag, corners, self.worker(), out)
        self.assertTrue(self.cell("offset", -6.5)["numeric_gate"])
        self.write_part(tag, offset_population(3, -6.5), self.worker(), out)
        self.assertIn("planned seed", self.cell("offset", -6.5)["problem"])
