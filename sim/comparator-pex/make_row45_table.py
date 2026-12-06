#!/usr/bin/env python3
"""State DR-0002 Rows 4 and 5 on the extracted netlist from a committed `klt pex` envelope (issue #61).

usage: make_row45_table.py <pex_envelope.json> <out_stem>
       make_row45_table.py --check <pex_envelope.json> <out_stem>

<pex_envelope.json> is a collected `klt pex` report of the committed kickback and regeneration PVT
requests: the `delta[]` rows make_delta_table.py reads for Row 3. Writes <out_stem>.json and
<out_stem>.md (new files only; refuses to overwrite); --check regenerates in memory and compares
with the committed pair. Nothing is simulated and no bound is changed.

The committed requests emit node measurements, not the schematic bench's composite keys, so every
quantity is rebuilt from the nodes with the bench's own definitions (sim/kltsim/benches.py,
KICKBACK, and the B-sources of dut/tb_kickback.sp):

  kick_1k_peak_mv   max(|ad_pos|, |ad_neg|) x 1e3      branch A (1 kohm / 100 fF), differential
  kick_sigdep_uv    |(cd1 - cd0) - (bd1 - bd0)| x 1e6  branches B and C (1 Gohm / 1 pF)
  kick_cm_uv        (bc1 - bc0) x 1e6                  common mode of the floating inputs
  gates             dout_1k_end = da_end, dout_float_small_end = db_end,
                    dout_float_big_end = dc_end; each >= 0.9
  i_static_ua       |i_stat| x 1e6                      regeneration bench, 25 ... 29 ns

Row 4 (sim/klt-corner-verification/rows.json 4a to 4c). 4b, the signal-dependent residue, is graded
at every PVT point against Target <= 100 uV and Stretch <= 30 uV, a point valid only with its two
decision gates correct. 4c, the peak excursion, is a reporting requirement: reported, unbounded.
4a, the injected charge, is not certified from this envelope and gets no verdict: the committed
request derives from the harness bench, which emits no Q_kick (the validated direct instrument
exists only in the klt port, sim/kltsim/benches.py). The estimator kick_1k_peak_mv x C_in is
reported with DR-0002 Row 4 (b)'s 1.3 to 2.9x under-reporting range. The schematic leg is set
beside the schematic numbers DR-0002 quotes, so a reader can see the rebuild is the bench's quantity.

Row 5. 5b, the average power, is not established: the committed regeneration request has no p_avg
(30 ... 60 ns average) measurement. The static current is reported, and |i_stat| x supply is
restated as the static part alone. 5a coverage is the points each bench exercised, with the supply
probe the regeneration bench carries (neither request probes the temperature).
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True  # --check must leave the tree untouched
sys.path.insert(0, str(HERE))  # also under `python3 -I`
from make_delta_table import FIELDS, canonical, in_grid, load  # noqa: E402
from make_mc_grid import bound_verdict  # noqa: E402

LEGS = ("schematic", "extracted")
C_IN_F = 100e-15  # branch A's node capacitance, `.param cin=100f` in dut/tb_kickback.sp (1 mV on it is 0.1 fC)
GATE_MIN = 0.9    # the three decision gates' floor (benches.py KICKBACK, tb.json checks)
SUPPLY_TOL_V = 1e-3
# DR-0002 Rows 4 and 5, restated in sim/klt-corner-verification/rows.json (tests cross-check the two).
RESIDUE = {"target_uv": 100.0, "stretch_uv": 30.0}
CHARGE = {"target_fc": 25.0, "stretch_fc": 8.0, "bias_range": (1.3, 2.9)}
POWER = {"stretch_uw": 20.0}
BOUNDS = {"residue_target_uv": 100.0, "residue_stretch_uv": 30.0, "charge_target_fc": 25.0,
          "charge_stretch_fc": 8.0, "power_stretch_uw": 20.0, "source": "spec/decision-records/0002"}
KICK = ("ad_pos", "ad_neg", "bd0", "bd1", "cd0", "cd1", "bc0", "bc1", "da_end", "db_end", "dc_end")
RESIDUE_GATES = ("dout_float_small_end", "dout_float_big_end")
# What DR-0002 quotes for its schematic record 20260916-022249-36773c7, and how far this envelope's
# schematic leg may sit from it to count as the same quantity. The envelope was simulated by another
# engine build on the batch fleet; the residue is a difference of two small node displacements and is
# the quantity that moves most. "floor" compares as got >= quoted.
QUOTED = {"kick_1k_peak_mv": ((87.7, 143.3), 0.05), "kick_sigdep_uv": ((1.70, 15.40), 0.05),
          "dout_1k_end_min": (0.99998, "floor"), "kick_cm_abs_mv_max": (1.67, 0.005),
          "q_kick_est_fc": ((8.8, 14.3), 0.05), "i_static_ua": ((20.22, 20.83), 0.01)}


def gather(env):
    """{(bench, measurement): {corner_id: (schematic, extracted)}} over the node rows this tool reads."""
    out = {}
    for i, r in enumerate(env["delta"]):
        if not isinstance(r, dict) or any(k not in r for k in FIELDS):
            raise ValueError(f"delta[{i}]: missing one of {FIELDS}")
        parts = r["spec_row"].split(".")
        key = (parts[0], parts[-1])
        if (key[0] == "kickback" and key[1] in KICK) or key in (("regeneration", "i_stat"), ("regeneration", "vsup_v")):
            d = out.setdefault(key, {})
            if r["corner_id"] in d:
                raise ValueError(f"duplicate {r['spec_row']} @ {r['corner_id']}")
            d[r["corner_id"]] = (r["schematic_value"], r["extracted_value"])
    return out


def points(rows, bench):
    """One entry per corner of `bench`, in the envelope's order; two corners sharing a physical point
    are ambiguous evidence and are refused (make_delta_table.py's rule for mapped measurements)."""
    seen, out = {}, []
    for cid in dict.fromkeys(c for (b, _), d in rows.items() if b == bench for c in d):
        k = canonical(cid)
        if k in seen:
            raise ValueError(f"{cid} repeats the physical point of {seen[k]}: ambiguous evidence")
        seen[k] = cid
        out.append({"corner": cid, "in_grid": in_grid(cid), "vdd": None if not in_grid(cid) else float(k[1])})
    return out


def cell(rows, key, cid, i):
    v = rows.get(key, {}).get(cid)
    return None if v is None else v[i]


def kickback(rows):
    out = []
    for p in points(rows, "kickback"):
        for leg, i in (("schematic", 0), ("extracted", 1)):
            v = {m: cell(rows, ("kickback", m), p["corner"], i) for m in KICK}
            missing = [m for m, x in v.items() if x is None]
            if missing:
                p[leg] = {"problem": "no value for " + ", ".join(missing)}
                continue
            peak = max(abs(v["ad_pos"]), abs(v["ad_neg"])) * 1e3
            gates = {"dout_1k_end": v["da_end"], "dout_float_small_end": v["db_end"],
                     "dout_float_big_end": v["dc_end"]}
            failed = [g for g in RESIDUE_GATES if gates[g] < GATE_MIN]
            p[leg] = {"kick_1k_peak_mv": round(peak, 4),
                      "q_kick_est_fc": round(peak * 1e-3 * C_IN_F * 1e15, 4),
                      "kick_sigdep_uv": round(abs((v["cd1"] - v["cd0"]) - (v["bd1"] - v["bd0"])) * 1e6, 4),
                      "kick_cm_uv": round((v["bc1"] - v["bc0"]) * 1e6, 4),
                      "gates_v_over_v": {g: round(x, 6) for g, x in gates.items()},
                      "residue_gates_ok": not failed, "charge_gate_ok": gates["dout_1k_end"] >= GATE_MIN}
            if failed:
                p[leg]["residue_gate_failed"] = failed
        out.append(p)
    return out


def split(pts, leg, invalid=None):
    """(valid [(corner, entry)], invalid [{corner, why}]) over the in-grid points of one leg. An entry
    with a `problem` is invalid; `invalid(entry)` names any further condition and returns its reason."""
    ok, bad = [], []
    for p in pts:
        if not p["in_grid"]:
            continue
        x = p[leg]
        why = x.get("problem") or (invalid(x) if invalid else None)
        (bad.append({"corner": p["corner"], "why": why}) if why else ok.append((p["corner"], x)))
    return ok, bad


def not_gate(x):
    return f"decision gate {', '.join(x['residue_gate_failed'])} below {GATE_MIN}" if not x["residue_gates_ok"] else None


def not_verified(x):
    return None if x["supply_verified"] else "supply probe disagrees with the corner"


def ranged(vals, key):
    """The least and the greatest of one per-corner value, each with its corner."""
    v = [(c, x[key]) for c, x in vals]
    return {"min": min(v, key=lambda t: t[1]), "max": max(v, key=lambda t: t[1])} if v else None


def ends(r):
    return None if r is None else (r["min"][1], r["max"][1])


def row4(pts):
    out = {"out_of_grid": [p["corner"] for p in pts if not p["in_grid"]],
           "points_in_grid": sum(p["in_grid"] for p in pts)}
    b_lo, b_hi = CHARGE["bias_range"]
    for leg in LEGS:
        all_ok, all_bad = split(pts, leg)
        res_ok, res_bad = split(pts, leg, not_gate)
        est = [(c, x) for c, x in all_ok if x["charge_gate_ok"]]
        est_r = ranged(est, "q_kick_est_fc")
        lo, hi = ends(est_r) if est_r else (None, None)
        out[leg] = {
            "residue_4b": {
                "statistic": "kick_sigdep_uv at every PVT point; a point is valid only with both floating-input "
                             "decision gates correct",
                "points_valid": len(res_ok), "invalid": res_bad, "kick_sigdep_uv": ranged(res_ok, "kick_sigdep_uv"),
                "target_verdict": bound_verdict([(c, x["kick_sigdep_uv"]) for c, x in res_ok], RESIDUE["target_uv"], "uV")
                if res_ok else "not established: no valid point",
                "stretch_verdict": bound_verdict([(c, x["kick_sigdep_uv"]) for c, x in res_ok], RESIDUE["stretch_uv"], "uV")
                if res_ok else "not established: no valid point"},
            "peak_excursion_4c": {
                "status": "REPORTED: a reporting requirement, deliberately unbounded (DR-0002 Row 4, Option B)",
                "kick_1k_peak_mv": ranged(all_ok, "kick_1k_peak_mv"), "kick_cm_uv": ranged(all_ok, "kick_cm_uv"),
                "dout_1k_end_min": min(x["gates_v_over_v"]["dout_1k_end"] for _, x in all_ok) if all_ok else None,
                "invalid": all_bad},
            "charge_4a": {
                "statistic": "no Q_kick measurement in the committed request (the direct instrument is in the klt "
                             "port only); the estimator kick_1k_peak_mv x C_in "
                             f"with C_in = {C_IN_F * 1e15:g} fF, which under-reports by {b_lo:g} to {b_hi:g}x "
                             "(DR-0002 Row 4 (b))",
                "points_with_gate_correct": len(est), "estimator_fc": est_r,
                "with_dr0002_bias_range_fc": [round(lo * b_lo, 2), round(hi * b_hi, 2)] if est else None,
                "target_verdict": f"not certified: the estimator spans {lo:.2f} to {hi:.2f} fC/side and, with "
                                  f"DR-0002's {b_lo:g} to {b_hi:g}x range, about {lo * b_lo:.1f} to {hi * b_hi:.1f} "
                                  f"fC/side, which straddles the {CHARGE['target_fc']:g} fC Target" if est else
                "not certified: no point with a correct decision",
                "stretch_verdict": f"not certified: the same estimator against {CHARGE['stretch_fc']:g} fC/side, "
                                  f"which it exceeds at its maximum" if est and hi > CHARGE["stretch_fc"] else
                "not certified: the same estimator against 8 fC/side" if est else "not certified: no point"}}
    return out


def row5(rows, kick_pts):
    pts = []
    for p in points(rows, "regeneration"):
        for leg, i in (("schematic", 0), ("extracted", 1)):
            i_stat, vsup = (cell(rows, ("regeneration", m), p["corner"], i) for m in ("i_stat", "vsup_v"))
            if i_stat is None or vsup is None:
                p[leg] = {"problem": "no value for " + ", ".join(n for n, v in (("i_stat", i_stat), ("vsup_v", vsup)) if v is None)}
            else:
                p[leg] = {"i_static_ua": round(abs(i_stat) * 1e6, 4), "vsup_v": vsup,
                          "supply_verified": abs(vsup - p["vdd"]) <= SUPPLY_TOL_V,
                          "static_power_uw": round(abs(i_stat) * vsup * 1e6, 4)}
        pts.append(p)
    kb = sum(p["in_grid"] and all("problem" not in p[leg] for leg in LEGS) for p in kick_pts)
    out = {"coverage_5a": {
        "note": "in-grid points each bench exercised with a value on both legs; the supply is verified only where "
                "the bench has a probe (the regeneration bench's vsup_v); neither request probes the temperature",
        "kickback_points": kb}}
    for leg in LEGS:
        ok, unverified = split(pts, leg, not_verified)
        _, bad = split(pts, leg)
        sp = [(c, x["static_power_uw"]) for c, x in ok]
        out[leg] = {"regeneration_points": sum(p["in_grid"] for p in pts), "points_supply_verified": len(ok),
                    "invalid": bad + unverified, "i_static_ua": ranged(ok, "i_static_ua"),
                    "static_power_uw": ranged(ok, "static_power_uw")}
        out[leg]["power_5b"] = {
            "statistic": "the designated statistic, p_avg over one 30 ns cycle (30 ... 60 ns), is not measured by the "
                         "committed request; |i_stat| x supply is the static part alone, not that average",
            "stretch_verdict": (
                f"not established as the designated statistic; the static part alone is {min(v for _, v in sp):.2f} to "
                f"{max(v for _, v in sp):.2f} uW, above the {POWER['stretch_uw']:g} uW Stretch at "
                f"{sum(v > POWER['stretch_uw'] for _, v in sp)} of {len(sp)} supply-verified points"
                if sp else "not established: no supply-verified point")}
    return out, pts


def versus_dr0002(r4, r5):
    """Does the schematic leg reproduce what DR-0002 quotes for the schematic record?"""
    pk, rs, ch = r4["schematic"]["peak_excursion_4c"], r4["schematic"]["residue_4b"], r4["schematic"]["charge_4a"]
    cm = pk["kick_cm_uv"]
    got = {"kick_1k_peak_mv": ends(pk["kick_1k_peak_mv"]), "kick_sigdep_uv": ends(rs["kick_sigdep_uv"]),
           "dout_1k_end_min": pk["dout_1k_end_min"],
           "kick_cm_abs_mv_max": None if cm is None else round(max(abs(cm["min"][1]), abs(cm["max"][1])) / 1e3, 4),
           "q_kick_est_fc": ends(ch["estimator_fc"]), "i_static_ua": ends(r5["schematic"]["i_static_ua"])}
    out = {}
    for k, (want, tol) in QUOTED.items():
        x = got[k]
        pair = lambda v: v if isinstance(v, tuple) else (v,)  # noqa: E731
        diff = None if x is None else [round(a - b, 6) for a, b in zip(pair(x), pair(want))]
        out[k] = {"dr0002": want, "schematic_leg": x, "schematic_leg_minus_dr0002": diff,
                  "within": None if diff is None else all(d >= 0 for d in diff) if tol == "floor"
                  else all(abs(d) <= tol for d in diff), "tolerance": tol}
    return out


def build(source):
    env = load(source)
    if not isinstance(env, dict) or not isinstance(env.get("delta"), list) or not env["delta"]:
        raise ValueError("envelope has no delta[] rows")
    rows = gather(env)
    kb = kickback(rows)
    r4 = row4(kb)
    r5, regen = row5(rows, kb)
    prov, ext, mm = env.get("provenance") or {}, (env.get("extraction") or {}).get("model") or {}, env.get("model_mismatch") or {}
    return {
        "issue": 61,
        "purpose": "DR-0002 Rows 4 and 5 on the extracted netlist, rebuilt from the node rows of the committed "
                   "kickback and regeneration PVT envelope; nothing simulated",
        "source_envelope": source.name,
        "envelope_status": env.get("status"),
        "klt_version": prov.get("klt_version"),
        "layout_content_hash": (prov.get("input") or {}).get("content_hash"),
        "extracted_netlist_sha256": (env.get("extraction") or {}).get("netlist_sha256"),
        "extraction_model": {k: ext.get(k) for k in ("capacitance", "coupling", "resistance", "frequency")},
        "body_bias": {k: (env.get("body_bias") or {}).get(k) for k in ("status", "unbiased_device_count")},
        "model_mismatch": mm.get("kind"),
        "model_mismatch_counts": (mm.get("counts") or None),
        "bounds_quoted": BOUNDS,
        "schematic_leg_vs_dr0002": versus_dr0002(r4, r5),
        "row4_kickback": r4,
        "row5_supply_power": r5,
        "kickback_corners": kb,
        "regeneration_corners": regen,
    }


def span(r, unit, nd=2):
    return "none" if r is None else f"{r['min'][1]:.{nd}f} {unit} ({r['min'][0]}) to {r['max'][1]:.{nd}f} {unit} ({r['max'][0]})"


def render_md(r, stem):
    r4, r5 = r["row4_kickback"], r["row5_supply_power"]
    bb = r["body_bias"]
    L = ["# DR-0002 Rows 4 and 5 on the extracted netlist (issue #61)", "",
         f"Derived only from the node rows of `{r['source_envelope']}`; nothing was simulated for this file and nothing "
         "ran locally. Regenerate with `python3 sim/comparator-pex/make_row45_table.py --check sim/comparator-pex/reports/"
         f"{stem}`. Envelope: klt {r['klt_version']}, status `{r['envelope_status']}`, layout content hash "
         f"`{r['layout_content_hash']}`, extracted netlist sha256 `{r['extracted_netlist_sha256']}`, `body_bias` "
         f"{bb['status']} ({bb['unbiased_device_count']} unbiased devices), `model_mismatch` `{r['model_mismatch']}` "
         "(device counts differ between the two netlists: representation effects ride in the deltas with the "
         "parasitics). The extraction model is quoted in full in the envelope.", "",
         "The committed requests emit node measurements, so each quantity is the bench's own, rebuilt from the nodes "
         "(`sim/kltsim/benches.py`): `kick_1k_peak_mv = max(|ad_pos|, |ad_neg|) x 1e3`; "
         "`kick_sigdep_uv = |(cd1 - cd0) - (bd1 - bd0)| x 1e6`; gates `da_end`, `db_end`, `dc_end`, each >= 0.9; "
         "`i_static_ua = |i_stat| x 1e6`.", "",
         "## Row 4, kickback", "",
         f"- **Signal-dependent residue (4b)**, Target <= {RESIDUE['target_uv']:g} uV, Stretch <= {RESIDUE['stretch_uv']:g} uV, "
         "valid only with both floating-input decision gates correct:"]
    for leg in LEGS:
        s = r4[leg]["residue_4b"]
        L += [f"  - **{leg}**: {span(s['kick_sigdep_uv'], 'uV', 2)} at {s['points_valid']} valid points. "
              f"Target: {s['target_verdict']}. Stretch: {s['stretch_verdict']}."]
    L.append("- **Peak excursion at 1 kohm / 100 fF (4c)**, a reporting requirement, unbounded:")
    for leg in LEGS:
        s = r4[leg]["peak_excursion_4c"]
        L.append(f"  - **{leg}**: {span(s['kick_1k_peak_mv'], 'mV')}; common-mode shift of the floating inputs "
                 f"{span(s['kick_cm_uv'], 'uV', 1)}; `dout_1k_end` at least "
                 f"{'none' if s['dout_1k_end_min'] is None else format(s['dout_1k_end_min'], '.6f')}.")
    L.append(f"- **Injected charge (4a)**, Target <= {CHARGE['target_fc']:g} fC/side, Stretch <= {CHARGE['stretch_fc']:g} "
             "fC/side. The committed request derives from the harness bench, which emits no Q_kick, so neither leg is "
             "certified from this envelope. Estimator `kick_1k_peak_mv` x 100 fF:")
    for leg in LEGS:
        s = r4[leg]["charge_4a"]
        b = s["with_dr0002_bias_range_fc"]
        L.append(f"  - **{leg}**: {span(s['estimator_fc'], 'fC/side')}"
                 + (f"; with DR-0002 Row 4 (b)'s 1.3 to 2.9x under-reporting range about {b[0]:g} to {b[1]:g} fC/side"
                    if b else "")
                 + f". Target: {s['target_verdict']}.")
    L += ["", "Schematic leg against the schematic numbers DR-0002 quotes (record 20260916-022249-36773c7); the "
          "difference is this envelope's schematic leg minus the quoted value: "
          + "; ".join(f"`{k}` {v['schematic_leg']} against {v['dr0002']} (difference {v['schematic_leg_minus_dr0002']}, "
                      f"{'within' if v['within'] else 'OUTSIDE'} {v['tolerance']})"
                      for k, v in r["schematic_leg_vs_dr0002"].items()) + ".", "",
          "| corner | peak sch | peak ext | Q est sch | Q est ext | residue sch | residue ext | Q est ext with 1.3 to 2.9x "
          "| gates min sch / ext |", "|---|---|---|---|---|---|---|---|---|"]
    for p in r["kickback_corners"]:
        if any("problem" in p[leg] for leg in LEGS):
            L.append(f"| {p['corner']} | - | - | - | - | - | - | - | "
                     f"{p['schematic'].get('problem', 'ok')} / {p['extracted'].get('problem', 'ok')} |")
            continue
        s, x = p["schematic"], p["extracted"]
        gates = lambda e: min(e["gates_v_over_v"].values())  # noqa: E731
        L.append(f"| {p['corner']} | {s['kick_1k_peak_mv']:.2f} | {x['kick_1k_peak_mv']:.2f} | {s['q_kick_est_fc']:.2f} | "
                 f"{x['q_kick_est_fc']:.2f} | {s['kick_sigdep_uv']:.2f} | {x['kick_sigdep_uv']:.2f} | "
                 f"{x['q_kick_est_fc'] * 1.3:.1f} to {x['q_kick_est_fc'] * 2.9:.1f} | "
                 f"{gates(s):.6f} / {gates(x):.6f}{'' if x['residue_gates_ok'] else ' (gate failed)'} |")
    L += ["", "## Row 5, supply / power", "",
          f"- Coverage (5a): {r5['coverage_5a']['kickback_points']} in-grid kickback points and "
          f"{r5['extracted']['regeneration_points']} in-grid regeneration points with a value on both legs; the "
          "supply is verified by the regeneration bench's `vsup_v` on both legs at "
          f"{r5['schematic']['points_supply_verified']} (schematic) and {r5['extracted']['points_supply_verified']} "
          "(extracted) points. Neither request probes the temperature."]
    for leg in LEGS:
        s = r5[leg]
        L += [f"- **{leg}**: static current {span(s['i_static_ua'], 'uA')}. Power Stretch <= {POWER['stretch_uw']:g} uW: "
              f"{s['power_5b']['stretch_verdict']}."]
    L += ["", "| corner | i stat sch (uA) | i stat ext (uA) | static power sch (uW) | static power ext (uW) | "
          "supply verified sch / ext |", "|---|---|---|---|---|---|"]
    for p in r["regeneration_corners"]:
        if any("problem" in p[leg] for leg in LEGS):
            L.append(f"| {p['corner']} | - | - | - | - | - |")
            continue
        s, x = p["schematic"], p["extracted"]
        L.append(f"| {p['corner']} | {s['i_static_ua']:.3f} | {x['i_static_ua']:.3f} | {s['static_power_uw']:.3f} | "
                 f"{x['static_power_uw']:.3f} | {'yes' if s['supply_verified'] else 'NO'} / "
                 f"{'yes' if x['supply_verified'] else 'NO'} |")
    return "\n".join(L) + "\n"


def main(argv):
    check = argv[:1] == ["--check"]
    args = argv[1:] if check else argv
    if len(args) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    src, stem = Path(args[0]), Path(args[1])
    try:
        r = build(src)
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"error: {src}: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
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
