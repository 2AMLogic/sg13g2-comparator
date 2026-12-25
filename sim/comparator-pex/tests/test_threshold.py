"""Static-threshold bench generator and reducer (issue #662). Stdlib only, synthetic envelopes."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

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
            values.update({f"v{i}{k}": vd * 1e-3, f"c{i}{k}": 1.0 if high else -1.0,
                           f"d{i}{k}": 1.0 if high else 0.0})
            if k < len(mt.STEPS_MV):
                vd += -mt.STEPS_MV[k] if vd > th else mt.STEPS_MV[k]
    return values


class Bench(unittest.TestCase):
    def test_legs_differ_only_in_include(self):
        texts = {leg: mt.bench(leg).splitlines() for leg in mt.LEGS}
        ref = texts["schematic"]
        for leg, lines in texts.items():
            self.assertEqual(len(lines), len(ref), leg)
            diff = [(a, b) for a, b in zip(ref, lines) if a != b]
            self.assertEqual(diff, [] if leg == "schematic" else
                             [(f".include {mt.LEGS['schematic']}", f".include {mt.LEGS[leg]}")])

    def test_includes_exist(self):
        for rel in mt.LEGS.values():
            self.assertTrue((PEX / "dut" / rel).is_file(), rel)

    def test_committed_outputs_are_fresh(self):
        for path, text in mt.build().items():
            self.assertEqual(path.read_text(), text, path.name)


class Reduce(unittest.TestCase):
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

    def test_controls_fail_when_broken(self):
        r = mtr.reduce_values(simulate({"a": -0.51, "p": -0.51, "s": -0.51}))
        self.assertFalse(r["controls"]["positive"]["pass"])
        self.assertFalse(r["controls"]["negative"]["pass"])


class Report(unittest.TestCase):
    def envelope(self, th):
        meas = [{"name": k, "value": v} for k, v in simulate({"a": th, "p": th - 0.5, "s": -th}).items()]
        return {"status": "pass", "corners": [{"corner_id": c, "measurements": meas}
                                              for c in mtr.grid_ids()[1:]]}

    def test_split_missing_corner_and_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for leg, th in (("schematic", 0.0), ("devonly", -0.1), ("pex", -0.5)):
                (tmp / f"{leg}.pvt.json").write_text(json.dumps(self.envelope(th)))
            r = mtr.reduce_dir(tmp)
            self.assertEqual(len(r["rows"]), 45)
            # the corner absent from every envelope is listed, not dropped or filled in
            self.assertEqual({u["corner_id"] for u in r["unresolved"]}, {mtr.grid_ids()[0]})
            self.assertEqual(len(r["unresolved"]), 9)
            self.assertAlmostEqual(r["summary"]["split_mv"]["sch_to_pex"]["mean"], -0.5, delta=0.05)
            self.assertIn("not compliance evidence for Row 1", mtr.render(r, "x"))
            args = [str(tmp), str(tmp / "out.20260101")]
            self.assertEqual(mtr.main(args), 0)
            self.assertEqual(mtr.main(["--check", *args]), 0)
            self.assertEqual(mtr.main(args), 2)  # append-only


if __name__ == "__main__":
    unittest.main()
