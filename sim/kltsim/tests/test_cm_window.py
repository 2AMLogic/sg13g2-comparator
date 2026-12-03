"""Contracts of the #609 campaign inputs, offset statistics and span intersection."""

import json
import unittest
from pathlib import Path

from kltsim import cm_window, cmdecision, kickback_init_probe as init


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
        from statistics import NormalDist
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
        from tempfile import TemporaryDirectory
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


class PointGates(unittest.TestCase):
    def test_incomplete_and_duplicate_offset_samples(self):
        from statistics import NormalDist
        from kltsim.cm_window_report import _offset

        corners = []
        for i in range(256):
            n_low = round(16.5 + NormalDist().inv_cdf((i + 0.5) / 256))
            levels = [0] * n_low + [1] * (33 - n_low)
            values = {
                "vcm_meas": (0.575, "V"),
                "temp_meas": (-40, "C"),
                "vdd_meas": (1.2, "V"),
                "lowcount": (n_low, "levels"),
                "vos_mv": (-48 + (n_low - 0.5) * 3, "mV"),
            }
            values.update({f"rung{k}": (v, "V/V") for k, v in enumerate(levels)})
            corners.append(
                {
                    "process": "mos_ss_mismatch",
                    "supply_v": {"vsup": 1.2},
                    "temperature_c": -40,
                    "monte_carlo": {"sample_index": i, "seed": 1000 + i},
                    "status": "pass",
                    "measurements": [
                        {"name": k, "value": v, "unit": u, "status": "pass"}
                        for k, (v, u) in values.items()
                    ],
                }
            )
        measured = _offset(corners, 575000)
        self.assertTrue(measured["numeric_gate"], measured)
        self.assertEqual(measured["usable"], 256)
        for c in corners[:57]:
            c["status"] = "error"
        incomplete = _offset(corners, 575000)
        self.assertFalse(incomplete["numeric_gate"])
        self.assertEqual(incomplete["usable"], 199)
        self.assertEqual(len(incomplete["excluded"]), 57)
        corners[-1]["monte_carlo"]["seed"] = 1000
        with self.assertRaisesRegex(ValueError, "distinct"):
            _offset(corners, 575000)

    def test_bad_or_missing_enclosure_derivation(self):
        from tempfile import TemporaryDirectory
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
