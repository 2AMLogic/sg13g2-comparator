"""Decision-qualified kickback on both input-pair widths (issue #634). Stdlib
only, no PDK, no ngspice, no fleet: the bodies and requests are composed and
compared byte for byte against the archived grids of the same width, the
qualification rules are exercised on synthetic corners for every failure mode
the issue names, the offline report is built over a materialized staged
campaign, and the submit path is exercised with the fleet submit patched.
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import run_kickback_decision as rkd  # noqa: E402
from kltsim import build as build_mod  # noqa: E402
from kltsim import kickback_decision as kd  # noqa: E402
from kltsim import kickback_init_probe as kip  # noqa: E402
from kltsim import staged_run  # noqa: E402
from kltsim.benches import KICKBACK  # noqa: E402

ARCHIVED_W12 = (build_mod.EXPERIMENT_DIR / "campaigns" / "20261009-d73a9ac" / "kickback.body.spice")
GRID = kd.expected_keys()
VDD = 1.32
T_HALF = 30.9e-9
PINS = {"bpp": 0.6005, "bpn": 0.5995, "cpp": 0.65, "cpn": 0.55, "apa": 0.6005, "ana": 0.5995}
VD = {"a": 1e-3, "b": 1e-3, "c": 100e-3}


def key_of(label: str):
    return next(k for k in GRID if kd.point_label(k) == label)


def qualified_values(name: str) -> dict:
    """Every card of the arm's request at the values of a clean, qualified
    corner: full programmed stimulus, LOW before the strobe, rising at the
    strobe, gates 1, charge and residue within their Targets."""
    values = {}
    for m in kd.request(name)["measurements"]:
        n = m["name"]
        if n == "vdd_meas":
            values[n] = VDD
        elif n == "temp_meas":
            values[n] = 27.0
        elif n.endswith("_t_half") or n.endswith("_t_pair"):
            values[n] = T_HALF
        elif n.startswith("init_ctl_"):
            values[n] = 1.0 if n == "init_ctl_1n" else 0.0
        elif re.fullmatch(r"[abc]_(dp|dn)_\d+n", n):
            # dp (the non-inverting output) is still LOW at the 30 ns strobe and
            # HIGH after it; dn is its complement.
            dp = n.split("_")[1] == "dp"
            after = int(n.split("_")[2][:-1]) > 30
            values[n] = (VDD if after else 0.0) if dp else (0.0 if after else VDD)
        elif n in ("dan_29n", "dbn_29n", "dcn_29n"):
            values[n] = 0.0
        elif re.fullmatch(r"[abc]_vd_(1n|26n|strobe)", n) or n in ("bd0", "bd1", "cd0", "cd1"):
            values[n] = VD[n[0]]
        elif n == "kick_sigdep_uv":
            values[n] = 9.5
        elif n in ("qkick_p_fc", "qkick_n_fc", "qkick_fc"):
            values[n] = 20.0
        elif re.fullmatch(r"(bpp|bpn|cpp|cpn|apa|ana)_\d+n", n):
            values[n] = PINS[n.split("_")[0]]
        elif n in ("dout_1k_end", "dout_float_small_end", "dout_float_big_end"):
            values[n] = 1.0
        else:
            values[n] = 0.0
    return values


def corner(key, overrides=None, **kw):
    """A synthetic corner of the request at ``key`` with every measurement
    present once; ``overrides`` replace values (None makes a card unmeasured)."""
    proc, supply, temp = key
    base = qualified_values("w12")
    base["vdd_meas"], base["temp_meas"] = supply, float(temp)
    ms = []
    for m in kd.request("w12")["measurements"]:
        v = base[m["name"]]
        status = "pass"
        if overrides and m["name"] in overrides:
            v = overrides[m["name"]]
            status = "error" if v is None else "pass"
        ms.append({"name": m["name"], "value": v, "unit": m["unit"], "status": status,
                   "margin": None})
    c = {"corner_id": f"mos_{proc}/{supply:.3f}V/{temp:g}C".replace("-40C", "n40C"),
         "process": f"mos_{proc}", "supply_v": {"vsup": supply}, "temperature_c": temp,
         "status": "pass", "runtime_s": 6.4, "measurements": ms, "diagnostics": [],
         "monte_carlo": None}
    c.update(kw)
    return c


def envelope(name: str, corners, status="pass"):
    return {"schema_version": 1, "netlist": kd.BODY_NAME, "status": status,
            "corner_count": len(corners), "passed": len(corners), "failed": 0, "errored": 0,
            "environment": {"engine": "ngspice", "engine_version": "47",
                            "models_lib_sha256": "ab" * 32, "netlist_source": "schematic",
                            "netlist_sha256": build_mod.sha256_bytes(kd.expected_body(name).encode()),
                            "remote": {"provider": "aws-batch-fleet", "job_id": f"klt-sim-{name}",
                                       "lifecycle": "spot", "state": "done",
                                       "instance_type": "m6i.4xlarge"}},
            "provenance": {"klt_version": "0.9.2",
                           "input": {"content_hash": "sha256:" + build_mod.sha256_bytes(
                               kd.expected_body(name).encode())}},
            "corners": corners}


def materialize(root: Path, envs: dict) -> Path:
    """Staged campaign ``c`` under ``root``: each arm's body + request and, for
    each ``name -> envelope`` (None: not run), the envelope and invocation."""
    campaign = root / "c"
    for name, env in envs.items():
        out = campaign / name
        out.mkdir(parents=True)
        for fname, data in kd.input_bytes(name).items():
            (out / fname).write_bytes(data)
        if env is None:
            continue
        raw = (json.dumps(env) + "\n").encode("utf-8")
        e, i = staged_run.pair(out, kd.TAG)
        e.write_bytes(raw)
        i.write_text(json.dumps({
            "tag": kd.TAG, "width": name, "issue": kd.ISSUE, "klt_version": "klt 0.9.2",
            "env": {"KLT_SIM_BACKEND": "batch"}, "exit_code": 0,
            "request_sha256": build_mod.sha256_file(out / f"{kd.TAG}.request.json"),
            "envelope_sha256": build_mod.sha256_bytes(raw),
            "started_utc": "s", "finished_utc": "f", **kd.extra(name)}), encoding="utf-8")
    return campaign


class BodyAndRequest(unittest.TestCase):
    def test_w12_body_is_the_archived_62_body_plus_the_init_block(self):
        # The committed baseline grid's body, byte for byte, then the block.
        self.assertEqual(kd.expected_body("w12"), ARCHIVED_W12.read_text(encoding="utf-8")
                         + kd.init_supplement())

    def test_w8_body_is_the_archived_candidate_body_plus_the_init_block(self):
        # The issue #92 full_w8_l034 body is today's DUT with exactly the
        # candidate override; the same bytes, then the same block.
        archived = build_mod.compose_body(KICKBACK, build_mod.BATCH_OSDI_DIR,
                                          geometry_overrides={"XM1.w": "8u", "XM2.w": "8u"})
        self.assertEqual(kd.expected_body("w8"), archived + kd.init_supplement())
        self.assertEqual(build_mod.extract_geometry(kd.expected_body("w8")),
                         {"XM1.w": "8u", "XM2.w": "8u"})
        self.assertEqual(build_mod.extract_geometry(kd.expected_body("w12")), {})

    def test_init_block_is_the_578_block_element_for_element(self):
        def elements(text):
            return [line.replace(kd.INIT_SW_MODEL, "SW").replace(kip.INIT_SW_MODEL, "SW")
                    for line in text.splitlines() if line.strip() and not line.startswith("*")]
        self.assertEqual(elements(kd.init_supplement()), elements(kip.init_supplement()))
        # and it is appended once, after the circuit, with nothing else changed
        body = kd.expected_body("w12")
        self.assertEqual(body.count("vclti clti 0"), 1)
        self.assertTrue(body.rstrip("\n").endswith(
            f".model {kd.INIT_SW_MODEL} sw ron=200 roff=1e12 vt=0.5 vh=0.1"))

    def test_only_the_declared_instances_change_between_arms(self):
        a = kd.expected_body("w12").splitlines()
        b = [line for line in kd.expected_body("w8").splitlines()
             if not line.startswith(build_mod.GEOMETRY_MARKER)
             and not line.startswith("*   base DUT (unmodified) sha256=")]
        self.assertEqual(len(a), len(b))
        changed = [(x, y) for x, y in zip(a, b) if x != y]
        # the two width fields, the DUT sha line and the DUT block's own hash line
        self.assertEqual([x for x, _ in changed if x.startswith("XM")], [
            "XM1 np vinp tail vss sg13_lv_nmos w=12u l=0.34u ng=1 m=1",
            "XM2 nn vinn tail vss sg13_lv_nmos w=12u l=0.34u ng=1 m=1"])
        self.assertEqual([x for x, _ in changed if x.startswith("*")], [
            "*   DUT:     design/comparator.spice  sha256="
            + build_mod.sha256_bytes(build_mod.load_dut_binding()["_netlist_path"].read_bytes()),
            "* ==== BEGIN DUT design/comparator.spice sha256="
            + build_mod.sha256_bytes(build_mod.load_dut_binding()["_netlist_path"].read_bytes())
            + " ===="])
        self.assertEqual(len(changed), 4)

    def test_input_pair_as_simulated(self):
        self.assertEqual(kd.metadata("w12")["input_pair"],
                         {"XM1": {"w": "12u", "l": "0.34u"}, "XM2": {"w": "12u", "l": "0.34u"}})
        self.assertEqual(kd.metadata("w8")["input_pair"],
                         {"XM1": {"w": "8u", "l": "0.34u"}, "XM2": {"w": "8u", "l": "0.34u"}})
        self.assertEqual(kd.metadata("w8")["dut_ib_a"], 2e-05)
        with self.assertRaises(kd.KickbackDecisionError):
            kd.width("w10")

    def test_request_is_the_62_grid_with_the_578_observables(self):
        for name in kd.WIDTHS:
            req = kd.request(name)
            names = [m["name"] for m in req["measurements"]]
            self.assertEqual(len(names), len(set(names)))
            self.assertEqual(req["measurements"][:len(KICKBACK.measurements)],
                             [m.request_entry() for m in KICKBACK.measurements])
            self.assertEqual(req["measurements"][len(KICKBACK.measurements):],
                             kip.observables("init"))
            self.assertEqual(req["netlist"], kd.BODY_NAME)
            self.assertEqual(req["backend"], "batch")
            self.assertEqual(req["batch"], {"capacity_wait_s": 600})
            self.assertEqual(req["corners"]["process"], ["mos_tt", "mos_ff", "mos_ss", "mos_fs", "mos_sf"])
            self.assertEqual(req["corners"]["supply_v"], {"vsup": [1.08, 1.2, 1.32]})
            self.assertEqual(req["corners"]["temperature_c"], [-40, 27, 125])
            self.assertEqual(req["_decision"]["issue"], kd.ISSUE)
            self.assertEqual(req["_decision"]["geometry_override"], kd.width(name))
            self.assertNotIn("monte_carlo", req)
        for card in ("dan_29n", "a_t_half", "a_dp_30n", "b_vd_strobe", "c_vd_strobe",
                     "dbn_29n", "dcn_29n", "b_t_half", "c_t_half", "init_ctl_1n",
                     "init_ctl_55n", "qkick_p_fc", "qkick_n_fc", "kick_sigdep_uv"):
            self.assertIn(card, [m["name"] for m in kd.request("w8")["measurements"]])


class Qualification(unittest.TestCase):
    def evaluate(self, overrides=None, **kw):
        return kd.evaluate_corner(corner(GRID[1], overrides, **kw))

    def test_clean_corner_qualifies_both_rows(self):
        rec = self.evaluate()
        for row in kd.ROWS:
            self.assertTrue(rec["rows"][row]["qualified"], rec["rows"][row]["failed"])
            self.assertEqual(rec["rows"][row]["verdict"], "MET")
        self.assertEqual(rec["rows"]["row4a"]["value"], 20.0)
        self.assertEqual(rec["rows"]["row4b"]["value"], 9.5)

    def test_rows_qualify_independently(self):
        # A missing crossing on the DRIVEN branch disqualifies the charge only.
        rec = self.evaluate({"a_t_half": None})
        self.assertFalse(rec["rows"]["row4a"]["qualified"])
        self.assertTrue(rec["rows"]["row4b"]["qualified"])
        self.assertEqual(rec["rows"]["row4a"]["verdict"], None)
        self.assertTrue(any("a_t_half missing" in x for x in rec["rows"]["row4a"]["failed"]))
        # A collapsed stimulus disqualifies the residue only.
        rec = self.evaluate({"b_vd_strobe": 0.018e-3, "c_vd_strobe": 1.82e-3})
        self.assertTrue(rec["rows"]["row4a"]["qualified"])
        self.assertFalse(rec["rows"]["row4b"]["qualified"])
        self.assertTrue(any("branch-b differential" in x and "outside" in x
                            for x in rec["rows"]["row4b"]["failed"]))
        # A floating branch already HIGH at 29 ns disqualifies the residue only.
        rec = self.evaluate({"dcn_29n": 1.0})
        self.assertTrue(rec["rows"]["row4a"]["qualified"])
        self.assertFalse(rec["rows"]["row4b"]["qualified"])
        # The driven branch HIGH at 29 ns disqualifies the charge only.
        rec = self.evaluate({"dan_29n": 1.0})
        self.assertFalse(rec["rows"]["row4a"]["qualified"])
        self.assertTrue(rec["rows"]["row4b"]["qualified"])

    def test_stimulus_tolerance_is_two_percent_at_the_strobe(self):
        ok = self.evaluate({"b_vd_strobe": 1.02e-3, "c_vd_strobe": 98e-3})
        self.assertTrue(ok["rows"]["row4b"]["qualified"])
        bad = self.evaluate({"c_vd_strobe": 102.01e-3})
        self.assertFalse(bad["rows"]["row4b"]["qualified"])
        # the 29 ns samples are context, not the rule: the strobe sample decides
        late = self.evaluate({"bd0": 0.5e-3})
        self.assertTrue(late["rows"]["row4b"]["qualified"])

    def test_transition_window_and_strobe_level(self):
        for value in (29.9e-9, 55.1e-9):
            rec = self.evaluate({"b_t_half": value})
            self.assertFalse(rec["rows"]["row4b"]["qualified"])
            self.assertTrue(rec["rows"]["row4a"]["qualified"])
        early = self.evaluate({"a_dp_30n": VDD * 0.9})
        self.assertFalse(early["rows"]["row4a"]["qualified"])
        self.assertTrue(any("already above half supply" in x for x in early["rows"]["row4a"]["failed"]))

    def test_gates(self):
        rec = self.evaluate({"dout_1k_end": 0.5})
        self.assertFalse(rec["rows"]["row4a"]["qualified"])
        self.assertTrue(rec["rows"]["row4b"]["qualified"])
        rec = self.evaluate({"dout_float_big_end": 0.5})
        self.assertTrue(rec["rows"]["row4a"]["qualified"])
        self.assertFalse(rec["rows"]["row4b"]["qualified"])

    def test_release_must_be_proven_for_both_rows(self):
        for override in ({"init_ctl_1n": 0.0}, {"init_ctl_29n": 1.0}, {"init_ctl_30n": None},
                         {"init_ctl_55n": 0.5}):
            rec = self.evaluate(override)
            for row in kd.ROWS:
                self.assertFalse(rec["rows"][row]["qualified"], (override, row))
                self.assertTrue(any(x.startswith("release:") for x in rec["rows"][row]["failed"]))

    def test_value_must_be_present_and_within_target(self):
        rec = self.evaluate({"qkick_p_fc": 26.0, "qkick_n_fc": 10.0, "qkick_fc": 26.0})
        self.assertTrue(rec["rows"]["row4a"]["qualified"])
        self.assertEqual(rec["rows"]["row4a"]["verdict"], "NOT MET")
        self.assertEqual(rec["rows"]["row4b"]["verdict"], "MET")
        rec = self.evaluate({"kick_sigdep_uv": 100.0})
        self.assertEqual(rec["rows"]["row4b"]["verdict"], "MET")
        rec = self.evaluate({"kick_sigdep_uv": 100.01})
        self.assertEqual(rec["rows"]["row4b"]["verdict"], "NOT MET")
        rec = self.evaluate({"qkick_p_fc": None})
        self.assertFalse(rec["rows"]["row4a"]["qualified"])
        self.assertTrue(any("qkick_p_fc missing" in x for x in rec["rows"]["row4a"]["failed"]))
        self.assertTrue(rec["rows"]["row4b"]["qualified"])
        rec = self.evaluate({"qkick_n_fc": float("nan")})
        self.assertFalse(rec["rows"]["row4a"]["qualified"])
        rec = self.evaluate({"qkick_fc": float("nan")})
        self.assertFalse(rec["rows"]["row4a"]["qualified"])

    def test_validity_failures_disqualify_both_rows(self):
        dup = corner(GRID[1])
        dup["measurements"].append(copy.deepcopy(dup["measurements"][0]))
        for rec, needle in (
                (kd.evaluate_corner(dup), "duplicate measurement"),
                (kd.evaluate_corner(corner(GRID[1], {"vdd_meas": 1.32})), "supply probe"),
                (kd.evaluate_corner(corner(GRID[1], {"temp_meas": -40.0})), "temperature probe"),
                (self.evaluate({"vdd_meas": None}), "supply probe"),
                (kd.evaluate_corner(corner(GRID[0], process="mos_xx")), "not on the 45-point grid"),
                (kd.evaluate_corner(corner(GRID[1], supply_v={})), "not on the 45-point grid")):
            for row in kd.ROWS:
                self.assertFalse(rec["rows"][row]["qualified"], needle)
                self.assertTrue(any(needle in x for x in rec["rows"][row]["failed"]), (needle, row))

    def test_convergence_diagnostic_is_reported_not_deciding(self):
        warn = {"severity": "warning", "code": "nonconvergence",
                "message": "Warning: Dynamic gmin stepping failed"}
        meas = {"severity": "error", "code": "measurement", "message": "a_t_half: no value"}
        rec = self.evaluate(status="error", diagnostics=[warn])
        for row in kd.ROWS:
            self.assertTrue(rec["rows"][row]["qualified"])
        self.assertEqual(len(rec["convergence_warnings"]), 1)
        rec = self.evaluate({"a_t_half": None}, status="error", diagnostics=[warn, meas])
        self.assertFalse(rec["rows"]["row4a"]["qualified"])
        self.assertTrue(rec["rows"]["row4b"]["qualified"])
        self.assertEqual(len(rec["measurement_errors"]), 1)
        rec = self.evaluate(status="error", diagnostics=[{"severity": "error", "code": "other",
                                                          "message": "x"}])
        for row in kd.ROWS:
            self.assertFalse(rec["rows"][row]["qualified"])
            self.assertTrue(any("diagnostic other" in x for x in rec["rows"][row]["failed"]))


    def reunit(self, spec, key=None, **kw):
        """The first grid corner with measurements re-expressed as
        ``name -> (value, unit)`` (the same physical quantity, another unit)."""
        c = corner(key or GRID[1], **kw)
        for m in c["measurements"]:
            if m["name"] in spec:
                m["value"], m["unit"] = spec[m["name"]]
        return kd.evaluate_corner(c)

    def test_equivalent_unit_representations_grade_identically(self):
        # (name -> (value in the declared unit, same quantity in another unit))
        cases = {
            "charge": ({"qkick_p_fc": 30.0, "qkick_n_fc": 30.0, "qkick_fc": 30.0},
                       {n: (0.030, "pC") for n in ("qkick_p_fc", "qkick_n_fc", "qkick_fc")}, "row4a"),
            "residue": ({kd.RESIDUE: 150.0}, {kd.RESIDUE: (0.150, "mV")}, "row4b"),
            "supply": ({}, {"vdd_meas": (GRID[1][1] * 1e3, "mV")}, "row4a"),
        }
        for label, (declared, other, row) in cases.items():
            with self.subTest(case=label):
                base = self.evaluate(declared or None)["rows"][row]
                alt = self.reunit(other)["rows"][row]
                self.assertEqual((alt["qualified"], alt["verdict"]),
                                 (base["qualified"], base["verdict"]), alt["failed"])
                self.assertAlmostEqual(alt["value"], base["value"])
        # and the failing charge / residue stay failing, never MET
        self.assertEqual(self.reunit({n: (0.030, "pC") for n in ("qkick_p_fc", "qkick_n_fc", "qkick_fc")}
                                     )["rows"]["row4a"]["verdict"], "NOT MET")
        self.assertEqual(self.reunit({kd.RESIDUE: (0.150, "mV")})["rows"]["row4b"]["verdict"], "NOT MET")

    def test_worst_pin_controls_the_bound_even_with_aggregate_rounding(self):
        rec = self.reunit({"qkick_p_fc": (0.019, "pC"), "qkick_n_fc": (0.0250001, "pC"),
                           "qkick_fc": (25.0, "fC")})
        row = rec["rows"]["row4a"]
        self.assertTrue(row["qualified"], row["failed"])
        self.assertAlmostEqual(row["value"], 25.0001)
        self.assertEqual(row["verdict"], "NOT MET")

    def test_supply_in_millivolts_does_not_flip_the_half_supply_check(self):
        # 1.08 V as 1080 mV with outputs at 0.8 V must still be judged against 0.54 V
        loud = {n: 0.8 for n in ("a_dp_30n", "b_dp_30n", "c_dp_30n")}
        c = corner(GRID[1], loud)
        raw = kd.evaluate_corner(c)
        supply = next(m for m in c["measurements"] if m["name"] == "vdd_meas")["value"]
        for m in c["measurements"]:
            if m["name"] == "vdd_meas":
                m["value"], m["unit"] = supply * 1e3, "mV"
        self.assertEqual(kd.evaluate_corner(c)["rows"], raw["rows"])

    def test_incompatible_or_missing_unit_disqualifies_the_consuming_row_only(self):
        for unit in ("fC", "pC-ish", None):
            with self.subTest(unit=unit):
                rec = self.reunit({kd.RESIDUE: (150.0, unit)})
                self.assertFalse(rec["rows"]["row4b"]["qualified"])
                self.assertIsNone(rec["rows"]["row4b"]["verdict"])
                self.assertTrue(any(kd.RESIDUE in f and "unit" in f
                                    for f in rec["rows"]["row4b"]["failed"]), rec["rows"]["row4b"]["failed"])
                self.assertTrue(rec["rows"]["row4a"]["qualified"], rec["rows"]["row4a"]["failed"])
        rec = self.reunit({"qkick_fc": (20.0, None)})
        self.assertFalse(rec["rows"]["row4a"]["qualified"])
        self.assertTrue(rec["rows"]["row4b"]["qualified"])


class Summary(unittest.TestCase):
    def records(self, **overrides):
        out = []
        for key in GRID:
            c = corner(key, overrides.get(kd.point_label(key)))
            out.append({**kd.evaluate_corner(c), "point": kd.point_label(key)})
        return out

    def test_verdicts(self):
        recs = self.records()
        for row in kd.ROWS:
            s = kd.summarise(recs, row)
            self.assertEqual((s["points_qualified"], s["coverage"], s["verdict"]), (45, "45/45", "MET"))
            self.assertEqual(s["min"], s["max"])
        self.assertEqual(kd.summarise(recs, "row4a")["qkick_p_fc"]["max"], 20.0)

        # one unqualified corner: INCOMPLETE, never MET, and named
        recs = self.records(**{kd.point_label(GRID[7]): {"a_t_half": None}})
        s = kd.summarise(recs, "row4a")
        self.assertEqual((s["points_qualified"], s["verdict"]), (44, "INCOMPLETE (44/45 qualified)"))
        self.assertEqual([x["point"] for x in s["invalid"]], [kd.point_label(GRID[7])])
        self.assertEqual(kd.summarise(recs, "row4b")["verdict"], "MET")

        # all qualified but one over the Target: NOT MET at the binding corner
        recs = self.records(**{kd.point_label(GRID[13]): {"qkick_fc": 31.0, "qkick_p_fc": 31.0}})
        s = kd.summarise(recs, "row4a")
        self.assertEqual((s["verdict"], s["max"], s["max_at"]), ("NOT MET", 31.0, kd.point_label(GRID[13])))
        self.assertEqual(s["stretch_verdict"], "NOT MET")


class Report(unittest.TestCase):
    def test_report_over_a_materialized_campaign(self):
        bad = {kd.point_label(GRID[5]): {"c_vd_strobe": 1.8e-3}}
        over = {kd.point_label(GRID[40]): {"qkick_fc": 30.0, "qkick_p_fc": 30.0}}
        warning = {"code": "nonconvergence", "severity": "warning", "message": "gmin stepping failed"}
        with tempfile.TemporaryDirectory() as td:
            campaign = materialize(Path(td), {
                "w12": envelope("w12", [corner(k, bad.get(kd.point_label(k)),
                                               diagnostics=[warning] if k == GRID[5] else []) for k in GRID]),
                "w8": envelope("w8", [corner(k, over.get(kd.point_label(k))) for k in GRID]),
            })
            with mock.patch.object(kd, "archived_context", lambda name: {
                    "campaign": name, "points": {}, "problems": []}):
                res = kd.report(campaign)
            self.assertEqual(res["problems"], [])
            w12, w8 = res["widths"]["w12"], res["widths"]["w8"]
            self.assertEqual(w12["summary"]["row4b"]["verdict"], "INCOMPLETE (44/45 qualified)")
            self.assertEqual(w12["summary"]["row4a"]["verdict"], "MET")
            self.assertEqual(w8["summary"]["row4a"]["verdict"], "NOT MET")
            self.assertEqual(w8["summary"]["row4b"]["verdict"], "MET")
            self.assertEqual(res["comparison"]["corners_both_qualified"], {"row4a": 45, "row4b": 44})
            self.assertEqual(res["comparison"]["qualified_max_ratio"]["row4a"], 30.0 / 20.0)
            self.assertEqual(res["comparison"]["per_point"][5]["row4b"]["ratio"], None)
            self.assertEqual(res["comparison"]["per_point"][0]["row4b"]["ratio"], 0.5 * 2)
            self.assertEqual(w12["remote"]["job_id"], "klt-sim-w12")
            self.assertEqual(w12["input_sha256"]["body"],
                             build_mod.sha256_bytes(kd.expected_body("w12").encode()))
            md = kd.render_markdown(res)
            self.assertIn("Convergence diagnostics", md)
            self.assertNotIn("which these corners all met", md)
            for needle in ("issue #634", "`w12`", "`w8`", "INCOMPLETE (44/45 qualified)",
                           "NOT MET", "Qualification rules", "branch-c differential at the 30 ns strobe",
                           kd.point_label(GRID[5])):
                self.assertIn(needle, md)
            # a changed staged input is refused before any grading
            (campaign / "w8" / kd.BODY_NAME).write_text("* edited\n", encoding="utf-8")
            with self.assertRaises(kd.KickbackDecisionError):
                kd.report(campaign)

    def test_report_names_a_missing_arm_and_a_tampered_pair(self):
        with tempfile.TemporaryDirectory() as td:
            campaign = materialize(Path(td), {"w12": envelope("w12", [corner(k) for k in GRID]),
                                              "w8": None})
            with mock.patch.object(kd, "archived_context", lambda name: {"points": {}, "problems": []}):
                res = kd.report(campaign)
                self.assertEqual(len(res["problems"]), 1)
                self.assertIn("w8: missing envelope", res["problems"][0])
                self.assertIsNone(res["comparison"])
                (campaign / "w12" / f"{kd.TAG}.envelope.json").write_text("{}", encoding="utf-8")
                with self.assertRaises(kd.KickbackDecisionError):
                    kd.report(campaign, ("w12",))

    def test_archived_context_reads_the_committed_baseline(self):
        ctx = kd.archived_context("w12")
        self.assertEqual(ctx["campaign"], "20261009-d73a9ac")
        self.assertEqual(ctx["problems"], [])
        self.assertEqual(len(ctx["points"]), 45)
        self.assertEqual(ctx["points"]["ff_125c_1.32v"]["qkick_fc"], 31.4623)
        self.assertIn(kd.RESIDUE, ctx["points"]["ff_125c_1.32v"])
        self.assertEqual(kd.archived_context("w8")["campaign"], "20261009-issue92/full_w8_l034")


class Runner(unittest.TestCase):
    def args(self, **kw):
        base = {"klt": "klt", "force": False, "capacity_wait_s": 600}
        base.update(kw)
        return argparse.Namespace(**base)

    def test_read_pair_accepts_minimal_invocation_and_rejects_wrong_identity(self):
        with tempfile.TemporaryDirectory() as td:
            campaign = materialize(Path(td), {"w12": envelope("w12", [])})
            out = campaign / "w12"
            env_path, inv_path = staged_run.pair(out, kd.TAG)
            invocation = json.loads(inv_path.read_bytes())
            required = {key: invocation[key] for key in (
                "tag", "width", "issue", "request_sha256", "envelope_sha256")}
            inv_path.write_text(json.dumps(required), encoding="utf-8")
            self.assertEqual(kd.read_pair(out, "w12"), (env_path, inv_path))
            for field, wrong in (("tag", "other"), ("width", "w8"), ("issue", kd.ISSUE + 1)):
                with self.subTest(field=field):
                    inv_path.write_text(json.dumps({**required, field: wrong}), encoding="utf-8")
                    with self.assertRaisesRegex(kd.KickbackDecisionError, "invocation does not identify"):
                        kd.read_pair(out, "w12")

    def test_run_submits_through_staged_run_and_skips_an_existing_pair(self):
        with tempfile.TemporaryDirectory() as td:
            campaign = materialize(Path(td), {"w12": None})
            out = campaign / "w12"
            with mock.patch.object(kd.staged_run, "submit_part", return_value=0) as sub:
                self.assertEqual(kd.run_width(out, "w12", self.args()), 0)
                sub.assert_called_once_with(out / f"{kd.TAG}.request.json", out, kd.TAG,
                                            mock.ANY, kd.extra("w12"))
            # staged inputs that drifted from the builder are refused
            (out / kd.BODY_NAME).write_text("* edited\n", encoding="utf-8")
            with self.assertRaises(kd.KickbackDecisionError):
                kd.run_width(out, "w12", self.args())

    def test_run_resumes_through_staged_run(self):
        with tempfile.TemporaryDirectory() as td:
            campaign = materialize(Path(td), {"w8": None})
            with mock.patch.object(kd.staged_run, "resume_part", return_value=0) as res:
                self.assertEqual(kd.run_width(campaign / "w8", "w8", self.args(), resume_job="j1"), 0)
                self.assertEqual(res.call_args.args[:5],
                                 (campaign / "w8" / f"{kd.TAG}.request.json", campaign / "w8",
                                  kd.TAG, mock.ANY, kd.extra("w8")))
                self.assertEqual(res.call_args.args[5], "j1")
            with self.assertRaises(kd.KickbackDecisionError):
                kd.run_width(campaign / "w8", "w10", self.args())

    def test_build_cli_is_append_only(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out = io.StringIO()
            argv = ["build", "--campaign", "c", "--root", str(root)]
            with contextlib.redirect_stdout(out):
                self.assertEqual(rkd.main(argv), 0)
                self.assertEqual(rkd.main(argv), 0)
            self.assertEqual(out.getvalue().count("wrote "), 4)
            self.assertEqual(out.getvalue().count("unchanged "), 4)
            (root / "c" / "w12" / kd.BODY_NAME).write_text("* edited\n", encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(rkd.main(argv), 1)
            self.assertIn("append-only", err.getvalue())

    def test_report_cli_with_a_missing_corner_in_either_width_order(self):
        missing = "sf_125c_1.32v"
        w8_values = {"qkick_fc": 30.0, "qkick_p_fc": 30.0, "kick_sigdep_uv": 19.0}
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            campaign = materialize(root, {
                "w12": envelope("w12", [corner(k) for k in GRID]),
                "w8": envelope("w8", [corner(k, w8_values) for k in GRID if kd.point_label(k) != missing]),
            })
            argv = ["report", "--campaign", campaign.name, "--root", str(root)]
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                for first, second in (("w8", "w12"), ("w12", "w8")):
                    with self.subTest(first=first):
                        # A missing grid point signals a problem after publishing both reports.
                        self.assertEqual(rkd.main(argv + ["--width", first, "--width", second]), 1)
                        result = json.loads((campaign / "decision-report.json").read_text())
                        md = (campaign / "decision-report.md").read_text()
                        w12, w8 = (result["widths"][key]["summary"] for key in ("w12", "w8"))
                        self.assertEqual([w12[row]["coverage"] for row in kd.ROWS], ["45/45", "45/45"])
                        self.assertEqual([w8[row]["coverage"] for row in kd.ROWS], ["44/45", "44/45"])
                        self.assertIn(f"| `{missing}` | grid point not in the envelope |", md)
                        self.assertIn(f"| `{missing}` | 20 / 20 | 0 / 30.9 ns |", md)
                        self.assertIn(" | UNQUALIFIED | - / - ns |", md)
                        self.assertIn(" | - / - | - / - | - / - | UNQUALIFIED |", md)
                        self.assertIn("| Row 4a driven-pin charge | 20 | 30 | 1.5 |", md)
                        self.assertIn("| Row 4b floating-input residue | 9.5 | 19 | 2 |", md)
                        cells = [line.split(" | ") for line in md.splitlines()
                                 if line.startswith(f"| `{kd.point_label(GRID[1])}` |")]
                        self.assertEqual((cells[0][1], cells[0][4], cells[0][-1]), ("20 / 20", "30 / 20", "1.5 |"))
                        self.assertEqual((cells[1][4], cells[1][-1]), ("9.5", "19 |"))
                        self.assertEqual(result["comparison"]["qualified_max_ratio"], {"row4a": 1.5, "row4b": 2})
                        self.assertNotIn("every corner of both arms reported a measurement", md)
                        self.assertEqual(rkd.main(argv + ["--width", first, "--width", second, "--check"]), 0)

    def test_report_cli(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            campaign = materialize(root, {"w12": envelope("w12", [corner(k) for k in GRID]),
                                          "w8": envelope("w8", [corner(k) for k in GRID])})
            out = io.StringIO()
            with mock.patch.object(kd, "archived_context", lambda name: {"points": {}, "problems": []}), \
                    contextlib.redirect_stdout(out):
                self.assertEqual(rkd.main(["report", "--campaign", "c", "--root", str(root)]), 0)
                self.assertIn("row4a: 45/45 qualified, MET", out.getvalue())
                self.assertTrue((campaign / "decision-report.md").is_file())
                self.assertTrue((campaign / "decision-report.json").is_file())
                # the read-only twin
                self.assertEqual(rkd.main(["report", "--campaign", "c", "--root", str(root), "--check"]), 0)
                # a second write over different bytes is refused (append-only evidence)
                (campaign / "decision-report.md").write_text("edited\n", encoding="utf-8")
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    self.assertEqual(rkd.main(["report", "--campaign", "c", "--root", str(root)]), 1)


    def test_report_cli_normalises_units_before_grading(self):
        # The same physical measurements in another unit at one corner must not
        # change what the published report says.
        first = GRID[0]

        def run(spec):
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                corners = []
                for k in GRID:
                    c = corner(k, {"qkick_fc": 30.0, "qkick_p_fc": 30.0, "qkick_n_fc": 30.0,
                                   kd.RESIDUE: 150.0})
                    if k == first:
                        for m in c["measurements"]:
                            if m["name"] in spec:
                                m["value"], m["unit"] = spec[m["name"]]
                    corners.append(c)
                campaign = materialize(root, {"w12": envelope("w12", corners),
                                              "w8": envelope("w8", [corner(k) for k in GRID])})
                with mock.patch.object(kd, "archived_context",
                                       lambda name: {"points": {}, "problems": []}), \
                        contextlib.redirect_stdout(io.StringIO()):
                    rkd.main(["report", "--campaign", "c", "--root", str(root)])
                rows = json.loads((campaign / "decision-report.json").read_text())["widths"]["w12"]
                return {r: (rows["summary"][r]["verdict"], rows["summary"][r]["coverage"])
                        for r in kd.ROWS}

        base = run({})
        equivalent = run({"qkick_fc": (0.030, "pC"), "qkick_p_fc": (0.030, "pC"),
                          "qkick_n_fc": (0.030, "pC"), kd.RESIDUE: (0.150, "mV")})
        self.assertEqual(base, {"row4a": ("NOT MET", "45/45"), "row4b": ("NOT MET", "45/45")})
        self.assertEqual(equivalent, base)


if __name__ == "__main__":
    unittest.main()
