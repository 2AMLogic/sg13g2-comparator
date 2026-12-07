"""The issue #634 comparison note. Stdlib only; the two campaign reports are
the synthetic ones of the kickback and offset tests, the 12 um N = 200
reference and the archived N = 60 grade are the committed campaigns (read
only, both inside the harness job's sparse cone).
"""

from __future__ import annotations

import contextlib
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
import run_preadoption as rpa  # noqa: E402
from kltsim import kickback_decision as kd  # noqa: E402
from kltsim import offset_population as op  # noqa: E402
from kltsim import preadoption as pa  # noqa: E402
from kltsim import yield_reports  # noqa: E402
from kltsim.tests import test_kickback_decision as tk  # noqa: E402
from kltsim.tests import test_offset_population as to  # noqa: E402


def reports(root: Path) -> tuple[dict, dict, Path]:
    """A decision report with one 12 um residue corner unqualified and one 8 um
    charge corner over the Target, and a population report with one short
    corner, built the way the two campaign tests build theirs."""
    campaign = tk.materialize(root, {
        "w12": tk.envelope("w12", [tk.corner(k) for k in tk.GRID]),
        "w8": tk.envelope("w8", [tk.corner(k, {"qkick_fc": 30.0, "qkick_p_fc": 30.0}
                                       if kd.point_label(k) == to.GRID_LABELS[40] else None)
                                 for k in tk.GRID]),
    })
    # one 12 um corner fails the residue stimulus
    env = tk.envelope("w12", [tk.corner(k, {"c_vd_strobe": 1.8e-3}
                                       if kd.point_label(k) == to.GRID_LABELS[5] else None)
                              for k in tk.GRID])
    raw = (json.dumps(env) + "\n").encode("utf-8")
    tk.staged_run.pair(campaign / "w12", kd.TAG)[0].write_bytes(raw)
    tk.staged_run.pair(campaign / "w12", kd.TAG)[1].write_text(json.dumps({
        "tag": kd.TAG, "width": "w12", "issue": kd.ISSUE, "klt_version": "klt 0.9.2",
        "request_sha256": tk.build_mod.sha256_file(campaign / "w12" / f"{kd.TAG}.request.json"),
        "envelope_sha256": tk.build_mod.sha256_bytes(raw), **kd.extra("w12")}), encoding="utf-8")
    with mock.patch.object(kd, "archived_context", lambda name: {
            "campaign": name, "problems": [],
            "points": {kd.point_label(k): {"qkick_fc": 20.0} for k in tk.GRID}}):
        decision = kd.report(campaign)
    pops = {label: to.population(label, sigma=3.3, seed=i) for i, label in enumerate(to.GRID_LABELS)}
    pops[to.GRID_LABELS[40]] = to.population(to.GRID_LABELS[40], sigma=4.8, seed=99)
    short = to.GRID_LABELS[7]
    pops[short] = yield_reports.Population(
        point=short, corner_id="c", measurement="vos_mv", unit="mV", expected_n=op.N,
        values=pops[short].values[:199], value_indices=list(range(199)), seeds=pops[short].seeds,
        excluded=[{"sample_index": 3, "category": "errored", "reason": "analysis_aborted"}])
    ydir = to.yield_dir(root, pops)
    with mock.patch.object(op.yield_reports, "derive_inputs",
                           return_value={"offset_pops": pops, "step_mv": 3.0}), \
            mock.patch.object(op, "grade_campaign",
                              return_value=to.grader_result(44, worst=to.GRID_LABELS[40], worst_value=14.4)):
        population = op.report(root / "c2", ydir)
    return decision, population, campaign


class Reference(unittest.TestCase):
    def test_reference_is_the_committed_12um_n200_campaign(self):
        ref = pa.reference_bounds()
        self.assertEqual((ref["campaign"], ref["corners"], ref["corners_with_200_usable"]),
                         ("20261010-n200", 45, 45))
        self.assertEqual(ref["input_pair"], {"XM1": {"w": "12u", "l": "0.34u"},
                                             "XM2": {"w": "12u", "l": "0.34u"}})
        worst = ref["worst_point_estimate"]
        self.assertEqual(worst["point"], "ff_125c_1.08v")
        self.assertAlmostEqual(worst["value"], 11.4109, places=3)
        self.assertAlmostEqual(worst["per_corner_upper"], 12.527, places=2)
        self.assertAlmostEqual(worst["simultaneous_upper"], 13.570, places=2)
        self.assertEqual(ref["corners_simultaneous_bound_at_or_above_target"], [])
        self.assertEqual((ref["corners_per_corner_bound_below_target"],
                          ref["corners_simultaneous_bound_below_target"]), (45, 45))
        self.assertEqual(ref["non_normal_corners"], 45)
        self.assertEqual(ref["committed_grade"], {"target_verdict": "PASS", "points_valid": 45})
        self.assertEqual(ref["min_per_draw_yield"], 1.0)

    def test_archived_n60_grade(self):
        a = pa.archived_w8_n60()
        self.assertEqual((a["worst_point"], a["target_verdict"], a["points_valid"]),
                         ("tt_125c_1.08v", "PASS", 45))
        self.assertAlmostEqual(a["worst_mv"], 13.9297, places=3)


class Compare(unittest.TestCase):
    def test_compare_and_render(self):
        with tempfile.TemporaryDirectory() as td:
            decision, population, _ = reports(Path(td))
            ref = {"campaign": "ref", "source": "s", "yield_campaign": "y", "yield_engine": "klt x",
                   "committed_grade": {"target_verdict": "PASS", "points_valid": 45},
                   "input_pair": {"XM1": {"w": "12u", "l": "0.34u"}}, "corners": 45,
                   "corners_with_200_usable": 45, "corners_per_corner_bound_below_target": 45,
                   "corners_simultaneous_bound_below_target": 45,
                   "corners_simultaneous_bound_at_or_above_target": [], "non_normal_corners": 45,
                   "min_per_draw_yield": 1.0,
                   "worst_point_estimate": {"point": "ff_125c_1.08v", "value": 11.411,
                                            "per_corner_upper": 12.527, "simultaneous_upper": 13.57},
                   "interval_method": {}}
            archived = {"worst_point": "tt_125c_1.08v", "worst_mv": 13.93, "target_verdict": "PASS",
                        "points_valid": 45}
            # Older decision reports used the CLI flag order as the ratio direction.
            decision["comparison"]["widths"] = ["w8", "w12"]
            decision["comparison"]["qualified_max_ratio"]["row4a"] = 20.0 / 30.0
            for point in decision["comparison"]["per_point"]:
                point["row4a"]["ratio"] = 1 / point["row4a"]["ratio"]
            population["populations"][0]["per_draw_yield"]["ci_low"] = 0.9654
            n = pa.compare(decision, population, ref, archived)
            k = n["kickback"]
            self.assertEqual(k["widths"]["w12"]["row4a"]["verdict"], "MET")
            self.assertEqual(k["widths"]["w8"]["row4a"]["verdict"], "NOT MET")
            self.assertEqual(k["widths"]["w8"]["row4a_corners_over_target"], [to.GRID_LABELS[40]])
            self.assertEqual(len(k["widths"]["w12"]["row4b"]["invalid"]), 1)
            self.assertAlmostEqual(k["charge_ratio_8_over_12"], 30.0 / 20.0)
            self.assertEqual(k["corners_compared_to_archived"], 90)
            self.assertAlmostEqual(k["max_abs_delta_to_archived_fc"], 10.0)  # the 30 fC corner
            o = n["offset"]
            self.assertEqual((o["corners_short"], o["grader_target_verdict"]), ([to.GRID_LABELS[7]], "INCOMPLETE"))
            self.assertEqual(o["range"]["max"]["point"], to.GRID_LABELS[40])
            self.assertEqual(o["corners_simultaneous_bound_at_or_above_target"],
                             [to.GRID_LABELS[40]])  # sigma 4.8 at N = 200 clears 15 mV simultaneously
            self.assertEqual(o["non_normal_corners"], 1)
            self.assertEqual(o["per_draw_yield_ci_low_min"], 0.9654)
            self.assertEqual(k["per_corner_charge_ratio_range"], [1.0, 1.5])
            self.assertAlmostEqual(n["archived_n60_point_at_n200"],
                                   next(r for r in population["populations"]
                                        if r["point"] == "tt_125c_1.08v")["corrected_3sigma_mv"])
            md = pa.render_markdown(n)
            for needle in ("issue #634", "nothing here is ratified", "**NOT MET** (1 corners over)",
                           "**MET** (0 corners over)", "10.000 fC",
                           "**INCOMPLETE** (44/45 valid points)", "PASS (45/45 valid, its committed grade)",
                           "13.93 mV at `tt_125c_1.08v`",
                           f"`{to.GRID_LABELS[40]}`", "read only"):
                self.assertIn(needle, md)
            self.assertIn("| Row 4b residue: qualified coverage | 44/45 | 45/45 |", md)
            self.assertIn("1/45 (A2*", md)
            self.assertIn("0.9654", md)
            for false_claim in ("below the 25 fC Target at all 45 corners", "at every corner of both widths",
                                "zero draws outside", "every corner fails", "without moving the charge"):
                self.assertNotIn(false_claim, md)
            with self.assertRaises(pa.ComparisonError):
                pa.compare({"widths": {"w12": decision["widths"]["w12"]}}, population, ref, archived)

    def test_cli_publishes_append_only(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            decision, population, _ = reports(root)
            (root / "d.json").write_text(json.dumps(decision), encoding="utf-8")
            (root / "p.json").write_text(json.dumps(population), encoding="utf-8")
            out = root / "note"
            argv = ["compare", "--kickback-report", str(root / "d.json"),
                    "--offset-report", str(root / "p.json"), "--report-dir", str(out)]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(rpa.main(argv), 0)
                self.assertEqual(rpa.main(argv), 0)  # identical rerun writes nothing
                self.assertEqual(rpa.main(argv + ["--check"]), 0)
            self.assertEqual(sorted(p.name for p in out.iterdir()),
                             [f"{pa.NOTE_STEM}.json", f"{pa.NOTE_STEM}.md"])
            saved = json.loads((out / f"{pa.NOTE_STEM}.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["schema"], pa.SCHEMA)
            self.assertEqual(saved["source_campaign_dir"],
                             "sim/klt-corner-verification/campaigns")
            links = re.findall(r"\[`[^`]+`\]\(([^)]+)\)", (out / f"{pa.NOTE_STEM}.md").read_text())
            self.assertEqual([(out / link).resolve() for link in links], [
                tk.build_mod.EXPERIMENT_DIR / "campaigns" / "c.md",
                tk.build_mod.EXPERIMENT_DIR / "campaigns" / "y.md",
                root / yield_reports.OUT_ROOT / "y" / "population-report.md",
            ])
            (out / f"{pa.NOTE_STEM}.md").write_text("edited\n", encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(rpa.main(argv), 1)  # never overwritten

    def test_clis_withhold_width_ratios_without_matching_environment(self):
        cases = [
            ("models_lib_sha256", "cd" * 32, "mismatch"),
            ("engine_version", "46", "mismatch"),
            ("engine", "other", "mismatch"),
            ("models_lib_sha256", "unknown", "invalid"),
            ("engine_version", None, "missing"),
        ]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            matched, population, _ = reports(root)
            offset = root / "offset.json"
            offset.write_text(json.dumps(population), encoding="utf-8")
            for i, (field, value, problem) in enumerate(cases):
                with self.subTest(field=field, value=value):
                    scratch = root / str(i)
                    corners = [tk.corner(key) for key in tk.GRID]
                    arms = {name: tk.envelope(name, corners) for name in kd.WIDTHS}
                    if value is None:
                        # Two absent values do not establish a match.
                        for envelope in arms.values():
                            del envelope["environment"][field]
                    else:
                        arms["w8"]["environment"][field] = value
                    campaign = tk.materialize(scratch, arms)
                    report = campaign / "decision-report.json"
                    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                        self.assertEqual(rkd.main(["report", "--campaign", campaign.name,
                                                   "--root", str(scratch)]), 1)
                    decision = json.loads(report.read_text())
                    md = report.with_suffix(".md").read_text()
                    self.assertIsNone(decision["comparison"])
                    self.assertTrue(any(field in p and problem in p for p in decision["problems"]))
                    for width in decision["widths"].values():
                        self.assertEqual(len(width["corners"]), 45)
                        for row in kd.ROWS:
                            self.assertEqual(width["summary"][row]["coverage"], "45/45")
                    for needle in (field, problem, "Per-corner Row 4a", "Per-corner Row 4b",
                                   "20 / 20", "9.5"):
                        self.assertIn(needle, md)
                    for claim in ("with the same cards and engine", "Width comparison", "ratio 8/12"):
                        self.assertNotIn(claim, md)

                    # Recheck the raw arm provenance even if a legacy report
                    # already published ratios and recorded no problems.
                    legacy = scratch / "legacy.json"
                    legacy.write_text(json.dumps({**decision, "comparison": matched["comparison"],
                                                  "problems": []}), encoding="utf-8")
                    for source in (report, legacy):
                        out = scratch / source.stem
                        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                            self.assertEqual(rpa.main(["compare", "--kickback-report", str(source),
                                                       "--offset-report", str(offset), "--report-dir", str(out)]), 1)
                        note = json.loads((out / f"{pa.NOTE_STEM}.json").read_text())["kickback"]
                        self.assertEqual(note["problems"], decision["problems"])
                        for key in ("charge_ratio_8_over_12", "residue_ratio_8_over_12",
                                    "per_corner_charge_ratio_range", "corners_both_qualified"):
                            self.assertIsNone(note[key])
                        md = (out / f"{pa.NOTE_STEM}.md").read_text()
                        self.assertIn("| Row 4a charge: qualified coverage | 45/45 | 45/45 |", md)
                        self.assertIn("| Row 4b residue: qualified coverage | 45/45 | 45/45 |", md)
                        self.assertIn(field, md)
                        self.assertIn(problem, md)
                        self.assertNotIn("matched grids", md)
                        self.assertNotIn("Ratio of the qualified maxima", md)


if __name__ == "__main__":
    unittest.main()
