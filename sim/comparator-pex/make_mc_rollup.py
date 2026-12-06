#!/usr/bin/env python3
"""Roll up the committed extracted whole-latch Monte Carlo point reports (issue #61).

usage: make_mc_rollup.py <out_stem>      write <out_stem>.json and <out_stem>.md (refuses to overwrite)
       make_mc_rollup.py --check <out_stem>   regenerate in memory and compare with the committed pair

Reads only `reports/batch-mc-{offset,noise}-*.json` (the per-point records that already exist); nothing is
re-simulated. For every PVT point it restates, from the committed rows, the schematic and extracted offset sigma
(sample, N-1, over samples with a value on BOTH sides) or the committed transient-noise probit fit, the sample or
trial counts, and the ratified DR-0002 bound it is read against. The bound is quoted, never changed: DR-0002 Row 1
Target is 3 sigma <= 15 mV, Row 2 Target is <= 1.0 mV rms. A single point is a Monte Carlo sigma at that point; the
roll-up lists the points covered out of the 45-point grid and does not claim the grid. Per-point offset sigma is
quantized by the 3 mV `lowcount` staircase and the per-point noise fit has about 13 % 1-sigma scatter at N = 80, so
the roll-up reports a difference only as a ratio and marks nothing as established.

A noise record also states how many of its trials are distinct (`trials`, else counted from its samples by
`make_noise_record.distinct_trials`): ngspice seeds each `trnoise()` stream from the process id, so trials run in
different batch jobs can repeat one outcome. Per point the roll-up keeps the noise record with the most distinct
trials (then the most compared trials, then the later file) and lists the others as superseded. A fit whose rungs
do not rise with overdrive, or whose sigma sits on the edge of the search range, is `not resolved`: its sigma is a
least-squares compromise and the `within` column does not compare it.
"""
import json
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True  # --check must leave the tree untouched
sys.path.insert(0, str(HERE))  # also under `python3 -I`
from make_noise_record import distinct_trials  # noqa: E402

REPORTS = HERE / "reports"
OFFSET_TARGET_3SIGMA_MV = 15.0   # DR-0002 Row 1 ratified Target (quoted, not changed)
NOISE_TARGET_MV = 1.0            # DR-0002 Row 2 ratified Target (quoted, not changed)
GRID_POINTS = 45                 # 5 process x 3 temperature x 3 supply
CORNER = re.compile(r"^(\w+)/\w+/(-?\d+)C/params:vdd_val=([0-9.]+)")


def point_key(proc, temp, vdd):
    return f"{proc}/{int(temp)}C/{float(vdd):.2f}V"


def _vos_pairs(d):
    """Return {sample: (schematic, extracted)} for vos_mv from any of the three committed layouts."""
    out = {}
    if "samples" in d:
        for s in d["samples"]:
            v = s.get("vos_mv", {})
            out[s["sample"]] = (v.get("schematic"), v.get("extracted"))
        return out
    for r in d["rows"]:
        name = r.get("spec_row", r.get("measurement"))
        if name != "vos_mv":
            continue
        cid = r.get("corner_id", r.get("corner", ""))
        sample = r["sample"] if "sample" in r else int(cid.rsplit("/mc", 1)[1])
        sch = r.get("schematic_value", r.get("schematic"))
        ext = r.get("extracted_value", r.get("extracted"))
        out[sample] = (sch, ext)
    return out


def _offset_point(d):
    if "corner" in d:  # nominal record: "tt / 27 C / vdd 1.20 V, mos_tt_mismatch"
        m = re.match(r"(\w+) / (-?\d+) C / vdd ([0-9.]+) V", d["corner"])
        return point_key(*m.groups())
    for r in d["rows"]:
        m = CORNER.match(r.get("corner_id", r.get("corner", "")))
        if m:
            return point_key(m.group(1), m.group(2), m.group(3))
    raise ValueError("no corner id found")


def offset_entry(path):
    d = json.loads(path.read_text())
    pairs = _vos_pairs(d)
    both = [(s, e) for s, e in pairs.values() if s is not None and e is not None]
    n_req = d.get("n", 60)
    if len(both) < 2:
        return {"file": path.name, "point": _offset_point(d), "n_requested": n_req, "n_compared": len(both),
                "usable": False}
    sch = [s for s, _ in both]
    ext = [e for _, e in both]
    ss, se = statistics.stdev(sch), statistics.stdev(ext)
    return {"file": path.name, "point": _offset_point(d), "n_requested": n_req, "n_compared": len(both),
            "sigma_sch_mv": round(ss, 2), "sigma_ext_mv": round(se, 2),
            "sigma_ratio_ext_over_sch": round(se / ss, 2),
            "three_sigma_sch_mv": round(3 * ss, 2), "three_sigma_ext_mv": round(3 * se, 2),
            "within_15mv_target_both": 3 * max(ss, se) <= OFFSET_TARGET_3SIGMA_MV,
            "envelope_status": d.get("status"), "usable": True}


def noise_entry(path):
    d = json.loads(path.read_text())
    p = d["point"]
    proc = p["process"].split()[0]
    key = point_key(proc, p["temperature_c"], p["vdd_v"])
    n_req = d["n"]
    fit = d.get("fit")
    e = {"file": path.name, "point": key, "n_requested": n_req,
         "n_compared": d.get("n_compared", len(d.get("samples", []))),
         "n_distinct_schematic": distinct_trials(d, "schematic"),
         "n_distinct_extracted": distinct_trials(d, "extracted")}
    if fit is None:
        e["usable"] = False
        return e
    sch, ext = fit["schematic"], fit["extracted"]
    e.update({
        "sigma_sch_mv": round(sch["sigma_mv"], 2),
        "sigma_ext_mv": round(ext["sigma_mv"], 2),
        "clamped_rungs_sch": sch["clamped_rungs"],
        "clamped_rungs_ext": ext["clamped_rungs"],
        "envelope_status": d["envelope"]["status"], "usable": True})
    e["sch_slope_resolved"] = sch.get("slope_resolved", True)
    e["ext_slope_resolved"] = ext.get("slope_resolved", True)
    e["ext_fit_rough"] = bool(e["clamped_rungs_ext"]) or not e["ext_slope_resolved"]
    e["sch_fit_rough"] = bool(e["clamped_rungs_sch"]) or not e["sch_slope_resolved"]
    e["within_1mv_target_both"] = None
    if e["sch_slope_resolved"] and e["ext_slope_resolved"]:
        e["within_1mv_target_both"] = max(e["sigma_sch_mv"], e["sigma_ext_mv"]) <= NOISE_TARGET_MV
    return e


def slope_text(resolved, clamped):
    if not resolved:
        return "not resolved"
    return "rough: " + ", ".join(clamped) if clamped else "resolved"


def noise_rank(e):
    return (e["usable"], min(e.get("n_distinct_schematic", 0), e.get("n_distinct_extracted", 0)),
            e.get("n_compared") or 0, e["file"])


def offset_rank(e):
    return (e["n_compared"] or 0, e["file"])


def best_per_point(entries, rank):
    """One entry per point: the rank key's last entry wins; the rest are listed superseded."""
    by = {}
    for e in entries:
        by.setdefault(e["point"], []).append(e)
    chosen, superseded = [], []
    for k in sorted(by):
        c = sorted(by[k], key=rank)
        chosen.append(c[-1])
        superseded += [{"point": k, "file": x["file"], "n_compared": x.get("n_compared"),
                        "n_distinct_schematic": x.get("n_distinct_schematic"),
                        "n_distinct_extracted": x.get("n_distinct_extracted")} for x in c[:-1]]
    return chosen, superseded


def build():
    off = [offset_entry(p) for p in sorted(REPORTS.glob("batch-mc-offset-*-n60.*.json"))]
    noi = [noise_entry(p) for p in sorted(REPORTS.glob("batch-mc-noise-*-n80.*.json"))]
    off_c, off_s = best_per_point(off, offset_rank)
    noi_c, noi_s = best_per_point(noi, noise_rank)
    return {
        "issue": 61,
        "purpose": "roll-up of committed per-point extracted whole-latch Monte Carlo reports; no new simulation",
        "bounds_quoted": {"offset_3sigma_target_mv": OFFSET_TARGET_3SIGMA_MV,
                          "noise_target_mv_rms": NOISE_TARGET_MV, "source": "spec/decision-records/0002"},
        "grid_points": GRID_POINTS,
        "offset": {"points": off_c, "superseded": off_s, "points_with_data": sum(e["usable"] for e in off_c)},
        "noise": {"points": noi_c, "superseded": noi_s, "points_with_data": sum(e["usable"] for e in noi_c),
                  "points_with_resolved_slopes": sum(e["usable"] and e["sch_slope_resolved"]
                                                     and e["ext_slope_resolved"] for e in noi_c)},
    }


def render_md(r, stem):
    L = ["# Extracted whole-latch Monte Carlo roll-up, per point (issue #61)", "",
         "Derived only from the committed per-point reports named in the last column; nothing was simulated for this "
         "file and nothing ran locally. Regenerate with `python3 sim/comparator-pex/make_mc_rollup.py --check "
         f"sim/comparator-pex/reports/{stem}`.", "",
         "## Reading rules", "",
         "- Each row is a Monte Carlo sigma **at one PVT point**. It is not a corner-matrix result and not a sigma of "
         f"the grid. {r['offset']['points_with_data']} offset and {r['noise']['points_with_data']} noise points have "
         f"data, out of {GRID_POINTS} grid points.",
         "- Offset sigma is the sample (N-1) sigma over samples with a value on both sides, quantized by the 3 mV "
         "staircase, with about 9 % relative uncertainty at N = 60. A ratio near 1 establishes no difference.",
         "- Noise is the probit-fit sigma of the committed report over the trials compared on both sides. `distinct` "
         "counts the trials of a side with different outcomes, a lower bound on its distinct noise streams: ngspice "
         "seeds each `trnoise()` stream from the process id, not from `monte_carlo.seed`, so trials that ran in "
         "different batch jobs can repeat one outcome. About 13 % 1-sigma scatter at N = 80, more when `distinct` is "
         "below N.",
         "- A noise fit with a clamped rung is `rough`. A fit whose rungs do not rise with overdrive, or whose sigma "
         "sits on the edge of its search range, is `not resolved`: it is a least-squares compromise, and the `within` "
         "column does not compare it.",
         "- The DR-0002 Targets are quoted unchanged (offset 3 sigma <= 15 mV, noise <= 1.0 mV rms). The `within` column "
         "only restates that comparison for this point; it is **not** a DR-0002 verdict, because the rows require every "
         "grid point (offset) or the ratified compliance statistic (noise) and neither is complete here.", "",
         "## Offset (DR-0002 Row 1), N = 60 requested per point", "",
         "| point | compared | sigma sch | sigma ext | ratio | 3 sigma sch | 3 sigma ext | both <= 15 mV | envelope | file |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for e in r["offset"]["points"]:
        if e["usable"]:
            L.append(f"| {e['point']} | {e['n_compared']}/{e['n_requested']} | {e['sigma_sch_mv']:.2f} | "
                     f"{e['sigma_ext_mv']:.2f} | {e['sigma_ratio_ext_over_sch']:.2f} | {e['three_sigma_sch_mv']:.2f} | "
                     f"{e['three_sigma_ext_mv']:.2f} | {'yes' if e['within_15mv_target_both'] else 'NO'} | "
                     f"{e['envelope_status']} | `{e['file']}` |")
        else:
            L.append(f"| {e['point']} | {e['n_compared']}/{e['n_requested']} | - | - | - | - | - | no data | - | `{e['file']}` |")
    L += ["", "## Transient noise (DR-0002 Row 2), N = 80 trials per rung requested", "",
          "| point | trials compared | distinct sch / ext | sigma sch | sigma ext | ext slope | both <= 1.0 mV | envelope | file |",
          "|---|---|---|---|---|---|---|---|---|"]
    for e in r["noise"]["points"]:
        if e["usable"]:
            within = "n/a" if e["within_1mv_target_both"] is None else ("yes" if e["within_1mv_target_both"] else "NO")
            L.append(f"| {e['point']} | {e['n_compared']}/{e['n_requested']} | "
                     f"{e['n_distinct_schematic']} / {e['n_distinct_extracted']} | {e['sigma_sch_mv']:.2f} | "
                     f"{e['sigma_ext_mv']:.2f} | {slope_text(e['ext_slope_resolved'], e['clamped_rungs_ext'])} | "
                     f"{within} | {e['envelope_status']} | `{e['file']}` |")
        else:
            L.append(f"| {e['point']} | {e.get('n_compared', 0)}/{e['n_requested']} | - | - | - | no fit | - | - | "
                     f"`{e['file']}` |")
    if r["offset"]["superseded"]:
        L += ["", "Superseded offset files for a point that has a better record (kept, not edited): "
               + ", ".join(f"`{s['file']}` ({s['point']}, {s['n_compared']} compared)" for s in r["offset"]["superseded"])]
    if r["noise"]["superseded"]:
        L += ["", "Superseded noise files for a point that has a better record (kept, not edited; compared trials, "
               "distinct trials schematic / extracted): "
               + ", ".join(f"`{s['file']}` ({s['point']}, {s['n_compared']} compared, {s['n_distinct_schematic']} / "
                           f"{s['n_distinct_extracted']} distinct)" for s in r["noise"]["superseded"])]
    L += ["", "## Not established", "",
          "Any DR-0002 offset or noise verdict, `td_c` (no extracted value at any corner; see "
          "`batch-extracted-grid.regeneration.20261031.md`), and the item-7 citation: `klt signoff` accepts only a `klt "
          "pex` report for item 7, and the committed one is the single-corner run. Item 7 stays `unmet`.", ""]
    return "\n".join(L)


def main(argv):
    check = argv[:1] == ["--check"]
    args = argv[1:] if check else argv
    if len(args) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    stem = Path(args[0])
    r = build()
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
