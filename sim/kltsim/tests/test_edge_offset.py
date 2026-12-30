"""DR-0004 band-edge N = 200 offset campaign tests (issue #577). Stdlib only,
no PDK, no ngspice, no fleet: the inputs are composed in a temporary
directory, the statistics are checked against closed forms and the grader's
own formula, and the submit path is exercised with ``kcli._submit`` patched.

Covers: the edge campaign's inputs are the issue #167 N = 200 workflow with
one declared ``dut_vcm`` override (accepted by the grader's request and DUT
checks unchanged), the geometry record names the committed DUT, the
chi-square quantile, the quantization-corrected 3sigma point estimate and
its one-sided upper bound (per corner and Bonferroni-simultaneous), the
per-edge report's verdicts, and the runner's ``edge-build`` / ``edge-run``
/ ``edge-grade`` plumbing.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import statistics
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import run_offset_cm_band as rcb  # noqa: E402
from kltsim import build as build_mod  # noqa: E402
from kltsim import cli as kcli  # noqa: E402
from kltsim import edge_offset as eo  # noqa: E402
from kltsim import grade  # noqa: E402
from kltsim import yield_reports  # noqa: E402
from kltsim.tests.test_grade import offset_envelope  # noqa: E402
from kltsim.benches import OFFSET_MC  # noqa: E402

LOW = eo.edge("vcm-m050")
HIGH = eo.edge("vcm-p050")
TAGS = eo.part_tags()


def _cdf(k: int, x: float) -> float:
    """The chi-square CDF at ``x`` for ``k`` degrees of freedom, from the
    module's own regularized gamma (a round-trip check of the quantile)."""
    return eo._gammainc_lower(k / 2.0, x / 2.0)


class ChiSquare(unittest.TestCase):
    def test_known_quantiles(self):
        # Table values (scipy chi2.ppf), both tails.
        for p, k, value, places in ((0.95, 1, 3.841459, 5), (0.95, 2, 5.991465, 5),
                                    (0.95, 10, 18.30704, 4), (0.95, 199, 232.912, 2),
                                    (0.05, 1, 0.00393214, 8), (0.05, 2, 0.102587, 5),
                                    (0.05, 10, 3.94030, 4)):
            self.assertAlmostEqual(eo.chi2_quantile(p, k), value, places=places)
        # Round trip: the quantile's own CDF is the requested probability.
        for k in (1, 2, 10, 199):
            self.assertAlmostEqual(_cdf(k, eo.chi2_quantile(0.95, k)), 0.95, places=12)
            self.assertAlmostEqual(_cdf(k, eo.chi2_quantile(0.05, k)), 0.05, places=12)

    def test_lower_tail_against_poisson_cdf(self):
        # For even k the shape a = k/2 is an integer, where the regularized
        # gamma is the Poisson CDF: P(a, x) = 1 - exp(-x) sum_{j<a} x^j/j!.
        def poisson_cdf(a, x):
            term, total = 1.0, 1.0
            for j in range(1, a):
                term *= x / j
                total += term
            return 1.0 - math.exp(-x) * total

        for k in (100, 200):
            a = k // 2
            for p in (0.001, 0.05, 0.5, 0.95):
                x = eo.chi2_quantile(p, k) / 2.0
                self.assertAlmostEqual(poisson_cdf(a, x), p, places=12)

    def test_rejects_degenerate_arguments(self):
        for p, k in ((0.0, 3), (1.0, 3), (0.5, 0), (0.5, -2)):
            with self.assertRaises(eo.EdgeError):
                eo.chi2_quantile(p, k)


class Bounds(unittest.TestCase):
    def test_point_estimate_is_the_graders(self):
        values = [3.1, -2.2, 0.4, 5.5, -4.4, 1.1, 2.2, -0.3, 0.0, 1.7]
        rec = eo.corrected_3sigma_bounds(values, 3.0, 0.05)
        self.assertAlmostEqual(rec["corrected_3sigma_mv"],
                               grade.three_sigma_dr_basis(len(values), statistics.stdev(values), 3.0))
        self.assertAlmostEqual(rec["sample_sigma_mv"], statistics.stdev(values))

    def test_upper_bound_brackets_and_scales(self):
        values = [1.0] * 100 + [-1.0] * 100
        rec = eo.corrected_3sigma_bounds(values, 3.0, 0.05)
        self.assertGreaterEqual(rec["corrected_3sigma_upper_mv"], rec["corrected_3sigma_mv"])
        # sigma^2 <= (n-1) s^2 / chi2_{alpha, n-1}, then the known
        # quantization variance is subtracted before the square root.
        self.assertAlmostEqual(rec["chi2_quantile"], eo.chi2_quantile(0.05, 199))
        self.assertAlmostEqual(rec["sigma_scale_upper"],
                               math.sqrt(199 / eo.chi2_quantile(0.05, 199)))
        expected = 3.0 * math.sqrt(max(199 * rec["sample_sigma_mv"] ** 2
                                       / eo.chi2_quantile(0.05, 199) - 0.75, 0.0))
        self.assertAlmostEqual(rec["corrected_3sigma_upper_mv"], expected)
        # A smaller alpha asks for more confidence and gives a larger bound.
        looser = eo.corrected_3sigma_bounds(values, 3.0, 0.001)
        self.assertGreater(looser["corrected_3sigma_upper_mv"], rec["corrected_3sigma_upper_mv"])

    def test_simultaneous_bound_is_at_least_the_per_corner_one(self):
        values = [math.sin(i) * 3.0 for i in range(200)]
        per = eo.corrected_3sigma_bounds(values, 3.0, 0.05)
        sim = eo.corrected_3sigma_bounds(values, 3.0, 0.05 / 45)
        self.assertGreater(sim["corrected_3sigma_upper_mv"], per["corrected_3sigma_upper_mv"])

    def test_needs_two_draws(self):
        with self.assertRaises(eo.EdgeError):
            eo.corrected_3sigma_bounds([1.0], 3.0, 0.05)


class Population:
    """The slice of ``yield_reports.Population`` the statistics read."""

    def __init__(self, point, values):
        self.point, self.values = point, list(values)


def _pops():
    rng = [math.sin(i * 1.7) for i in range(9000)]
    out, k = {}, 0
    for proc in ("tt", "ff", "ss", "fs", "sf"):
        for supply in (1.08, 1.2, 1.32):
            for temp in (-40, 27, 125):
                point = f"{proc}_{temp}c_{supply:g}v".replace("-", "m")
                scale = 2.0 if point != "ff_125c_1.08v" else 3.2
                chunk, k = rng[k:k + 200], k + 200
                out[point] = Population(point, [scale * v for v in chunk])
    return out


class EdgeStatistics(unittest.TestCase):
    def test_binding_corner_and_counts(self):
        pops = _pops()
        s = eo.edge_statistics(pops, 3.0, 0.95)
        self.assertEqual(s["corners"], 45)
        self.assertEqual(s["binding_corner"]["point"], "ff_125c_1.08v")
        worst = max(s["points"], key=lambda p: s["points"][p]["corrected_3sigma_upper_mv"])
        self.assertEqual(worst, "ff_125c_1.08v")
        self.assertAlmostEqual(s["binding_corner"]["corrected_3sigma_upper_mv"],
                               s["points"][worst]["corrected_3sigma_upper_mv"])
        below = sum(1 for r in s["points"].values() if r["corrected_3sigma_upper_mv"] < 15.0)
        self.assertEqual(s["corners_below_target_per_corner"], below)
        self.assertEqual(s["corners_below_target_simultaneous"],
                         sum(1 for r in s["points"].values()
                             if r["corrected_3sigma_upper_simultaneous_mv"] < 15.0))
        for r in s["points"].values():
            self.assertGreaterEqual(r["corrected_3sigma_upper_simultaneous_mv"],
                                    r["corrected_3sigma_upper_mv"])
        self.assertAlmostEqual(s["interval_method"]["simultaneous"]["alpha"], 0.05 / 45)
        self.assertEqual(s["target_mv"], 15.0)


class Inputs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "campaign"
        self.planned = eo.plan_edge_inputs(LOW, self.out)

    def _files(self):
        return {path.name: data for path, data in self.planned}

    def test_body_and_five_requests(self):
        self.assertEqual([p.name for p, _ in self.planned],
                         ["offset_mc.body.spice"] + [f"{t}.request.json" for t in TAGS])
        self.assertEqual(len(TAGS), 5)

    def test_body_is_the_offset_mc_body_with_one_declared_override(self):
        body = self._files()["offset_mc.body.spice"].decode("utf-8")
        reference = build_mod.compose_body(OFFSET_MC, build_mod.BATCH_OSDI_DIR)
        self.assertIn(".param dut_vcm=0.55", body)
        self.assertIn("OVERRIDE (issue #80 sweep; sim/dut.json untouched): dut_vcm=0.55", body)
        self.assertIn("vcm cm 0 dc {dut_vcm}", body)
        # From the operating-point block on, the body is the reference body
        # with exactly the one override applied.
        anchor = "* ---- DUT operating point"
        self.assertEqual(body.split(anchor, 1)[1].replace(".param dut_vcm=0.55", ".param dut_vcm=0.6"),
                         reference.split(anchor, 1)[1])
        self.assertEqual(build_mod.extract_dut_block(body)[1:],
                         build_mod.extract_dut_block(reference)[1:])
        self.assertEqual(build_mod.extract_param_overrides(body), {"dut_vcm": "0.55"})

    def test_requests_are_the_n200_bench_contract_with_edge_metadata(self):
        bench = eo.edge_bench()
        self.assertEqual(bench.monte_carlo["n"], 200)
        for tag in TAGS:
            request = json.loads(self._files()[f"{tag}.request.json"])
            self.assertEqual(request["monte_carlo"], bench.monte_carlo)
            self.assertEqual(request["monte_carlo"]["n"], eo.EDGE_N)
            self.assertEqual(request["backend"], "batch")
            self.assertEqual(request["_edge"]["vcm_v"], 0.55)
            self.assertEqual(request["_edge"]["name"], "vcm-m050")
            self.assertEqual(request["_edge"]["issue"], eo.ISSUE)
            self.assertEqual(request["_edge"]["n_per_point"], 200)
            # The grader's request check is the nominal N = 200 campaign's.
            self.assertEqual(grade.check_request_semantics(bench, tag, request), [])

    def test_high_edge_and_geometry(self):
        high = {p.name: json.loads(d) for p, d in eo.plan_edge_inputs(HIGH, self.out)
                if p.name.endswith(".request.json")}
        self.assertEqual(high[f"{TAGS[0]}.request.json"]["_edge"]["vcm_v"], 0.65)
        geometry = eo.dut_geometry()
        netlist = build_mod.REPO_ROOT / geometry["netlist"]
        self.assertEqual(geometry["netlist_sha256"], build_mod.sha256_file(netlist))
        self.assertEqual(geometry["input_pair"],
                         {"XM1": {"w": "12u", "l": "0.34u"}, "XM2": {"w": "12u", "l": "0.34u"}})
        self.assertEqual(geometry["dut_vcm_nominal_v"], 0.6)
        self.assertEqual(geometry["dut_ib_a"], 2e-05)
        self.assertEqual(eo.edge_metadata(HIGH)["vcm_v"], 0.65)

    def test_grader_dut_check_accepts_the_edge_body(self):
        body = self._files()["offset_mc.body.spice"].decode("utf-8")
        evidence = grade.BenchEvidence(name="offset_mc", envelopes=[], body_text=body)
        self.assertEqual(grade.check_dut(evidence, grade.load_dut_reference()), [])

    def test_edge_selection(self):
        self.assertEqual([c.name for c in eo.CONDITIONS], ["vcm-m050", "vcm-p050"])
        self.assertNotIn(cmband_nominal(), [c.name for c in eo.CONDITIONS])
        with self.assertRaises(eo.EdgeError):
            eo.edge("vcm-nom")

    def test_smoke_inputs_are_the_n4_on_off_preflight_at_the_edge(self):
        smoke = self.out / "smoke"
        planned = eo.plan_smoke_inputs(LOW, smoke)
        self.assertEqual([p.name for p, _ in planned],
                         [f"{eo.SMOKE_TAG}.body.spice", f"{eo.SMOKE_TAG}.request.json"])
        body = planned[0][1].decode("utf-8")
        self.assertIn(".param dut_vcm=0.55", body)
        request = json.loads(planned[1][1].decode("utf-8"))
        self.assertEqual(request["corners"]["process"], ["mos_tt_mismatch", "mos_tt"])
        self.assertEqual(request["corners"]["supply_v"], {"vsup": [1.2]})
        self.assertEqual(request["corners"]["temperature_c"], [27])
        self.assertEqual(request["monte_carlo"]["n"], 4)
        self.assertEqual(request["backend"], "batch")
        self.assertEqual(request["_edge"]["vcm_v"], 0.55)
        # The name the yield index looks for first.
        self.assertEqual(yield_reports.PREFLIGHT, f"smoke/{eo.SMOKE_TAG}.envelope.json")


def cmband_nominal():
    from kltsim import cmband

    return cmband.NOMINAL


class Staging(unittest.TestCase):
    def test_requires_a_root(self):
        with self.assertRaises(eo.EdgeError):
            eo.staged_campaign(None, "x")

    def test_relative_root_resolves_under_the_repo(self):
        self.assertEqual(eo.staged_campaign(Path("sim/.work/x"), "id"),
                         build_mod.REPO_ROOT / "sim/.work/x/id")
        absolute = Path(tempfile.gettempdir()) / "x"
        self.assertEqual(eo.staged_campaign(absolute, "id"), absolute / "id")


def _write_pair(directory, tag, cond, env):
    request = directory / f"{tag}.request.json"
    body = directory / json.loads(request.read_bytes())["netlist"]
    envelope = directory / f"{tag}.envelope.json"
    env.setdefault("provenance", {"input": {"content_hash": "sha256:" + build_mod.sha256_file(body)}})
    envelope.write_text(json.dumps(env))
    invocation = directory / f"{tag}.invocation.json"
    invocation.write_text(json.dumps({
        "tag": tag, **eo.edge_extra(cond), "request_sha256": build_mod.sha256_file(request),
        "envelope_sha256": build_mod.sha256_file(envelope)}))
    return envelope, invocation


def _snapshot(directory):
    return {p.relative_to(directory): (p.stat().st_mtime_ns,
                                      build_mod.sha256_file(p) if p.is_file() else None)
            for p in directory.rglob("*")}


class RunEdge(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "campaign"
        for path, data in eo.plan_edge_inputs(LOW, self.out):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.args = argparse.Namespace(part=None, force=False, klt="klt", capacity_wait_s=600)
        self.calls, self.backends, self.extras = [], [], []
        p = mock.patch.object(kcli, "_submit", self._submit)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(time, "sleep", lambda s: None)
        p.start()
        self.addCleanup(p.stop)

    def _submit(self, request, out_dir, tag, args, backend=None, extra=None):
        self.calls.append(tag)
        self.backends.append(backend)
        self.extras.append(extra)
        _write_pair(out_dir, tag, LOW, {})
        with (out_dir / "attempts.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"tag": tag, "stderr_tail": ""}) + "\n")
        return 0

    def test_submits_every_part_on_the_batch_backend_with_the_edge_metadata(self):
        self.assertEqual(eo.run_edge(self.out, LOW, self.args), 0)
        self.assertEqual(sorted(self.calls), sorted(TAGS))
        self.assertEqual(set(self.backends), {"batch"})
        for extra in self.extras:
            self.assertEqual(extra["issue"], eo.ISSUE)
            self.assertEqual(extra["edge"]["vcm_v"], 0.55)
            self.assertEqual(extra["condition"]["name"], "vcm-m050")

    def test_refuses_an_existing_envelope_unless_resuming(self):
        _write_pair(self.out, TAGS[0], LOW, {})
        with self.assertRaises(eo.EdgeError):
            eo.run_edge(self.out, LOW, self.args)
        self.assertEqual(self.calls, [])
        self.assertEqual(eo.run_edge(self.out, LOW, self.args, skip_existing=True), 0)
        self.assertEqual(sorted(self.calls), sorted(TAGS[1:]))

    def test_all_selected_requests_checked_before_first_submit(self):
        other = dict(eo.plan_edge_inputs(HIGH, self.out))
        path = self.out / f"{TAGS[-1]}.request.json"
        path.write_bytes(other[path])
        with self.assertRaisesRegex(eo.EdgeError, path.name):
            eo.run_edge(self.out, LOW, self.args)
        self.assertEqual(self.calls, [])

    def test_rejects_wrong_body_even_when_requests_identify_selected_edge(self):
        path = self.out / "offset_mc.body.spice"
        path.write_bytes(path.read_bytes().replace(b".param dut_vcm=0.55", b".param dut_vcm=0.6"))
        with self.assertRaisesRegex(eo.EdgeError, path.name):
            eo.run_edge(self.out, LOW, self.args)
        self.assertEqual(self.calls, [])

    def test_skip_checks_envelope_provenance_and_invocation(self):
        for cond, env in ((HIGH, {}), (LOW, {"provenance": {"input": {"content_hash": "wrong"}}})):
            with self.subTest(cond=cond, env=env):
                _write_pair(self.out, TAGS[0], cond, env)
                with self.assertRaises(eo.EdgeError):
                    eo.run_edge(self.out, LOW, self.args, skip_existing=True)
                self.assertEqual(self.calls, [])

    def test_unknown_part_and_missing_request(self):
        self.args.part = ["offset_mc.mos_xx_mismatch"]
        with self.assertRaises(eo.EdgeError):
            eo.run_edge(self.out, LOW, self.args)
        self.args.part = None
        (self.out / f"{TAGS[1]}.request.json").unlink()
        with self.assertRaises(eo.EdgeError):
            eo.run_edge(self.out, LOW, self.args)
        self.assertEqual(self.calls, [])

    def test_smoke_submits_once_into_smoke_dir(self):
        self.assertEqual(eo.run_smoke(self.out, LOW, self.args), 0)
        self.assertEqual(self.calls, [eo.SMOKE_TAG])
        self.assertTrue((self.out / "smoke" / f"{eo.SMOKE_TAG}.envelope.json").is_file())
        self.assertEqual(eo.run_smoke(self.out, LOW, self.args), 0)
        self.assertEqual(self.calls, [eo.SMOKE_TAG])

    def test_smoke_rejects_a_campaign_staged_for_another_edge(self):
        with self.assertRaisesRegex(eo.EdgeError, HIGH.name):
            eo.run_smoke(self.out, HIGH, self.args)
        self.assertFalse((self.out / "smoke").exists())
        self.assertEqual(self.calls, [])

    def test_smoke_does_not_reuse_opposite_edge(self):
        standalone = self.out.parent / "standalone"
        self.assertEqual(eo.run_smoke(standalone, LOW, self.args), 0)
        before = _snapshot(standalone)
        with self.assertRaisesRegex(eo.EdgeError, HIGH.name):
            eo.run_smoke(standalone, HIGH, self.args)
        self.assertEqual(before, _snapshot(standalone))
        self.assertEqual(self.calls, [eo.SMOKE_TAG])

    def test_grid_refuses_existing_preflight_for_another_edge(self):
        smoke = self.out / "smoke"
        build_mod.commit_inputs(eo.plan_smoke_inputs(HIGH, smoke))
        _write_pair(smoke, eo.SMOKE_TAG, HIGH, {})
        with self.assertRaisesRegex(eo.EdgeError, "body.spice"):
            eo.run_edge(self.out, LOW, self.args)
        self.assertEqual(self.calls, [])

    def test_capacity_refusal_is_retried_other_failures_are_not(self):
        codes = iter([1, 0])
        tails = iter(["batch_no_capacity", ""])
        attempts = []

        def submit(request, out_dir, tag, args, backend=None, extra=None):
            code = next(codes)
            attempts.append({"tag": tag, "stderr_tail": next(tails)})
            with (out_dir / "attempts.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(attempts[-1]) + "\n")
            if code == 0:
                (out_dir / f"{tag}.envelope.json").write_text("{}", encoding="utf-8")
            return code

        self.args.part = [TAGS[0]]
        with mock.patch.object(kcli, "_submit", submit):
            self.assertEqual(eo.run_edge(self.out, LOW, self.args), 0)
        self.assertEqual(len(attempts), 2)

        codes = iter([1, 1])
        tails = iter(["simulator exploded", "simulator exploded"])
        attempts.clear()
        (self.out / f"{TAGS[0]}.envelope.json").unlink(missing_ok=True)
        with mock.patch.object(kcli, "_submit", submit):
            self.assertEqual(eo.run_edge(self.out, LOW, self.args), 1)
        self.assertEqual(len(attempts), 1)


def _interrupted(n=3):
    return {"status": "error", "environment": {"remote": {"job_id": "klt-sim-x"}}, "corners": [
        {"corner_id": f"c/mc{i}", "status": "error",
         "diagnostics": [{"severity": "error", "code": "batch_job_interrupted",
                          "message": "job klt-sim-x stayed 'interrupted' (Spot reclaimed)"}]}
        for i in range(n)]}


class Resume(unittest.TestCase):
    """Recovery of a part whose fleet job was Spot-reclaimed."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name).resolve() / "campaign"
        for path, data in eo.plan_edge_inputs(LOW, self.out):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.args = argparse.Namespace(part=None, force=False, klt="klt", capacity_wait_s=600)
        self.cmds = []

    def _klt(self, cmd, **kw):
        self.cmds.append(cmd)
        self.last_out = json.dumps({"status": "pass", "corners": []}) + "\n"
        return subprocess.CompletedProcess(cmd, 0, stdout=self.last_out, stderr="")

    def test_resume_keeps_the_interrupted_envelope_and_reruns_with_resume(self):
        tag = TAGS[0]
        _write_pair(self.out, tag, LOW, _interrupted())
        self.args.part = [tag]
        with mock.patch.object(kcli.subprocess, "run", self._klt), \
                mock.patch.object(kcli, "_klt_version", lambda klt: "klt 0.9.2"):
            self.assertEqual(eo.run_edge(self.out, LOW, self.args, resume_job="klt-sim-x"), 0)
        self.assertEqual(len(self.cmds), 1)
        self.assertIn("--resume", self.cmds[0])
        self.assertIn("--wait-for-capacity", self.cmds[0])
        kept = self.out / f"{tag}.envelope.interrupted-klt-sim-x.json"
        self.assertTrue(kept.is_file())
        self.assertTrue((self.out / f"{tag}.invocation.interrupted-klt-sim-x.json").is_file())
        invocation = json.loads((self.out / f"{tag}.invocation.json").read_text(encoding="utf-8"))
        self.assertEqual(invocation["resumed_from_job"], "klt-sim-x")
        self.assertEqual(invocation["edge"]["vcm_v"], 0.55)
        attempts = [json.loads(l) for l in (self.out / "attempts.jsonl").read_text().splitlines()]
        self.assertEqual([a["resumed_from_job"] for a in attempts], ["klt-sim-x"])
        self.assertEqual(build_mod.sha256_file(self.out / f"{tag}.envelope.json"),
                         invocation["envelope_sha256"])

    def test_resume_requires_matching_interrupted_job_and_request(self):
        tag = TAGS[0]
        self.args.part = [tag]
        with mock.patch.object(kcli, "_submit") as submit:
            with self.assertRaises(eo.EdgeError):
                eo.run_edge(self.out, LOW, self.args, resume_job="unknown-job")
            _write_pair(self.out, tag, LOW, _interrupted())
            with self.assertRaisesRegex(eo.EdgeError, "unknown-job"):
                eo.run_edge(self.out, LOW, self.args, resume_job="unknown-job")
            for field in ("request_sha256", "envelope_sha256"):
                _, invocation = _write_pair(self.out, tag, LOW, _interrupted())
                record = json.loads(invocation.read_bytes())
                record[field] = "0" * 64
                invocation.write_text(json.dumps(record))
                before = _snapshot(self.out)
                with self.assertRaisesRegex(eo.EdgeError, field):
                    eo.run_edge(self.out, LOW, self.args, resume_job="klt-sim-x")
                self.assertEqual(before, _snapshot(self.out))
            submit.assert_not_called()
            self.assertFalse((self.out / "attempts.jsonl").exists())

    def test_archive_collision_preserves_both_original_files(self):
        tag = TAGS[0]
        self.args.part = [tag]
        _write_pair(self.out, tag, LOW, _interrupted())
        for kind in ("envelope", "invocation"):
            archive = self.out / f"{tag}.{kind}.interrupted-klt-sim-x.json"
            archive.write_text("pre-existing")
            before = _snapshot(self.out)
            with self.assertRaisesRegex(eo.EdgeError, "destination"):
                eo.run_edge(self.out, LOW, self.args, resume_job="klt-sim-x")
            self.assertEqual(before, _snapshot(self.out))
            archive.unlink()

    def test_archive_rolls_back_if_second_link_fails(self):
        tag = TAGS[0]
        self.args.part = [tag]
        env, inv = _write_pair(self.out, tag, LOW, _interrupted())
        before = _snapshot(self.out)
        link = eo.os.link

        def fail_second(src, dst):
            if src == inv:
                raise OSError("archive unavailable")
            self.assertEqual(src, env)
            link(src, dst)

        with mock.patch.object(eo.os, "link", fail_second), self.assertRaises(OSError):
            eo.run_edge(self.out, LOW, self.args, resume_job="klt-sim-x")
        self.assertEqual(before, _snapshot(self.out))

    def test_retry_uses_verified_archived_pair_after_fleet_refusal(self):
        tag = TAGS[0]
        self.args.part = [tag]
        _write_pair(self.out, tag, LOW, _interrupted())
        with mock.patch.object(kcli, "_submit", return_value=1) as submit:
            self.assertEqual(eo.run_edge(self.out, LOW, self.args, resume_job="klt-sim-x"), 1)
            before = _snapshot(self.out)
            with self.assertRaises(eo.EdgeError):
                eo.run_edge(self.out, LOW, self.args, resume_job="wrong")
            self.assertEqual(before, _snapshot(self.out))
            self.assertEqual(eo.run_edge(self.out, LOW, self.args, resume_job="klt-sim-x"), 1)
            archive = self.out / f"{tag}.invocation.interrupted-klt-sim-x.json"
            archive.write_text("{}")
            with self.assertRaises(eo.EdgeError):
                eo.run_edge(self.out, LOW, self.args, resume_job="klt-sim-x")
            self.assertEqual(submit.call_count, 2)

    def test_resume_refuses_a_part_that_ran(self):
        tag = TAGS[0]
        (self.out / f"{tag}.envelope.json").write_text(
            json.dumps({"status": "error", "corners": [{"corner_id": "c/mc0", "status": "error",
                                                        "diagnostics": []}]}),
            encoding="utf-8")
        self.args.part = [tag]
        with self.assertRaises(eo.EdgeError):
            eo.run_edge(self.out, LOW, self.args, resume_job="klt-sim-x")
        self.assertEqual(self.cmds, [])
        self.assertTrue((self.out / f"{tag}.envelope.json").is_file())

    def test_resume_needs_exactly_one_part(self):
        with self.assertRaises(eo.EdgeError):
            eo.run_edge(self.out, LOW, self.args, resume_job="klt-sim-x")
        self.args.part = [TAGS[0], TAGS[1]]
        with self.assertRaises(eo.EdgeError):
            eo.run_edge(self.out, LOW, self.args, resume_job="klt-sim-x")


class Runner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def _run(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = rcb.main(list(argv))
        return rc, out.getvalue(), err.getvalue()

    def test_edge_submit_help_lists_only_supported_capacity_options(self):
        for command in ("edge-run", "edge-smoke"):
            with self.subTest(command=command):
                out = io.StringIO()
                with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as raised:
                    rcb.main([command, "--help"])
                self.assertEqual(raised.exception.code, 0)
                self.assertIn("--capacity-wait-s", out.getvalue())
                self.assertNotIn("--retry-refused", out.getvalue())
                self.assertNotIn("--retry-wait", out.getvalue())

    def test_edge_build_then_refuses_a_conflicting_rebuild(self):
        campaign = self.root / "c"
        rc, out, _ = self._run("edge-build", "--edge", "vcm-m050", "--campaign", "c",
                               "--root", str(self.root))
        self.assertEqual(rc, 0, out)
        self.assertEqual(sorted(p.name for p in campaign.iterdir()),
                         sorted(["offset_mc.body.spice"] + [f"{t}.request.json" for t in TAGS]))
        rc, out, _ = self._run("edge-build", "--edge", "vcm-m050", "--campaign", "c",
                               "--root", str(self.root))
        self.assertEqual(rc, 0, out)
        self.assertNotIn("wrote", out)
        (campaign / "offset_mc.body.spice").write_text("tampered", encoding="utf-8")
        rc, _, err = self._run("edge-build", "--edge", "vcm-m050", "--campaign", "c",
                               "--root", str(self.root))
        self.assertEqual(rc, 1)
        self.assertIn("edge-build", err)

    def test_edge_run_reports_a_missing_request(self):
        rc, _, err = self._run("edge-run", "--edge", "vcm-p050", "--campaign", "none",
                               "--root", str(self.root))
        self.assertEqual(rc, 1)
        self.assertIn("edge-build", err)

    def test_edge_grade_requires_a_staged_campaign(self):
        rc, _, err = self._run("edge-grade", "--edge", "vcm-p050", "--campaign", "none",
                               "--root", str(self.root))
        self.assertEqual(rc, 2)
        self.assertIn("edge-grade", err)

    def test_edge_grade_checks_evidence_before_loading_invocation_metadata(self):
        campaign = self.root / "c"
        build_mod.commit_inputs(eo.plan_edge_inputs(LOW, campaign))
        tag = TAGS[0]
        envelope, _ = _write_pair(campaign, tag, LOW, {})
        wrong_body = {"provenance": {"input": {"content_hash": "sha256:" + "0" * 64}}}
        args = ["--edge", LOW.name, "--campaign", campaign.name, "--root", str(self.root)]
        for raw, message in (
                (None, f"missing or unsafe evidence file: {envelope}"),
                ("{", f"{tag}: invalid evidence pair:"),
                (json.dumps(wrong_body), f"{envelope.name}: simulated netlist differs")):
            with self.subTest(message=message):
                if raw is None:
                    envelope.unlink()
                else:
                    envelope.write_text(raw, encoding="utf-8")
                with mock.patch.object(eo, "edge_extra",
                                       side_effect=build_mod.BuildError("DUT binding changed")) as extra:
                    rc, _, err = self._run("edge-grade", *args)
                    self.assertEqual(rc, 2)
                    self.assertIn(message, err)
                    extra.assert_not_called()

    def test_nominal_and_opposite_edge_evidence_cannot_be_graded_or_published(self):
        nominal = build_mod.EXPERIMENT_DIR / "campaigns" / "20261010-n200"
        low = self.root / "low"
        build_mod.commit_inputs(eo.plan_edge_inputs(LOW, low))
        with mock.patch.object(yield_reports, "generate") as generate:
            for source in (nominal, low):
                args = ["--edge", HIGH.name, "--campaign", source.name, "--root", str(source.parent)]
                for verb, opts in (("edge-grade", []), ("edge-yield", ["--yield-campaign", "x"])):
                    rc, _, err = self._run(verb, *args, *opts)
                    self.assertEqual(rc, 2)
                    self.assertIn("offset_mc.body.spice", err)
            generate.assert_not_called()

    def test_check_published_edge_yield_is_read_only(self):
        # Exercise the real builder, grader, yield index and both edge reports.
        # Use four synthetic draws per point and stand in for the external engine.
        source = self.root / "source"
        scratch = tempfile.TemporaryDirectory(dir=build_mod.REPO_ROOT)
        self.addCleanup(scratch.cleanup)
        output = Path(scratch.name)
        self.enterContext(mock.patch.object(yield_reports, "OUT_ROOT",
                                            output.relative_to(build_mod.REPO_ROOT).as_posix()))
        self.enterContext(mock.patch.object(eo, "EDGE_N", 4))
        build_mod.commit_inputs(eo.plan_edge_inputs(LOW, source))
        body = (source / "offset_mc.body.spice").read_text()
        env = offset_envelope(body, n=4, stddev=lambda *args: 0.0)
        for corner in env["corners"]:
            mc = corner["monte_carlo"]
            mc["seed"] = 1000 + mc["sample_index"]
        for tag in TAGS:
            process = tag.split(".")[1]
            corners = [c for c in env["corners"] if c["process"] == process]
            by_corner = [c for c in env["measurements"][0]["monte_carlo"]["by_corner"]
                         if c["corner_id"].startswith(process + "/")]
            measure = {**env["measurements"][0], "monte_carlo": {"by_corner": by_corner}}
            _write_pair(source, tag, LOW, {**env, "corners": corners, "corner_count": len(corners),
                                            "measurements": [measure]})
        smoke = source / "smoke"
        build_mod.commit_inputs(eo.plan_smoke_inputs(LOW, smoke))
        on = {"corner_id": "mos_tt_mismatch/1.200V/27C", "stddev": 1.0, "n": 4}
        off = {"corner_id": "mos_tt/1.200V/27C", "stddev": 0, "n": 4, "min": 0, "max": 0}
        _write_pair(smoke, eo.SMOKE_TAG, LOW, {
            "measurements": [{"name": "vos_mv", "monte_carlo": {"by_corner": [on, off]}}],
            "corners": [{"corner_id": on["corner_id"] + f"/mc{i}",
                         "monte_carlo": {"mismatch_seed": 1000 + i}} for i in range(4)],
        })
        args = ["--edge", LOW.name, "--campaign", source.name, "--root", str(self.root)]
        rc, _, err = self._run("edge-grade", *args)
        self.assertEqual(rc, 0, err)

        def engine(cmd, samples):
            doc = json.loads((build_mod.REPO_ROOT / samples).read_bytes())
            measurements = [
                {"name": m["name"], "sample_size": {"verdict": "insufficient"},
                 "negative_control": {"verdict": "detected"}, "yield": {"empirical": {
                     "estimate": 1.0, "confidence_interval": {"low": 0.4, "high": 1.0}}}}
                for m in doc["measurements"]]
            return json.dumps({"samples": samples, "measurements": measurements}).encode()

        def run(*opts, campaign="published"):
            return self._run("edge-yield", *args, "--yield-campaign", campaign, *opts)

        with mock.patch.object(yield_reports, "engine_preflight", return_value="test engine"), \
                mock.patch.object(yield_reports, "run_yield", engine):
            rc, _, err = run()
            self.assertEqual(rc, 0, err)
            before = _snapshot(output)
            rc, _, err = run()
            self.assertEqual(rc, 2)
            self.assertIn("already exists", err)
            self.assertEqual(_snapshot(output), before)

        def check(expected, campaign="published"):
            before = _snapshot(output), _snapshot(source)
            rc, _, err = run("--check", campaign=campaign)
            self.assertEqual(rc, expected, err)
            self.assertEqual((_snapshot(output), _snapshot(source)), before)

        with mock.patch.object(yield_reports, "generate", side_effect=AssertionError("write")):
            check(0)
            check(1, campaign="never-created")
            for name in ("edge-report.json", "edge-report.md", "index.json", "index.md",
                         "inputs/offset.samples.json", "offset.yield.json"):
                with self.subTest(name=name):
                    path = output / "published" / name
                    original = path.read_bytes()
                    path.write_bytes(b"stale")
                    check(1)
                    path.unlink()
                    check(1)
                    path.write_bytes(original)


if __name__ == "__main__":
    unittest.main()
