"""N = 200 whole-latch offset population on the 8 um pair (issue #634). Stdlib
only, no PDK, no ngspice, no fleet: the inputs are composed and compared
against the committed nominal N = 200 campaign, the grader's DUT check is run
on the composed body, the report is built over synthetic populations with the
engine and grader outputs supplied, and the submit path is exercised with the
fleet submit patched.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import run_offset_population as rop  # noqa: E402
from kltsim import build as build_mod  # noqa: E402
from kltsim import edge_offset  # noqa: E402
from kltsim import grade  # noqa: E402
from kltsim import offset_population as op  # noqa: E402
from kltsim import staged_run  # noqa: E402
from kltsim import yield_reports  # noqa: E402

N200 = build_mod.EXPERIMENT_DIR / "campaigns" / "20261010-n200"
TAGS = op.part_tags()
GRID_LABELS = [f"{p}_{t:g}c_{v:.2f}v" for p in ("tt", "ff", "ss", "fs", "sf")
               for v in (1.08, 1.2, 1.32) for t in (-40, 27, 125)]


def materialize(root: Path) -> Path:
    """A staged campaign with its inputs (no envelopes)."""
    out = root / "c"
    for path, data in op.plan_inputs(out):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return out


def write_pair(out_dir: Path, tag: str, env: dict) -> None:
    raw = (json.dumps(env) + "\n").encode("utf-8")
    e, i = staged_run.pair(out_dir, tag)
    e.write_bytes(raw)
    i.write_text(json.dumps({
        "tag": tag, "klt_version": "klt 0.9.2", "exit_code": 0, **op.extra(),
        "request_sha256": build_mod.sha256_file(out_dir / f"{tag}.request.json"),
        "envelope_sha256": build_mod.sha256_bytes(raw)}), encoding="utf-8")


def env(tag: str, status="pass"):
    body = build_mod.sha256_bytes(op.expected_body().encode())
    return {"status": status, "corners": [], "provenance": {"input": {"content_hash": "sha256:" + body}},
            "environment": {"engine": "ngspice", "netlist_sha256": body}}


def population(label: str, n: int = op.N, sigma: float = 4.0, seed: int = 0) -> yield_reports.Population:
    rng = random.Random(seed)
    values = [rng.gauss(0.8, sigma) for _ in range(n)]
    return yield_reports.Population(
        point=label, corner_id="mos_tt_mismatch/1.080V/-40C/mc", measurement="vos_mv", unit="mV",
        expected_n=op.N, values=values, value_indices=list(range(n)), seeds=list(range(1000, 1000 + n)),
        excluded=[])


def grader_result(valid: int, worst: str = "tt_125c_1.08v", worst_value: float = 13.5) -> dict:
    """The grader's Row 1 entry in its committed shape."""
    return {"rows": [{"id": "1", "target_verdict": "PASS" if valid == 45 else "INCOMPLETE",
                      "stretch_verdict": "FAIL",
                      "target": {"points_expected": 45, "points_valid": valid,
                                 "points_missing_or_invalid": [], "failing_points": [],
                                 "range": {"min": {"value": 8.0, "point": "sf_-40c_1.32v"},
                                           "max": {"value": worst_value, "point": worst}},
                                 "binding": {"point": worst, "value": worst_value},
                                 "verdict": "PASS" if valid == 45 else "INCOMPLETE"}}]}


def yield_dir(root: Path, pops: dict, non_normal=("tt_125c_1.08v",)) -> Path:
    """A minimal `klt yield` campaign directory over ``pops``."""
    out = root / yield_reports.OUT_ROOT / "y"
    (out / "inputs").mkdir(parents=True)
    (out / "index.json").write_text(json.dumps({"tool": {"klt_version_reported": "klt 0.9.2"}}),
                                    encoding="utf-8")
    (out / "inputs" / "offset.samples.json").write_text("{}", encoding="utf-8")
    measurements = []
    for label, pop in pops.items():
        rejected = label in non_normal
        measurements.append({
            "name": f"vos_mv@{label}", "n": pop.attempted, "limits": {"min": -15.0, "max": 15.0},
            "yield": {"empirical": {"method": "clopper-pearson", "estimate": 0.995,
                                    "confidence": 0.95, "n": pop.attempted,
                                    "confidence_interval": {"low": 0.9727, "high": 1.0}}},
            "distribution": {"model": "normal", "skewness": -0.1, "excess_kurtosis": -0.3,
                             "min": -9.0, "max": 8.0, "median": 1.5,
                             "normality": {"test": "anderson-darling", "statistic": 6.64,
                                           "critical_value": 0.787, "significance": 0.05,
                                           "verdict": "rejected" if rejected else "not-rejected"}},
            "sample_size": {"verdict": "sufficient", "required_n": 183},
            "negative_control": {"verdict": "detected"}, "warnings": []})
    (out / "offset.yield.json").write_text(json.dumps({"measurements": measurements}),
                                           encoding="utf-8")
    return out


class Inputs(unittest.TestCase):
    def test_body_is_the_nominal_n200_body_with_the_pair_narrowed(self):
        archived = (N200 / "offset_mc.body.spice").read_text(encoding="utf-8").splitlines()
        ours = [line for line in op.expected_body().splitlines()
                if not line.startswith(build_mod.GEOMETRY_MARKER)
                and not line.startswith("*   base DUT (unmodified) sha256=")]
        self.assertEqual(len(archived), len(ours))  # the geometry header lines removed
        changed = [(a, b) for a, b in zip(archived, ours) if a != b]
        self.assertEqual([b for _, b in changed if not b.startswith("*")], [
            "XM1 np vinp tail vss sg13_lv_nmos w=8u l=0.34u ng=1 m=1",
            "XM2 nn vinn tail vss sg13_lv_nmos w=8u l=0.34u ng=1 m=1"])
        self.assertEqual([a for a, _ in changed if not a.startswith("*")], [
            "XM1 np vinp tail vss sg13_lv_nmos w=12u l=0.34u ng=1 m=1",
            "XM2 nn vinn tail vss sg13_lv_nmos w=12u l=0.34u ng=1 m=1"])
        # the only other changed lines are the two that re-state the DUT's hash
        star = [(a, b) for a, b in changed if b.startswith("*")]
        self.assertEqual(len(star), 2)
        self.assertTrue(all("sha256=" in a and "sha256=" in b for a, b in star))

    def test_grader_accepts_the_body_as_todays_dut_plus_the_override(self):
        body = op.expected_body()
        self.assertEqual(build_mod.extract_geometry(body), op.GEOMETRY)
        dut = grade.load_dut_reference()
        evidence = grade.BenchEvidence(name="offset_mc", envelopes=[], body_text=body)
        self.assertEqual(grade.check_dut(evidence, dut), [])
        # a body whose override is not the declared one is refused by the grader
        tampered = body.replace("XM1 np vinp tail vss sg13_lv_nmos w=8u", "XM1 np vinp tail vss sg13_lv_nmos w=6u")
        self.assertNotEqual(grade.check_dut(grade.BenchEvidence(name="offset_mc", envelopes=[], body_text=tampered), dut), [])

    def test_requests_are_the_issue_167_n200_contract(self):
        bench = op.bench()
        self.assertEqual(bench.monte_carlo["n"], 200)
        self.assertEqual(bench.monte_carlo["seed"], 20260916)
        planned = op.plan_inputs(Path("/nonexistent/c"))
        self.assertEqual([p.name for p, _ in planned][0], "offset_mc.body.spice")
        by_name = {p.name: json.loads(data) for p, data in planned if p.name.endswith(".request.json")}
        self.assertEqual(sorted(by_name), sorted(f"{t}.request.json" for t in TAGS))
        for tag in TAGS:
            section = tag.split(".", 1)[1]
            base = build_mod.compose_request(bench, "offset_mc.body.spice", "batch", processes=(section,))
            ours = by_name[f"{tag}.request.json"]
            for key in ("corners", "analysis", "monte_carlo", "measurements", "netlist_source",
                        "netlist", "backend", "options", "models", "engine"):
                self.assertEqual(ours[key], base[key], (tag, key))
            self.assertEqual(ours["_population"]["issue"], op.ISSUE)
            self.assertEqual(ours["_population"]["geometry_override"], {"XM1.w": "8u", "XM2.w": "8u"})
            self.assertIn("issue #634", ours["_comment"][0])
            self.assertEqual(ours["corners"]["process"], [section])

    def test_metadata(self):
        meta = op.metadata()
        self.assertEqual(meta["input_pair_as_simulated"],
                         {"XM1": {"w": "8u", "l": "0.34u"}, "XM2": {"w": "8u", "l": "0.34u"}})
        self.assertEqual(meta["base_dut"]["input_pair"],
                         {"XM1": {"w": "12u", "l": "0.34u"}, "XM2": {"w": "12u", "l": "0.34u"}})
        self.assertEqual((meta["dut_ib_a"], meta["dut_vcm_v"], meta["n_per_point"]), (2e-05, 0.6, 200))
        self.assertEqual(op.extra()["kind"], "offset-population-n200")

    def test_smoke_is_the_n4_seed_check_on_the_same_body(self):
        with tempfile.TemporaryDirectory() as td:
            body, request = op.plan_smoke_inputs(Path(td))
            req = json.loads(request[1].decode("utf-8"))
            self.assertEqual(body[1], op.expected_body().encode())
            self.assertEqual(req["netlist"], f"{op.SMOKE_TAG}.body.spice")
            self.assertEqual(req["monte_carlo"]["n"], 4)
            self.assertEqual(req["corners"], {"process": ["mos_tt_mismatch", "mos_tt"],
                                              "supply_v": {"vsup": [1.2]}, "temperature_c": [27]})
            self.assertEqual(req["backend"], "batch")

    def test_check_inputs_refuses_drift(self):
        with tempfile.TemporaryDirectory() as td:
            out = materialize(Path(td))
            op.check_inputs(out, TAGS)
            (out / "offset_mc.mos_ff_mismatch.request.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(op.PopulationError):
                op.check_inputs(out, TAGS)


class Report(unittest.TestCase):
    def test_report(self):
        pops = {label: population(label, seed=i) for i, label in enumerate(GRID_LABELS)}
        short = "sf_125c_1.08v"
        pops[short] = yield_reports.Population(
            point=short, corner_id="c", measurement="vos_mv", unit="mV", expected_n=op.N,
            values=pops[short].values[:199], value_indices=list(range(199)),
            seeds=pops[short].seeds,
            excluded=[{"sample_index": 114, "category": "errored",
                       "reason": "analysis_aborted,measurement,timestep_too_small"}])
        pops["tt_125c_1.08v"] = population("tt_125c_1.08v", sigma=4.76, seed=99)
        derived = {"offset_pops": pops, "step_mv": 3.0}
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ydir = yield_dir(root, pops)
            with mock.patch.object(op.yield_reports, "derive_inputs", return_value=derived), \
                    mock.patch.object(op, "grade_campaign", return_value=grader_result(44)):
                rep = op.report(root / "c", ydir)
            v = rep["verdicts"]
            self.assertEqual((v["corners"], v["corners_with_n_usable"], v["min_usable_draws"]), (45, 44, 199))
            self.assertEqual(v["total_excluded"], 1)
            self.assertFalse(v["population_complete"])
            self.assertEqual([c["point"] for c in v["corners_short_of_n_usable"]], [short])
            self.assertEqual((v["sample_size_sufficient"], v["control_detected"], v["non_normal_corners"]),
                             (45, 45, 1))
            self.assertTrue(v["distinct_seeds_everywhere"])
            by_point = {r["point"]: r for r in rep["populations"]}
            binding = by_point["tt_125c_1.08v"]
            self.assertEqual(binding["corrected_3sigma_mv"], edge_offset.corrected_3sigma_bounds(
                list(pops["tt_125c_1.08v"].values), 3.0, 0.05)["corrected_3sigma_mv"])
            self.assertGreater(binding["corrected_3sigma_upper_simultaneous_mv"],
                               binding["corrected_3sigma_upper_mv"])
            self.assertGreater(binding["corrected_3sigma_upper_mv"], binding["corrected_3sigma_mv"])
            self.assertEqual(binding["distribution"]["normal_verdict"], "rejected")
            self.assertEqual(by_point["ff_27c_1.08v"]["distribution"]["normal_verdict"], "not-rejected")
            self.assertEqual(binding["per_draw_yield"]["empirical"], 0.995)
            self.assertFalse(by_point[short]["usable_meets_requirement"])
            self.assertEqual(by_point[short]["excluded"][0]["sample_index"], 114)
            pe = rep["ratified_point_estimate"]
            self.assertEqual((pe["grader_target_verdict"], pe["points_valid"]), ("INCOMPLETE", 44))
            self.assertEqual(pe["worst_usable_point"], "tt_125c_1.08v")
            self.assertEqual(rep["statistics"]["binding_corner"]["point"], "tt_125c_1.08v")
            md = op.render_report_md(rep)
            for needle in ("issue #634", "population complete | **NO**", "INCOMPLETE",
                           "`tt_125c_1.08v`", "`sf_125c_1.08v` | 200 / 199 *", "Anderson-Darling",
                           "Bonferroni", "not-rejected", "rejected"):
                self.assertIn(needle, md)

    def test_complete_population(self):
        pops = {label: population(label, sigma=3.3, seed=i) for i, label in enumerate(GRID_LABELS)}
        derived = {"offset_pops": pops, "step_mv": 3.0}
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ydir = yield_dir(root, pops, non_normal=())
            with mock.patch.object(op.yield_reports, "derive_inputs", return_value=derived), \
                    mock.patch.object(op, "grade_campaign", return_value=grader_result(45)):
                rep = op.report(root / "c", ydir)
            self.assertTrue(rep["verdicts"]["population_complete"])
            self.assertEqual(rep["verdicts"]["non_normal_corners"], 0)
            self.assertEqual(rep["ratified_point_estimate"]["grader_target_verdict"], "PASS")
            self.assertLess(rep["statistics"]["binding_corner_simultaneous"]
                            ["corrected_3sigma_upper_mv"], 15.0)


class Runner(unittest.TestCase):
    def args(self, **kw):
        base = {"klt": "klt", "force": False, "capacity_wait_s": 600, "part": None}
        base.update(kw)
        return argparse.Namespace(**base)

    def test_run_submits_every_part_and_refuses_existing_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            out = materialize(Path(td))
            with mock.patch.object(op.staged_run, "submit_part", return_value=0) as sub:
                self.assertEqual(op.run(out, self.args()), 0)
                self.assertEqual(sub.call_count, 5)
                # the parts run in parallel, so only the set of submissions is fixed
                self.assertEqual({(call.args[0], *call.args[1:3]) for call in sub.call_args_list},
                                 {(out / f"{tag}.request.json", out, tag) for tag in TAGS})
                self.assertTrue(all(call.args[3:] == (mock.ANY, op.extra())
                                    for call in sub.call_args_list))
            # once a part has its envelope, the default refuses; --skip-existing resumes
            write_pair(out, TAGS[0], env(TAGS[0]))
            with mock.patch.object(op.staged_run, "submit_part", return_value=0) as sub:
                with self.assertRaises(op.PopulationError):
                    op.run(out, self.args())
                sub.assert_not_called()
                out_stream = io.StringIO()
                with contextlib.redirect_stdout(out_stream):
                    self.assertEqual(op.run(out, self.args(skip_existing=True), skip_existing=True), 0)
                self.assertEqual(sub.call_count, 4)
                self.assertIn("verified existing envelope", out_stream.getvalue())
            with self.assertRaises(op.PopulationError):
                op.run(out, self.args(part=["offset_mc.mos_xx_mismatch"]))

    def test_run_resumes_one_part_through_staged_run(self):
        with tempfile.TemporaryDirectory() as td:
            out = materialize(Path(td))
            with mock.patch.object(op.staged_run, "resume_part", return_value=0) as res:
                args = self.args(part=[TAGS[2]])
                self.assertEqual(op.run(out, args, resume_job="klt-sim-abc"), 0)
                self.assertEqual(res.call_args.args[:6],
                                 (out / f"{TAGS[2]}.request.json", out, TAGS[2], args, op.extra(), "klt-sim-abc"))
                with self.assertRaises(op.PopulationError):
                    op.run(out, self.args(), resume_job="klt-sim-abc")

    def test_read_pair_binds_the_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            out = materialize(Path(td))
            write_pair(out, TAGS[1], env(TAGS[1]))
            op._read_pair(out, TAGS[1], *staged_run.pair(out, TAGS[1]))
            bad = env(TAGS[1])
            bad["provenance"]["input"]["content_hash"] = "sha256:" + "0" * 64
            staged_run.pair(out, TAGS[1])[0].write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(op.PopulationError):
                op._read_pair(out, TAGS[1], *staged_run.pair(out, TAGS[1]))
            with self.assertRaises(op.PopulationError):
                op.staged_campaign(None, "c")

    def test_grade_checks_evidence_before_loading_invocation_metadata(self):
        with tempfile.TemporaryDirectory() as td:
            out = materialize(Path(td))
            tag = TAGS[0]
            write_pair(out, tag, env(tag))
            envelope, _ = staged_run.pair(out, tag)
            wrong_body = {"provenance": {"input": {"content_hash": "sha256:" + "0" * 64}}}
            args = ["grade", "--campaign", out.name, "--root", td]
            for raw, message in (
                    (None, f"missing or unsafe evidence file: {envelope}"),
                    ("{", f"{tag}: invalid evidence pair:"),
                    (json.dumps(wrong_body), f"{envelope.name}: simulated netlist differs")):
                with self.subTest(message=message):
                    if raw is None:
                        envelope.unlink()
                    else:
                        envelope.write_text(raw, encoding="utf-8")
                    err = io.StringIO()
                    with mock.patch.object(op, "extra",
                                           side_effect=build_mod.BuildError("DUT binding changed")) as extra, \
                            contextlib.redirect_stderr(err):
                        self.assertEqual(rop.main(args), 2)
                        self.assertIn(message, err.getvalue())
                        extra.assert_not_called()

    def test_cli_build_is_append_only(self):
        with tempfile.TemporaryDirectory() as td:
            out = io.StringIO()
            argv = ["build", "--campaign", "c", "--root", td]
            with contextlib.redirect_stdout(out):
                self.assertEqual(rop.main(argv), 0)
                self.assertEqual(rop.main(argv), 0)
            self.assertEqual(out.getvalue().count("wrote "), 6)
            self.assertEqual(out.getvalue().count("unchanged "), 6)


if __name__ == "__main__":
    unittest.main()
