"""Static-threshold bench generator and reducer (issue #662). Stdlib only, synthetic envelopes."""
import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from decimal import Decimal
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
        # Ideal stimulus, without cumulative floating-point integration error.
        vd = Decimal(str(mt.VSTART_MV))
        th = Decimal(str(th))
        for k in range(mt.N_CYCLES):
            high = (vd > th) == (mt.POLARITY[i] > 0)
            values.update({f"v{i}{k}": float(vd / 1000), f"c{i}{k}": 1.0 if high else -1.0,
                           f"d{i}{k}": 1.0 if high else 0.0})
            if k < len(mt.STEPS_MV):
                step = Decimal(str(mt.STEPS_MV[k]))
                vd += -step if vd > th else step
    return values


def measured_bracket(lo_mv, hi_mv, inst="a"):
    low, high = mt.POLARITY[inst] < 0, mt.POLARITY[inst] > 0
    return mtr.bracket({f"v{inst}0": lo_mv / 1e3, f"c{inst}0": 1 if low else -1, f"d{inst}0": int(low),
                        f"v{inst}1": hi_mv / 1e3, f"c{inst}1": 1 if high else -1, f"d{inst}1": int(high)}, inst)


def control_brackets(a, p, s, width=0.05):
    return {inst: measured_bracket(th - width / 2, th + width / 2, inst)
            for inst, th in zip(mt.INSTANCES, (a, p, s))}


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

    def test_requests_record_executed_transient_for_every_corner(self):
        for leg in mt.LEGS:
            for kind in mt.KINDS:
                with self.subTest(leg=leg, kind=kind):
                    request = mt.request(leg, kind)
                    self.assertEqual(request["analysis_overrides"], [{"match": {}, "args": mt.tran_args(kind)}])

    def test_pvt_requests_wait_for_fleet_capacity(self):
        for leg in mt.LEGS:
            with self.subTest(leg=leg):
                self.assertEqual(mt.request(leg, "pvt")["batch"]["capacity_wait_s"], 600)


class Reduce(unittest.TestCase):
    def test_measured_width_bound_before_rounding(self):
        for lo in (0., -0.525, 2.9):
            for width, expected in ((0.0499999, True), (0.05, True), (0.0500001, False), (0.0509, False),
                                    (0., False), (-0.01, False)):
                with self.subTest(lo=lo, width=width):
                    b = measured_bracket(lo, lo + width)
                    self.assertEqual(b["valid"], expected)
                    self.assertEqual(b["threshold_mv"] is not None, expected)
        # A nominal PEX probe measured these injected endpoints, in mV.
        self.assertFalse(measured_bracket(-1.02499, -0.974986, "p")["valid"])

    def test_control_bound_on_unrounded_midpoints(self):
        for p, expected in ((-0.4500001, True), (-0.45, True), (-0.4499999, False)):
            with self.subTest(p=p):
                self.assertEqual(mtr.controls(control_brackets(0., p, 0.))["positive"]["pass"], expected)
        for s, expected in ((0.0499999, True), (0.05, True), (0.0500001, False)):
            with self.subTest(s=s):
                result = mtr.controls(control_brackets(0., -0.5, s))["negative"]
                self.assertEqual(result["kind"], "within_bracket_of_zero")
                self.assertEqual(result["pass"], expected)
        for a in (0.0500001, 0.051):
            result = mtr.controls(control_brackets(a, a - 0.5, a))["negative"]
            self.assertEqual(result["kind"], "sign_reversal")
            self.assertFalse(result["pass"])
        for s, expected in ((-0.4499999, True), (-0.45, True), (-0.4500001, False)):
            with self.subTest(s=s):
                result = mtr.controls(control_brackets(0.4, -0.1, s))["negative"]
                self.assertEqual(result["kind"], "sign_reversal")
                self.assertEqual(result["pass"], expected)
        # The control tolerance follows the actual direct bracket, even when
        # bisection successfully encloses the direct threshold more tightly.
        result = mtr.controls(control_brackets(0., -0.47, 0.03, width=0.025))
        self.assertFalse(result["positive"]["pass"])
        self.assertFalse(result["negative"]["pass"])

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

    def test_failed_or_nonfinite_measurements_cannot_certify_a_bracket(self):
        values = {"va0": 0, "ca0": -1, "da0": 0, "va1": 0.000025, "ca1": 1, "da1": 1}
        corner = {"status": "pass", "measurements": [
            {"name": k, "value": v, "status": "error" if k == "da0" else "pass"} for k, v in values.items()]}
        self.assertFalse(mtr.bracket(mtr.corner_values(corner), "a")["valid"])
        corner["measurements"][2]["status"] = "pass"
        corner["status"] = "error"
        self.assertFalse(mtr.bracket(mtr.corner_values(corner), "a")["valid"])
        for bad in (float("inf"), float("nan"), True, "1"):
            self.assertFalse(mtr.bracket({**values, "ca1": bad}, "a")["valid"])
        corner["status"] = "pass"
        corner["measurements"].append(corner["measurements"][0])
        with self.assertRaisesRegex(ValueError, "duplicate measurement"):
            mtr.corner_values(corner)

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
    def envelope(self, leg, th, kind="pvt"):
        meas = [{"name": k, "value": v, "status": "pass"}
                for k, v in simulate({"a": th, "p": th - 0.5, "s": -th}).items()]
        files = (PEX / "dut" / f"tb_threshold.{leg}.sp", PEX / "dut" / mt.LEGS[leg])
        environment = {"backend": {"resolved": "batch" if kind == "pvt" else "local"},
                       "netlist_closure": [{"sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]}
        if kind == "pvt":
            ids = mtr.grid_ids()[1:]
            environment["remote"] = {"job_id": f"test-{leg}"}
            environment["netlist_closure_scope"] = "staged"
        else:
            suffix = f",vstart_mv={mt.VSTART_HISTORY_MV}" if kind == "history" else ""
            ids = [mtr.NOMINAL_ID + suffix]
        corners = [{"corner_id": c, "status": "pass", "measurements": meas,
                    "analysis_args": mt.tran_args(kind)} for c in ids]
        return {"status": "pass", "environment": environment, "corners": corners}

    def write_envelope(self, directory, leg, th, kind="pvt"):
        path = directory / f"{leg}.{kind}.json"
        path.write_text(json.dumps(self.envelope(leg, th, kind)))
        return path

    def test_swapped_grid_and_probes_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for leg in mt.LEGS:
                self.write_envelope(tmp, leg, 0.)
            path = tmp / "devonly.pvt.json"
            path.write_bytes((tmp / "schematic.pvt.json").read_bytes())
            with self.assertRaisesRegex(ValueError, "netlist or include does not match devonly"):
                mtr.reduce_dir(tmp)
            self.write_envelope(tmp, "devonly", 0.)
            for kind in mtr.PROBES:
                with self.subTest(kind=kind):
                    path = tmp / f"pex.{kind}.json"
                    path.write_text(json.dumps(self.envelope("schematic", 0., kind)))
                    with self.assertRaisesRegex(ValueError, "netlist or include does not match pex"):
                        mtr.reduce_dir(tmp)
                    path.unlink()

    def test_probe_without_executed_analysis_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            for kind in mtr.PROBES:
                with self.subTest(kind=kind):
                    path = Path(tmp) / f"schematic.{kind}.json"
                    env = self.envelope("schematic", 0., kind)
                    del env["corners"][0]["analysis_args"]
                    path.write_text(json.dumps(env))
                    with self.assertRaisesRegex(ValueError, "expected executed transient arguments"):
                        mtr.read_envelope(path, "schematic", kind)

    def test_grid_requires_executed_transient_at_every_returned_corner(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "devonly.pvt.json"
            for bad_args in (None, mt.tran_args("fine")):
                with self.subTest(bad_args=bad_args):
                    env = self.envelope("devonly", 0.)
                    corner = env["corners"][-1]
                    if bad_args is None:
                        del corner["analysis_args"]
                    else:
                        corner["analysis_args"] = bad_args
                    path.write_text(json.dumps(env))
                    with self.assertRaisesRegex(ValueError, "expected executed transient arguments") as err:
                        mtr.read_envelope(path, "devonly", "pvt")
                    self.assertIn(corner["corner_id"], str(err.exception))

    def test_grid_rejects_ambiguous_or_non_batch_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for leg in mt.LEGS:
                self.write_envelope(tmp, leg, 0.)
            for case in ("duplicate", "wrong include", "collection only", "local", "monte carlo", "off grid"):
                with self.subTest(case=case):
                    e = self.envelope("schematic", 0.)
                    if case == "duplicate":
                        e["corners"].append(e["corners"][0])
                    elif case == "wrong include":
                        e["environment"]["netlist_closure"][1]["sha256"] = "0" * 64
                    elif case == "collection only":
                        e["environment"]["netlist_closure_scope"] = "client-at-collection"
                    elif case == "local":
                        e["environment"]["backend"]["resolved"] = "local"
                    elif case == "monte carlo":
                        e["corners"][0]["monte_carlo"] = {"sample": 0}
                    else:
                        e["corners"][0]["corner_id"] = "tt/unknown"
                    (tmp / "schematic.pvt.json").write_text(json.dumps(e))
                    with self.assertRaises(ValueError):
                        mtr.reduce_dir(tmp)

    def test_overwide_bracket_is_unresolved_in_split_and_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for leg in mt.LEGS:
                self.write_envelope(tmp, leg, 0.)
            env = self.envelope("devonly", -0.1)
            corner = env["corners"][0]
            corner["measurements"] = [m for m in corner["measurements"] if m["name"][1] != "a"]
            corner["measurements"].extend({"name": k, "value": v, "status": "pass"}
                                          for k, v in {"va0": -0.000125, "ca0": -1, "da0": 0,
                                                       "va1": -0.0000749, "ca1": 1, "da1": 1}.items())
            (tmp / "devonly.pvt.json").write_text(json.dumps(env))
            report = mtr.reduce_dir(tmp)
            row = report["rows"][1]
            self.assertEqual(row["corner_id"], corner["corner_id"])
            self.assertFalse(row["legs"]["devonly"]["a"]["valid"])
            self.assertIsNone(row["split_mv"]["sch_to_dev"])
            self.assertIsNone(row["split_mv"]["dev_to_pex"])
            self.assertIsNotNone(row["split_mv"]["sch_to_pex"])
            self.assertIn({"corner_id": row["corner_id"], "leg": "devonly", "instance": "a",
                           "reason": "bracket not positive or wider than 0.05 mV"}, report["unresolved"])
            self.assertEqual(report["summary"]["controls"]["devonly"]["positive_unresolved"], 2)
            self.assertEqual(report["summary"]["controls"]["devonly"]["negative_unresolved"], 2)

    def test_split_missing_corner_and_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            paths = []
            for leg, th in (("schematic", 0.0), ("devonly", -0.1), ("pex", -0.5)):
                paths.append(self.write_envelope(tmp, leg, th))
                paths.extend(self.write_envelope(tmp, leg, th, kind) for kind in mtr.PROBES)
            r = mtr.reduce_dir(tmp)
            self.assertEqual(len(r["rows"]), 45)
            # the corner absent from every envelope is listed, not dropped or filled in
            self.assertEqual({u["corner_id"] for u in r["unresolved"]}, {mtr.grid_ids()[0]})
            self.assertEqual(len(r["unresolved"]), 9)
            self.assertAlmostEqual(r["summary"]["split_mv"]["sch_to_pex"]["mean"], -0.5, delta=0.05)
            self.assertEqual(r["rows"][0]["split_mv"], dict.fromkeys(k for k, _, _ in mtr.SPLITS))
            entries = [{"name": f"sim/comparator-pex/reports/20260101-issue662-threshold/{p.name}",
                        "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in paths]
            stem = tmp / "threshold.pvt.20260101"
            args = [str(tmp), str(stem)]
            manifest = tmp / "manifests/artifacts/comparator-pex-20260101-issue662-threshold.manifest.json"
            manifest.parent.mkdir(parents=True)
            with patch.object(mtr, "ROOT", tmp):
                self.assertEqual(mtr.main(args), 2)  # no manifest
                manifest.write_text(json.dumps({"entries": entries}))
                self.assertEqual(mtr.main(args), 0)
                self.assertEqual(mtr.main(["--check", *args]), 0)
                self.assertEqual(mtr.main(args), 2)  # append-only
                report = stem.with_name(stem.name + ".md").read_text()
                self.assertIn("not compliance evidence for Row 1", report)
                self.assertIn(manifest.name, report)
                inputs = json.loads(stem.with_name(stem.name + ".json").read_text())["inputs"]
                analysis_args = {p["file"]: p["analysis_args"] for p in inputs}
                self.assertEqual(analysis_args["devonly.pvt.json"], "100p 210n 0 100p")
                self.assertEqual(analysis_args["schematic.nominal.json"], "100p 210n 0 100p")
                self.assertEqual(analysis_args["schematic.fine.json"], "20p 210n 0 20p")
                # A modified same-leg probe still has the right netlist, but
                # its envelope bytes no longer match the named manifest entry.
                self.write_envelope(tmp, "pex", -0.4, "fine")
                self.assertEqual(mtr.main(["--check", *args]), 2)

    def test_same_day_rerun_binds_its_own_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stem = root / "threshold.pvt.20261229-b"
            run = "20261229-issue662-threshold-b"
            manifest = root / f"manifests/artifacts/comparator-pex-{run}.manifest.json"
            manifest.parent.mkdir(parents=True)
            manifest.write_text(json.dumps({"entries": [{
                "name": f"sim/comparator-pex/reports/{run}/devonly.pvt.json", "sha256": "a" * 64}]}))
            result = {"inputs": [{"file": "devonly.pvt.json", "sha256": "a" * 64}]}
            with patch.object(mtr, "ROOT", root):
                mtr.bind_manifest(result, stem)
            self.assertEqual(result["manifest"], manifest.relative_to(root).as_posix())

    def test_same_leg_timestep_swap_rejected_with_matching_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            paths = [self.write_envelope(tmp, leg, 0.) for leg in mt.LEGS]
            nominal = self.write_envelope(tmp, "schematic", 0., "nominal")
            fine = self.write_envelope(tmp, "schematic", 0., "fine")
            nominal_bytes, fine_bytes = nominal.read_bytes(), fine.read_bytes()
            nominal.write_bytes(fine_bytes)
            fine.write_bytes(nominal_bytes)
            manifest = tmp / "manifests/artifacts/comparator-pex-20260101-issue662-threshold.manifest.json"
            manifest.parent.mkdir(parents=True)
            manifest.write_text(json.dumps({"entries": [
                {"name": f"sim/comparator-pex/reports/20260101-issue662-threshold/{p.name}",
                 "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                for p in [*paths, nominal, fine]
            ]}))
            stem = tmp / "threshold.pvt.20260101"
            with patch.object(mtr, "ROOT", tmp):
                for options in ([], ["--check"]):
                    with self.subTest(options=options), redirect_stderr(io.StringIO()) as err:
                        self.assertEqual(mtr.main([*options, str(tmp), str(stem)]), 2)
                    self.assertIn("expected executed transient arguments '100p 210n 0 100p', "
                                  "got '20p 210n 0 20p'", err.getvalue())


if __name__ == "__main__":
    unittest.main()
