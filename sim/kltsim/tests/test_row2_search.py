"""Issue #665 search driver: the planned inputs are bench overrides only."""

from __future__ import annotations

import contextlib
import fcntl
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import run_row2_search as rs  # noqa: E402

from kltsim import build as build_mod  # noqa: E402
from kltsim import grade as grade_mod  # noqa: E402
from kltsim import cli  # noqa: E402
from kltsim import sizesweep as sw  # noqa: E402
from kltsim.tests.test_grade import (  # noqa: E402
    kickback_envelope, noise_envelope, offset_envelope, regeneration_envelope,
)
from kltsim.tests.test_kickback_decision import corner as qualified_corner  # noqa: E402
from kltsim.tests.test_loadwidth import _tn_screen_envelope, _write_tn_screen_evidence  # noqa: E402

ROOT = Path("/nonexistent-row2-search")


class PlanTests(unittest.TestCase):
    def test_reference_matches_stored_mc_names_and_recomputes_paired_points(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            experiment = root / "sim" / "klt-corner-verification"
            camp = experiment / "campaigns" / "20261121-issue498"
            ref_dir = root / "scr_w10"
            (camp / "full_w10").mkdir(parents=True)
            shutil.copyfile(build_mod.EXPERIMENT_DIR / "rows.json", experiment / "rows.json")
            (camp / "full_w10" / "grading.json").write_text('{"rows": []}')
            plan = rs.lw.plan_scr_inputs(root, "w10", "10u")
            _write_tn_screen_evidence(ref_dir, plan)
            entries = []
            for tag in rs.NOISE_TAGS:
                part = ref_dir / f"{tag}.envelope.json"
                entries.append({
                    "name": f"sim/klt-corner-verification/campaigns/20261121-issue498-mc/scr_w10/{part.name}",
                    "sha256": build_mod.sha256_file(part),
                })
            manifest = root / rs.W10_MC_MANIFEST
            manifest.parent.mkdir(parents=True)
            manifest.write_text(json.dumps({"entries": entries}))
            study = {"candidates": [{"name": "w10", "row2": {
                "statistic": rs.lw.screen_row2(ref_dir)["statistic"]}}]}
            (camp / "loadwidth-final.json").write_text(json.dumps(study))
            dut = grade_mod.load_dut_reference()
            with mock.patch.object(rs, "W10_REF_DIR", ref_dir), \
                    mock.patch.object(build_mod, "REPO_ROOT", root), \
                    mock.patch.object(build_mod, "EXPERIMENT_DIR", experiment), \
                    mock.patch.object(sw, "screen", return_value=[{"metrics": {}, "geometry": {}}]), \
                    mock.patch.object(grade_mod, "load_dut_reference", return_value=dut):
                ref = rs.reference()
                self.assertEqual(len(ref["row2_per_point"]), 18)
                self.assertEqual(len(ref["row2_envelopes"]), 3)
                self.assertEqual(rs.paired_row2(ref, ref)["points"], 18)
                part.write_bytes(part.read_bytes() + b"\n")
                self.assertIsNone(rs.reference()["row2_per_point"])

    def test_w10_base_matches_the_measured_candidate(self):
        self.assertEqual(rs._candidate()["geometry"], rs.W10)
        self.assertEqual(rs.W10["XM1.w"], "8u")
        self.assertEqual(rs.W10["XM5.w"], "10u")

    def test_noise_parts_tile_the_screen_grid_once(self):
        files = rs.plan_noise(ROOT, "p10")
        seen = []
        for path, data in files:
            if not path.name.endswith(".request.json"):
                continue
            corners = json.loads(data)["corners"]
            seen += [sw._pt(p, v, t) for p in corners["process"]
                     for v in corners["supply_v"]["vsup"] for t in corners["temperature_c"]]
        self.assertEqual(sorted(seen), sorted(sw.EXPECTED_POINTS))

    def test_bodies_declare_the_override_and_leave_the_dut_file_alone(self):
        dut = build_mod.REPO_ROOT / "design" / "comparator.spice"
        before = dut.read_bytes()
        body = next(d for p, d in rs.plan_full(ROOT, "p10")
                    if p.name == "kickback.body.spice").decode()
        self.assertEqual(build_mod.extract_geometry(body), rs.CANDIDATES["p10"]["geometry"])
        self.assertEqual(dut.read_bytes(), before)

    def test_full_plan_covers_the_graded_grid_and_the_qualified_kickback(self):
        files = dict((p.name, d) for p, d in rs.plan_full(ROOT, "p10"))
        regen = json.loads(files["regeneration.request.json"])
        self.assertEqual(regen["corners"],
                         grade_mod._expected_request(rs.REGENERATION, "regeneration")["corners"])
        init = json.loads(files["kickback-init.request.json"])
        self.assertEqual(init["netlist"], "kickback-init.body.spice")
        self.assertIn("Sinit_", files["kickback-init.body.spice"].decode())


def save_pair(directory: Path, tag: str, env: dict, *, exit_code: int = 0) -> None:
    request = directory / f"{tag}.request.json"
    envelope, invocation = rs.staged_run.pair(directory, tag)
    raw = (json.dumps(env) + "\n").encode()
    envelope.write_bytes(raw)
    invocation.write_text(json.dumps({
        "tag": tag,
        "exit_code": exit_code,
        "request_sha256": build_mod.sha256_file(request),
        "envelope_sha256": build_mod.sha256_bytes(raw),
    }), encoding="utf-8")


def body_for(request: Path) -> str:
    body_name = json.loads(request.read_bytes())["netlist"]
    return (request.parent / body_name).read_text(encoding="utf-8")


def fast_envelope(request: Path, fixture) -> dict:
    env = fixture(body_for(request))
    env["corners"] = [c for c in env["corners"] if grade_mod._corner_key(c) in sw.EXPECTED_POINTS]
    env["corner_count"] = len(env["corners"])
    return env


class StagedTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "report.json"
        self.md = self.root / "report.md"
        self.scr = self.root / "scr_p9"
        self.full = self.root / "full_p9"

        # CI's sparse checkout omits the historical w10 campaign. These tests
        # exercise the staged campaign's grading with a synthetic reference.
        ref = {
            "campaign": "fixture",
            "metrics": {metric: {"available": True, "value": 1.0, "point": "tt_27c_1.20v"}
                        for metric, *_ in rs.SCREEN_METRIC_ROWS},
            "row2_screen": {"grid_mean": 1.01, "points_valid": 18, "points_expected": 18},
            "row2_per_point": None, "row2_envelopes": {},
            "full": {row: {"target_bound": "-", "target_verdict": grade_mod.PASS,
                           "stretch_verdict": grade_mod.PASS} for row in rs.FULL_ROWS},
        }
        archived_reference = mock.patch.object(rs, "reference", return_value=ref)
        archived_reference.start()
        self.addCleanup(archived_reference.stop)

    def run_report(self, expected_code=0):
        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            code = rs.main(["report", "--root", str(self.root), "--out", str(self.out),
                            "--out-md", str(self.md)])
        self.assertEqual(code, expected_code, stderr.getvalue())
        return json.loads(self.out.read_bytes())

    def stage_fast(self, candidate="p9"):
        plan = rs.plan_fast(self.root, candidate)
        build_mod.commit_inputs(plan)
        sub = plan[0][0].parent
        for tag, fixture in (("kickback", kickback_envelope), ("regeneration", regeneration_envelope)):
            request = sub / f"{tag}.request.json"
            save_pair(sub, tag, fast_envelope(request, fixture))
        return sub

    def stage_full_standard(self, standard_charge, *, noise_fixture=noise_envelope):
        plan = rs.plan_full(self.root, "p9")
        build_mod.commit_inputs(plan)
        fixtures = {
            "kickback": lambda body: kickback_envelope(body, q=lambda *_: standard_charge),
            "regeneration": regeneration_envelope,
            "offset_mc": offset_envelope,
            "transient_noise": noise_fixture,
        }
        # Construct one fixture per bench, then slice each simulation request
        # into its actual process section.
        for bench, fixture in fixtures.items():
            body = (self.full / f"{bench}.body.spice").read_text(encoding="utf-8")
            env = fixture(body)
            for path in sorted(self.full.glob(f"{bench}*.request.json")):
                if path.name.startswith("kickback-init"):
                    continue
                tag = path.name.removesuffix(".request.json")
                processes = set(json.loads(path.read_bytes())["corners"]["process"])
                corners = [c for c in env["corners"] if c["process"] in processes]
                part = dict(env, corners=corners, corner_count=len(corners))
                if "." in tag:
                    part["measurements"] = [
                        dict(m, monte_carlo={"by_corner": [
                            c for c in m["monte_carlo"]["by_corner"]
                            if c["corner_id"].split("/")[0] in processes]})
                        for m in env["measurements"]]
                save_pair(self.full, tag, part)

    def stage_qualified(self, charge=20, limit=45):
        body = body_for(self.full / "kickback-init.request.json")
        env = {"provenance": {"input": {"content_hash": "sha256:" + build_mod.sha256_bytes(body.encode())}},
               "environment": {"netlist_source": "schematic"},
               "corners": [qualified_corner(key, {"qkick_p_fc": charge, "qkick_fc": charge})
                           for key in rs.kd.expected_keys()[:limit]]}
        save_pair(self.full, rs.INIT_TAG, env)

    def test_continuation_splits_restored_parts_from_new_ones(self):
        self.stage_fast()
        manifest = self.root / "previous.manifest.json"
        no_manifest = mock.patch.object(rs, "PREVIOUS_MANIFEST", str(manifest))
        no_manifest.start()
        self.addCleanup(no_manifest.stop)
        self.assertIsNone(self.run_report()["continues"])
        self.assertNotIn("This campaign continues", self.md.read_text())
        archived = self.scr / "kickback.envelope.json"
        prefix = f"sim/klt-corner-verification/campaigns/{rs.PREVIOUS_CAMPAIGN}/"
        manifest.write_text(json.dumps({"entries": [
            {"name": prefix + "scr_p9/kickback.envelope.json",
             "sha256": build_mod.sha256_file(archived)}]}))
        split = self.run_report()["continues"]
        self.assertEqual(split["identical"], ["scr_p9/kickback.envelope.json"])
        self.assertEqual(sorted(split["differing"]), [
            "scr_p9/kickback.invocation.json", "scr_p9/regeneration.envelope.json",
            "scr_p9/regeneration.invocation.json"])
        text = self.md.read_text()
        self.assertIn(f"continues `{rs.PREVIOUS_CAMPAIGN}` (PR #677)", text)
        self.assertIn("Of the 4 envelope and invocation files in the accepted pairs, 1 match", text)
        self.assertIn("do not (the parts measured in this campaign)", text)
        self.assertEqual(split, json.loads(self.out.read_bytes())["continues"])

        # A rejected pair has no provenance, whether or not its digest is known.
        archived.write_text("{}")
        result = self.run_report()
        self.assertFalse(result["screen"][0]["metrics"]["qkick_worst"]["available"])
        self.assertEqual(result["continues"]["identical"], [])
        self.assertEqual(sorted(result["continues"]["differing"]), [
            "scr_p9/regeneration.envelope.json", "scr_p9/regeneration.invocation.json"])

    def test_full_grid_parts_are_in_the_environment_table(self):
        self.stage_full_standard(20)
        self.stage_qualified()
        path = self.full / "regeneration.envelope.json"
        env = json.loads(path.read_bytes())
        env["environment"]["engine_version"] = "99"
        save_pair(self.full, "regeneration", env)
        result = self.run_report()
        tags = {p.name.removesuffix(".envelope.json") for p in self.full.glob("*.envelope.json")}
        self.assertEqual(set(result["full"][0]["part_environment"]), tags)
        text = self.md.read_text(encoding="utf-8")
        for tag in tags:
            self.assertIn(f"| `full_p9` | {tag} |", text)
        self.assertIn("record client none recorded and ngspice 99.", text)

    def test_unfinished_settings_are_listed_as_still_open(self):
        self.stage_fast()
        self.run_report()
        self.assertIn("- `p9`: complete the 18-point screen.",
                      self.md.read_text(encoding="utf-8"))

    def test_open_settings_carry_their_screen_rank_beside_the_graded_finalist(self):
        def stage_screen(candidate):
            build_mod.commit_inputs(rs.plan_noise(self.root, candidate))
            sub = self.root / f"scr_{candidate}"
            for tag in rs.NOISE_TAGS:
                request = sub / f"{tag}.request.json"
                save_pair(sub, tag, _tn_screen_envelope(body_for(request), tag.split(".", 1)[1]))

        self.stage_fast()
        stage_screen("p9")
        self.stage_full_standard(20)
        self.stage_qualified(charge=26)
        self.stage_fast("p10")
        stage_screen("p10")
        result = self.run_report()
        self.assertEqual(result["selection"]["ranked"], ["p9", "p10"])
        self.assertEqual([e["name"] for e in result["outcome"]["fails"]], ["p9"])
        text = self.md.read_text(encoding="utf-8")
        self.assertIn("- `p10`: screen rank 2 of 2, ", text)
        self.assertIn("0.0 uV above the lowest graded finalist's screen mean; no 45-point grade.",
                      text)

    def test_breach_with_missing_timing_stays_visible_but_cannot_finalize(self):
        self.stage_full_standard(20)
        self.stage_qualified()
        body = body_for(self.full / "regeneration.request.json")
        env = regeneration_envelope(body, td50=lambda *_: 2.0)
        env["corners"][0]["measurements"] = [
            m for m in env["corners"][0]["measurements"] if m["name"] != "td_od50_ns"]
        save_pair(self.full, "regeneration", env)
        result = self.run_report()
        entry, = result["outcome"]["incomplete"]
        self.assertEqual(entry["failing_rows"], ["3a"])
        self.assertTrue(any(p.startswith("row 3a: 44/45 points valid") for p in entry["problems"]),
                        entry["problems"])
        self.assertIn("fails Rows 3a", self.md.read_text())
        self.assertFalse((self.full / "grading.json").exists())
        save_pair(self.full, "regeneration", regeneration_envelope(body, td50=lambda *_: 2.0))
        self.assertEqual(self.run_report()["outcome"]["fails"][0]["failing_rows"], ["3a"])
        self.assertTrue((self.full / "grading.json").exists())

    def test_power_coverage_required_without_a_power_target(self):
        self.stage_full_standard(20)
        self.stage_qualified()
        body = body_for(self.full / "regeneration.request.json")
        env = regeneration_envelope(body)
        for corner in env["corners"]:
            corner["measurements"] = [m for m in corner["measurements"] if m["name"] != "p_avg_uw"]
        save_pair(self.full, "regeneration", env)
        entry, = self.run_report()["outcome"]["incomplete"]
        problem, = [p for p in entry["problems"] if p.startswith("row 5b: 0/45 points valid")]
        self.assertIn("measurement p_avg_uw not reported", problem)
        self.assertFalse((self.full / "grading.md").exists())
        save_pair(self.full, "regeneration", regeneration_envelope(body))
        self.assertEqual(self.run_report()["outcome"]["meets"][0]["name"], "p9")

    def test_report_destination_errors_precede_publication(self):
        self.stage_fast()
        self.stage_full_standard(20)
        self.run_report()
        previous = self.out.read_bytes(), self.md.read_bytes()
        self.stage_qualified()
        bench_files = [
            self.scr / "kickback.request.json", self.scr / "kickback.body.spice",
            self.full / "kickback-init.envelope.json", self.full / "kickback-init.invocation.json",
            self.scr / "attempts.jsonl", self.full / "artifacts" / "regeneration" / "ngspice.log",
        ]
        bench_files[-2].write_bytes(b"attempt\n")
        bench_files[-1].parent.mkdir(parents=True)
        bench_files[-1].write_bytes(b"log\n")
        alias = self.root / "alias"
        alias.symlink_to(self.scr, target_is_directory=True)
        bench_files.append(alias / "regeneration.request.json")
        linked = self.root / "linked.json"
        os.link(bench_files[0], linked)
        bench_files.append(linked)
        original = {p: p.read_bytes() for p in bench_files}
        destinations = [(p, self.md) for p in bench_files] + [(self.out, p) for p in bench_files]
        for out, md in ((self.out, self.root / "missing" / "summary.md"),
                        (self.out, self.root / "." / "report.json"),
                        (self.full / "grading.json", self.md),
                        (self.out, self.full / "grading.md"), *destinations):
            with self.subTest(out=out, md=md), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(rs.main(["report", "--root", str(self.root),
                                          "--out", str(out), "--out-md", str(md)]), 1)
                self.assertEqual((self.out.read_bytes(), self.md.read_bytes()), previous)
                self.assertEqual({p: p.read_bytes() for p in bench_files}, original)
                self.assertFalse((self.full / "grading.json").exists())
                self.assertFalse((self.full / "grading.md").exists())
        self.assertEqual(self.run_report()["outcome"]["meets"][0]["name"], "p9")

    def test_second_replace_failure_restores_previous_report(self):
        self.stage_full_standard(20)
        self.run_report()
        previous = self.out.read_bytes(), self.md.read_bytes()
        self.stage_qualified()
        replace = os.replace

        def replace_except_summary(src, dst):
            if dst == self.md:
                raise OSError("cannot replace summary")
            replace(src, dst)

        with mock.patch.object(os, "replace", side_effect=replace_except_summary):
            self.run_report(expected_code=1)
        self.assertEqual((self.out.read_bytes(), self.md.read_bytes()), previous)
        self.assertFalse((self.full / "grading.json").exists())
        self.assertFalse((self.full / "grading.md").exists())
        self.assertEqual(self.run_report()["outcome"]["meets"][0]["name"], "p9")

    def test_grade_failure_rolls_back_only_new_files(self):
        self.stage_full_standard(20)
        self.run_report()
        previous = self.out.read_bytes(), self.md.read_bytes()
        self.stage_qualified()
        grade = self.full / "grading.json"
        summary = self.full / "grading.md"
        link = os.link

        def fail_second_grade(src, dst):
            if dst == summary:
                raise OSError("cannot publish grade")
            link(src, dst)

        with mock.patch.object(os, "link", side_effect=fail_second_grade):
            self.run_report(expected_code=1)
            self.assertFalse(grade.exists())
            self.assertFalse(summary.exists())
            self.assertEqual((self.out.read_bytes(), self.md.read_bytes()), previous)
            grading = rs.report(self.root)["full"][0]["grading"]
            grade.write_text(grade_mod.dumps_strict(grading, indent=2) + "\n")
            existing = grade.read_bytes()
            self.run_report(expected_code=1)
            self.assertEqual(grade.read_bytes(), existing)
            self.assertEqual((self.out.read_bytes(), self.md.read_bytes()), previous)
        self.assertEqual(self.run_report()["outcome"]["meets"][0]["name"], "p9")

    def test_overlapping_reports_serialize_read_and_publication(self):
        self.stage_full_standard(20)
        args = ["report", "--root", str(self.root), "--out", str(self.out), "--out-md", str(self.md)]
        installed, resume = Event(), Event()
        read, replace = rs.report, os.replace

        def assert_locked():
            fd = os.open(self.root, os.O_RDONLY)
            try:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(fd)

        def checked_read(root):
            assert_locked()
            return read(root)

        def pause_after_json(src, dst):
            replace(src, dst)
            if dst == self.out and not installed.is_set():
                installed.set()
                self.assertTrue(resume.wait(10))

        with mock.patch.object(rs, "report", side_effect=checked_read), \
                mock.patch.object(os, "replace", side_effect=pause_after_json), \
                ThreadPoolExecutor(2) as pool:
            first = pool.submit(rs.main, args)
            try:
                self.assertTrue(installed.wait(10))
                assert_locked()
                self.stage_qualified()
                second = pool.submit(rs.main, args)
            finally:
                resume.set()
            self.assertEqual(first.result(timeout=10), 0)
            self.assertEqual(second.result(timeout=10), 0)
        final = json.loads(self.out.read_bytes())
        self.assertEqual(final["outcome"]["meets"][0]["name"], "p9")
        self.assertEqual(self.md.read_text(), rs.render_markdown(final))
        self.assertEqual(json.loads((self.full / "grading.json").read_bytes()), final["full"][0]["grading"])

    def test_full_report_keeps_missing_qualified_corners_in_denominator(self):
        self.stage_full_standard(20)
        self.stage_qualified(limit=1)
        result = self.run_report()
        self.assertEqual(result["outcome"]["incomplete"][0]["qualified_row4a"],
                         "INCOMPLETE (1/45 qualified)")
        self.assertFalse(result["outcome"]["meets"])
        self.assertFalse((self.full / "grading.json").exists())
        self.assertIn("| `p9` | input pair 9 um | 45-point grade: INCOMPLETE |",
                      self.md.read_text(encoding="utf-8"))

    def test_unqualified_corners_list_their_reasons(self):
        self.stage_full_standard(20)
        keys = rs.kd.expected_keys()
        body = body_for(self.full / "kickback-init.request.json")
        env = {"provenance": {"input": {"content_hash": "sha256:" + build_mod.sha256_bytes(body.encode())}},
               "environment": {"netlist_source": "schematic"},
               "corners": [qualified_corner(key, {"qkick_p_fc": 20, "qkick_fc": 20})
                           for key in keys[:-1]]
                          + [qualified_corner(keys[-1], {"qkick_p_fc": None, "qkick_n_fc": None,
                                                        "qkick_fc": 20})]}
        save_pair(self.full, rs.INIT_TAG, env)
        result = self.run_report()
        self.assertEqual(result["outcome"]["incomplete"][0]["qualified_row4a"],
                         "INCOMPLETE (44/45 qualified)")
        self.assertIn("- row4a: 1 of 45 corners are not qualified: ", self.md.read_text())

    def test_measured_row2_failure_is_stated_when_no_grade_is_complete(self):
        self.stage_full_standard(20, noise_fixture=lambda body: noise_envelope(
            body, kplus=lambda *_: 50, kminus=lambda *_: 12))
        self.stage_qualified(limit=1)
        result = self.run_report()
        entry, = result["outcome"]["incomplete"]
        self.assertEqual(entry["failing_rows"], ["2"])
        self.assertFalse((self.full / "grading.json").exists())
        text = self.md.read_text(encoding="utf-8")
        self.assertIn("meets Row 2 and Row 4a together: each fails Row 2 with every grid "
                      "point valid.** No finalist's decision-qualified Row 4a is complete, "
                      "so no final grade is published", text)
        self.assertNotIn("No finalist has a complete 45-point grade", text)
        self.assertIn("| `p9` | input pair 9 um | 45-point grade: INCOMPLETE (fails Rows 2; "
                      "decision-qualified Row 4a INCOMPLETE (1/45 qualified)) |", text)
        self.assertIn(f"fails Rows 2 (Row 2 grid mean {entry['row2_grid_mean']:.6g} mV rms "
                      "against <= 1)", text)

    def test_qualified_miss_is_a_final_failure_with_standard_rows_passing(self):
        self.stage_full_standard(20)
        self.stage_qualified(charge=26)
        result = self.run_report()
        self.assertEqual(result["outcome"]["fails"][0]["failing_rows"], ["4a"])
        self.assertTrue((self.full / "grading.json").is_file())
        self.assertIn("No candidate graded on the 45-point grid", self.md.read_text())
        self.assertIn("| `p9` | input pair 9 um | 45-point grade: fails Rows 4a |",
                      self.md.read_text(encoding="utf-8"))

    def test_qualified_aggregate_disagreeing_with_either_pin_cannot_finalize(self):
        self.stage_full_standard(20)
        self.stage_qualified()
        path, _ = rs.staged_run.pair(self.full, rs.INIT_TAG)
        original = path.read_bytes()
        for pin in ("qkick_p_fc", "qkick_n_fc"):
            with self.subTest(pin=pin):
                env = json.loads(original)
                row = next(m for m in env["corners"][0]["measurements"] if m["name"] == pin)
                row.update(value=0.030, unit="pC")
                save_pair(self.full, rs.INIT_TAG, env)
                result = self.run_report()
                summary = result["full"][0]["qualified_kickback"]["summary"]["row4a"]
                self.assertEqual(summary["coverage"], "44/45")
                invalid, = summary["invalid"]
                self.assertEqual(invalid["failed"], [
                    "qkick_fc (20 fC) disagrees with the worst pin charge (30 fC)"])
                self.assertFalse(result["outcome"]["meets"])
                self.assertFalse((self.full / "grading.json").exists())
                self.assertFalse((self.full / "grading.md").exists())

    def test_full_grid_uses_its_measured_margin_without_screen_uncertainty(self):
        self.stage_full_standard(20, noise_fixture=lambda body: noise_envelope(
            body, kplus=lambda *_: 60, kminus=lambda *_: 7))
        self.stage_qualified()
        result = self.run_report()
        self.assertEqual(result["screen"], [])
        entry, = result["outcome"]["meets"]
        self.assertAlmostEqual(entry["row2_grid_mean"], 0.984833, places=6)
        self.assertAlmostEqual(entry["row2_margin_mv"], 0.015167, places=6)
        self.assertIsNone(entry["row2_grid_mean_se_mv"])
        text = self.md.read_text()
        self.assertIn("margin 0.015167 mV rms", text)
        self.assertIn("Full-grid Row 2 uncertainty was not measured.", text)
        self.assertNotIn("within the screen's stated uncertainty", text)

    def test_resuming_publishes_grade_once_and_conflict_preserves_previous_summary(self):
        self.stage_full_standard(30)
        draft = self.run_report()
        self.assertEqual(draft["outcome"]["incomplete"][0]["qualified_row4a"], "not run")
        self.assertFalse((self.full / "grading.md").exists())
        self.assertIn("No finalist has a complete 45-point grade", self.md.read_text())
        self.assertNotIn("No candidate graded on the 45-point grid", self.md.read_text())
        self.stage_qualified()
        final = self.run_report()
        self.assertEqual(final["outcome"]["meets"][0]["name"], "p9")
        grade_path = self.full / "grading.json"
        saved_grade = json.loads(grade_path.read_bytes())
        self.assertEqual(saved_grade, final["full"][0]["grading"])
        self.assertEqual(next(row["target_verdict"] for row in saved_grade["rows"] if row["id"] == "4a"),
                         grade_mod.FAIL)
        self.assertIn("| `p9` | input pair 9 um | 45-point grade: meets every gated Target |",
                      self.md.read_text(encoding="utf-8"))
        self.assertEqual(self.run_report(), final)
        before = self.out.read_bytes(), self.md.read_bytes()
        grade_path.write_text("older conflicting grade", encoding="utf-8")
        self.run_report(expected_code=1)
        self.assertEqual((self.out.read_bytes(), self.md.read_bytes()), before)
        self.assertEqual(grade_path.read_text(encoding="utf-8"), "older conflicting grade")

    def test_report_rejects_wrong_geometry_bias_and_unbound_initialization(self):
        other = self.stage_fast("p10_ib9")
        shutil.copytree(other, self.scr)
        self.full.mkdir()
        (self.full / "kickback-init.envelope.json").write_text(json.dumps({
            "corners": [qualified_corner(key) for key in rs.kd.expected_keys()],
        }), encoding="utf-8")
        result = self.run_report()
        screen = next(r for r in result["screen"] if r["name"] == "p9")
        self.assertFalse(screen["metrics"]["qkick_worst"]["available"])
        self.assertIn("staged inputs differ from candidate plan", str(screen["benches"]))
        self.assertNotIn("p9", result["selection"]["inside_fast_gates"])
        self.assertEqual(result["outcome"]["incomplete"][0]["qualified_row4a"],
                         "INCOMPLETE (0/45 qualified)")
        self.assertIn("staged inputs differ from candidate plan",
                      str(result["full"][0]["qualified_kickback"]["notes"]))

    def test_report_checks_request_envelope_and_invocation_after_matching_the_body(self):
        self.stage_fast()
        request = self.scr / "kickback.request.json"
        path = self.scr / "kickback.invocation.json"
        env_path = self.scr / "kickback.envelope.json"
        orig_request, orig_inv = request.read_bytes(), path.read_bytes()
        with self.subTest("wrong request"):
            request.write_bytes(orig_request + b" ")
            self.assertIn("staged inputs differ", str(self.run_report()["screen"][0]["benches"]))
            request.write_bytes(orig_request)
        with self.subTest("wrong body digest despite valid invocation hashes"):
            env = json.loads(env_path.read_bytes())
            env["provenance"]["input"]["content_hash"] = "sha256:" + "0" * 64
            save_pair(self.scr, "kickback", env)
            self.assertIn("simulated netlist differs", str(self.run_report()["screen"][0]["benches"]))
        with self.subTest("wrong envelope digest"):
            env["provenance"]["input"]["content_hash"] = (
                "sha256:" + build_mod.sha256_bytes(body_for(request).encode()))
            env["status"] = "fail"
            save_pair(self.scr, "kickback", env)
            path.write_bytes(orig_inv)
            self.assertIn("envelope_sha256 mismatch", str(self.run_report()["screen"][0]["benches"]))

    def test_noise_part_cannot_supply_other_processes(self):
        self.stage_fast()
        build_mod.commit_inputs(rs.plan_noise(self.root, "p9"))
        tag = "transient_noise.mos_tt"
        body = body_for(self.scr / f"{tag}.request.json")
        env = _tn_screen_envelope(body, "mos_tt")
        save_pair(self.scr, tag, env)
        result = self.run_report()
        self.assertEqual(result["screen"][0]["row2_screen"]["points_valid"], 6)
        self.assertIn("Row 2 screen 6/18 measured", self.md.read_text())
        self.assertNotIn("Row 2 screen not measured", self.md.read_text())
        for section in ("mos_ff", "mos_ss"):
            extra = _tn_screen_envelope(body, section)
            env["corners"].extend(extra["corners"])
            for measurement, other in zip(env["measurements"], extra["measurements"]):
                measurement["monte_carlo"]["by_corner"].extend(other["monte_carlo"]["by_corner"])
        env["corner_count"] = len(env["corners"])
        save_pair(self.scr, tag, env)
        result = self.run_report()
        self.assertIn("outside requested grid", str(result["screen"][0]["row2_problems"]))
        self.assertIsNone(result["selection"]["best"])

    def test_offset_part_cannot_supply_missing_sections_or_plain_mos(self):
        self.stage_full_standard(20)
        self.stage_qualified()
        tag = "offset_mc.mos_tt_mismatch"
        for path in self.full.glob("offset_mc.*.envelope.json"):
            if path.name == f"{tag}.envelope.json":
                continue
            path.unlink()
            path.with_name(path.name.replace(".envelope.", ".invocation.")).unlink()
        result = self.run_report()
        problem, = [p for p in result["outcome"]["incomplete"][0]["problems"]
                    if p.startswith("row 1: 9/45 points valid")]
        self.assertIn("no Monte-Carlo population for this grid point", problem)
        self.assertIn("and 33 more", problem)
        self.assertFalse((self.full / "grading.json").exists())

        env = offset_envelope(body_for(self.full / f"{tag}.request.json"))
        save_pair(self.full, tag, env)
        result = self.run_report()
        self.assertIn("outside requested grid", str(result["full"][0]["problems"]))
        self.assertFalse(result["outcome"]["meets"])
        self.assertFalse((self.full / "grading.json").exists())

        self.stage_full_standard(20)
        for path in self.full.glob("offset_mc.*.envelope.json"):
            part = json.loads(path.read_bytes())
            for corner in part["corners"]:
                corner["process"] = corner["process"].removesuffix("_mismatch")
            save_pair(self.full, path.name.removesuffix(".envelope.json"), part)
        result = self.run_report()
        self.assertEqual(len(result["full"][0]["problems"]), 5)
        self.assertFalse(result["outcome"]["meets"])
        self.assertFalse((self.full / "grading.md").exists())

    def test_offset_summaries_cannot_move_between_parts(self):
        self.stage_full_standard(20)
        self.stage_qualified()
        tag = "offset_mc.mos_tt_mismatch"
        env = json.loads((self.full / f"{tag}.envelope.json").read_bytes())
        summaries = env["measurements"][0]["monte_carlo"]["by_corner"]
        summaries.append(dict(summaries[0], corner_id="mos_ff_mismatch/1.080V/-40C"))
        save_pair(self.full, tag, env)
        result = self.run_report()
        self.assertIn("summary outside returned grid", str(result["full"][0]["problems"]))
        self.assertFalse((self.full / "grading.json").exists())

        summaries.pop()
        for corner in env["corners"]:
            corner["corner_id"] = corner["corner_id"].replace("mos_tt", "mos_ff")
        for entry in summaries:
            entry["corner_id"] = entry["corner_id"].replace("mos_tt", "mos_ff")
        save_pair(self.full, tag, env)
        result = self.run_report()
        self.assertIn("does not identify", str(result["full"][0]["problems"]))
        self.assertFalse((self.full / "grading.json").exists())

    def test_fast_rails_must_be_present_and_swept_together(self):
        self.stage_fast()
        path = self.scr / "regeneration.envelope.json"
        original = path.read_bytes()
        for vsupa in (None, 1.32):
            with self.subTest(vsupa=vsupa):
                env = json.loads(original)
                rails = env["corners"][0]["supply_v"]
                if vsupa is None:
                    del rails["vsupa"]
                else:
                    self.assertEqual(rails["vsup"], 1.08)
                    rails["vsupa"] = vsupa
                save_pair(self.scr, "regeneration", env)
                result = self.run_report()
                self.assertFalse(result["screen"][0]["metrics"]["td50_worst"]["available"])
                self.assertNotIn("p9", result["selection"]["inside_fast_gates"])

    def test_initialization_rejects_extra_temperature_even_with_all_expected_points(self):
        self.stage_full_standard(20)
        self.stage_qualified()
        env = json.loads((self.full / "kickback-init.envelope.json").read_bytes())
        env["corners"].append(qualified_corner(("tt", 1.08, 25)))
        save_pair(self.full, rs.INIT_TAG, env)
        result = self.run_report()
        self.assertIn("outside requested grid", str(result["full"][0]["qualified_kickback"]["notes"]))
        self.assertFalse(result["outcome"]["meets"])
        self.assertFalse((self.full / "grading.json").exists())

    def test_noise_summaries_must_belong_to_samples_in_the_same_part(self):
        build_mod.commit_inputs(rs.plan_noise(self.root, "p9"))
        tag = "transient_noise.mos_tt"
        body = body_for(self.scr / f"{tag}.request.json")
        env = _tn_screen_envelope(body, "mos_tt")
        env["measurements"][0]["monte_carlo"]["by_corner"][0]["corner_id"] = "mos_ff/1.080V/-40C"
        save_pair(self.scr, tag, env)
        result = self.run_report()
        self.assertIn("summary outside returned grid", str(result["screen"][0]["row2_problems"]))
        self.assertIsNone(result["screen"][0]["row2_screen"])

    def test_extracted_noise_cannot_enter_screen_ranking(self):
        self.stage_fast()
        build_mod.commit_inputs(rs.plan_noise(self.root, "p9"))
        for tag in rs.NOISE_TAGS:
            body = body_for(self.scr / f"{tag}.request.json")
            env = _tn_screen_envelope(body, tag.split(".")[1])
            env["environment"]["netlist_source"] = "extracted"
            save_pair(self.scr, tag, env)
        result = self.run_report()
        self.assertEqual(len(result["screen"][0]["row2_problems"]), 3)
        self.assertIn("netlist_source", str(result["screen"][0]["row2_problems"]))
        self.assertIsNone(result["selection"]["best"])

    def test_row2_screen_renders_complete_and_partial_coverage_with_optional_pairing(self):
        plan = rs.plan_noise(self.root, "p9")
        build_mod.commit_inputs(plan)
        for tag in rs.NOISE_TAGS:
            request = self.scr / f"{tag}.request.json"
            env = _tn_screen_envelope(body_for(request), tag.split(".", 1)[1])
            save_pair(self.scr, tag, env)
        result = self.run_report()
        stat = result["screen"][0]["row2_screen"]
        self.assertEqual(stat["points_valid"], 18)
        self.assertIsNone(result["screen"][0]["row2_paired_vs_w10"])
        self.assertIn("- `p9`:", self.md.read_text(encoding="utf-8"))
        self.assertIn("18-point mean", self.md.read_text(encoding="utf-8"))
        self.assertNotIn("no Row 2 screen part ran", self.md.read_text(encoding="utf-8"))

        tag = "transient_noise.mos_tt"
        request = self.scr / f"{tag}.request.json"
        env = _tn_screen_envelope(body_for(request), "mos_tt", drop={("tt", 1.08, -40)})
        save_pair(self.scr, tag, env)
        reference = result["reference"]
        reference["row2_per_point"] = [
            {"point": grade_mod.key_label(key), "sigma": 0.92} for key in sw.EXPECTED_POINTS]
        with mock.patch.object(rs, "reference", return_value=reference):
            result = self.run_report()
        self.assertEqual(result["screen"][0]["row2_screen"]["points_valid"], 17)
        self.assertIn("| `p9` | 17/18 |", self.md.read_text(encoding="utf-8"))
        self.assertIn("`p9`: 17 of 18 points valid", self.md.read_text(encoding="utf-8"))

    def test_plan_cost_counts_synchronized_supply_voltage_steps_once(self):
        plan = dict(rs.plan_fast(self.root, "p9") + rs.plan_noise(self.root, "p9"))
        build_mod.commit_inputs(list(plan.items()))
        costs = {path.name: rs.request_units(json.loads(data)) for path, data in plan.items()
                 if path.name.endswith(".request.json")}
        self.assertEqual(costs["kickback.request.json"], 18)
        self.assertEqual(costs["regeneration.request.json"], 18)
        self.assertEqual(costs["transient_noise.mos_tt.request.json"], 480)
        self.assertEqual(self.run_report()["units_submitted"], 1476)

    def test_submission_retries_capacity_and_always_supplies_the_batch_wait(self):
        plan = {path: data for path, data in rs.plan_fast(self.root, "p9")
                if path.name.startswith("kickback.")}
        build_mod.commit_inputs(list(plan.items()))
        request = self.scr / "kickback.request.json"
        raw = json.dumps(fast_envelope(request, kickback_envelope))
        runs = []

        def run(cmd, **_kw):
            if cmd[1] == "--version":
                return subprocess.CompletedProcess(cmd, 0, "klt stub\n", "")
            runs.append(cmd)
            if len(runs) == 1:
                return subprocess.CompletedProcess(cmd, 1, "", "batch_no_capacity")
            return subprocess.CompletedProcess(cmd, 0, raw, "")

        with mock.patch.dict("os.environ"), mock.patch.object(cli.subprocess, "run", side_effect=run), \
                mock.patch.object(rs.staged_run.time, "sleep"):
            os.environ.pop("KLT_SIM_BACKEND", None)
            self.assertEqual(rs.submit(plan, 1), 0)
            self.assertEqual(rs.submit(plan, 1), 0)
            (_env, inv) = rs.staged_run.pair(self.scr, "kickback")
            inv.unlink()
            self.assertEqual(rs.submit(plan, 1), 1)
        self.assertEqual(len(runs), 2)
        for cmd in runs:
            self.assertEqual(cmd[-4:], ["--backend", "batch", "--wait-for-capacity", "600"])

    def test_cli_recovers_only_the_named_interrupted_job_and_preserves_its_pair(self):
        self.stage_fast()
        tag = "kickback"
        paths = rs.staged_run.pair(self.scr, tag)
        recovered = paths[0].read_text()
        interrupted = json.loads(recovered)
        interrupted["environment"]["remote"] = {"job_id": "interrupted-job"}
        for corner in interrupted["corners"]:
            corner.update(status="error", measurements=[],
                          diagnostics=[{"code": rs.staged_run.INTERRUPTED}])
        save_pair(self.scr, tag, interrupted, exit_code=4)
        original = [p.read_bytes() for p in paths]
        archive = rs.staged_run.pair(self.scr, tag, ".interrupted-interrupted-job")
        runs = []

        def run(cmd, **_kw):
            if cmd[1] == "--version":
                return subprocess.CompletedProcess(cmd, 0, "klt stub\n", "")
            runs.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, recovered, "")

        args = ["fast", "--root", str(self.root), "--candidate", "p9"]
        with mock.patch.object(cli.subprocess, "run", side_effect=run), \
                contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(rs.main(args), 1)
            self.assertIn("--candidate p9 --part kickback --resume-job 'interrupted-job'",
                          stderr.getvalue())
            self.assertEqual(rs.main(args + ["--part", tag, "--resume-job", "wrong-job"]), 1)
            self.assertEqual(runs, [])
            self.assertEqual([p.read_bytes() for p in paths], original)
            self.assertFalse(any(p.exists() for p in archive))
            self.assertEqual(rs.main(args + ["--part", tag, "--resume-job", "interrupted-job"]), 0)
            self.assertEqual(rs.main(args), 0)
        launch, = runs
        self.assertTrue(launch[2].endswith("/scr_p9/kickback.request.json"))
        self.assertEqual(launch[-5:], ["--backend", "batch", "--resume", "--wait-for-capacity", "600"])
        self.assertEqual([p.read_bytes() for p in archive], original)
        self.assertEqual(json.loads(paths[1].read_bytes())["resumed_from_job"], "interrupted-job")
        attempt, = (self.scr / "attempts.jsonl").read_text().splitlines()
        self.assertEqual(json.loads(attempt)["resumed_from_job"], "interrupted-job")
        self.assertEqual(self.run_report()["screen"][0]["metrics"]["qkick_worst"]["valid"], 18)

    def test_overlapping_submissions_launch_only_once(self):
        plan = {path: data for path, data in rs.plan_fast(self.root, "p9")
                if path.name.startswith("kickback.")}
        build_mod.commit_inputs(list(plan.items()))
        raw = json.dumps(fast_envelope(self.scr / "kickback.request.json", kickback_envelope))
        running, finish = Event(), Event()
        launches = []

        def run(cmd, **_kw):
            if cmd[1] == "--version":
                return subprocess.CompletedProcess(cmd, 0, "klt stub\n", "")
            launches.append(cmd)
            running.set()
            if not finish.wait(10):
                raise TimeoutError("mock fleet was not released")
            return subprocess.CompletedProcess(cmd, 0, raw, "")

        with mock.patch.object(cli.subprocess, "run", side_effect=run), ThreadPoolExecutor(1) as pool:
            first = pool.submit(rs.submit, plan, 1)
            try:
                self.assertTrue(running.wait(10))
                self.assertEqual(rs.submit(plan, 1), 1)
            finally:
                finish.set()
            self.assertEqual(first.result(timeout=10), 0)
            self.assertEqual(rs.submit(plan, 1), 0)
        self.assertEqual(len(launches), 1)


if __name__ == "__main__":
    unittest.main()
