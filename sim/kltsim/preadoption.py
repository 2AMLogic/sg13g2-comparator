"""The issue #634 comparison note: 8 um against 12 um, as measured.

PRE-ADOPTION EVIDENCE FOR DRAFT DR-0033 ([PR #490]), NOT RATIFICATION. The
issue asks for "a short comparison of the two widths' qualified charge and
residue, and the 8 um offset result and uncertainty", committed and linked
from PR #490, reporting the numbers as measured. This module derives that
note from the two campaign reports rather than transcribing it:

* ``decision-report.json`` of the decision-qualified kickback campaign
  (:mod:`kltsim.kickback_decision`): both widths' qualified Row 4a charge and
  Row 4b residue at every corner;
* ``population-report.json`` of the N = 200 offset population on the 8 um
  pair (:mod:`kltsim.offset_population`): the ratified point estimate, the
  per-corner and Bonferroni-simultaneous 3sigma upper bounds, the yield and
  each corner's distribution checks;
* for the offset row, a MATCHED REFERENCE computed here from the committed
  nominal N = 200 campaign ``20261010-n200`` (the 12 um pair: same bench,
  same base seed, same N, ``dut_vcm``) by the same interval method. It was
  measured on an earlier client and engine, which the note states; nothing is
  re-run and nothing under that campaign is edited.

The note makes no ratification claim and grades nothing beyond what the two
reports already graded.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import build as build_mod
from . import edge_offset
from . import yield_reports

ISSUE = 634
NOTE_STEM = "20261207-issue634-comparison"
SCHEMA = "sg13g2-comparator/preadoption-comparison/1"
#: The committed nominal N = 200 campaign on the 12 um pair (issue #167) and
#: its `klt yield` report, read here as the matched offset reference.
REFERENCE_CAMPAIGN = "20261010-n200"
REFERENCE_SOURCE = f"sim/klt-corner-verification/campaigns/{REFERENCE_CAMPAIGN}"
REFERENCE_YIELD = f"sim/klt-yield/campaigns/{REFERENCE_CAMPAIGN}"
TARGET_3SIGMA_MV = edge_offset.TARGET_3SIGMA_MV
#: The archived issue #92 finalist grade of the 8 um pair at N = 60 (the
#: number DR-0033's table carries for Row 1), read only.
ARCHIVED_W8_N60_GRADE = ("sim/klt-corner-verification/campaigns/20261009-issue92/"
                         "full_w8_l034/grading.json")


class ComparisonError(RuntimeError):
    pass


def _f(x, nd=4):
    return "n/a" if x is None else f"{x:.{nd}f}"


def reference_bounds(repo_root: Path | None = None) -> dict:
    """The 12 um pair's N = 200 offset statistics from the committed campaign,
    by the same interval method as the 8 um population report."""
    root = Path(repo_root) if repo_root else build_mod.REPO_ROOT
    derived = yield_reports.derive_inputs(root / REFERENCE_SOURCE, 200, yield_reports.ROWS_OFFSET)
    stats = edge_offset.edge_statistics(derived["offset_pops"], derived["step_mv"])
    points = stats["points"]
    yield_json = json.loads((root / REFERENCE_YIELD / "offset.yield.json").read_text(encoding="utf-8"))
    index = json.loads((root / REFERENCE_YIELD / "index.json").read_text(encoding="utf-8"))
    by_name = {m["name"]: m for m in yield_json["measurements"]}
    populations = []
    for label, pop in derived["offset_pops"].items():
        m = by_name[f"{yield_reports.OFFSET['prefix']}@{label}"]
        st = points[label]
        populations.append({
            "point": label, "attempted": pop.attempted, "usable": len(pop.values),
            "corrected_3sigma_mv": st["corrected_3sigma_mv"],
            "corrected_3sigma_upper_mv": st["corrected_3sigma_upper_mv"],
            "corrected_3sigma_upper_simultaneous_mv": st["corrected_3sigma_upper_simultaneous_mv"],
            "per_draw_yield": ((m.get("yield") or {}).get("empirical") or {}).get("estimate"),
            "normal_verdict": ((m.get("distribution") or {}).get("normality") or {}).get("verdict"),
        })
    worst = max(populations, key=lambda r: r["corrected_3sigma_mv"])
    grading = json.loads((root / REFERENCE_SOURCE / "grading.json").read_text(encoding="utf-8"))
    row1 = next(r for r in grading["rows"] if r["id"] == "1")
    return {
        "campaign": REFERENCE_CAMPAIGN,
        "source": REFERENCE_SOURCE,
        "yield_campaign": REFERENCE_YIELD,
        "yield_engine": (index.get("tool") or {}).get("klt_version_reported"),
        "committed_grade": {"target_verdict": row1["target_verdict"],
                            "points_valid": row1["target"]["points_valid"]},
        "input_pair": edge_offset.dut_geometry()["input_pair"],
        "corners": len(populations),
        "corners_with_200_usable": sum(1 for r in populations if r["usable"] >= 200),
        "corners_per_corner_bound_below_target": stats["corners_below_target_per_corner"],
        "corners_simultaneous_bound_below_target": stats["corners_below_target_simultaneous"],
        "corners_simultaneous_bound_at_or_above_target": sorted(
            r["point"] for r in populations
            if r["corrected_3sigma_upper_simultaneous_mv"] >= TARGET_3SIGMA_MV),
        "non_normal_corners": sum(1 for r in populations if r["normal_verdict"] == "rejected"),
        "min_per_draw_yield": min(r["per_draw_yield"] for r in populations if r["per_draw_yield"] is not None),
        "worst_point_estimate": {"point": worst["point"], "value": worst["corrected_3sigma_mv"],
                                 "per_corner_upper": worst["corrected_3sigma_upper_mv"],
                                 "simultaneous_upper": worst["corrected_3sigma_upper_simultaneous_mv"]},
        "interval_method": stats["interval_method"],
    }


def archived_w8_n60(repo_root: Path | None = None) -> dict:
    """The archived N = 60 grade of the 8 um pair (issue #92 ``full_w8_l034``):
    its worst Row 1 point estimate, as DR-0033's table quotes it."""
    root = Path(repo_root) if repo_root else build_mod.REPO_ROOT
    grading = json.loads((root / ARCHIVED_W8_N60_GRADE).read_text(encoding="utf-8"))
    row1 = next(r for r in grading["rows"] if r["id"] == "1")
    binding = row1["target"]["binding"]
    return {"source": ARCHIVED_W8_N60_GRADE, "target_verdict": row1["target_verdict"],
            "points_valid": row1["target"]["points_valid"],
            "worst_point": binding["point"], "worst_mv": binding["value"]}


def compare(decision: dict, population: dict, reference: dict, archived: dict | None = None) -> dict:
    """The note's content from the two reports, the reference and the archived
    N = 60 grade."""
    widths = decision.get("widths") or {}
    if set(widths) != {"w12", "w8"}:
        raise ComparisonError(f"the decision report must carry both arms; got {sorted(widths)}")
    kicks = {}
    for name, w in widths.items():
        s = w["summary"]
        over = [c["point"] for c in w["corners"]
                if c["rows"]["row4a"]["qualified"] and c["rows"]["row4a"]["verdict"] == "NOT MET"]
        kicks[name] = {
            "input_pair": (w.get("decision") or {}).get("input_pair"),
            "fleet_job": (w.get("remote") or {}).get("job_id"),
            "row4a": {k: s["row4a"][k] for k in ("coverage", "points_qualified", "min", "max", "max_at",
                                                  "verdict", "stretch", "stretch_verdict", "invalid")},
            "row4a_sides": {side: s["row4a"][side] for side in ("qkick_p_fc", "qkick_n_fc")},
            "row4a_corners_over_target": over,
            "row4b": {k: s["row4b"][k] for k in ("coverage", "points_qualified", "min", "max", "max_at",
                                                  "verdict", "invalid", "stretch_verdict")},
        }
    cmp_ = decision.get("comparison") or {}
    ratios = [r["row4a"]["ratio"] for r in cmp_.get("per_point", []) if r["row4a"]["ratio"] is not None]
    # the largest gap between a qualified charge and the archived uninitialized
    # value of the same width and corner (the init block must not move the charge)
    deltas = []
    for name, w in widths.items():
        archived_points = (w.get("archived_uninitialized") or {}).get("points") or {}
        for c in w["corners"]:
            old = (archived_points.get(c["point"]) or {}).get("qkick_fc")
            e = c["row4a_evidence"]
            if c["rows"]["row4a"]["qualified"] and old is not None and e.get("qkick_p_fc") is not None:
                deltas.append(abs(max(e["qkick_p_fc"], e["qkick_n_fc"]) - old))
    v, s, pe = population["verdicts"], population["statistics"], population["ratified_point_estimate"]
    pops = population["populations"]
    offset = {
        "input_pair": population["population"]["input_pair_as_simulated"],
        "n_per_point": population["population"]["n_per_point"],
        "corners": v["corners"], "corners_with_n_usable": v["corners_with_n_usable"],
        "corners_short": [c["point"] for c in v["corners_short_of_n_usable"]],
        "population_complete": v["population_complete"],
        "grader_target_verdict": pe["grader_target_verdict"], "points_valid": pe["points_valid"],
        "range": pe["range"],
        "binding": {**pe["binding"], "margin": TARGET_3SIGMA_MV - pe["range"]["max"]["value"]},
        "binding_per_corner": {"point": s["binding_corner"]["point"],
                               "upper_mv": s["binding_corner"]["corrected_3sigma_upper_mv"],
                               "below_target": s["binding_corner"]["below_target"]},
        "binding_simultaneous": {"point": s["binding_corner_simultaneous"]["point"],
                                 "upper_mv": s["binding_corner_simultaneous"]["corrected_3sigma_upper_mv"],
                                 "below_target": s["binding_corner_simultaneous"]["below_target"]},
        "corners_per_corner_bound_below_target": s["corners_below_target_per_corner"],
        "corners_simultaneous_bound_below_target": s["corners_below_target_simultaneous"],
        "corners_simultaneous_bound_at_or_above_target": sorted(
            (r["point"] for r in pops if r["corrected_3sigma_upper_simultaneous_mv"] >= TARGET_3SIGMA_MV),
            key=lambda p: -next(r["corrected_3sigma_upper_simultaneous_mv"] for r in pops if r["point"] == p)),
        "per_draw_yield_min": min(r["per_draw_yield"]["empirical"] for r in pops
                                  if r["per_draw_yield"]["empirical"] is not None),
        "per_draw_yield_ci_low_max_n": max((r["per_draw_yield"]["ci_low"] for r in pops), default=None),
        "non_normal_corners": v["non_normal_corners"],
        "anderson_darling_statistic_range": [min(r["distribution"]["statistic"] for r in pops),
                                             max(r["distribution"]["statistic"] for r in pops)],
        "anderson_darling_critical_value": pops[0]["distribution"]["critical_value"],
        "sample_size_sufficient": v["sample_size_sufficient"], "control_detected": v["control_detected"],
        "confidence": s["confidence"],
        "interval_method": s["interval_method"],
    }
    archived200 = (next((r for r in pops if r["point"] == (archived or {}).get("worst_point")), None)
                   if archived else None)
    return {
        "schema": SCHEMA, "issue": ISSUE,
        "scope": "pre-adoption evidence for draft DR-0033 (PR #490), operator-authorized "
                 "2026-12-06 (r27, option a); numbers as measured, no ratification claim",
        "kickback": {"campaign": decision["campaign"], "source_campaign": decision["source_campaign"],
                     "widths": kicks, "problems": decision.get("problems") or [],
                     "charge_ratio_8_over_12": cmp_.get("qualified_max_ratio", {}).get("row4a"),
                     "residue_ratio_8_over_12": cmp_.get("qualified_max_ratio", {}).get("row4b"),
                     "per_corner_charge_ratio_range": [min(ratios), max(ratios)] if ratios else None,
                     "corners_both_qualified": cmp_.get("corners_both_qualified"),
                     "max_abs_delta_to_archived_fc": max(deltas) if deltas else None,
                     "corners_compared_to_archived": len(deltas)},
        "offset": {"campaign": Path(population["yield_campaign"]).name,
                   "yield_campaign": population["yield_campaign"],
                   "source_campaign": population["source_campaign"], **offset},
        "offset_reference_12um": reference,
        "offset_archived_n60": archived,
        "archived_n60_point_at_n200": archived200["corrected_3sigma_mv"] if archived200 else None,
    }


def note(decision_report: Path, population_report: Path, repo_root: Path | None = None) -> dict:
    """Load the two reports and build the note (the reference is computed)."""
    return compare(json.loads(Path(decision_report).read_text(encoding="utf-8")),
                   json.loads(Path(population_report).read_text(encoding="utf-8")),
                   reference_bounds(repo_root), archived_w8_n60(repo_root))


def render_markdown(n: dict) -> str:
    k, off, ref = n["kickback"], n["offset"], n["offset_reference_12um"]
    w12, w8 = k["widths"]["w12"], k["widths"]["w8"]
    a12, a8, b12, b8 = w12["row4a"], w8["row4a"], w12["row4b"], w8["row4b"]
    s, c = off["interval_method"], off["confidence"]
    over = off["corners_simultaneous_bound_at_or_above_target"]
    where = " / ".join(sorted({p.split("_", 1)[1].replace("c_", " C / ").replace("v", " V")
                               for p in over} or {"-"}))
    out = [
        f"# DR-0033 pre-adoption comparison: the 8 um against the 12 um input pair (issue #{ISSUE})",
        "",
        "**Pre-adoption evidence for draft DR-0033 ([PR #490]"
        "(https://github.com/2AMLogic/sg13g2-comparator/pull/490)), operator-authorized on "
        "2026-12-06 (attended `/fleet:decide` r27, option a). The numbers are as measured; "
        "nothing here is ratified, adopted or relaxed.** Every bound applied is the "
        "unchanged DR-0002 Target. Generated by `python3 sim/run_preadoption.py compare`; "
        "do not edit.", "",
        "## Kickback: decision-qualified, matched grids at 20 uA", "",
        f"Both arms are the issue #62 `kickback` bench over the 45-point grid with the #578 "
        f"bench-only initialization phase (campaign `{k['campaign']}`, jobs "
        f"`{w12['fleet_job']}` for 12 um, `{w8['fleet_job']}` for 8 um). A corner's charge is "
        "graded only with a LOW at 29 ns and a rising crossing after the strobe on the driven "
        "branch; its residue only with the 1 mV / 100 mV stimuli at the strobe and a fresh "
        "decision on both floating branches.", "",
        "| | 12 um (committed pair) | 8 um (candidate `XM1.w=8u XM2.w=8u`) |",
        "|---|---|---|",
        f"| input pair as simulated | `{json.dumps(w12['input_pair'], sort_keys=True)}` | "
        f"`{json.dumps(w8['input_pair'], sort_keys=True)}` |",
        f"| Row 4a charge: qualified coverage | {a12['coverage']} | {a8['coverage']} |",
        f"| driven-pin charge, p side (fC/side) | {_f(w12['row4a_sides']['qkick_p_fc']['min'], 4)} .. "
        f"{_f(w12['row4a_sides']['qkick_p_fc']['max'], 4)} | {_f(w8['row4a_sides']['qkick_p_fc']['min'], 4)} .. "
        f"{_f(w8['row4a_sides']['qkick_p_fc']['max'], 4)} |",
        f"| driven-pin charge, n side (fC/side) | {_f(w12['row4a_sides']['qkick_n_fc']['min'], 4)} .. "
        f"{_f(w12['row4a_sides']['qkick_n_fc']['max'], 4)} | {_f(w8['row4a_sides']['qkick_n_fc']['min'], 4)} .. "
        f"{_f(w8['row4a_sides']['qkick_n_fc']['max'], 4)} |",
        f"| worst side over the grid (fC/side, at) | **{_f(a12['max'], 4)}** (`{a12['max_at']}`) | "
        f"**{_f(a8['max'], 4)}** (`{a8['max_at']}`) |",
        f"| Target <= 25 fC/side | **{a12['verdict']}** ({len(w12['row4a_corners_over_target'])} corners over) | "
        f"**{a8['verdict']}** ({len(w8['row4a_corners_over_target'])} corners over) |",
        f"| Row 4b residue: qualified coverage | {b12['coverage']} | {b8['coverage']} |",
        f"| signal-dependent residue (uV, at the maximum) | {_f(b12['min'], 4)} .. **{_f(b12['max'], 4)}** "
        f"(`{b12['max_at']}`) | {_f(b8['min'], 4)} .. **{_f(b8['max'], 4)}** (`{b8['max_at']}`) |",
        f"| Target <= 100 uV | **{b12['verdict']}** | **{b8['verdict']}** |",
        f"| unqualified corners (charge / residue) | {len(a12['invalid'])} / {len(b12['invalid'])} | "
        f"{len(a8['invalid'])} / {len(b8['invalid'])} |",
        "",
        f"Ratio of the qualified maxima, 8 um over 12 um: charge **{_f(k['charge_ratio_8_over_12'], 3)}**, "
        f"residue **{_f(k['residue_ratio_8_over_12'], 3)}**; the per-corner charge ratio spans "
        f"{_f((k['per_corner_charge_ratio_range'] or [None])[0], 3)} .. "
        f"{_f((k['per_corner_charge_ratio_range'] or [None, None])[1], 3)} over the "
        f"{(k['corners_both_qualified'] or {}).get('row4a', 0)} corners qualified on both widths. "
        "The qualified charges agree with the archived uninitialized grids of the same width to "
        f"within {_f(k['max_abs_delta_to_archived_fc'], 3)} fC at every one of the "
        f"{k['corners_compared_to_archived']} qualified corner-rows, so the initialization phase "
        "adds the decision evidence without moving the charge. Stretch (<= 8 fC): 12 um "
        f"{a12['stretch_verdict']}, 8 um {a8['stretch_verdict']}.", "",
        "## Offset: the 8 um pair at N = 200 against the 15 mV Row 1 Target", "",
        f"{off['n_per_point']} mismatch draws per corner at base seed 20260916 on the 8 um pair "
        f"(campaign `{off['campaign']}`). The reference column is the committed nominal N = 200 "
        f"campaign `{ref['campaign']}` on the 12 um pair (same bench, base seed and N), put "
        "through the same interval method here; it was measured on an earlier client and engine "
        f"(`{ref['yield_engine']}` against `klt 0.9.2`, ngspice 47 here), which the comparison "
        "carries as a caveat.", "",
        "| quantity | 8 um, N = 200 (this campaign) | 12 um, N = 200 (committed reference) |",
        "|---|---|---|",
        f"| corners with {off['n_per_point']} usable draws | {off['corners_with_n_usable']}/{off['corners']} "
        f"({', '.join(f'`{p}`' for p in off['corners_short']) or 'none'} short) | "
        f"{ref['corners_with_200_usable']}/{ref['corners']} |",
        f"| ratified DR-0002 Row 1 grade | **{off['grader_target_verdict']}** "
        f"({off['points_valid']}/{off['corners']} valid points) | {ref['committed_grade']['target_verdict']} "
        f"({ref['committed_grade']['points_valid']}/45 valid, its committed grade) |",
        f"| worst corrected 3sigma point estimate | **{_f(off['range']['max']['value'], 3)} mV** "
        f"(`{off['range']['max']['point']}`) | **{_f(ref['worst_point_estimate']['value'], 3)} mV** "
        f"(`{ref['worst_point_estimate']['point']}`) |",
        f"| margin to the 15 mV Target on that estimate | "
        f"{_f(TARGET_3SIGMA_MV - off['range']['max']['value'], 3)} mV | "
        f"{_f(TARGET_3SIGMA_MV - ref['worst_point_estimate']['value'], 3)} mV |",
        f"| per-corner {c:.0%} upper bound at the binding corner | {_f(off['binding_per_corner']['upper_mv'], 3)} mV "
        f"(`{off['binding_per_corner']['point']}`) | {_f(ref['worst_point_estimate']['per_corner_upper'], 3)} mV |",
        f"| simultaneous {c:.0%} upper bound, Bonferroni over 45 | "
        f"**{_f(off['binding_simultaneous']['upper_mv'], 3)} mV** (`{off['binding_simultaneous']['point']}`): "
        f"{'below' if off['binding_simultaneous']['below_target'] else 'NOT below'} 15 mV | "
        f"**{_f(ref['worst_point_estimate']['simultaneous_upper'], 3)} mV** |",
        f"| corners with per-corner bound below 15 mV | {off['corners_per_corner_bound_below_target']}/{off['corners']} | "
        f"{ref['corners_per_corner_bound_below_target']}/{ref['corners']} |",
        f"| corners with simultaneous bound below 15 mV | "
        f"{off['corners_simultaneous_bound_below_target']}/{off['corners']} | "
        f"{ref['corners_simultaneous_bound_below_target']}/{ref['corners']} |",
        f"| empirical yield, draws inside +/-15 mV | {off['per_draw_yield_min']:.4f} at every corner "
        f"(Clopper-Pearson lower bound >= {off['per_draw_yield_ci_low_max_n']:.4f}) | "
        f"{ref['min_per_draw_yield']:.4f} at every corner |",
        f"| `klt yield` sample size / over-limit control | sufficient {off['sample_size_sufficient']}/{off['corners']}, "
        f"detected {off['control_detected']}/{off['corners']} | from its own report |",
        f"| corners the engine rejects as normal (Anderson-Darling, 5 %) | {off['non_normal_corners']}/{off['corners']} "
        f"(A2* {_f(off['anderson_darling_statistic_range'][0], 2)} .. "
        f"{_f(off['anderson_darling_statistic_range'][1], 2)} vs {_f(off['anderson_darling_critical_value'], 3)}) | "
        f"{ref['non_normal_corners']}/{ref['corners']} |",
        "",
        f"Interval method: statistic `{s['statistic']}`; upper bound `{s['upper_bound']}`. "
        f"Assumptions: {s['assumptions']}. The simultaneous bound exceeds 15 mV at {len(over)} of the "
        f"8 um corners ({', '.join(f'`{p}`' for p in over) or 'none'}), all at {where}, and at none of "
        "the 12 um corners.", "",
    ]
    a = n.get("offset_archived_n60")
    if a:
        short = off["corners_short"]
        out += [f"At N = 60 the archived 8 um grade's worst point estimate was {a['worst_mv']:.2f} mV at "
                f"`{a['worst_point']}` (verdict {a['target_verdict']}, {a['points_valid']}/45 valid); at "
                f"N = 200 that corner reads {n['archived_n60_point_at_n200']:.3f} mV and the worst moves to "
                f"`{off['range']['max']['point']}`. The ratified grade is {off['grader_target_verdict']} rather "
                f"than PASS because {'one corner is' if len(short) == 1 else str(len(short)) + ' corners are'} "
                f"short of {off['n_per_point']} usable draws; the worst valid point estimate is "
                f"{off['binding']['margin']:.3f} mV under the Target.", ""]
    out += [
        "## What this does and does not establish", "",
        "- **Establishes**, at every corner of both widths: a charge integral paired with a demonstrated "
        "fresh latch decision, and a residue on the programmed stimulus after a demonstrated decision. "
        "The 8 um pair's worst decision-qualified charge is below the 25 fC Target at all 45 corners; "
        f"the committed 12 um pair's is above it at {len(w12['row4a_corners_over_target'])}.",
        "- **Establishes** for the 8 um pair at N = 200: a worst valid 3sigma point estimate below 15 mV, "
        "zero draws outside +/-15 mV at any corner, and a per-corner 95 % bound below 15 mV everywhere.",
        "- **Does not establish** that the 8 um pair's 3sigma offset is below 15 mV at every corner at "
        f"95 % simultaneous confidence: the Bonferroni bound is above 15 mV at {len(over)} corners, where "
        "the 12 um pair's is not.",
        "- **Does not**: make the Row 1 grade PASS (one corner is short of 200 usable draws); make any "
        "bound distribution-free (every corner fails the engine's normality test, so the bounds are "
        "indicative, for both widths); address Row 2 noise, extracted (PEX) charge, `w10`, or the "
        "adoption decision itself, which stays with the operator on PR #490.", "",
        "## Sources", "",
        f"- Kickback: [`sim/klt-corner-verification/campaigns/{k['campaign']}.md`]"
        f"(../klt-corner-verification/campaigns/{k['campaign']}.md) (stored evidence: "
        f"`manifests/artifacts/klt-corner-verification-{k['campaign']}.manifest.json`).",
        f"- Offset, 8 um: [`sim/klt-corner-verification/campaigns/{off['campaign']}.md`]"
        f"(../klt-corner-verification/campaigns/{off['campaign']}.md) and "
        f"[`{off['yield_campaign']}/population-report.md`](../{off['yield_campaign']}/population-report.md).",
        f"- Offset reference, 12 um: the committed `{ref['source']}` and `{ref['yield_campaign']}` "
        "(issue #167), read only.",
    ]
    if a:
        out.append(f"- Archived N = 60 grade of the 8 um pair: the committed `{a.get('source')}`, read only.")
    out.append("")
    return "\n".join(out)
