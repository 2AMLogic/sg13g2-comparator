"""Static-threshold bench generator and reducer (issue #662). Stdlib only, synthetic envelopes."""
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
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
    MODEL = "03d505847c880d233b341be115a1e5460edf4d8e9b3e8a7df791a52fa4455d67"
    STAGED = "07f15f24b990ab9eff8e1000457ad180a5199b48fc17217ac3572bdcdfbf5f72"

    INCLUDE = "1" * 64

    def inventory(self, include=None, library=None, staged=None):
        library = library or self.MODEL
        return [{"name": "cornerMOSlv.lib", "kind": "library", "source_sha256": library,
                 "sha256": staged or self.STAGED},
                {"name": "sg13g2_moslv_mod.lib", "kind": "dependency", "source_sha256": include or self.INCLUDE,
                 "sha256": include or self.INCLUDE}]

    def klt(self, envelopes, include=None, *, write_receipt=True):
        """Stand in for klt: dry runs list the model files, real runs return the next envelope."""
        calls, queue = [], list(envelopes)

        def run(command, **kwargs):
            if "--dry-run" in command:
                files = [{**item, "field": "models.lib"} for item in self.inventory(include)]
                return SimpleNamespace(returncode=0, stdout=json.dumps({"staged_files": files}).encode())
            calls.append(command)
            code, env = queue.pop(0)
            if "-o" in command and "--attach" not in command and write_receipt:
                receipt = Path(command[command.index("-o") + 1]) / run_threshold.RECEIPT
                receipt.write_text(json.dumps({"job_id": env["environment"]["remote"]["job_id"]}))
            return SimpleNamespace(returncode=code, stdout=json.dumps(env).encode())

        return calls, run

    def envelope(self, leg, th, kind="pvt"):
        values = simulate({"a": th, "p": th - 0.5, "s": -th})
        files = (PEX / "dut" / f"tb_threshold.{leg}.sp", PEX / "dut" / mt.LEGS[leg])
        environment = {"backend": {"resolved": "batch" if kind == "pvt" else "local"},
                       "models_lib_sha256": self.MODEL,
                       "models_lib_sha256_scope": "client" if kind == "pvt" else "local",
                       "netlist_closure": [{"sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]}
        lines = ["set measureprec=15"]
        osdi = [{"name": Path(path).name, "sha256": str(i) * 64} for i, path in enumerate(mt.OSDI)]
        worker = environment
        if kind == "pvt":
            lines.insert(0, "set num_threads=1")
            library = {"name": "cornerMOSlv.lib", "sha256": self.STAGED}
            environment["staged_model_inputs"] = [{**item, "field": "models.lib"} for item in self.inventory()]
            worker = {"threads_per_worker": 1,
                      "model_inputs": [{k: item[k] for k in library} for item in self.inventory()]}
            environment["remote"] = {"job_id": f"test-{leg}", "worker_environment": worker,
                                     "runner_osdi_preload": osdi}
            environment["netlist_closure_scope"] = "staged"
        else:
            environment["osdi_preload"] = osdi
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

    def write_envelope(self, directory, leg, th, kind="pvt", env=None, request=None, models=None):
        path = directory / f"{leg}.{kind}.json"
        path.write_text(json.dumps(env or self.envelope(leg, th, kind)))
        raw = request or mt.request_text(leg, kind)
        record = {"request_sha256": hashlib.sha256(raw.encode()).hexdigest(),
                  "envelope_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                  "process": json.loads(raw)["corners"]["process"],
                  "model_inputs": models or self.inventory()}
        path.with_suffix(".invocation.json").write_text(json.dumps(record))
        return path

    def manifest_entries(self, paths, run="20260101-issue662-threshold"):
        return [{"name": f"sim/comparator-pex/reports/{run}/{p.name}",
                 "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                for path in paths for p in (path, path.with_suffix(".invocation.json"))]

    def test_overlapping_collector_refused_before_klt(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            env = self.envelope("pex", -0.5, "nominal")
            calls, klt = self.klt([(0, env)])

            def competing_run(command, **kwargs):
                if "--dry-run" not in command:
                    with self.assertRaisesRegex(run_threshold.StagedRunError, "another submission"):
                        run_threshold.collect("pex", "nominal", directory)
                return klt(command, **kwargs)

            with patch.object(subprocess, "run", side_effect=competing_run):
                self.assertEqual(run_threshold.collect("pex", "nominal", directory), 0)
                with self.assertRaises(FileExistsError):
                    run_threshold.collect("pex", "nominal", directory)
                self.assertEqual(len(calls), 1)
            self.assertEqual((directory / "pex.nominal.json").read_bytes(), json.dumps(env).encode())

    def test_retry_completes_interrupted_pair_without_rerunning(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            envelope = directory / "pex.nominal.json"
            invocation = envelope.with_suffix(".invocation.json")
            env = self.envelope("pex", -0.5, "nominal")
            calls, klt = self.klt([(3, env)])
            link = Path.hardlink_to

            def interrupt(path, source):
                if path == invocation:
                    raise InterruptedError("between writes")
                link(path, source)

            with patch.object(subprocess, "run", side_effect=klt):
                with patch.object(Path, "hardlink_to", interrupt), self.assertRaises(InterruptedError):
                    run_threshold.collect("pex", "nominal", directory)
                self.assertEqual(envelope.read_bytes(), json.dumps(env).encode())
                self.assertFalse(invocation.exists())
                self.assertEqual(run_threshold.collect("pex", "nominal", directory), 3)
                self.assertEqual(len(calls), 1)
            _, prov = mtr.read_envelope(envelope, "pex", "nominal")
            self.assertEqual(prov["models_lib_sha256"], self.MODEL)
            self.assertFalse(list(directory.glob("*.pending")))

    def unfinished_grid(self, code):
        """Match a single klt job returning all 135 unmeasured units."""
        env = self.envelope("pex", -0.5)
        env["corners"] = [{"corner_id": cid, "status": "error", "measurements": [{"value": None}],
                           "diagnostics": [{"code": code}]} for cid in mtr.run_ids("pvt")]
        return env

    def test_poll_timeout_is_not_published_and_retry_attaches_to_the_same_job(self):
        for code in run_threshold.UNFINISHED:
            with self.subTest(code=code), tempfile.TemporaryDirectory() as tmp:
                directory = Path(tmp)
                done = self.envelope("pex", -0.5)
                waiting = deepcopy(done)
                for corner in waiting["corners"]:
                    corner.update(status="error", measurements=[], diagnostics=[{"code": code}])
                calls, klt = self.klt([(4, waiting), (4, waiting), (0, done)])
                with patch.object(subprocess, "run", side_effect=klt):
                    for _ in range(2):
                        with self.assertRaisesRegex(ValueError, "not finished"):
                            run_threshold.collect("pex", "pvt", directory)
                        self.assertFalse((directory / "pex.pvt.json").exists())
                    self.assertEqual(run_threshold.collect("pex", "pvt", directory), 0)
                self.assertNotIn("--attach", calls[0])
                for command in calls[1:]:
                    self.assertEqual(command[command.index("--attach") + 1], "test-pex")
                _, prov = mtr.read_envelope(directory / "pex.pvt.json", "pex", "pvt")
                self.assertIsNone(prov["model_issue"])

    def test_missing_receipt_recovers_returned_job_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            waiting = self.unfinished_grid("batch_poll_timeout")
            done = self.envelope("pex", -0.5)
            calls, klt = self.klt([(4, waiting), (0, done)], write_receipt=False)
            with patch.object(subprocess, "run", side_effect=klt):
                with self.assertRaisesRegex(ValueError, "not finished"):
                    run_threshold.collect("pex", "pvt", directory)
                with self.assertRaisesRegex(ValueError, "no wholly interrupted"):
                    run_threshold.collect("pex", "pvt", directory, resume=True)
                self.assertEqual(run_threshold.collect("pex", "pvt", directory), 0)
            self.assertEqual(len(calls), 2)
            self.assertNotIn("--attach", calls[0])
            self.assertEqual(calls[1][-2:], ["--attach", "test-pex"])

    def test_crash_after_launch_before_receipt_requires_reconciliation(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            done = self.envelope("pex", -0.5)
            calls, klt = self.klt([(0, done), (0, done)], write_receipt=False)

            def crash(command, **kwargs):
                result = klt(command, **kwargs)
                if "--dry-run" not in command and "--attach" not in command:
                    raise InterruptedError("lost client after launch")
                return result

            with patch.object(subprocess, "run", side_effect=crash):
                with self.assertRaises(InterruptedError):
                    run_threshold.collect("pex", "pvt", directory)
                for resume in (False, True):
                    with self.assertRaisesRegex(ValueError, "job ID unknown"):
                        run_threshold.collect("pex", "pvt", directory, resume=resume)
                self.assertEqual(len(calls), 1)
                self.assertEqual(run_threshold.collect("pex", "pvt", directory, attach="test-pex"), 0)
            self.assertEqual(calls[1][-2:], ["--attach", "test-pex"])

    def test_spot_resume_archives_verified_attempt_and_collects_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            interrupted = self.unfinished_grid("batch_job_interrupted")
            done = self.envelope("pex", -0.5)
            done["environment"]["remote"]["job_id"] = "replacement"
            calls, klt = self.klt([(4, interrupted), (0, done)])
            with patch.object(subprocess, "run", side_effect=klt):
                with self.assertRaisesRegex(ValueError, "archived"):
                    run_threshold.collect("pex", "pvt", directory)
                self.assertFalse((directory / "pex.pvt.json").exists())
                self.assertEqual(run_threshold.collect("pex", "pvt", directory, resume=True), 0)
            self.assertEqual(calls[1], calls[0] + ["--resume"])
            archive = directory / ".pex.pvt.json.klt" / "interrupted-test-pex"
            self.assertEqual((archive / "pex.pvt.json").read_bytes(), json.dumps(interrupted).encode())
            invocation = json.loads((directory / "pex.pvt.invocation.json").read_bytes())
            self.assertEqual(invocation["resumed_from_job"], "test-pex")
            self.assertEqual(invocation["job_id"], "replacement")
            _, prov = mtr.read_envelope(directory / "pex.pvt.json", "pex", "pvt")
            self.assertEqual(prov["jobs"], ["replacement"])

    def test_spot_resume_without_receipt_checks_for_late_completion(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            interrupted = self.unfinished_grid("batch_job_interrupted")
            done = self.envelope("pex", -0.5)
            calls, klt = self.klt([(4, interrupted), (0, done)], write_receipt=False)
            with patch.object(subprocess, "run", side_effect=klt):
                with self.assertRaisesRegex(ValueError, "archived"):
                    run_threshold.collect("pex", "pvt", directory)
                self.assertEqual(run_threshold.collect("pex", "pvt", directory, resume=True), 0)
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[-1][-2:], ["--attach", "test-pex"])

    def test_resume_rejects_tampered_archive_and_changed_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            interrupted = self.unfinished_grid("batch_job_interrupted")
            calls, klt = self.klt([(4, interrupted)])
            with patch.object(subprocess, "run", side_effect=klt):
                with self.assertRaisesRegex(ValueError, "archived"):
                    run_threshold.collect("pex", "pvt", directory)
                _, changed = self.klt([], include="2" * 64)
                with patch.object(subprocess, "run", side_effect=changed):
                    with self.assertRaisesRegex(ValueError, "model files changed"):
                        run_threshold.collect("pex", "pvt", directory, resume=True)
                archive = directory / ".pex.pvt.json.klt" / "interrupted-test-pex" / "pex.pvt.json"
                archive.write_bytes(archive.read_bytes() + b"\n")
                with self.assertRaisesRegex(ValueError, "inconsistent interrupted"):
                    run_threshold.collect("pex", "pvt", directory, resume=True)
                self.assertEqual(len(calls), 1)

    def test_resume_crash_does_not_reuse_previous_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            interrupted = self.unfinished_grid("batch_job_interrupted")
            calls, klt = self.klt([(4, interrupted)])

            def crash(command, **kwargs):
                if "--resume" in command:
                    calls.append(command)
                    raise InterruptedError("lost replacement receipt")
                return klt(command, **kwargs)

            with patch.object(subprocess, "run", side_effect=crash):
                with self.assertRaisesRegex(ValueError, "archived"):
                    run_threshold.collect("pex", "pvt", directory)
                with self.assertRaises(InterruptedError):
                    run_threshold.collect("pex", "pvt", directory, resume=True)
                with self.assertRaisesRegex(ValueError, "job ID unknown"):
                    run_threshold.collect("pex", "pvt", directory)
                self.assertEqual(len(calls), 2)

    def test_only_complete_unmeasured_interruption_permits_resume(self):
        env = self.unfinished_grid("batch_job_interrupted")
        self.assertTrue(run_threshold.interrupted_grid(env))
        corner = env["corners"].pop()
        self.assertFalse(run_threshold.interrupted_grid(env))
        env["corners"].append(corner)
        corner["measurements"][0]["value"] = 0.0
        self.assertFalse(run_threshold.interrupted_grid(env))
        corner["measurements"][0]["value"] = None
        corner["status"] = "pass"
        self.assertFalse(run_threshold.interrupted_grid(env))

    def test_terminal_failures_are_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = self.envelope("pex", -0.5)
            env["corners"][0].update(status="error", diagnostics=[{"code": "timeout"}])
            _, klt = self.klt([(4, env)])
            with patch.object(subprocess, "run", side_effect=klt):
                self.assertEqual(run_threshold.collect("pex", "pvt", Path(tmp)), 4)
            self.assertTrue((Path(tmp) / "pex.pvt.json").exists())

    def test_attach_refuses_changed_model_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            waiting = self.envelope("pex", -0.5)
            waiting["corners"][0]["diagnostics"] = [{"code": "batch_poll_timeout"}]
            calls, klt = self.klt([(4, waiting)])
            with patch.object(subprocess, "run", side_effect=klt), self.assertRaisesRegex(ValueError, "not finished"):
                run_threshold.collect("pex", "pvt", Path(tmp))
            _, changed = self.klt([], include="2" * 64)
            with patch.object(subprocess, "run", side_effect=changed):
                with self.assertRaisesRegex(ValueError, "model files changed since submission"):
                    run_threshold.collect("pex", "pvt", Path(tmp))
            self.assertEqual(len(calls), 1)

    def test_changed_compiled_model_withholds_only_affected_comparisons(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for leg in mt.LEGS:
                self.write_envelope(directory, leg, 0.)
            probe = self.envelope("pex", -0.625, "nominal")
            probe["environment"]["osdi_preload"][0]["sha256"] = "a" * 64
            self.write_envelope(directory, "pex", -0.625, "nominal", env=probe)
            self.write_envelope(directory, "pex", -0.5, "fine")
            grid = self.envelope("devonly", -0.1)
            grid["environment"]["remote"]["runner_osdi_preload"][0]["sha256"] = "b" * 64
            self.write_envelope(directory, "devonly", -0.1, env=grid)

            report = mtr.reduce_dir(directory)
            self.assertEqual([c["kind"] for c in report["checks"]], ["fine"])
            self.assertEqual(len(report["incomparable"]), 3)
            splits = report["summary"]["split_mv"]
            self.assertEqual(splits["sch_to_dev"]["n"], 0)
            self.assertEqual(splits["dev_to_pex"]["n"], 0)
            self.assertEqual(splits["sch_to_pex"]["n"], 44)

    def test_each_worker_must_prove_the_ordered_preload(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for leg in mt.LEGS:
                self.write_envelope(directory, leg, 0.)
            self.write_envelope(directory, "pex", 0., "nominal")
            grid = self.envelope("pex", -0.5)
            env = grid["environment"]
            first = env["remote"]
            second = deepcopy(first)
            second["job_id"] = "second"
            env["remote"] = {"fleet": [first, second]}
            # A matching client preload cannot supply missing worker evidence.
            osdi = env["osdi_preload"] = deepcopy(first["runner_osdi_preload"])
            for bad in (None, osdi[:-1], osdi[::-1], [dict(osdi[0], sha256=None), *osdi[1:]],
                        [dict(osdi[0], sha256="f" * 64), *osdi[1:]]):
                with self.subTest(preload=bad):
                    second["runner_osdi_preload"] = bad
                    self.write_envelope(directory, "pex", -0.5, env=grid)
                    report = mtr.reduce_dir(directory)
                    self.assertEqual(report["checks"], [])
                    self.assertIn("OSDI preload on worker second", report["inputs"][2]["model_issue"])
                    self.assertEqual(report["summary"]["split_mv"]["sch_to_pex"]["n"], 0)
                    self.assertEqual(report["summary"]["controls"]["pex"]["positive_unresolved"], 45)

    def test_missing_local_preload_withholds_probe(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for leg in mt.LEGS:
                self.write_envelope(directory, leg, 0.)
            probe = self.envelope("pex", -0.5, "nominal")
            del probe["environment"]["osdi_preload"]
            self.write_envelope(directory, "pex", -0.5, "nominal", env=probe)
            report = mtr.reduce_dir(directory)
            self.assertEqual(report["checks"], [])
            self.assertIn("OSDI preload on local run", report["inputs"][-1]["model_issue"])

    def test_changed_included_model_file_withholds_comparisons(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for leg in mt.LEGS:
                self.write_envelope(directory, leg, 0.)
            # Same cornerMOSlv.lib, different included file.
            models = self.inventory(include="2" * 64)
            self.write_envelope(directory, "pex", -0.625, "nominal", models=models)
            grid = self.envelope("devonly", -0.1)
            env = grid["environment"]
            env["staged_model_inputs"] = [{**item, "field": "models.lib"} for item in models]
            env["remote"]["worker_environment"]["model_inputs"][1]["sha256"] = "2" * 64
            self.write_envelope(directory, "devonly", -0.1, env=grid, models=models)
            report = mtr.reduce_dir(directory)
            self.assertEqual(report["checks"], [])
            self.assertEqual([i["reason"] for i in report["incomparable"]], ["different model files"] * 3)
            self.assertEqual(report["summary"]["split_mv"]["sch_to_dev"]["n"], 0)
            self.assertEqual(report["summary"]["split_mv"]["sch_to_pex"]["n"], 44)

    def test_worker_dependency_must_match_the_collected_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for leg in mt.LEGS:
                self.write_envelope(directory, leg, 0.)
            grid = self.envelope("pex", -0.5)
            grid["environment"]["remote"]["worker_environment"]["model_inputs"][1]["sha256"] = "2" * 64
            self.write_envelope(directory, "pex", -0.5, env=grid)
            report = mtr.reduce_dir(directory)
            self.assertIn("sg13g2_moslv_mod.lib", report["inputs"][2]["model_issue"])
            self.assertEqual(report["summary"]["split_mv"]["sch_to_pex"]["n"], 0)

    def test_mixed_mos_libraries_withhold_only_affected_comparisons(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for leg in mt.LEGS:
                self.write_envelope(directory, leg, 0.)
            probe = self.envelope("pex", 0.35, "nominal")
            probe["environment"]["models_lib_sha256"] = "a" * 64
            self.write_envelope(directory, "pex", 0.35, "nominal", env=probe, models=self.inventory(library="a" * 64))
            self.write_envelope(directory, "pex", -0.5, "fine")
            grid = self.envelope("devonly", -0.1)
            env = grid["environment"]
            env["models_lib_sha256"] = "b" * 64
            models = self.inventory(library="b" * 64, staged="c" * 64)
            env["staged_model_inputs"] = [{**item, "field": "models.lib"} for item in models]
            env["remote"]["worker_environment"]["model_inputs"][0]["sha256"] = "c" * 64
            self.write_envelope(directory, "devonly", -0.1, env=grid, models=models)

            report = mtr.reduce_dir(directory)
            self.assertEqual([c["kind"] for c in report["checks"]], ["fine"])
            self.assertEqual(len(report["incomparable"]), 3)
            for row in report["rows"]:
                self.assertIsNone(row["split_mv"]["sch_to_dev"])
                self.assertIsNone(row["split_mv"]["dev_to_pex"])
            self.assertEqual(report["summary"]["split_mv"]["sch_to_pex"]["n"], 44)
            self.assertEqual(report["summary"]["split_mv"]["dev_to_pex"]["n"], 0)
            report.update(manifest="test", store_prefix="test")
            md = mtr.render(report, "test")
            self.assertIn("`pex.nominal.json` and `pex.pvt.json` (different model files)", md)
            self.assertNotIn("| full PEX | nominal |", md)
            self.assertIn(report["inputs"][-2]["models_sha256"], md)

    def test_missing_or_inconsistent_worker_library_blocks_grid_and_probe(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for leg in mt.LEGS:
                self.write_envelope(directory, leg, 0.)
            self.write_envelope(directory, "pex", 0., "nominal")
            for digest in (None, "d" * 64):
                with self.subTest(digest=digest):
                    grid = self.envelope("pex", -0.5)
                    env = grid["environment"]
                    first = env["remote"]
                    second = deepcopy(first)
                    second["job_id"] = "second"
                    second["worker_environment"]["model_inputs"][0]["sha256"] = digest
                    env["remote"] = {"fleet": [first, second]}
                    self.write_envelope(directory, "pex", -0.5, env=grid)
                    report = mtr.reduce_dir(directory)
                    self.assertEqual(report["checks"], [])
                    self.assertEqual(report["summary"]["split_mv"]["sch_to_pex"]["n"], 0)
                    self.assertEqual(report["summary"]["split_mv"]["dev_to_pex"]["n"], 0)
                    self.assertIn("worker second", report["inputs"][2]["model_issue"])
                    self.assertIsNone(report["inputs"][2]["models_sha256"])
                    self.assertEqual(report["summary"]["controls"]["pex"]["positive_unresolved"], 45)
                    self.assertEqual(report["summary"]["threshold_mv"]["pex"]["n"], 0)

    def test_missing_model_hashes_never_match_each_other(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for leg in mt.LEGS:
                grid = self.envelope(leg, 0.)
                del grid["environment"]["models_lib_sha256"]
                self.write_envelope(directory, leg, 0., env=grid)
            probe = self.envelope("pex", 0., "nominal")
            del probe["environment"]["models_lib_sha256"]
            self.write_envelope(directory, "pex", 0., "nominal", env=probe)
            report = mtr.reduce_dir(directory)
            self.assertEqual(report["checks"], [])
            self.assertEqual(len(report["incomparable"]), 4)
            self.assertTrue(all(s["n"] == 0 for s in report["summary"]["split_mv"].values()))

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
