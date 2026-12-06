#!/usr/bin/env python3
"""State DR-0002 Row 4a on the extracted netlist from a `klt pex` envelope of the klt-port kickback bench (issue #61).

usage: make_row4a_table.py <pex_envelope.json> <out_stem>
       make_row4a_table.py --check <pex_envelope.json> <out_stem>

<pex_envelope.json> is a collected `klt pex` report of requests/kickback_qkick.{nominal,pvt}.json: the klt sim
port bench `kickback` (sim/kltsim/benches.py) run through `klt pex`, the only bench that carries the direct Q_kick
instrument of DR-0002 Row 4a (an ammeter and an integrator on each branch-A input pin, validated against known
charge in sim/klt-corner-verification/campaigns/20261009-issue78). The envelope's bytes are stored, not
committed (issue #318): fetch them with `klt artifact get <manifest>#<name>` before --check. Writes
<out_stem>.json and <out_stem>.md (new files only; refuses to overwrite); --check regenerates in memory and
compares with the committed pair. Nothing is simulated and no bound is changed.

Row 4a, the injected charge (sim/klt-corner-verification/rows.json 4a): Q_kick = max(qkick_p_fc, qkick_n_fc),
the worst side per point, at every PVT point; Target <= 25 fC/side, Stretch <= 8 fC/side; met only if the
worst valid point meets it. A point is valid only with the instrument consistent, the bench's charge gate
correct (dout_1k_end >= 0.9) and its supply and temperature probes agreeing with the corner.

Three checks tie the envelope to the instrument and to the ratified schematic record, and each is recorded
with the statement:

  instrument        qkick_fc equals the maximum of its two sides, and each side equals its own definition
                    applied to its q nodes, max(|qmax - q29|, |qmin - q29|) x 1e3
  klt's own verdict the request carries the bench's Target limit, so every delta row holds klt's own
                    pass or fail of that leg; it must agree with the bound at every valid point
  schematic record  the schematic leg against the klt-port schematic record DR-0003 quotes
                    (campaigns/20261009-d73a9ac/kickback.envelope.json), side by side and corner by corner,
                    and against the figures of DR-0003's own text

Rows 4b and 4c are restated from the same envelope's composite keys as corroboration only; their statement
of record is row45-grid.pvt.20261206, which rebuilds them from node rows. Row 5a coverage is this bench's
supply and temperature probes: the first klt-pex request that carries both.
"""
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True  # --check must leave the tree untouched
sys.path.insert(0, str(HERE))  # also under `python3 -I`
from make_delta_table import FIELDS, canonical, in_grid, load  # noqa: E402
from make_mc_grid import bound_verdict  # noqa: E402
from make_row45_table import ranged, split  # noqa: E402

ROOT = HERE.parents[1]
LEGS = (("schematic", "schematic_value", "schematic_status"),
        ("extracted", "extracted_value", "extracted_status"))
C_IN_F = 100e-15  # branch A's node capacitance, `.param cin=100f`
SIDE_TOL_FC = 1e-6  # qkick_fc is max(qkick_p_fc, qkick_n_fc): param cards of one run
NODE_TOL_FC = 1e-3  # a side against its q nodes, which .meas prints to six significant figures
SUPPLY_TOL_V = 1e-3
TEMP_TOL_C = 0.5
# DR-0002 Rows 4a to 4c, restated in sim/klt-corner-verification/rows.json (tests cross-check the two).
CHARGE = {"target_fc": 25.0, "stretch_fc": 8.0}
RESIDUE = {"target_uv": 100.0, "stretch_uv": 30.0}
GATE_MIN = 0.9
BOUNDS = {"charge_target_fc": 25.0, "charge_stretch_fc": 8.0, "residue_target_uv": 100.0,
          "residue_stretch_uv": 30.0, "decision_gate_min": 0.9, "source": "spec/decision-records/0002"}
SIDES = (("qkick_p_fc", ("qp29", "qpmax", "qpmin")), ("qkick_n_fc", ("qn29", "qnmax", "qnmin")))
CHARGE_GATE = "dout_1k_end"
RESIDUE_GATES = ("dout_float_small_end", "dout_float_big_end")
NEED = ("qkick_fc", "kick_1k_peak_mv", "kick_sigdep_uv", "kick_cm_uv", "vdd_meas", "temp_meas", "bd0", "cd0", "bc0",
        CHARGE_GATE, *RESIDUE_GATES, *(s for s, _ in SIDES), *(n for _, nodes in SIDES for n in nodes))
GRADED = ("qkick_fc", "kick_sigdep_uv", CHARGE_GATE, *RESIDUE_GATES)
# The klt-port schematic record DR-0003 quotes for the direct Q_kick, and what its text says of it.
PORT_RECORD = "sim/klt-corner-verification/campaigns/20261009-d73a9ac/kickback.envelope.json"
PORT_POINT = re.compile(r"mos_(\w+)/([0-9.]+)V/(-?\d+)C")
PORT_TOL = 0.002  # relative, per side per corner: the fleet's engine build is not the record's
BINDING = ("ff", "1.32", 125)  # DR-0003's binding point, `ff_125c_1.32v`
QUOTED = {"qkick_fc_min": 23.58, "qkick_fc_max": 31.46, "binding_p_fc": 30.87, "binding_n_fc": 31.46,
          "points_over_target": 39, "points_over_stretch": 45}
REMOTE = ("job_id", "instance_type", "availability_zone", "lifecycle", "state", "exit_code", "elapsed_seconds",
          "client_submitted_at", "client_status_terminal_at")


def gather(env):
    """`({measurement: {corner_id: row}}, request prefix)` over delta[]: one request's rows, named as the
    request names them (klt prefixes the names with the request's stem only in a multi-request run)."""
    out, prefixes = {}, set()
    for i, r in enumerate(env["delta"]):
        if not isinstance(r, dict) or any(k not in r for k in (*FIELDS, "schematic_status", "extracted_status")):
            raise ValueError(f"delta[{i}]: missing one of {FIELDS} or a side status")
        parts = r["spec_row"].split(".")
        prefixes.add(".".join(parts[:-1]))
        d = out.setdefault(parts[-1], {})
        if r["corner_id"] in d:
            raise ValueError(f"duplicate {r['spec_row']} @ {r['corner_id']}")
        d[r["corner_id"]] = r
    if len(prefixes) > 1:
        raise ValueError(f"delta[] carries more than one request prefix: {sorted(prefixes)}")
    return out, prefixes.pop()


def points(rows):
    """One entry per corner in the envelope's order; two corners sharing a physical point are refused."""
    seen, out = set(), []
    for cid in dict.fromkeys(c for d in rows.values() for c in d):
        k = canonical(cid)
        if k in seen:
            raise ValueError(f"{cid} repeats the physical point of another corner: ambiguous evidence")
        seen.add(k)
        grid = in_grid(cid)
        out.append({"corner": cid, "in_grid": grid, "vdd": float(k[1]) if grid else None,
                    "temp": k[2] if grid else None})
    return out


def side_fc(x, nodes):
    """One side's Q_kick from its own q nodes, the bench's definition (sim/kltsim/benches.py)."""
    return max(abs(x[nodes[1]] - x[nodes[0]]), abs(x[nodes[2]] - x[nodes[0]])) * 1e3


def leg_entry(rows, cid, value, status, p, diagnostics=()):
    got = {m: rows.get(m, {}).get(cid) for m in NEED}
    missing = [m for m, r in got.items() if r is None or r[value] is None]
    if missing:
        return {"problem": "no value for " + ", ".join(missing)}
    x = {m: r[value] for m, r in got.items()}
    if x["kick_1k_peak_mv"] <= 0:
        return {"problem": "kick_1k_peak_mv is not positive"}
    est = x["kick_1k_peak_mv"] * 1e-3 * C_IN_F * 1e15
    gates = {g: x[g] for g in (CHARGE_GATE, *RESIDUE_GATES)}
    return {
        "qkick_p_fc": round(x["qkick_p_fc"], 4), "qkick_n_fc": round(x["qkick_n_fc"], 4),
        "qkick_fc": round(x["qkick_fc"], 4),
        "sides_consistent": abs(x["qkick_fc"] - max(x["qkick_p_fc"], x["qkick_n_fc"])) <= SIDE_TOL_FC,
        "nodes_consistent": all(abs(x[name] - side_fc(x, nodes)) <= NODE_TOL_FC for name, nodes in SIDES),
        "kick_1k_peak_mv": round(x["kick_1k_peak_mv"], 4), "q_kick_est_fc": round(est, 4),
        "direct_over_estimator": round(x["qkick_fc"] / est, 4),
        "kick_sigdep_uv": round(x["kick_sigdep_uv"], 4), "kick_cm_uv": round(x["kick_cm_uv"], 4),
        "gates_v_over_v": {g: round(v, 6) for g, v in gates.items()},
        "charge_gate_ok": gates[CHARGE_GATE] >= GATE_MIN,
        "residue_gates_ok": all(gates[g] >= GATE_MIN for g in RESIDUE_GATES),
        "supply_verified": p["vdd"] is not None and abs(x["vdd_meas"] - p["vdd"]) <= SUPPLY_TOL_V,
        "temperature_verified": p["temp"] is not None and abs(x["temp_meas"] - p["temp"]) <= TEMP_TOL_C,
        "vdd_meas": x["vdd_meas"], "temp_meas": x["temp_meas"],
        "floating_inputs_v": {m: x[m] for m in ("bd0", "cd0", "bc0")},
        "klt_status": {m: got[m][status] for m in GRADED},
        "diagnostics": sorted(diagnostics),
    }


def corners(rows, sides):
    """The per-corner entries, each leg carrying the diagnostic codes klt reported for that corner."""
    diag = {leg: {c["corner_id"]: sorted(d.get("code") or d.get("message", "") for d in c.get("diagnostics") or [])
                  for c in ((sides.get(leg) or {}).get("corners") or [])} for leg, _, _ in LEGS}
    pts = points(rows)
    for p in pts:
        for leg, value, status in LEGS:
            p[leg] = leg_entry(rows, p["corner"], value, status, p, diag[leg].get(p["corner"], ()))
    return pts


def instrument_problem(x):
    if not x["sides_consistent"]:
        return "qkick_fc disagrees with the maximum of its sides"
    return None if x["nodes_consistent"] else "a side disagrees with its q nodes"


def charge_problem(x):
    why = instrument_problem(x)
    for ok, reason in ((x["supply_verified"], "supply probe disagrees with the corner"),
                       (x["temperature_verified"], "temperature probe disagrees with the corner"),
                       (x["charge_gate_ok"], f"decision gate {CHARGE_GATE} below {GATE_MIN}")):
        why = why or (None if ok else reason)
    return why


def residue_problem(x):
    failed = [g for g in RESIDUE_GATES if x["gates_v_over_v"][g] < GATE_MIN]
    return instrument_problem(x) or (f"decision gate {', '.join(failed)} below {GATE_MIN}" if failed else None)


def own_limit(pts, leg):
    """klt's own pass or fail of `qkick_fc` against the request's limit at the charge-valid points."""
    ok, _ = split(pts, leg, charge_problem)
    status = Counter(x["klt_status"]["qkick_fc"] for _, x in ok)
    agrees = sum((x["qkick_fc"] > CHARGE["target_fc"]) == (x["klt_status"]["qkick_fc"] == "fail") for _, x in ok)
    return {"limit_fc": CHARGE["target_fc"], "pass": status["pass"], "fail": status["fail"],
            "other": len(ok) - status["pass"] - status["fail"],
            "agrees_with_the_bound_at": agrees, "of": len(ok)}


def row4a(pts):
    out = {"out_of_grid": [p["corner"] for p in pts if not p["in_grid"]],
           "points_in_grid": sum(p["in_grid"] for p in pts)}
    for leg, _, _ in LEGS:
        ok, bad = split(pts, leg, charge_problem)
        q = [(c, x["qkick_fc"]) for c, x in ok]
        out[leg] = {
            "statistic": "qkick_fc = max(qkick_p_fc, qkick_n_fc), the worst side per point, at every PVT point; "
                         "a point is valid only with the instrument consistent, its supply and temperature probes "
                         f"agreeing with the corner and {CHARGE_GATE} >= {GATE_MIN}",
            "points_valid": len(ok), "invalid": bad, "qkick_fc": ranged(ok, "qkick_fc"),
            "qkick_p_fc": ranged(ok, "qkick_p_fc"), "qkick_n_fc": ranged(ok, "qkick_n_fc"),
            "target_verdict": bound_verdict(q, CHARGE["target_fc"], "fC/side") if q else "not established: no valid point",
            "stretch_verdict": bound_verdict(q, CHARGE["stretch_fc"], "fC/side") if q else "not established: no valid point",
            "points_over_target": sum(v > CHARGE["target_fc"] for _, v in q),
            "points_over_stretch": sum(v > CHARGE["stretch_fc"] for _, v in q),
            "klt_own_limit": own_limit(pts, leg),
            "estimator_fc": ranged(ok, "q_kick_est_fc"),
            "direct_over_estimator": ranged(ok, "direct_over_estimator"),
        }
    paired = [(p["corner"], round(p["extracted"]["qkick_fc"] - p["schematic"]["qkick_fc"], 4)) for p in pts
              if p["in_grid"] and all("problem" not in p[leg] and charge_problem(p[leg]) is None for leg, _, _ in LEGS)]
    out["paired"] = {
        "statistic": "qkick_fc extracted minus schematic at the points valid on both legs, the worst side of each",
        "points": len(paired),
        "extracted_minus_schematic_fc": ranged([(c, {"d": d}) for c, d in paired], "d"),
        "corners_with_extracted_higher": sum(d > 0 for _, d in paired)}
    return out


def binding_sides(pts, leg):
    """(qkick_p_fc, qkick_n_fc) at DR-0003's binding point on `leg`, or None."""
    cid = f"{BINDING[0]}/novdd/{BINDING[2]}C/params:vdd_val={BINDING[1]}"
    x = next((p[leg] for p in pts if p["corner"] == cid), {})
    return (x["qkick_p_fc"], x["qkick_n_fc"]) if "qkick_p_fc" in x else None


def versus_dr0003(r4, pts):
    s = r4["schematic"]
    sides = binding_sides(pts, "schematic")
    got = {"qkick_fc_min": None if s["qkick_fc"] is None else s["qkick_fc"]["min"][1],
           "qkick_fc_max": None if s["qkick_fc"] is None else s["qkick_fc"]["max"][1],
           "binding_p_fc": None if sides is None else sides[0], "binding_n_fc": None if sides is None else sides[1],
           "points_over_target": s["points_over_target"], "points_over_stretch": s["points_over_stretch"]}
    return {"source": "spec/decision-records/0003-evidence-state-update-rows-1-4-5.md, Row 4",
            "binding_point": f"{BINDING[0]} / {BINDING[1]} V / {BINDING[2]} C",
            **{k: {"dr0003": QUOTED[k], "schematic_leg": v, "within": v is not None and round(v, 2) == QUOTED[k]}
               for k, v in got.items()}}


def port_record(path):
    """`{(process, volts, temp): {qkick_p_fc, qkick_n_fc, qkick_fc}}` of the klt-port schematic record."""
    out = {}
    for c in load(path)["corners"]:
        m = PORT_POINT.fullmatch(c["corner_id"])
        if not m:
            raise ValueError(f"{path.name}: unparseable corner {c['corner_id']!r}")
        out[(m[1], float(m[2]), int(m[3]))] = {x["name"]: x["value"] for x in c["measurements"]
                                               if x["name"] in ("qkick_p_fc", "qkick_n_fc", "qkick_fc")}
    return out


def versus_port(pts, path):
    """The schematic leg's two sides against the klt-port record, corner by corner."""
    rec = port_record(path)
    devs, outside, missing = [], [], []
    for p in pts:
        x = p["schematic"]
        ref = rec.get((canonical(p["corner"])[0], p["vdd"], p["temp"]))
        if "problem" in x or ref is None:
            missing.append(p["corner"])
            continue
        d = {k: (x[k] - ref[k]) / ref[k] for k in ("qkick_p_fc", "qkick_n_fc")}
        devs.append((p["corner"], d))
        if any(abs(v) > PORT_TOL for v in d.values()):
            outside.append({"corner": p["corner"], **{k: round(v, 6) for k, v in d.items()}})
    worst = max(((abs(v), c, k) for c, d in devs for k, v in d.items()), default=None)
    return {"source": path.relative_to(ROOT).as_posix(),
            "source_sha256": "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest(),
            "tolerance_relative": PORT_TOL, "sides_compared": 2 * len(devs),
            "corners_without_a_comparison": missing, "outside_tolerance": outside,
            "largest_relative_deviation": None if worst is None else {
                "side": worst[2], "corner": worst[1], "value": round(worst[0], 6)}}


def ranged_in(vals, outer, inner):
    """`ranged` of a value one level down: the least and the greatest x[outer][inner], with their corners."""
    pairs = [(c, x[outer][inner]) for c, x in vals]
    return {"min": min(pairs, key=lambda t: t[1]), "max": max(pairs, key=lambda t: t[1])} if pairs else None


def row4bc(pts):
    """Rows 4b and 4c from the composite keys, as corroboration of the statement of record."""
    out = {}
    for leg, _, _ in LEGS:
        res_ok, res_bad = split(pts, leg, residue_problem)
        all_ok, all_bad = split(pts, leg, instrument_problem)
        res = [(c, x["kick_sigdep_uv"]) for c, x in res_ok]
        out[leg] = {
            "residue_4b": {
                "points_valid": len(res_ok), "invalid": res_bad, "kick_sigdep_uv": ranged(res_ok, "kick_sigdep_uv"),
                "target_verdict": bound_verdict(res, RESIDUE["target_uv"], "uV") if res else "not established: no valid point",
                "stretch_verdict": bound_verdict(res, RESIDUE["stretch_uv"], "uV") if res else "not established: no valid point"},
            "peak_excursion_4c": {"kick_1k_peak_mv": ranged(all_ok, "kick_1k_peak_mv"),
                                  "kick_cm_uv": ranged(all_ok, "kick_cm_uv"), "invalid": all_bad},
            "floating_inputs_at_29ns_v": {m: ranged_in(all_ok, "floating_inputs_v", m)
                                          for m in ("bd0", "cd0", "bc0")},
            "corners_with_a_diagnostic": [{"corner": c, "diagnostics": x["diagnostics"]}
                                          for c, x in all_ok if x["diagnostics"]]}
    return out


def coverage(pts):
    out = {"note": "in-grid points where the bench's own probes read the corner back: vdd_meas at 25 ns against "
                   "the corner's supply, temp_meas (temper) against its temperature",
           "points_in_grid": sum(p["in_grid"] for p in pts)}
    for leg, _, _ in LEGS:
        ok, _ = split(pts, leg, instrument_problem)
        out[leg] = {"with_a_value": len(ok), "supply_verified": sum(x["supply_verified"] for _, x in ok),
                    "temperature_verified": sum(x["temperature_verified"] for _, x in ok)}
    return out


def jobs(env):
    """Per leg, the fleet jobs that ran it: one `remote` job, or the `fleet[]` a sharded run reports."""
    out = {}
    for leg, _, _ in LEGS:
        env_ = (((env["testbenches"][0].get("sides") or {}).get(leg) or {}).get("environment") or {})
        remote = env_.get("remote") or {}
        listed = remote.get("fleet") if isinstance(remote, dict) and remote.get("fleet") is not None else remote
        fleet = [j for j in (listed if isinstance(listed, list) else [listed]) if isinstance(j, dict)]
        out[leg] = {"jobs": [{k: j.get(k) for k in REMOTE} for j in fleet],
                    "runner_klt_version": fleet[0].get("runner_klt_version") if fleet else None,
                    "runner_compatibility": fleet[0].get("runner_compatibility") if fleet else None,
                    "request_features": (fleet[0].get("runner_request_features") or {}).get("status") if fleet else None,
                    "engine_version": env_.get("engine_version")}
    return out


def build(source):
    env = load(source)
    if not isinstance(env, dict) or not isinstance(env.get("delta"), list) or not env["delta"]:
        raise ValueError("envelope has no delta[] rows")
    if any(env.get(k) for k in ("unfinished", "backend_failure", "pin_count_mismatch", "pin_order_mismatch",
                                "flat_dut_mismatch")):
        raise ValueError("envelope has an unfinished leg or a netlist mismatch: not evidence of a comparison")
    mm = env.get("model_mismatch") or {}
    if mm.get("kind") not in (None, "count_only"):
        raise ValueError(f"model_mismatch {mm.get('kind')!r}: the two legs do not instantiate the same models")
    tb = env["testbenches"][0]
    rows, prefix = gather(env)
    names = tb["measurement_names"]
    if set(rows) - set(names) or any("." in n for n in names):
        raise ValueError("delta[] rows are not named as the request's measurements")
    pts = corners(rows, tb.get("sides") or {})
    r4a = row4a(pts)
    prov, ext, bb = env.get("provenance") or {}, env.get("extraction") or {}, env.get("body_bias") or {}
    return {
        "issue": 61,
        "purpose": "DR-0002 Row 4a, the injected charge, on the extracted netlist by the direct Q_kick instrument of "
                   "the klt sim port bench `kickback`, read from a klt pex envelope; nothing simulated",
        "source_envelope": source.name,
        "source_envelope_sha256": "sha256:" + hashlib.sha256(source.read_bytes()).hexdigest(),
        "request": {k: tb.get(k) for k in ("request", "request_sha256", "netlist", "netlist_sha256",
                                             "schematic_netlist", "schematic_netlist_sha256")},
        "spec_row_prefix": prefix,
        "envelope_status": env.get("status"),
        "envelope_counts": {k: env.get(k) for k in ("corner_count", "passed", "failed", "errored", "schematic_failed")},
        "klt_version": prov.get("klt_version"),
        "klt_git_commit": prov.get("klt_git_commit"),
        "layout_content_hash": (prov.get("input") or {}).get("content_hash"),
        "extracted_netlist_sha256": ext.get("netlist_sha256"),
        "extraction_model": {k: (ext.get("model") or {}).get(k)
                             for k in ("capacitance", "coupling", "resistance", "frequency")},
        "body_bias": {k: bb.get(k) for k in ("status", "unbiased_device_count")},
        "model_mismatch": mm.get("kind"),
        "model_mismatch_counts": mm.get("counts") or None,
        "legs": jobs(env),
        "bounds_quoted": BOUNDS,
        "row4a_charge": r4a,
        "schematic_leg_vs_dr0003": versus_dr0003(r4a, pts),
        "schematic_leg_vs_klt_port_record": versus_port(pts, ROOT / PORT_RECORD),
        "row4bc_corroboration": row4bc(pts),
        "coverage_5a": coverage(pts),
        "corners": pts,
    }


def span(r, unit, nd=2):
    return "none" if r is None else (
        f"{r['min'][1]:.{nd}f} {unit} ({r['min'][0]}) to {r['max'][1]:.{nd}f} {unit} ({r['max'][0]})")


def klt(entry):
    """One leg's own klt verdict of `qkick_fc`, with the engine diagnostics of that corner."""
    return entry["klt_status"]["qkick_fc"] + (f" ({', '.join(entry['diagnostics'])})" if entry["diagnostics"] else "")


def short(cid):
    proc, rest = cid.split("/novdd/")
    temp, vdd = rest.split("C/params:vdd_val=")
    return f"{proc} / {vdd} V / {temp} C"


def render_md(r, stem):
    r4, cov, bb = r["row4a_charge"], r["coverage_5a"], r["body_bias"]
    c = r["envelope_counts"]
    L = ["# DR-0002 Row 4a on the extracted netlist: the injected charge by the direct instrument (issue #61)", "",
         f"Derived only from `{r['source_envelope']}` (sha256 `{r['source_envelope_sha256']}`); nothing was simulated "
         "for this file and nothing ran locally. Regenerate with `python3 sim/comparator-pex/make_row4a_table.py "
         f"--check <fetched envelope> sim/comparator-pex/reports/{stem}`. Envelope: klt {r['klt_version']} (git "
         f"`{r['klt_git_commit']}`), status `{r['envelope_status']}`, {c['corner_count']} corners, {c['passed']} passed / "
         f"{c['failed']} failed / {c['errored']} errored, layout content hash `{r['layout_content_hash']}`, extracted "
         f"netlist sha256 `{r['extracted_netlist_sha256']}`, `body_bias` {bb['status']} ({bb['unbiased_device_count']} "
         f"unbiased devices), `model_mismatch` `{r['model_mismatch']}` (device counts differ between the two netlists: "
         "representation effects ride in the deltas with the parasitics).", "",
         "The bench is the klt sim port `kickback` (`sim/kltsim/benches.py`) on the klt-pex body "
         "`dut/tb_kickback_qkick.sp`: each branch-A input pin is reached through a 0 V ammeter whose current is "
         "integrated onto 1 pF, so `qkick_p_fc` and `qkick_n_fc` are the peak |q(t) - q(29 ns)| x 1e3 over 30 ... 45 ns "
         "on the + and the - input (1 kohm / 100 fF drive), and `qkick_fc` is their maximum, the worst side. The "
         "instrument was validated against known charge in `sim/klt-corner-verification/campaigns/20261009-issue78`.",
         "",
         "## Row 4a, injected charge", "",
         f"Target <= {CHARGE['target_fc']:g} fC/side, Stretch <= {CHARGE['stretch_fc']:g} fC/side, at every PVT point; "
         "met only if the worst valid point meets it. No bound is changed.", ""]
    for leg, _, _ in LEGS:
        s, own = r4[leg], r4[leg]["klt_own_limit"]
        L.append(f"- **{leg}**: {span(s['qkick_fc'], 'fC/side')} at {s['points_valid']} valid points; + input "
                 f"{span(s['qkick_p_fc'], 'fC/side')}, - input {span(s['qkick_n_fc'], 'fC/side')}. "
                 f"**Target: {s['target_verdict']}. Stretch: {s['stretch_verdict']}.** Over the Target at "
                 f"{s['points_over_target']} and over the Stretch at {s['points_over_stretch']} of the valid points.")
        if s["invalid"]:
            L.append(f"  - invalid points ({len(s['invalid'])}): "
                     + "; ".join(f"`{x['corner']}` ({x['why']})" for x in s["invalid"]) + ".")
        L.append(f"  - klt's own limit verdict on this leg agrees with the bound at {own['agrees_with_the_bound_at']} of "
                 f"{own['of']} valid points ({own['fail']} fail, {own['pass']} pass).")
        L.append(f"  - The estimator `kick_1k_peak_mv x 100 fF` reads {span(s['estimator_fc'], 'fC/side')}; the direct "
                 f"value is {span(s['direct_over_estimator'], 'x', 2)} of it.")
    if r4["out_of_grid"]:
        L.append(f"- Out of grid, ungraded: {', '.join(r4['out_of_grid'])}.")
    L.append(f"- Extracted minus schematic, the worst side of each, at the {r4['paired']['points']} points valid on "
             f"both legs: {span(r4['paired']['extracted_minus_schematic_fc'], 'fC/side')}; the extracted netlist "
             f"injects more at {r4['paired']['corners_with_extracted_higher']} of them.")
    v, w = r["schematic_leg_vs_dr0003"], r["schematic_leg_vs_klt_port_record"]
    worst = w["largest_relative_deviation"]
    L += ["", "## The schematic leg is the instrument DR-0003 measured with", "",
          f"- Against DR-0003's own text (the schematic leg and the quoted figure, both at 0.01 fC; "
          f"binding point {v['binding_point']}): "
          + "; ".join(f"`{k}` {v[k]['schematic_leg']} against {v[k]['dr0003']} "
                      f"({'within' if v[k]['within'] else 'OUTSIDE'})" for k in QUOTED) + ".",
          f"- Against the klt-port schematic record it quotes (`{w['source']}`, {w['sides_compared']} sides at "
          f"{w['sides_compared'] // 2} corners, tolerance {w['tolerance_relative']:g} relative): the largest deviation "
          f"is {worst['value']:.4%} on "
          f"`{worst['side']}` at `{worst['corner']}`; {len(w['outside_tolerance'])} sides sit outside the tolerance."
          + (f" Without a comparison: {', '.join(w['corners_without_a_comparison'])}."
             if w["corners_without_a_comparison"] else "")
          + " The record was made by another client and engine build; this agreement is what makes the extracted "
          "leg of this envelope a reading of the same instrument.", "",
          "## Rows 4b and 4c from the same envelope (corroboration; the statement of record is "
          "`row45-grid.pvt.20261206.md`)", ""]
    for leg, _, _ in LEGS:
        s, f = r["row4bc_corroboration"][leg], r["row4bc_corroboration"][leg]["floating_inputs_at_29ns_v"]
        L.append(f"- **{leg}**: signal-dependent residue {span(s['residue_4b']['kick_sigdep_uv'], 'uV')} at "
                 f"{s['residue_4b']['points_valid']} valid points; Target: {s['residue_4b']['target_verdict']}; "
                 f"Stretch: {s['residue_4b']['stretch_verdict']}. Peak excursion "
                 f"{span(s['peak_excursion_4c']['kick_1k_peak_mv'], 'mV')}.")
        for x in s["residue_4b"]["invalid"]:
            L.append(f"  - invalid for the residue: `{x['corner']}` ({x['why']}).")
        for x in s["corners_with_a_diagnostic"]:
            L.append(f"  - `{x['corner']}` carries the engine diagnostic `{', '.join(x['diagnostics'])}`.")
        L.append(f"  - Floating-input branches at 29 ns, before the decision: the +100 mV branch's differential `cd0` "
                 f"{span(f['cd0'], 'V', 4)}; the +1 mV branch's `bd0` {span(f['bd0'], 'V', 6)} and its common mode "
                 f"`bc0` {span(f['bc0'], 'V', 4)}.")
    L += ["", "## Row 5a coverage from this bench", "",
          f"- Of {cov['points_in_grid']} in-grid points, the supply probe agrees with the corner at "
          f"{cov['schematic']['supply_verified']} (schematic) and {cov['extracted']['supply_verified']} (extracted), "
          f"the temperature probe at {cov['schematic']['temperature_verified']} and "
          f"{cov['extracted']['temperature_verified']}. This is the first klt-pex request that carries a "
          "temperature probe.", "", "## Run", ""]
    for leg, _, _ in LEGS:
        lg = r["legs"][leg]
        L.append(f"- **{leg}** leg: runner klt {lg['runner_klt_version']} (`{lg['runner_compatibility']}`, request "
                 f"features `{lg['request_features']}`), engine ngspice {lg['engine_version']}; jobs "
                 + ", ".join(f"`{j['job_id']}` {j['state']} exit {j['exit_code']} in {j['elapsed_seconds']} s "
                             f"({j['instance_type']} {j['lifecycle']}, {j['availability_zone']})" for j in lg["jobs"])
                 + ".")
    L += ["", "| corner | Q + sch | Q - sch | Q sch | Q + ext | Q - ext | Q ext | peak sch / ext (mV) | direct over "
          "estimator sch / ext | charge gate sch / ext | klt's own verdict sch / ext |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for p in r["corners"]:
        if any("problem" in p[leg] for leg, _, _ in LEGS):
            L.append(f"| {short(p['corner'])} | - | - | - | - | - | - | - | - | - | "
                     f"{p['schematic'].get('problem', 'ok')} / {p['extracted'].get('problem', 'ok')} | - |")
            continue
        s, x = p["schematic"], p["extracted"]
        L.append(f"| {short(p['corner'])} | {s['qkick_p_fc']:.2f} | {s['qkick_n_fc']:.2f} | {s['qkick_fc']:.2f} | "
                 f"{x['qkick_p_fc']:.2f} | {x['qkick_n_fc']:.2f} | {x['qkick_fc']:.2f} | "
                 f"{s['kick_1k_peak_mv']:.2f} / {x['kick_1k_peak_mv']:.2f} | "
                 f"{s['direct_over_estimator']:.2f} / {x['direct_over_estimator']:.2f} | "
                 f"{'ok' if s['charge_gate_ok'] else 'FAILED'} / {'ok' if x['charge_gate_ok'] else 'FAILED'} | "
                 f"{klt(s)} / {klt(x)} |")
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
