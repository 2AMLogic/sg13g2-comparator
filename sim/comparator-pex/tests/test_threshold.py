"""Static-threshold bench generator and reducer (issue #662). Stdlib only, synthetic envelopes."""
import hashlib
import io
import json
import os
import subprocess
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
import run_threshold  # noqa: E402


def simulate(thresholds: dict) -> dict:
    """Ideal bisecting latch: measurement values for the given per-instance vd thresholds (mV)."""
    runs = {}
    for i, th in thresholds.items():
        values = runs[i] = {"precision": mt.PRECISION_CHECK}
        # Ideal stimulus, without cumulative floating-point integration error.
        vd = Decimal(str(mt.VSTART_MV))
        th = Decimal(str(th))
        for k in range(mt.N_CYCLES):
            high = (vd > th) == (mt.POLARITY[i] > 0)
            values.update({f"v{k}": float(vd / 1000), f"c{k}": 1.0 if high else -1.0,
                           f"d{k}": 1.0 if high else 0.0})
            if k < len(mt.STEPS_MV):
                step = Decimal(str(mt.STEPS_MV[k]))
                vd += -step if vd > th else step
    return runs


def measured_bracket(lo_mv, hi_mv, inst="a"):
    low, high = mt.POLARITY[inst] < 0, mt.POLARITY[inst] > 0
    return mtr.bracket({"v0": lo_mv / 1e3, "c0": 1 if low else -1, "d0": int(low),
                        "v1": hi_mv / 1e3, "c1": 1 if high else -1, "d1": int(high)}, inst)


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
                    self.assertEqual(request["options"]["ngspice_init"], ["set measureprec=15"])
                    self.assertEqual(request["measurements"][0]["name"], "precision")

    def test_one_dut_per_transient_and_all_modes_per_supply(self):
        for leg in mt.LEGS:
            body = mt.bench(leg)
            self.assertEqual(body.count(".if (mode==1)"), 1)
            self.assertEqual(body.count(".else"), 1)
            self.assertEqual(body.count(".endif"), 1)
            for branch in (body.split(".else")[0], body.split(".else")[1]):
                self.assertEqual(branch.count(" 0 comparator_dut\n"), 1)
            self.assertNotIn("vinj", body.split(".else")[1])
            for kind in mt.KINDS:
                params = mt.request(leg, kind)["corners"]["params"]
                self.assertEqual(len({len(col) for col in params.values()}), 1)
                supplies = mt.corners(kind == "pvt")["params"]["vdd_val"]
                self.assertEqual(list(zip(params["vdd_val"], params["mode"])),
                                 [(v, mode) for v in supplies for mode in (0, 1, 2)])
                self.assertEqual(len(mtr.run_ids(kind)), 135 if kind == "pvt" else 3)

    @unittest.skipUnless(os.environ.get("SG13G2_THRESHOLD_INTEGRATION") == "1", "requires klt and SG13G2")
    def test_pex_direct_matches_standalone_at_review_input(self):
        """Run the reviewer’s sensitive input through the mode sweep and a standalone latch."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            req = mt.request("pex", "nominal")
            params = req["corners"]["params"]
            params["vstart_mv"] = [-0.478125] * len(mt.MODES)

            def run(name):
                path = tmp / f"{name}.json"
                path.write_text(json.dumps(req))
                result = subprocess.run(["klt", "sim", str(path), "--backend", "local", "--format", "json"],
                                        check=True, stdout=subprocess.PIPE)
                corners = json.loads(result.stdout)["corners"]
                return [mtr.corner_values(c) for c in corners]

            req["netlist"] = str(PEX / "dut" / "tb_threshold.pex.sp")
            direct, injected, swapped = run("modes")
            # Standalone direct wiring with neither the series source nor the mode selector.
            body = mt.bench("pex").replace(mt.LEGS["pex"], str((PEX / "dut" / mt.LEGS["pex"]).resolve()))
            body = body.replace(".param mode=0\n.param polarity={1-2*(mode==2)}", ".param polarity=1")
            (tmp / "standalone.sp").write_text(body.split(".if")[0] + body.split(".else")[1].replace(".endif\n", ""))
            req["netlist"] = "standalone.sp"
            del params["mode"]
            params["vstart_mv"] = [-0.478125]
            params["vdd_val"] = [1.2]
            standalone, = run("standalone")
            for values in (direct, standalone):
                self.assertEqual(values["precision"], mt.PRECISION_CHECK)
                self.assertAlmostEqual(values["v0"] * 1e3, -0.478125)
                self.assertIs(mtr.decision(values["c0"], values["d0"]), False,
                              [(v["c0"], v["d0"]) for v in (direct, standalone, injected, swapped)])
            self.assertEqual(mtr.decision(direct["c0"], direct["d0"]), mtr.decision(standalone["c0"], standalone["d0"]))
            self.assertIs(mtr.decision(injected["c0"], injected["d0"]), True)
            self.assertIs(mtr.decision(swapped["c0"], swapped["d0"]), True)

    def test_pvt_requests_wait_for_fleet_capacity(self):
        for leg in mt.LEGS:
            with self.subTest(leg=leg):
                self.assertEqual(mt.request(leg, "pvt")["batch"]["capacity_wait_s"], 600)

    def test_collection_refuses_same_name_section_substitution_before_simulation(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(mt, "HERE", Path(tmp)):
            requests = Path(tmp) / "requests"
            requests.mkdir()
            path = requests / "threshold.pex.nominal.json"
            for section in ("mos_ss", "mos_tt_mismatch"):
                with self.subTest(section=section), patch.object(subprocess, "run") as run:
                    path.write_text(mt.request_text("pex", "nominal").replace("mos_tt", section))
                    with self.assertRaisesRegex(ValueError, "expected plain MOS sections"):
                        run_threshold.collect("pex", "nominal", Path(tmp))
                    run.assert_not_called()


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
        # Reviewer measured the same vectors at default and increased precision.
        self.assertTrue(measured_bracket(0.475, 0.525, "s")["valid"])
        self.assertFalse(measured_bracket(0.4749999998710098, 0.5249999998845842, "s")["valid"])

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
            b = mtr.bracket(simulate({"a": th})["a"], "a")
            self.assertTrue(b["valid"], th)
            self.assertAlmostEqual(b["hi_mv"] - b["lo_mv"], mt.STEPS_MV[-1])
            self.assertTrue(b["lo_mv"] < th + 1e-9 and th < b["hi_mv"] + 1e-9, (th, b))

    def test_out_of_range_is_unresolved(self):
        b = mtr.bracket(simulate({"a": 9.0})["a"], "a")
        self.assertFalse(b["valid"])
        self.assertIsNone(b["threshold_mv"])

    def test_disagreeing_or_missing_decisions_are_not_used(self):
        self.assertIsNone(mtr.decision(1.0, 0.0))
        self.assertIsNone(mtr.decision(0.3, 1.0))
        self.assertIsNone(mtr.decision(None, 1.0))
        self.assertFalse(mtr.bracket({}, "a")["valid"])

    def test_failed_or_nonfinite_measurements_cannot_certify_a_bracket(self):
        values = {"v0": 0, "c0": -1, "d0": 0, "v1": 0.000025, "c1": 1, "d1": 1}
        corner = {"status": "pass", "measurements": [
            {"name": k, "value": v, "status": "error" if k == "d0" else "pass"} for k, v in values.items()]}
        self.assertFalse(mtr.bracket(mtr.corner_values(corner), "a")["valid"])
        corner["measurements"][2]["status"] = "pass"
        corner["status"] = "error"
        self.assertFalse(mtr.bracket(mtr.corner_values(corner), "a")["valid"])
        for bad in (float("inf"), float("nan"), True, "1"):
            self.assertFalse(mtr.bracket({**values, "c1": bad}, "a")["valid"])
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
        values = simulate({"a": th, "p": th - 0.5, "s": -th})
        files = (PEX / "dut" / f"tb_threshold.{leg}.sp", PEX / "dut" / mt.LEGS[leg])
        environment = {"backend": {"resolved": "batch" if kind == "pvt" else "local"},
                       "netlist_closure": [{"sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]}
        lines = ["set measureprec=15"]
        worker = environment
        if kind == "pvt":
            lines.insert(0, "set num_threads=1")
            worker = {"threads_per_worker": 1}
            environment["remote"] = {"job_id": f"test-{leg}", "worker_environment": worker}
            environment["netlist_closure_scope"] = "staged"
        worker["ngspice_init"] = {"source": "request", "lines": lines,
                                 "sha256": "sha256:" + hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest()}
        corners = []
        for cid, (point, inst) in mtr.run_ids(kind).items():
            if point == mtr.grid_ids()[0]:
                continue
            meas = [{"name": k, "value": v, "status": "pass"} for k, v in values[inst].items()]
            corners.append({"corner_id": cid, "process": point.split("/")[0], "params": {"mode": mt.MODES[inst]},
                            "status": "pass", "measurements": meas, "analysis_args": mt.tran_args(kind)})
        return {"status": "pass", "environment": environment, "corners": corners}

    def write_envelope(self, directory, leg, th, kind="pvt", env=None, request=None):
        path = directory / f"{leg}.{kind}.json"
        path.write_text(json.dumps(env or self.envelope(leg, th, kind)))
        raw = request or mt.request_text(leg, kind)
        record = {"request_sha256": hashlib.sha256(raw.encode()).hexdigest(),
                  "envelope_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                  "process": json.loads(raw)["corners"]["process"]}
        path.with_suffix(".invocation.json").write_text(json.dumps(record))
        return path

    def manifest_entries(self, paths, run="20260101-issue662-threshold"):
        return [{"name": f"sim/comparator-pex/reports/{run}/{p.name}",
                 "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                for path in paths for p in (path, path.with_suffix(".invocation.json"))]

    def test_invocation_binds_request_and_raw_envelope(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            raw = mt.request_text("pex", "nominal")
            for section in ("mos_ss", "mos_tt_mismatch"):
                with self.subTest(section=section):
                    path = self.write_envelope(tmp, "pex", -0.45, "nominal", request=raw.replace("mos_tt", section))
                    with self.assertRaisesRegex(ValueError, "expected plain MOS sections"):
                        mtr.read_envelope(path, "pex", "nominal")
            path = self.write_envelope(tmp, "pex", -0.45, "nominal", request=raw.replace("mos_tt", "mos_ss"))
            invocation = path.with_suffix(".invocation.json")
            record = json.loads(invocation.read_text())
            record["process"] = mt.corners(False)["process"]
            invocation.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, "request or envelope hash mismatch"):
                mtr.read_envelope(path, "pex", "nominal")
            path = self.write_envelope(tmp, "pex", -0.45, "nominal")
            path.write_text(path.read_text() + "\n")
            with self.assertRaisesRegex(ValueError, "request or envelope hash mismatch"):
                mtr.read_envelope(path, "pex", "nominal")
            invocation.unlink()
            with self.assertRaises(FileNotFoundError):
                mtr.read_envelope(path, "pex", "nominal")

    def test_precision_must_be_applied_in_each_transient_and_recorded_by_each_worker(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            env = self.envelope("pex", -0.5, "nominal")
            env["corners"][-1]["measurements"][0]["value"] = 1.23457
            path = self.write_envelope(tmp, "pex", -0.5, "nominal", env=env)
            with self.assertRaisesRegex(ValueError, "insufficient .meas precision"):
                mtr.read_envelope(path, "pex", "nominal")
            env = self.envelope("pex", -0.5, "nominal")
            del env["environment"]["ngspice_init"]
            path = self.write_envelope(tmp, "pex", -0.5, "nominal", env=env)
            with self.assertRaisesRegex(ValueError, "measureprec=15"):
                mtr.read_envelope(path, "pex", "nominal")
            env = self.envelope("pex", -0.5)
            member = env["environment"]["remote"]
            env["environment"]["remote"] = {"fleet": [member, {"job_id": "missing-init"}]}
            path = self.write_envelope(tmp, "pex", -0.5, env=env)
            with self.assertRaisesRegex(ValueError, "measureprec=15"):
                mtr.read_envelope(path, "pex", "pvt")

    def test_missing_control_leaves_only_that_mode_unresolved(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for leg in mt.LEGS:
                self.write_envelope(tmp, leg, 0.)
            env = self.envelope("pex", -0.5)
            missing = env["corners"].pop(1)
            self.write_envelope(tmp, "pex", -0.5, env=env)
            row = mtr.reduce_dir(tmp)["rows"][1]
            self.assertEqual(mtr.run_ids("pvt")[missing["corner_id"]], (row["corner_id"], "p"))
            self.assertIsNotNone(row["split_mv"]["sch_to_pex"])
            self.assertIsNone(row["legs"]["pex"]["controls"]["positive"]["pass"])
            self.assertTrue(row["legs"]["pex"]["controls"]["negative"]["pass"])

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
            corner["measurements"] = [m for m in corner["measurements"] if m["name"] == "precision"]
            corner["measurements"].extend({"name": k, "value": v, "status": "pass"}
                                          for k, v in {"v0": -0.000125, "c0": -1, "d0": 0,
                                                       "v1": -0.0000749, "c1": 1, "d1": 1}.items())
            self.write_envelope(tmp, "devonly", -0.1, env=env)
            report = mtr.reduce_dir(tmp)
            row = report["rows"][1]
            self.assertEqual(row["corner_id"], mtr.run_ids("pvt")[corner["corner_id"]][0])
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
            entries = self.manifest_entries(paths)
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
                self.assertEqual(analysis_args["devonly.pvt.json"], "100p 240n 0 100p")
                self.assertEqual(analysis_args["schematic.nominal.json"], "100p 240n 0 100p")
                self.assertEqual(analysis_args["schematic.fine.json"], "20p 240n 0 20p")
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
            path = self.write_envelope(root, "devonly", 0.)
            manifest.write_text(json.dumps({"entries": self.manifest_entries([path], run)}))
            result = {"inputs": [mtr.read_envelope(path, "devonly", "pvt")[1]]}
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
            manifest.write_text(json.dumps({"entries": self.manifest_entries([*paths, nominal, fine])}))
            stem = tmp / "threshold.pvt.20260101"
            with patch.object(mtr, "ROOT", tmp):
                for options in ([], ["--check"]):
                    with self.subTest(options=options), redirect_stderr(io.StringIO()) as err:
                        self.assertEqual(mtr.main([*options, str(tmp), str(stem)]), 2)
                    self.assertIn("expected executed transient arguments '100p 240n 0 100p', "
                                  "got '20p 240n 0 20p'", err.getvalue())


if __name__ == "__main__":
    unittest.main()
