"""Staged batch submission helpers (issue #634). Stdlib only; the fleet submit
is replaced by a recording stub, so nothing here reaches klt or the fleet.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from kltsim import staged_run as sr  # noqa: E402

REFUSAL = ("batch-fleet-provision.sh launch failed (exit 75): error: 240 vCPU already "
           "running + 1 instance(s) of up to 32 vCPU exceeds BATCH_MAX_VCPU=224")
OTHER = "batch backend failed: batch-fleet-provision.sh launch failed (exit 1): boom"


def interrupted(job="klt-sim-abc", units=2):
    return {"corners": [{"status": "error", "corner_id": f"c{i}",
                         "diagnostics": [{"code": sr.INTERRUPTED, "message": "reclaimed"}]}
                        for i in range(units)],
            "environment": {"remote": {"job_id": job}}}


class Detection(unittest.TestCase):
    def test_refused_for_capacity_reads_the_tags_last_attempt(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            request = out / "p.request.json"
            request.write_text("{}", encoding="utf-8")
            self.assertFalse(sr.refused_for_capacity(out, "p"))
            log = out / "attempts.jsonl"
            log.write_text(json.dumps({"tag": "other", "stderr_tail": REFUSAL}) + "\n",
                           encoding="utf-8")
            self.assertFalse(sr.refused_for_capacity(out, "p"))
            log.write_text(json.dumps({"tag": "p", "stderr_tail": REFUSAL}) + "\n"
                           + json.dumps({"tag": "p", "stderr_tail": OTHER}) + "\n",
                           encoding="utf-8")
            self.assertFalse(sr.refused_for_capacity(out, "p"))
            # klt reports the refusal with its own diagnostic code in the error envelope
            log.write_text(json.dumps({"tag": "p", "stderr_tail": '"code": "batch_no_capacity"'
                                       " " + REFUSAL}) + "\n", encoding="utf-8")
            self.assertTrue(sr.refused_for_capacity(out, "p"))

    def test_wholly_interrupted(self):
        self.assertTrue(sr.wholly_interrupted(interrupted()))
        mixed = interrupted()
        mixed["corners"][1] = {"status": "pass", "diagnostics": []}
        self.assertFalse(sr.wholly_interrupted(mixed))
        self.assertFalse(sr.wholly_interrupted({"corners": []}))
        self.assertFalse(sr.wholly_interrupted({"corners": [{"status": "error", "diagnostics": [
            {"code": "batch_job_timeout"}]}]}))


class Submit(unittest.TestCase):
    def args(self):
        return argparse.Namespace(klt="klt", force=False, capacity_wait_s=600)

    def test_submit_part_retries_only_a_capacity_refusal(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            request = out / "p.request.json"
            request.write_text("{}", encoding="utf-8")
            with mock.patch.object(sr, "submit", return_value=1) as sub, \
                    mock.patch.object(sr, "refused_for_capacity", return_value=True), \
                    mock.patch.object(sr.time, "sleep") as sleep:
                self.assertEqual(sr.submit_part(request, out, "p", self.args(), {"issue": 634},
                                                retries=2, wait_s=5), 1)
                self.assertEqual(sub.call_count, 3)
                self.assertEqual(sleep.call_count, 2)
            with mock.patch.object(sr, "submit", return_value=1) as sub, \
                    mock.patch.object(sr, "refused_for_capacity", return_value=False), \
                    mock.patch.object(sr.time, "sleep") as sleep:
                self.assertEqual(sr.submit_part(request, out, "p", self.args(), {"issue": 634},
                                                retries=2, wait_s=5), 1)
                self.assertEqual(sub.call_count, 1)  # any other failure: never retried
                sleep.assert_not_called()
            with mock.patch.object(sr, "submit", return_value=0) as sub, \
                    mock.patch.object(sr, "refused_for_capacity", return_value=True), \
                    mock.patch.object(sr.time, "sleep") as sleep:
                self.assertEqual(sr.submit_part(request, out, "p", self.args(), {"issue": 634}), 0)
                self.assertEqual(sub.call_count, 1)
                sleep.assert_not_called()

    def test_submit_refuses_existing_or_interrupted_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            request = out / "p.request.json"
            request.write_text("{}", encoding="utf-8")
            with mock.patch("kltsim.cli._submit", return_value=0) as fleet:
                sr.pair(out, "p")[1].write_text("{}", encoding="utf-8")
                with self.assertRaises(sr.StagedRunError):
                    sr.submit(request, out, "p", self.args(), {})
                fleet.assert_not_called()
                sr.pair(out, "p")[1].unlink()
                (out / "p.envelope.interrupted-klt-sim-abc.json").write_text("{}", encoding="utf-8")
                with self.assertRaises(sr.StagedRunError):
                    sr.submit(request, out, "p", self.args(), {})
                fleet.assert_not_called()


class ReadPair(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        body = self.out / "p.body.spice"
        body.write_text("* body\n", encoding="utf-8")
        self.body_sha = sr.build_mod.sha256_file(body)
        self.request = self.out / "p.request.json"
        self.request.write_text(json.dumps({"netlist": body.name}), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, *, suffix="", environment=None, **inv):
        env_path, inv_path = sr.pair(self.out, "p", suffix)
        env = {"provenance": {"input": {"content_hash": "sha256:" + self.body_sha}}}
        if environment is not None:
            env["environment"] = environment
        env_path.write_text(json.dumps(env), encoding="utf-8")
        record = {"tag": "p", "issue": 1,
                  "request_sha256": sr.build_mod.sha256_file(self.request),
                  "envelope_sha256": sr.build_mod.sha256_file(env_path), **inv}
        inv_path.write_text(json.dumps(record), encoding="utf-8")
        return env_path, inv_path

    def read(self, paths):
        return sr.read_pair(self.out, "p", *paths, lambda: {"tag": "p", "issue": 1},
                            label="arm", identity_error="not this part")

    def test_accepts_live_and_archived_pairs(self):
        self.read(self.write())  # environment.netlist_sha256 is optional
        self.read(self.write(environment={"netlist_sha256": self.body_sha}))
        self.read(self.write(suffix=".interrupted-j1"))

    def test_rejects_an_unbound_pair(self):
        for kwargs, message in (
                ({"environment": {"netlist_sha256": "0" * 64}}, "simulated netlist differs"),
                ({"environment": []}, "simulated netlist differs"),
                ({"issue": 2}, "p.invocation.json: not this part"),
                ({"request_sha256": "0" * 64}, "request_sha256 mismatch"),
                ({"envelope_sha256": None}, "envelope_sha256 is missing")):
            with self.subTest(message), self.assertRaisesRegex(sr.StagedRunError, message):
                self.read(self.write(**kwargs))

    def test_rejects_unreadable_files(self):
        env_path, inv_path = self.write()
        inv_path.write_text("[]", encoding="utf-8")
        with self.assertRaisesRegex(sr.StagedRunError, "^arm: invalid evidence pair"):
            self.read((env_path, inv_path))
        inv_path.unlink()
        with self.assertRaisesRegex(sr.StagedRunError, "missing or unsafe"):
            self.read((env_path, inv_path))
        inv_path.symlink_to(self.request)
        with self.assertRaisesRegex(sr.StagedRunError, "missing or unsafe"):
            self.read((env_path, inv_path))


class Resume(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.request = self.out / "p.request.json"
        self.request.write_text("{}", encoding="utf-8")
        self.args = argparse.Namespace(klt="klt", force=False, capacity_wait_s=600)

    def tearDown(self):
        self.tmp.cleanup()

    def read_pair(self, envelope, invocation):
        return json.loads(envelope.read_text(encoding="utf-8"))

    def test_resume_keeps_the_interrupted_pair_and_reruns_with_resume(self):
        env, inv = sr.pair(self.out, "p")
        env.write_text(json.dumps(interrupted()), encoding="utf-8")
        inv.write_text("{}", encoding="utf-8")
        with mock.patch("kltsim.cli._submit", return_value=0) as fleet:
            self.assertEqual(sr.resume_part(self.request, self.out, "p", self.args,
                                            {"issue": 634}, "klt-sim-abc", self.read_pair), 0)
        fleet.assert_called_once_with(
            self.request, self.out, "p", self.args, backend="batch",
            extra={"issue": 634, "resumed_from_job": "klt-sim-abc"}, resume=True)
        kept = sr.pair(self.out, "p", ".interrupted-klt-sim-abc")
        self.assertEqual(json.loads(kept[0].read_text(encoding="utf-8")), interrupted())
        self.assertTrue(kept[1].is_file())
        self.assertFalse(env.exists())
        self.assertFalse(inv.exists())
        # a second resume of the same job re-verifies the kept pair
        with mock.patch("kltsim.cli._submit", return_value=0) as fleet:
            self.assertEqual(sr.resume_part(self.request, self.out, "p", self.args,
                                            {"issue": 634}, "klt-sim-abc", self.read_pair), 0)
        self.assertEqual(fleet.call_count, 1)

    def test_resume_refuses_anything_else(self):
        env, inv = sr.pair(self.out, "p")
        inv.write_text("{}", encoding="utf-8")
        for bad, job in ((interrupted(job="klt-sim-other"), "klt-sim-abc"),
                         ({"corners": [], "environment": {"remote": {"job_id": "klt-sim-abc"}}},
                          "klt-sim-abc")):
            env.write_text(json.dumps(bad), encoding="utf-8")
            with mock.patch("kltsim.cli._submit") as fleet, self.assertRaises(sr.StagedRunError):
                sr.resume_part(self.request, self.out, "p", self.args, {}, job, self.read_pair)
            fleet.assert_not_called()
        self.assertTrue(env.exists())  # nothing was archived or removed
        with self.assertRaises(sr.StagedRunError):
            sr.resume_part(self.request, self.out, "p", self.args, {}, "../x", self.read_pair)
        with self.assertRaises(sr.StagedRunError):
            sr.resume_part(self.request, self.out, "p", self.args, {}, "klt-sim-abc", self.read_pair)
        env.unlink()
        # no live pair and no kept one: the caller's binding function reports it
        with self.assertRaises(OSError):
            sr.resume_part(self.request, self.out, "p", self.args, {}, "klt-sim-abc", self.read_pair)

    def test_claim_part_is_exclusive_per_request(self):
        with sr.claim_part(self.request):
            with self.assertRaises(sr.StagedRunError):
                with sr.claim_part(self.request):
                    pass
        with sr.claim_part(self.request):
            pass  # released again


if __name__ == "__main__":
    unittest.main()
