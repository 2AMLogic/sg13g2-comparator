#!/usr/bin/env python3
"""Read DR-0002 Rows 1 and 2 as grid results on the extracted netlist (issue #61).

usage: make_mc_grid.py <rollup.json> <out_stem>
       make_mc_grid.py --check <rollup.json> <out_stem>

<rollup.json> is a committed per-point roll-up (make_mc_rollup.py). For every PVT point it names
the record this statement reads, so the choice of record stays the roll-up's. Writes <out_stem>.json
and <out_stem>.md (new files only; refuses to overwrite). --check regenerates in memory and compares
with the committed pair. Nothing is simulated and nothing ran locally.

Row 1 (offset sigma), per leg and point, at exactly the ratified N = 60: DR-0002's own per-point
statistic, 3 x population sigma net of the 3 mV staircase's quantization variance
(sim/kltsim/grade.py three_sigma_dr_basis, the schematic bench's vos_3sig_mv). The row is met only
if the worst point meets it. Reported beside it and not part of the row: each leg's sample mean and
the paired shift, extracted minus schematic, over the same samples.

Row 2 (input-referred noise), per leg and point: the DR-designated statistic, the two-rung
probit-slope sigma 2*od_x / (PhiInv(p+) - PhiInv(p-)) over the record's distinct trials
(grade.py probit_slope_sigma), summarised by the grid-wide mean. The grader's validity rules apply
(grade.py mc_probit_noise): a point is valid only with exactly N = 80 trials compared, no repeated
trial on that leg, the zero-overdrive hit fraction inside the injection guard on that leg, and no
saturated or inverted rung pair. The mean is graded only when every grid point is valid; else the
row is "not established" and the partial mean is reported, never graded. A second, lenient reading
counts every point that merely has a value and grades nothing. The three-rung least-squares fit the
roll-up tabulates is not the designated statistic; it is restated, labelled.

Verdict words follow make_delta_table.py: a bound that applies at every point is met at every point,
NOT MET at the points that exceed it, or not established when a valid value is missing and nothing
exceeds (a violation is NOT MET whatever else is missing, as grade.py grade_values keeps them apart).

The bounds are quoted from spec/decision-records/0002 and never changed: Row 1 Target 3 sigma
<= 15 mV, Stretch <= 8 mV; Row 2 Target <= 1.0 mV rms, Stretch <= 0.6 mV.
"""
import json
import math
import statistics
import sys
from pathlib import Path
from statistics import NormalDist

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True  # --check must leave the tree untouched
sys.path.insert(0, str(HERE))  # also under `python3 -I`
from make_mc_rollup import _vos_pairs  # noqa: E402

GRID_POINTS = 45
# DR-0002 Rows 1 and 2, restated in sim/klt-corner-verification/rows.json (tests/test_mc_grid.py cross-checks).
OFFSET = {"target_mv": 15.0, "stretch_mv": 8.0, "n": 60, "step_mv": 3.0}
NOISE = {"target_mv": 1.0, "stretch_mv": 0.6, "n": 80, "od_x_mv": 1.0, "zero_guard": (0.1, 0.9)}
BOUNDS = {"row1_target_3sigma_mv": 15.0, "row1_stretch_3sigma_mv": 8.0,
          "row2_target_mv_rms": 1.0, "row2_stretch_mv_rms": 0.6, "source": "spec/decision-records/0002"}
LEGS = ("schematic", "extracted")
MET = "met at every PVT grid point"


def three_sigma(n, s, step):
    """DR-0002 Row 1's per-point statistic: 3 x population sigma net of the staircase quantization."""
    return 3.0 * math.sqrt(max(s * s * (n - 1) / n - step * step / 12.0, 0.0))


def bound_verdict(values, limit, unit="mV"):
    """A bound that applies at every grid point; `values` is [(point, value)] over the valid points."""
    over = [p for p, v in values if v > limit]
    top = max(values, key=lambda x: x[1])
    if over:
        return (f"NOT MET at {len(over)} of {len(values)} valid points (worst {top[1]:.3f} {unit} at "
                f"{top[0]}; limit {limit:g} {unit})")
    if len(values) < GRID_POINTS:
        return (f"not established: no violation at the {len(values)} valid points of {GRID_POINTS} "
                f"(worst {top[1]:.3f} {unit} at {top[0]}; limit {limit:g} {unit})")
    return f"{MET} (worst {top[1]:.3f} {unit} at {top[0]}, within {limit:g} {unit})"


def mean_verdict(values, limit):
    """A bound on the grid-wide mean: graded only when every grid point has a valid value."""
    mean = statistics.mean(v for _, v in values)
    if len(values) < GRID_POINTS:
        return (f"not established: {len(values)} of {GRID_POINTS} points valid; partial mean "
                f"{mean:.3f} mV over them, not graded (limit {limit:g} mV)")
    return (f"grid-wide mean {mean:.3f} mV: NOT MET, exceeds {limit:g} mV" if mean > limit else
            f"grid-wide mean {mean:.3f} mV: within {limit:g} mV")


def client_class(d):
    v = d.get("klt_version")
    if v is None:
        return "not recorded"
    if (d.get("provenance") or {}).get("client", {}).get("released_client"):
        return f"released {v}"
    return f"development {v.split('+')[0]}" if "dev" in v else v


def offset_point(point, path):
    d = json.loads(path.read_text())
    both = [(s, e) for s, e in _vos_pairs(d).values() if s is not None and e is not None]
    n_req = d.get("n", OFFSET["n"])
    e = {"file": path.name, "point": point, "n_requested": n_req, "n_compared": len(both),
         "client": client_class(d), "seed": d.get("seed"),
         "seed_scope": (d.get("provenance") or {}).get("monte_carlo_seeding", {}).get("seed_scope", "not recorded")}
    if len(both) != n_req or len(both) < 2:
        e["problem"] = f"sampling basis is not N = {n_req}: {len(both)} samples with a value on both sides"
        return e
    for leg, i in (("schematic", 0), ("extracted", 1)):
        v = [p[i] for p in both]
        e[f"three_sigma_{leg}_mv"] = round(three_sigma(len(v), statistics.stdev(v), OFFSET["step_mv"]), 4)
        e[f"mean_{leg}_mv"] = round(statistics.mean(v), 4)
    diffs = [x - s for s, x in both]
    e["paired_shift_mv"] = round(statistics.mean(diffs), 4)
    e["paired_se_mv"] = round(statistics.stdev(diffs) / math.sqrt(len(diffs)), 4)
    return e


def two_rung(counts):
    """DR-0002 Row 2's per-point sigma from the two outer rungs, or None and (tag, reason) why not."""
    plus, minus = counts["d_plus"], counts["d_minus"]
    if not plus["n"] or not minus["n"]:
        return None, ("-", "no trials compared")
    p_plus, p_minus = plus["high"] / plus["n"], minus["high"] / minus["n"]
    for tag, name, p in (("S+", "d_plus", p_plus), ("S-", "d_minus", p_minus)):
        if p in (0.0, 1.0):
            return None, (tag, f"saturated {name}: {counts[name]['high']} of {counts[name]['n']} HIGH")
    if p_plus <= p_minus:
        return None, ("O", f"rungs not ordered (p+ {p_plus:.4f} <= p- {p_minus:.4f}): no positive slope")
    return 2.0 * NOISE["od_x_mv"] / (NormalDist().inv_cdf(p_plus) - NormalDist().inv_cdf(p_minus)), None


def noise_point(point, path):
    d = json.loads(path.read_text())
    counts = d.get("counts_distinct") or d["counts"]
    trials = d.get("trials") or {}
    n_cmp = d.get("n_compared")
    e = {"file": path.name, "point": point, "n_requested": d["n"], "n_compared": n_cmp}
    shared = []
    if n_cmp != NOISE["n"]:
        er = {leg: len(d.get(f"errored_{leg}_samples") or ()) for leg in LEGS}
        shared.append(("N", f"sampling basis is not N = {NOISE['n']}: {n_cmp} trials compared "
                           f"(errored: schematic {er['schematic']}, extracted {er['extracted']})"))
    for leg in LEGS:
        dis = (trials.get(leg) or {}).get("distinct")
        e[f"n_distinct_{leg}"] = dis
        value, why = two_rung(counts[leg])
        p_zero = counts[leg]["d_zero"]["high"] / counts[leg]["d_zero"]["n"]
        e[f"two_rung_{leg}_mv"] = None if value is None else round(value, 4)
        e[f"three_rung_{leg}_mv"] = round(d["fit"][leg]["sigma_mv"], 4)
        e[f"three_rung_{leg}_theta_mv"] = round(d["fit"][leg]["theta_mv"], 4)
        e[f"three_rung_{leg}_slope_resolved"] = d["fit"][leg]["slope_resolved"]
        e[f"p_zero_{leg}"] = round(p_zero, 4)
        reasons = list(shared)
        if dis is not None and dis < n_cmp:
            reasons.append(("R", f"{n_cmp - dis} trial(s) repeat another trial's outcome on the {leg} side"))
        if why:
            reasons.append(why)
        lo, hi = NOISE["zero_guard"]
        if not lo <= p_zero <= hi:
            reasons.append(("Z", f"zero-overdrive hit fraction {p_zero:.4f} outside [{lo:g}, {hi:g}]: "
                                  "noise not demonstrably injected"))
        e[f"invalid_{leg}"] = [text for _, text in reasons]
        e[f"invalid_tags_{leg}"] = [tag for tag, _ in reasons]
    return e


def rng(entries, key):
    """The least and the greatest of one per-point value, each with its point."""
    v = [(e["point"], e[key]) for e in entries if e.get(key) is not None]
    return {"min": min(v, key=lambda x: x[1]), "max": max(v, key=lambda x: x[1])} if v else None


def offset_summary(points):
    valid = [e for e in points if "problem" not in e]
    out = {"statistic": "per point, 3 x population sigma net of the 3 mV staircase quantization "
                        "(N = 60); met only if the worst point meets the bound",
           "points_expected": GRID_POINTS, "points_valid": len(valid),
           "invalid": [{"point": e["point"], "why": e["problem"]} for e in points if "problem" in e]}
    for leg in LEGS:
        vals = [(e["point"], e[f"three_sigma_{leg}_mv"]) for e in valid]
        o = {"three_sigma_mv": rng(valid, f"three_sigma_{leg}_mv"), "sample_mean_mv": rng(valid, f"mean_{leg}_mv"),
             "points_within_target": sum(v <= OFFSET["target_mv"] for _, v in vals),
             "points_within_stretch": sum(v <= OFFSET["stretch_mv"] for _, v in vals)}
        for col in ("target", "stretch"):
            o[f"{col}_verdict"] = bound_verdict(vals, OFFSET[f"{col}_mv"]) if vals else \
                f"not established: no valid point (limit {OFFSET[col + '_mv']:g} mV)"
        out[leg] = o
    shifts = [e["paired_shift_mv"] for e in valid]
    out["paired_shift_extracted_minus_schematic"] = {
        "min_mv": min(shifts), "max_mv": max(shifts), "mean_mv": round(statistics.mean(shifts), 4),
        "points_negative": sum(s < 0 for s in shifts), "points_positive": sum(s > 0 for s in shifts),
        "points_beyond_two_standard_errors": sum(abs(e["paired_shift_mv"] / e["paired_se_mv"]) > 2 for e in valid)}
    counts = {}
    for e in points:
        counts[e["client"]] = counts.get(e["client"], 0) + 1
    out["clients"] = counts
    out["seeds"] = sorted({str(e["seed"]) for e in points if e.get("seed") is not None})
    scopes = {}
    for e in points:
        scopes[e["seed_scope"]] = scopes.get(e["seed_scope"], 0) + 1
    out["seed_scope"] = scopes
    return out


def noise_summary(points):
    out = {"statistic": "per point, the two-rung probit-slope sigma 2*od_x/(PhiInv(p+) - PhiInv(p-)) at "
                        "od_x = 1.0 mV (N = 80); DR-designated summary: the grid-wide mean"}
    for leg in LEGS:
        key = f"two_rung_{leg}_mv"
        have = [e for e in points if e.get(key) is not None]
        ok = [e for e in have if not e[f"invalid_{leg}"]]
        resolved = [e for e in points if e.get(f"three_rung_{leg}_mv") is not None
                    and e.get(f"three_rung_{leg}_slope_resolved")]
        o = {"lenient": {"points_with_value": len(have), "complete_grid": len(have) == GRID_POINTS,
                         "range_mv": rng(have, key),
                         "mean_mv": round(statistics.mean(e[key] for e in have), 4) if have else None,
                         "above_target": statistics.mean(e[key] for e in have) > NOISE["target_mv"] if have else None,
                         "note": "every point with a value counts, whatever its trial count, repeats or "
                                 "zero-rung guard; not the ratified basis, so nothing is graded from it"},
             "valid": {"points": len(ok), "range_mv": rng(ok, key),
                       "invalid": [{"point": e["point"], "why": e[f"invalid_{leg}"]}
                                   for e in points if e.get(key) is None or e[f"invalid_{leg}"]]},
             "three_rung_fit_not_the_designated_statistic": {
                 "points_with_resolved_slope": len(resolved),
                 "sigma_mv": rng(resolved, f"three_rung_{leg}_mv"),
                 "static_threshold_mv": rng(resolved, f"three_rung_{leg}_theta_mv"),
                 "mean_mv": round(statistics.mean(e[f"three_rung_{leg}_mv"] for e in resolved), 4) if resolved else None}}
        for col in ("target", "stretch"):
            o[f"{col}_verdict"] = mean_verdict([(e["point"], e[key]) for e in ok], NOISE[f"{col}_mv"]) \
                if ok else f"not established: no valid point (limit {NOISE[col + '_mv']:g} mV)"
        out[leg] = o
    return out


def build(rollup):
    r = json.loads(rollup.read_text())
    rep = rollup.parent

    def read(section, fn):
        out = []
        for e in r[section]["points"]:
            if not e["usable"]:
                out.append({"file": e["file"], "point": e["point"], "problem": "no data (roll-up: not usable)"})
            else:
                out.append(fn(e["point"], rep / e["file"]))
        return out

    off, noi = read("offset", offset_point), read("noise", noise_point)
    return {
        "issue": 61,
        "purpose": "DR-0002 Rows 1 and 2 read as grid results on the extracted netlist, from committed "
                   "per-point records; nothing simulated",
        "source_rollup": rollup.name,
        "bounds_quoted": BOUNDS,
        "row1_offset": {**offset_summary(off), "points": off},
        "row2_noise": {**noise_summary(noi), "points": noi},
    }


def span(r, nd=2):
    lo, hi = r["min"], r["max"]
    return f"{lo[1]:.{nd}f} mV ({lo[0]}) to {hi[1]:.{nd}f} mV ({hi[0]})"


def render_md(r, stem):
    o, n = r["row1_offset"], r["row2_noise"]
    L = ["# DR-0002 Rows 1 and 2 on the extracted netlist, as grid results (issue #61)", "",
         "Derived only from the per-point records that `" + r["source_rollup"] + "` names; nothing was simulated "
         "for this file and nothing ran locally. Regenerate with `python3 sim/comparator-pex/make_mc_grid.py --check "
         f"sim/comparator-pex/reports/{stem}`. Bounds are quoted from DR-0002 and unchanged: Row 1 Target 3 sigma "
         "<= 15 mV, Stretch <= 8 mV; Row 2 Target <= 1.0 mV rms, Stretch <= 0.6 mV.", "",
         "## Row 1, offset sigma (N = 60 per point)", "",
         f"Statistic: {o['statistic']}. {o['points_valid']} of {o['points_expected']} points valid.", ""]
    for leg in LEGS:
        s = o[leg]
        L += [f"- **{leg}**: 3 sigma {span(s['three_sigma_mv'])}. Target: {s['target_verdict']}. "
              f"Stretch: {s['stretch_verdict']}."]
    p = o["paired_shift_extracted_minus_schematic"]
    L += ["", f"Paired shift, extracted minus schematic over the same samples: {p['min_mv']:+.2f} to "
          f"{p['max_mv']:+.2f} mV (mean {p['mean_mv']:+.2f} mV); negative at {p['points_negative']} of "
          f"{o['points_valid']} points, positive at {p['points_positive']}; beyond two standard errors at "
          f"{p['points_beyond_two_standard_errors']}. Reported, not part of the row: the row's statistic is the "
          "sigma alone.", "",
          "Records by client: " + ", ".join(f"{k}: {v}" for k, v in sorted(o["clients"].items())) + ". "
          f"Seeds recorded: {', '.join(o['seeds']) or 'none'}. Seed scope: "
          + ", ".join(f"{k}: {v} point(s)" for k, v in sorted(o["seed_scope"].items())) + ".", "",
          "| point | compared | client | 3 sigma sch | 3 sigma ext | mean sch | mean ext | paired shift (s.e.) | file |",
          "|---|---|---|---|---|---|---|---|---|"]
    for e in o["points"]:
        if "problem" in e:
            L.append(f"| {e['point']} | - | - | - | - | - | - | - | `{e['file']}` ({e['problem']}) |")
        else:
            L.append(f"| {e['point']} | {e['n_compared']}/{e['n_requested']} | {e['client']} | "
                     f"{e['three_sigma_schematic_mv']:.2f} | {e['three_sigma_extracted_mv']:.2f} | "
                     f"{e['mean_schematic_mv']:+.2f} | {e['mean_extracted_mv']:+.2f} | "
                     f"{e['paired_shift_mv']:+.2f} ({e['paired_se_mv']:.2f}) | `{e['file']}` |")
    L += ["", "## Row 2, input-referred noise (N = 80 trials per rung per point)", "",
          f"Statistic: {n['statistic']}. A point is valid only under the grader's rules: exactly N trials compared, "
          "no repeated trial, the zero-overdrive hit fraction inside [0.1, 0.9] on that leg, and no saturated or "
          "inverted rung pair.", ""]
    for leg in LEGS:
        s = n[leg]
        le, f3 = s["lenient"], s["three_rung_fit_not_the_designated_statistic"]
        above = "" if le["above_target"] is None else \
            ": above the 1.0 mV Target" if le["above_target"] else ": within the 1.0 mV Target"
        L += [f"- **{leg}**:", f"  - Target: {s['target_verdict']}. Stretch: {s['stretch_verdict']}.",
              f"  - Lenient: {le['points_with_value']} points with a value"
              + (f", {span(le['range_mv'], 3)}, mean {le['mean_mv']:.3f} mV{above}" if le["points_with_value"] else "")
              + ", not graded.", f"  - Three-rung fit (not the designated statistic): "
              f"{f3['points_with_resolved_slope']} resolved slopes"
              + (f", {span(f3['sigma_mv'], 3)}, mean {f3['mean_mv']:.3f} mV; static threshold "
                 f"{span(f3['static_threshold_mv'], 2)}" if f3["points_with_resolved_slope"] else "") + "."]
    L += ["", "| point | compared | distinct sch / ext | zero rung sch / ext | 2-rung sch | 2-rung ext | 3-rung ext | "
          "valid sch / ext | file |", "|---|---|---|---|---|---|---|---|---|"]
    for e in n["points"]:
        if "problem" in e:
            L.append(f"| {e['point']} | - | - | - | - | - | - | - | `{e['file']}` ({e['problem']}) |")
            continue
        cell = lambda k: "none" if e[k] is None else f"{e[k]:.3f}"  # noqa: E731
        tags = [" ".join(e[f"invalid_tags_{leg}"]) or "yes" for leg in LEGS]
        unres = "" if e["three_rung_extracted_slope_resolved"] else " (unresolved)"
        L.append(f"| {e['point']} | {e['n_compared']}/{e['n_requested']} | {e['n_distinct_schematic']} / "
                 f"{e['n_distinct_extracted']} | {e['p_zero_schematic']:.3f} / {e['p_zero_extracted']:.3f} | "
                 f"{cell('two_rung_schematic_mv')} | {cell('two_rung_extracted_mv')} | "
                 f"{e['three_rung_extracted_mv']:.3f}{unres} | {tags[0]} | {tags[1]} | `{e['file']}` |")
    L += ["", "Why a point is not valid: `N` fewer than 80 trials compared (errored trials, listed per point in the "
          "JSON); `R` a trial repeats another trial's outcome; `S+` / `S-` the +1 mV or the -1 mV rung is saturated, so "
          "it has no finite probit; `Z` the zero-overdrive hit fraction is outside [0.1, 0.9]; `O` the rungs do not "
          "rise with overdrive.", ""]
    return "\n".join(L)


def main(argv):
    check = argv[:1] == ["--check"]
    args = argv[1:] if check else argv
    if len(args) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    rollup, stem = Path(args[0]), Path(args[1])
    r = build(rollup)
    js = json.dumps(r, indent=1, sort_keys=True) + "\n"
    md = render_md(r, stem.name)
    jp, mp = stem.parent / (stem.name + ".json"), stem.parent / (stem.name + ".md")
    if check:
        ok = jp.exists() and mp.exists() and jp.read_text() == js and mp.read_text() == md
        print("fresh" if ok else "STALE")
        return 0 if ok else 1
    if jp.exists() or mp.exists():
        print("refusing to overwrite", jp, mp, file=sys.stderr)
        return 2
    jp.write_text(js)
    mp.write_text(md)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
