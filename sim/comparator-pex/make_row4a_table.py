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
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True  # --check must leave the tree untouched
sys.path.insert(0, str(HERE))  # also under `python3 -I`
from make_delta_table import FIELDS, canonical, in_grid, load_hashed  # noqa: E402
from make_mc_grid import bound_verdict  # noqa: E402
from make_row45_table import ranged, split  # noqa: E402
from report_writer import write_pair  # noqa: E402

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
INSTRUMENT = ("qkick_fc", *(name for name, _ in SIDES), *(n for _, nodes in SIDES for n in nodes))
NEED = (*INSTRUMENT, "kick_1k_peak_mv", "kick_sigdep_uv", "kick_cm_uv", "vdd_meas", "temp_meas",
        "bd0", "cd0", "bc0", CHARGE_GATE, *RESIDUE_GATES)
GRADED = ("qkick_fc", "kick_sigdep_uv", CHARGE_GATE, *RESIDUE_GATES)
# The klt-port schematic record DR-0003 quotes for the direct Q_kick, and what its text says of it.
PORT_RECORD = "sim/klt-corner-verification/campaigns/20261009-d73a9ac/kickback.envelope.json"
PORT_POINT = re.compile(r"mos_(\w+)/([0-9.]+)V/(-?\d+)C")
PORT_TOL = 0.002  # relative, per side per corner: the fleet's engine build is not the record's
BINDING = ("ff", "1.32", 125)  # DR-0003's binding point, `ff_125c_1.32v`
QUOTED = {"qkick_fc_min": 23.58, "qkick_fc_max": 31.46, "binding_p_fc": 30.87, "binding_n_fc": 31.46,
          "points_over_target": 39, "points_over_stretch": 45}
REMOTE = ("job_id", "provider", "instance_type", "availability_zone", "lifecycle", "state", "exit_code", "elapsed_seconds",
          "client_submitted_at", "client_status_terminal_at")


def envelope(source):
    """(the envelope at `source`, its `model_mismatch`, the sha256 of the bytes it was parsed from), once it is one
    complete comparison: `delta[]` rows, no unfinished leg or netlist mismatch, and a model mismatch that is absent
    or `count_only`, the device counts that differ between the two netlists. Anything else is refused; Row 5b reads
    its envelope through here too. The envelope is read once (issue #651), so the digest describes the bytes the
    rows came from whatever happens to the file afterwards."""
    env, sha = load_hashed(source)
    if not isinstance(env, dict) or not isinstance(env.get("delta"), list) or not env["delta"]:
        raise ValueError("envelope has no delta[] rows")
    if any(env.get(k) for k in ("unfinished", "backend_failure", "pin_count_mismatch", "pin_order_mismatch",
                                "flat_dut_mismatch")):
        raise ValueError("envelope has an unfinished leg or a netlist mismatch: not evidence of a comparison")
    mm = env.get("model_mismatch") or {}
    if mm.get("kind") not in (None, "count_only"):
        raise ValueError(f"model_mismatch {mm.get('kind')!r}: the two legs do not instantiate the same models")
    return env, mm, sha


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
    x = {m: r[value] if r is not None else None for m, r in got.items()}
    peak = x["kick_1k_peak_mv"]
    est = peak * 1e-3 * C_IN_F * 1e15 if peak is not None and peak > 0 else None
    q = x["qkick_fc"]
    gates = {g: x[g] for g in (CHARGE_GATE, *RESIDUE_GATES)}
    result = {
        "qkick_p_fc": x["qkick_p_fc"], "qkick_n_fc": x["qkick_n_fc"], "qkick_fc": q,
        "sides_consistent": all(x[m] is not None for m in ("qkick_fc", "qkick_p_fc", "qkick_n_fc"))
                            and abs(q - max(x["qkick_p_fc"], x["qkick_n_fc"])) <= SIDE_TOL_FC,
        "nodes_consistent": all(all(x[m] is not None for m in (name, *nodes))
                                and abs(x[name] - side_fc(x, nodes)) <= NODE_TOL_FC for name, nodes in SIDES),
        "kick_1k_peak_mv": peak, "q_kick_est_fc": est,
        "direct_over_estimator": q / est if q is not None and est is not None else None,
        "kick_sigdep_uv": x["kick_sigdep_uv"], "kick_cm_uv": x["kick_cm_uv"],
        "gates_v_over_v": gates,
        "charge_gate_ok": gates[CHARGE_GATE] is not None and gates[CHARGE_GATE] >= GATE_MIN,
        "residue_gates_ok": all(gates[g] is not None and gates[g] >= GATE_MIN for g in RESIDUE_GATES),
        "supply_verified": p["vdd"] is not None and x["vdd_meas"] is not None
                           and abs(x["vdd_meas"] - p["vdd"]) <= SUPPLY_TOL_V,
        "temperature_verified": p["temp"] is not None and x["temp_meas"] is not None
                                and abs(x["temp_meas"] - p["temp"]) <= TEMP_TOL_C,
        "vdd_meas": x["vdd_meas"], "temp_meas": x["temp_meas"],
        "floating_inputs_v": {m: x[m] for m in ("bd0", "cd0", "bc0")},
        "klt_status": {m: got[m][status] if got[m] is not None else None for m in GRADED},
        "diagnostics": sorted(diagnostics),
    }
    missing = [m for m in NEED if x[m] is None]
    if missing:
        result["missing"] = missing
    return result


def corners(rows, sides):
    """The per-corner entries, each leg carrying the diagnostic codes klt reported for that corner."""
    diag = {leg: {c["corner_id"]: sorted(d.get("code") or d.get("message", "") for d in c.get("diagnostics") or [])
                  for c in ((sides.get(leg) or {}).get("corners") or [])} for leg, _, _ in LEGS}
    pts = points(rows)
    for p in pts:
        for leg, value, status in LEGS:
            p[leg] = leg_entry(rows, p["corner"], value, status, p, diag[leg].get(p["corner"], ()))
    return pts


def missing_problem(x, names):
    missing = [m for m in x.get("missing", ()) if m in names]
    return "no value for " + ", ".join(missing) if missing else None


def instrument_problem(x):
    missing = missing_problem(x, INSTRUMENT)
    if missing:
        return missing
    if not x["sides_consistent"]:
        return "qkick_fc disagrees with the maximum of its sides"
    return None if x["nodes_consistent"] else "a side disagrees with its q nodes"


def charge_gate_problem(x):
    missing = missing_problem(x, (CHARGE_GATE, "vdd_meas", "temp_meas"))
    if missing:
        return missing
    if not x["supply_verified"]:
        return "supply probe disagrees with the corner"
    if not x["temperature_verified"]:
        return "temperature probe disagrees with the corner"
    if not x["charge_gate_ok"]:
        return f"decision gate {CHARGE_GATE} below {GATE_MIN}"
    return None


def charge_problem(x):
    return instrument_problem(x) or charge_gate_problem(x)


def residue_problem(x):
    missing = missing_problem(x, ("kick_sigdep_uv", *RESIDUE_GATES))
    if missing:
        return missing
    failed = [g for g in RESIDUE_GATES if x["gates_v_over_v"][g] < GATE_MIN]
    return f"decision gate {', '.join(failed)} below {GATE_MIN}" if failed else None


def own_limit(ok):
    """klt's own pass or fail of `qkick_fc` against the request's limit at the charge-valid points."""
    status = Counter(x["klt_status"]["qkick_fc"] for _, x in ok)
    agrees = sum(x["klt_status"]["qkick_fc"] == ("fail" if x["qkick_fc"] > CHARGE["target_fc"] else "pass")
                 for _, x in ok)
    return {"limit_fc": CHARGE["target_fc"], "pass": status["pass"], "fail": status["fail"],
            "other": len(ok) - status["pass"] - status["fail"],
            "agrees_with_the_bound_at": agrees, "of": len(ok)}


def available_range(entries, key):
    """Range of one measurement over the entries that supplied it."""
    return ranged([(c, x) for c, x in entries if x[key] is not None], key)


def row4a(pts):
    out = {"out_of_grid": [p["corner"] for p in pts if not p["in_grid"]],
           "points_in_grid": sum(p["in_grid"] for p in pts)}
    for leg, _, _ in LEGS:
        ok, bad = split(pts, leg, charge_problem)
        est_ok, _ = split(pts, leg, charge_gate_problem)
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
            "klt_own_limit": own_limit(ok),
            "estimator_fc": available_range(est_ok, "q_kick_est_fc"),
            "direct_over_estimator": available_range(ok, "direct_over_estimator"),
        }
    paired = [(p["corner"], p["extracted"]["qkick_fc"] - p["schematic"]["qkick_fc"]) for p in pts
              if p["in_grid"] and all(charge_problem(p[leg]) is None for leg, _, _ in LEGS)]
    out["paired"] = {
        "statistic": "qkick_fc extracted minus schematic at the points valid on both legs, the worst side of each",
        "points": len(paired),
        "extracted_minus_schematic_fc": ranged([(c, {"d": d}) for c, d in paired], "d"),
        "corners_with_extracted_higher": sum(d > 0 for _, d in paired)}
    return out


def binding_sides(pts, leg):
    """(qkick_p_fc, qkick_n_fc) at DR-0003's binding point on `leg`, or None."""
    key = canonical(f"{BINDING[0]}/{BINDING[1]}V/{BINDING[2]}C")
    x = next((p[leg] for p in pts if canonical(p["corner"]) == key), {})
    return (x["qkick_p_fc"], x["qkick_n_fc"]) if "qkick_p_fc" in x else None


def versus_dr0003(r4, pts):
    s = r4["schematic"]
    sides = binding_sides(pts, "schematic")
    got = {"qkick_fc_min": None if s["qkick_fc"] is None else s["qkick_fc"]["min"][1],
           "qkick_fc_max": None if s["qkick_fc"] is None else s["qkick_fc"]["max"][1],
           "binding_p_fc": None if sides is None else sides[0], "binding_n_fc": None if sides is None else sides[1],
           "points_over_target": s["points_over_target"] if s["points_valid"] else None,
           "points_over_stretch": s["points_over_stretch"] if s["points_valid"] else None}
    return {"source": "spec/decision-records/0003-evidence-state-update-rows-1-4-5.md, Row 4",
            "binding_point": f"{BINDING[0]} / {BINDING[1]} V / {BINDING[2]} C",
            **{k: {"dr0003": QUOTED[k], "schematic_leg": v, "within": v is not None and round(v, 2) == QUOTED[k]}
               for k, v in got.items()}}


def port_record(path):
    """`({(process, volts, temp): {qkick_p_fc, qkick_n_fc, qkick_fc}}, "sha256:<hex>")` of the klt-port schematic
    record: the mapping, and the digest of the one buffer it was parsed from (issue #651)."""
    record, sha = load_hashed(path)
    out = {}
    for c in record["corners"]:
        m = PORT_POINT.fullmatch(c["corner_id"])
        if not m:
            raise ValueError(f"{path.name}: unparseable corner {c['corner_id']!r}")
        out[(m[1], float(m[2]), int(m[3]))] = {x["name"]: x["value"] for x in c["measurements"]
                                               if x["name"] in ("qkick_p_fc", "qkick_n_fc", "qkick_fc")}
    return out, sha


def versus_port(pts, path):
    """The schematic leg's two sides against the klt-port record, corner by corner."""
    rec, sha = port_record(path)
    devs, outside, missing = [], [], []
    for p in pts:
        x = p["schematic"]
        ref = rec.get((canonical(p["corner"])[0], p["vdd"], p["temp"])) or {}
        absent = []
        for side, _ in SIDES:
            if x[side] is None or ref.get(side) in (None, 0):
                absent.append(side)
                continue
            deviation = (x[side] - ref[side]) / ref[side]
            devs.append((abs(deviation), p["corner"], side))
            if abs(deviation) > PORT_TOL:
                outside.append({"corner": p["corner"], "side": side, "relative_deviation": deviation})
        if absent:
            missing.append({"corner": p["corner"], "sides": absent})
    worst = max(devs, default=None)
    return {"source": path.relative_to(ROOT).as_posix(),
            "source_sha256": sha,
            "tolerance_relative": PORT_TOL, "sides_compared": len(devs),
            "corners_without_a_comparison": [m["corner"] for m in missing if len(m["sides"]) == len(SIDES)],
            "uncompared_sides": missing, "outside_tolerance": outside,
            "largest_relative_deviation": None if worst is None else {
                "side": worst[2], "corner": worst[1], "value": worst[0]}}


def row4bc(pts):
    """Rows 4b and 4c from the composite keys, as corroboration of the statement of record."""
    out = {}
    for leg, _, _ in LEGS:
        res_ok, res_bad = split(pts, leg, residue_problem)
        entries, _ = split(pts, leg)
        peaks, peak_bad = split(pts, leg, lambda x: missing_problem(x, ("kick_1k_peak_mv",)))
        floating = [(c, x["floating_inputs_v"]) for c, x in entries]
        res = [(c, x["kick_sigdep_uv"]) for c, x in res_ok]
        out[leg] = {
            "residue_4b": {
                "points_valid": len(res_ok), "invalid": res_bad, "kick_sigdep_uv": ranged(res_ok, "kick_sigdep_uv"),
                "target_verdict": bound_verdict(res, RESIDUE["target_uv"], "uV") if res else "not established: no valid point",
                "stretch_verdict": bound_verdict(res, RESIDUE["stretch_uv"], "uV") if res else "not established: no valid point"},
            "peak_excursion_4c": {"kick_1k_peak_mv": ranged(peaks, "kick_1k_peak_mv"),
                                  "kick_cm_uv": available_range(entries, "kick_cm_uv"),
                                  "invalid": peak_bad},
            "floating_inputs_at_29ns_v": {m: available_range(floating, m) for m in ("bd0", "cd0", "bc0")},
            "corners_with_a_diagnostic": [{"corner": c, "diagnostics": x["diagnostics"]}
                                          for c, x in entries if x["diagnostics"]]}
    return out


def coverage(pts):
    out = {"note": "in-grid points where the bench's own probes read the corner back: vdd_meas at 25 ns against "
                   "the corner's supply, temp_meas (temper) against its temperature",
           "points_in_grid": sum(p["in_grid"] for p in pts)}
    for leg, _, _ in LEGS:
        ok, _ = split(pts, leg)
        both = sum(x["vdd_meas"] is not None and x["temp_meas"] is not None for _, x in ok)
        out[leg] = {"with_a_value": both, "supply_verified": sum(x["supply_verified"] for _, x in ok),
                    "temperature_verified": sum(x["temperature_verified"] for _, x in ok)}
    return out


def jobs(env):
    """Per leg, the fleet jobs that ran it: one `remote` job, or the `fleet[]` a sharded run reports."""
    out = {}
    for leg, _, _ in LEGS:
        env_ = (((env["testbenches"][0].get("sides") or {}).get(leg) or {}).get("environment") or {})
        remote = env_.get("remote") or {}
        listed = remote.get("fleet") if isinstance(remote, dict) and remote.get("fleet") is not None else remote
        fleet = [j for j in (listed if isinstance(listed, list) else [listed]) if isinstance(j, dict) and j.get("job_id")]
        out[leg] = {"backend": env_.get("backend"), "engine_host": env_.get("engine_host"),
                    "jobs": [{k: j.get(k) for k in REMOTE} for j in fleet],
                    "runner_klt_version": fleet[0].get("runner_klt_version") if fleet else None,
                    "runner_compatibility": fleet[0].get("runner_compatibility") if fleet else None,
                    "request_features": (fleet[0].get("runner_request_features") or {}).get("status") if fleet else None,
                    "engine": env_.get("engine"), "engine_version": env_.get("engine_version")}
    return out


def provenance(source, env, mm, sha, prefix):
    """The report fields that identify the run behind an envelope, shared with Row 5b."""
    tb = env["testbenches"][0]
    prov, ext, bb = env.get("provenance") or {}, env.get("extraction") or {}, env.get("body_bias") or {}
    return {
        "source_envelope": source.name,
        "source_envelope_sha256": sha,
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
    }


def build(source):
    env, mm, sha = envelope(source)
    tb = env["testbenches"][0]
    rows, prefix = gather(env)
    names = tb["measurement_names"]
    if set(rows) - set(names) or any("." in n for n in names):
        raise ValueError("delta[] rows are not named as the request's measurements")
    pts = corners(rows, tb.get("sides") or {})
    r4a = row4a(pts)
    return {
        "issue": 61,
        "purpose": "DR-0002 Row 4a, the injected charge, on the extracted netlist by the direct Q_kick instrument of "
                   "the klt sim port bench `kickback`, read from a klt pex envelope; nothing simulated",
        **provenance(source, env, mm, sha, prefix),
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
    return (entry["klt_status"]["qkick_fc"] or "unavailable") + (f" ({', '.join(entry['diagnostics'])})" if entry["diagnostics"] else "")


def short(cid):
    point = canonical(cid)
    if len(point) != 3:
        return cid
    proc, vdd, temp = point
    return f"{proc} / {vdd} V / {temp} C"


def number(value):
    return "-" if value is None else f"{value:.2f}"


def gate_status(entry):
    if entry["gates_v_over_v"][CHARGE_GATE] is None:
        return "-"
    return "ok" if entry["charge_gate_ok"] else "FAILED"


def render_md(r, stem):
    r4, cov, bb = r["row4a_charge"], r["coverage_5a"], r["body_bias"]
    c = r["envelope_counts"]
    mismatch = (" (device counts differ between the two netlists: representation effects ride in the deltas "
                "with the parasitics)" if r["model_mismatch"] == "count_only" else "")
    L = ["# DR-0002 Row 4a on the extracted netlist: the injected charge by the direct instrument (issue #61)", "",
         f"Derived only from `{r['source_envelope']}` (sha256 `{r['source_envelope_sha256']}`); nothing was simulated "
         "for this file. Regenerate with `python3 sim/comparator-pex/make_row4a_table.py "
         f"--check <fetched envelope> sim/comparator-pex/reports/{stem}`. Envelope: klt {r['klt_version']} (git "
         f"`{r['klt_git_commit']}`), status `{r['envelope_status']}`, {c['corner_count']} corners, {c['passed']} passed / "
         f"{c['failed']} failed / {c['errored']} errored, layout content hash `{r['layout_content_hash']}`, extracted "
         f"netlist sha256 `{r['extracted_netlist_sha256']}`, `body_bias` {bb['status']} ({bb['unbiased_device_count']} "
         f"unbiased devices), `model_mismatch` `{r['model_mismatch']}`{mismatch}.", "",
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
                 f"{own['of']} valid points ({own['fail']} fail, {own['pass']} pass, {own['other']} other).")
        L.append(f"  - The estimator `kick_1k_peak_mv x 100 fF` reads {span(s['estimator_fc'], 'fC/side')}; the direct "
                 f"value is {span(s['direct_over_estimator'], 'x', 2)} of it.")
    if r4["out_of_grid"]:
        L.append(f"- Out of grid, ungraded: {', '.join(r4['out_of_grid'])}.")
    L.append(f"- Extracted minus schematic, the worst side of each, at the {r4['paired']['points']} points valid on "
             f"both legs: {span(r4['paired']['extracted_minus_schematic_fc'], 'fC/side')}; the extracted netlist "
             f"injects more at {r4['paired']['corners_with_extracted_higher']} of them.")
    v, w = r["schematic_leg_vs_dr0003"], r["schematic_leg_vs_klt_port_record"]
    worst = w["largest_relative_deviation"]
    quoted = []
    for key in QUOTED:
        item = v[key]
        value = item["schematic_leg"]
        verdict = "within" if item["within"] else "OUTSIDE"
        comparison = f"{value} against {item['dr0003']} ({verdict})" if value is not None else "unavailable"
        quoted.append(f"`{key}` {comparison}")
    L += ["", "## Schematic comparison with DR-0003", "",
          f"- Against DR-0003's own text ({r4['schematic']['points_valid']} valid schematic points, "
          f"charges compared at 0.01 fC, binding point {v['binding_point']}): "
          + "; ".join(quoted) + "."]
    comparison = (f"{w['sides_compared']} sides compared, {len(w['outside_tolerance'])} outside "
                  f"the {w['tolerance_relative']:g} relative tolerance. "
                  f"The largest deviation is {worst['value']:.4%} on `{worst['side']}` at `{worst['corner']}`."
                  if worst else "No schematic sides could be compared.")
    L.append(f"- Against the klt-port schematic record (`{w['source']}`): {comparison}")
    if w["uncompared_sides"]:
        L.append("  - Unavailable comparisons: " + "; ".join(
            f"`{m['corner']}` ({', '.join(m['sides'])})" for m in w["uncompared_sides"]) + ".")
    L += ["",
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
        location = lg["engine_host"] or ("remote" if lg["jobs"] else "unknown")
        run = f"- **{leg}** leg: execution location `{location}`."
        providers = sorted({j["provider"] for j in lg["jobs"] if j["provider"]})
        backend = lg["backend"] or ", ".join(providers)
        if backend:
            run += f" Backend `{backend}`."
        engine = " ".join(str(v) for v in (lg["engine"], lg["engine_version"]) if v is not None)
        if engine:
            run += f" Engine {engine}."
        if lg["jobs"]:
            run += (f" Runner klt {lg['runner_klt_version']} (`{lg['runner_compatibility']}`, request "
                    f"features `{lg['request_features']}`), jobs "
                    + ", ".join(f"`{j['job_id']}` {j['state']} exit {j['exit_code']} in {j['elapsed_seconds']} s "
                                f"({j['instance_type']} {j['lifecycle']}, {j['availability_zone']})" for j in lg["jobs"])
                    + ".")
        L.append(run)
    L += ["", "| corner | Q + sch | Q - sch | Q sch | Q + ext | Q - ext | Q ext | peak sch / ext (mV) | direct over "
          "estimator sch / ext | charge gate sch / ext | klt's own verdict sch / ext |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for p in r["corners"]:
        s, x = p["schematic"], p["extracted"]
        cells = [short(p["corner"])]
        for entry in (s, x):
            cells.extend(number(entry[key]) for key in ("qkick_p_fc", "qkick_n_fc", "qkick_fc"))
        for key in ("kick_1k_peak_mv", "direct_over_estimator"):
            cells.append(f"{number(s[key])} / {number(x[key])}")
        cells.extend((f"{gate_status(s)} / {gate_status(x)}", f"{klt(s)} / {klt(x)}"))
        L.append("| " + " | ".join(cells) + " |")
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
    return write_pair(r, render_md, stem, check)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
