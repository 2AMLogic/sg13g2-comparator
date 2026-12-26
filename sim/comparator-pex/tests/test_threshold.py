"""Static-threshold bench generator and reducer (issue #662). Stdlib only, synthetic envelopes."""

import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

PEX = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PEX))

import make_threshold as mt  # noqa: E402
import make_threshold_report as mtr  # noqa: E402


def simulate(thresholds: dict) -> dict:
    """Ideal bisecting latch: measurement values for the given per-instance vd thresholds (mV)."""
    values = {}
    for i, th in thresholds.items():
        vd = mt.VSTART_MV
        for k in range(mt.N_CYCLES):
            high = (vd > th) == (mt.POLARITY[i] > 0)
            values.update({f"v{i}{k}": vd * 1e-3, f"c{i}{k}": 1.0 if high else -1.0, f"d{i}{k}": 1.0 if high else 0.0})
            if k < len(mt.STEPS_MV):
                vd += -mt.STEPS_MV[k] if vd > th else mt.STEPS_MV[k]
    return values


class Bench(unittest.TestCase):
    def test_request_stimulus_matches_across_legs_and_source_is_traced(self):
        for kind in mt.KINDS:
            requests = []
            for leg in mt.LEGS:
                req = mt.request(leg, kind)
                self.assertEqual(req.pop("netlist"), f"../dut/tb_threshold.{leg}.sp")
                self.assertEqual(req.pop("netlist_source"), "schematic" if leg == "schematic" else "extracted")
                requests.append(req)
            self.assertEqual(requests, [requests[0]] * 3)

    def test_grids_are_mismatch_off_and_batch_only_by_default(self):
        for leg in mt.LEGS:
            req = mt.request(leg, "pvt")
            self.assertEqual(req.get("backend"), "batch")
            self.assertEqual(req["corners"], mt.corners(True))
            self.assertNotIn("monte_carlo", req)
            self.assertEqual(len(set(mtr.grid_ids())), 45)
            self.assertLess(mt.STEPS_MV[-1], 0.05)

    def test_legs_differ_only_in_include(self):
        texts = {leg: mt.bench(leg).splitlines() for leg in mt.LEGS}
        ref = texts["schematic"]
        for leg, lines in texts.items():
            self.assertEqual(len(lines), len(ref), leg)
            diff = [(a, b) for a, b in zip(ref, lines) if a != b]
            self.assertEqual(
                diff, [] if leg == "schematic" else [(f".include {mt.LEGS['schematic']}", f".include {mt.LEGS[leg]}")]
            )

    def test_includes_exist(self):
        for rel in mt.LEGS.values():
            self.assertTrue((PEX / "dut" / rel).is_file(), rel)

    def test_committed_outputs_are_fresh(self):
        for path, text in mt.build().items():
            self.assertEqual(path.read_text(), text, path.name)


class Reduce(unittest.TestCase):
    def test_no_slack_above_maximum_bracket(self):
        values = {"va0": 0, "ca0": -1, "da0": 0, "va1": 0.0000505, "ca1": 1, "da1": 1}
        self.assertFalse(mtr.bracket(values, "a")["valid"])
        values["va1"] = 0.00005
        self.assertTrue(mtr.bracket(values, "a")["valid"])
        values["va1"] = -0.00001
        self.assertFalse(mtr.bracket(values, "a")["valid"])

    def test_failed_measurements_and_invalid_numbers_cannot_certify_a_bracket(self):
        values = {"va0": 0, "ca0": -1, "da0": 0, "va1": 0.000025, "ca1": 1, "da1": 1}
        corner = {
            "status": "pass",
            "measurements": [
                {"name": name, "value": value, "status": "error" if name == "da0" else "pass"}
                for name, value in values.items()
            ],
        }
        self.assertFalse(mtr.bracket(mtr.corner_values(corner), "a")["valid"])
        corner["measurements"][2]["status"] = "pass"
        corner["status"] = "error"
        self.assertFalse(mtr.bracket(mtr.corner_values(corner), "a")["valid"])
        for invalid in (float("inf"), True, float("nan"), "1"):
            self.assertFalse(mtr.bracket({**values, "ca1": invalid}, "a")["valid"])

    def test_duplicate_measurements_rejected(self):
        meas = {"name": "da0", "value": 1, "status": "pass"}
        with self.assertRaisesRegex(ValueError, "duplicate"):
            mtr.corner_values({"status": "pass", "measurements": [meas, meas]})

    def test_bracket_is_one_step_and_holds_the_threshold(self):
        for th in (-1.234, -0.51, 0.0, 0.73, 2.9):
            b = mtr.bracket(simulate({"a": th}), "a")
            self.assertTrue(b["valid"], th)
            self.assertAlmostEqual(b["hi_mv"] - b["lo_mv"], mt.STEPS_MV[-1])
            self.assertTrue(b["lo_mv"] < th + 1e-9 and th < b["hi_mv"] + 1e-9, (th, b))

    def test_out_of_range_is_unresolved(self):
        b = mtr.bracket(simulate({"a": 9.0}), "a")
        self.assertFalse(b["valid"])
        self.assertIsNone(b["threshold_mv"])

    def test_disagreeing_or_missing_decisions_are_not_used(self):
        self.assertIsNone(mtr.decision(1.0, 0.0))
        self.assertIsNone(mtr.decision(0.3, 1.0))
        self.assertIsNone(mtr.decision(None, 1.0))
        self.assertFalse(mtr.bracket({}, "a")["valid"])

    def test_controls_pass_on_a_correct_bench(self):
        r = mtr.reduce_values(simulate({"a": -0.51, "p": -1.01, "s": 0.51}))
        self.assertTrue(r["controls"]["positive"]["pass"])
        self.assertEqual(r["controls"]["negative"]["kind"], "sign_reversal")
        self.assertTrue(r["controls"]["negative"]["pass"])

    def test_symmetric_case_claims_no_reversal(self):
        r = mtr.reduce_values(simulate({"a": 0.0, "p": -0.5, "s": 0.0}))
        self.assertEqual(r["controls"]["negative"]["kind"], "within_bracket_of_zero")
        self.assertTrue(r["controls"]["negative"]["pass"])

    def test_control_tolerance_is_one_direct_bracket(self):
        r = mtr.reduce_values(simulate({"a": 0.025, "p": -0.45, "s": 0.025}))
        self.assertTrue(r["controls"]["positive"]["pass"])
        self.assertEqual(r["controls"]["negative"]["kind"], "within_bracket_of_zero")
        self.assertTrue(r["controls"]["negative"]["pass"])
        r = mtr.reduce_values(simulate({"a": 0.025, "p": -0.425, "s": -0.05}))
        self.assertFalse(r["controls"]["positive"]["pass"])
        self.assertFalse(r["controls"]["negative"]["pass"])

    def test_controls_fail_when_broken(self):
        r = mtr.reduce_values(simulate({"a": -0.51, "p": -0.51, "s": -0.51}))
        self.assertFalse(r["controls"]["positive"]["pass"])
        self.assertFalse(r["controls"]["negative"]["pass"])


class Report(unittest.TestCase):
    def envelope(self, leg, th):
        meas = [
            {"name": k, "value": v, "status": "pass"} for k, v in simulate({"a": th, "p": th - 0.5, "s": -th}).items()
        ]
        files = (PEX / "dut" / f"tb_threshold.{leg}.sp", PEX / "dut" / mt.LEGS[leg])
        env = {
            "backend": {"resolved": "batch"},
            "remote": {"job_id": "test-job"},
            "netlist_closure": [{"sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in files],
        }
        return {
            "status": "pass",
            "environment": env,
            "corners": [{"corner_id": c, "status": "pass", "measurements": meas} for c in mtr.grid_ids()[1:]],
        }

    def test_probe_is_read_only_and_checks_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for leg, th in zip(mt.LEGS, (0, 0, -0.5)):
                env = self.envelope(leg, th)
                env["environment"].pop("remote")
                env["environment"]["backend"]["resolved"] = "local"
                env["corners"] = [c for c in env["corners"] if c["corner_id"] == mtr.NOMINAL_ID]
                path = tmp / f"{leg}.nominal.json"
                path.write_text(json.dumps(env))
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(mtr.main(["--probe", str(tmp)]), 0)
                self.assertIn("sign_reversal", out.getvalue())
                self.assertIn("within_bracket_of_zero", out.getvalue())
                env["corners"][0]["status"] = "error"
                path.write_text(json.dumps(env))
                self.assertEqual(mtr.main(["--probe", str(tmp)]), 1)
                self.assertEqual(len(list(tmp.iterdir())), 3)

    def test_grid_rejects_ambiguous_or_wrong_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for leg in mt.LEGS:
                (tmp / f"{leg}.pvt.json").write_text(json.dumps(self.envelope(leg, 0.0)))
            for case in ("duplicate", "wrong netlist", "local", "monte carlo", "off grid"):
                with self.subTest(case=case):
                    e = self.envelope("schematic", 0)
                    if case == "duplicate":
                        e["corners"].append(e["corners"][0])
                    elif case == "wrong netlist":
                        e["environment"] = self.envelope("pex", 0)["environment"]
                    elif case == "local":
                        e["environment"]["backend"]["resolved"] = "local"
                    elif case == "monte carlo":
                        e["corners"][0]["monte_carlo"] = {"sample": 0}
                    else:
                        e["corners"][0]["corner_id"] = "tt/unknown"
                    (tmp / "schematic.pvt.json").write_text(json.dumps(e))
                    with self.assertRaises(ValueError):
                        mtr.reduce_dir(tmp)

    def test_split_missing_corner_and_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            entries = []
            for leg, th in (("schematic", 0.0), ("devonly", -0.1), ("pex", -0.5)):
                path = tmp / f"{leg}.pvt.json"
                path.write_text(json.dumps(self.envelope(leg, th)))
                entries.append(
                    {
                        "name": f"sim/comparator-pex/reports/20260101-issue662-threshold/{path.name}",
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    }
                )
            r = mtr.reduce_dir(tmp)
            self.assertEqual(len(r["rows"]), 45)
            # the corner absent from every envelope is listed, not dropped or filled in
            self.assertEqual({u["corner_id"] for u in r["unresolved"]}, {mtr.grid_ids()[0]})
            self.assertEqual(len(r["unresolved"]), 9)
            self.assertIsNone(r["rows"][0]["split_mv"]["dev_to_pex"])
            self.assertEqual(r["summary"]["split_mv"]["sch_to_dev"]["mean"], -0.1)
            self.assertEqual(r["summary"]["split_mv"]["dev_to_pex"]["mean"], -0.4)
            self.assertAlmostEqual(r["summary"]["split_mv"]["sch_to_pex"]["mean"], -0.5, delta=0.05)
            self.assertIn("not compliance evidence for Row 1", mtr.render(r, "x"))
            args = [str(tmp), str(tmp / "threshold.pvt.20260101")]
            manifest = tmp / "manifests/artifacts/comparator-pex-20260101-issue662-threshold.manifest.json"
            manifest.parent.mkdir(parents=True)
            with patch.object(mtr, "ROOT", tmp):
                self.assertEqual(mtr.main(args), 2)  # missing manifest
                manifest.write_text(json.dumps({"entries": entries}))
                self.assertEqual(mtr.main(args), 0)
                self.assertEqual(mtr.main(["--check", *args]), 0)
                self.assertEqual(mtr.main(args), 2)  # append-only
                self.assertIn(manifest.name, (tmp / "threshold.pvt.20260101.md").read_text())
                entries[0]["sha256"] = "0" * 64
                manifest.write_text(json.dumps({"entries": entries}))
                self.assertEqual(mtr.main(["--check", *args]), 2)


if __name__ == "__main__":
    unittest.main()
