#!/usr/bin/env python3
"""State DR-0002 Row 5b on the extracted netlist from a `klt pex` envelope of the klt-port regeneration bench (issue #61).

usage: make_row5b_table.py <pex_envelope.json> <out_stem>
       make_row5b_table.py --check <pex_envelope.json> <out_stem>

<pex_envelope.json> is a collected `klt pex` report of requests/regeneration_pavg.{nominal,pvt}.json: the klt sim
port bench `regeneration` (sim/kltsim/benches.py) run through `klt pex`. It is the only bench that measures the
average power of DR-0002 Row 5b: `p_avg_uw`, the average of -v(vdda) x i(vsupa) over one full 30 ns cycle (30 ... 60 ns)
on instance A's own supply, so the core and its own tail-bias reference branch are both inside it, as the row's
condition names them. The envelope's bytes are stored, not committed (issue #318): fetch them with
`klt artifact get <manifest>#<name>` before --check. Writes <out_stem>.json and <out_stem>.md (new files only;
refuses to overwrite); --check regenerates in memory and compares with the committed pair. Nothing is simulated
and no bound is changed.

Row 5b (sim/klt-corner-verification/rows.json 5b): p_avg_uw at every PVT point. DR-0002 ratifies no Target-column
power bound (DR-0003, Row 5); the Stretch is <= 20 uW, met only if the worst valid point meets it. A point is valid
only with the instrument consistent (p_avg_uw is p_avg x 1e6 of the same run), both supply probes agreeing with
the corner (vdd, and vdda, the supply the power is integrated on), the temperature probe agreeing, instance A's
decision gates correct (dout_od50_first <= 0.1 and dout_od50_end >= 0.9: the row's "one decision that flips the
held output"), and no engine diagnostic at that corner. A measurement that produced no value is not an engine
diagnostic; neither is the `Error in netlist line no. N, new internal line no. M:` wrapper that klt codes
`ngspice_fatal` and strips of its cause (klayout-tools#6401), the echo of a `.meas ... param` card depending on a
measurement without a value, but only beside the failed `td_c` measurement of this bench (the same corner's `td_c`
"produced no value"); a header with no such chain, and a corner whose unit klt did not report, are invalid points,
on Rows 3a to 3c as on Row 5b. Both are reported per corner; any other diagnostic code is an engine diagnostic.

Three checks tie the envelope to the instrument and to the ratified schematic record, and each is recorded with
the statement:

  instrument        p_avg_uw equals p_avg x 1e6 at every point
  schematic record  the schematic leg against the klt-port schematic record (campaigns/20261009-d73a9ac/
                    regeneration.envelope.json): p_avg_uw and i_static_ua corner by corner
  decision records  the least and the worst schematic power, where DR-0003 quotes them; the static current at the
                    two corners DR-0002 names for it

The static part (i_static_ua x supply, the 25 ... 29 ns current) and the cycle average above it are reported beside
the row on each leg; neither is the row's statistic. Rows 3a to 3c are restated from the same envelope as
corroboration only: their statement of record is batch-extracted-grid.pvt.20261206.md. Row 5a coverage is this
bench's supply and temperature probes.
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
from make_delta_table import canonical, load  # noqa: E402
from make_mc_grid import bound_verdict  # noqa: E402
from make_row4a_table import gather, jobs, points  # noqa: E402
from make_row45_table import split  # noqa: E402

ROOT = HERE.parents[1]
LEGS = (("schematic", "schematic_value", "schematic_status"),
        ("extracted", "extracted_value", "extracted_status"))
UW_TOL = 1e-9  # p_avg_uw is p_avg x 1e6: param cards of one run
SUPPLY_TOL_V = 1e-3
TEMP_TOL_C = 0.5
CYCLE_NS = 30.0  # the strobe period: 1 uW sustained over it is 30 fJ
# DR-0002 Row 5 and the decision-polarity gates of its bench, restated in
# sim/klt-corner-verification/rows.json and sim/kltsim/benches.py (tests cross-check all three).
POWER = {"stretch_uw": 20.0}
FIRST_MAX = 0.1  # dout_*_first: the held answer is the opposite one before the input flips
END_MIN = 0.9  # dout_*_end: the instance has decided once the strobe has fallen
POWER_GATES = ("dout_od50_first", "dout_od50_end")  # instance A, the integrated supply: the row's own condition
BOUNDS = {"power_stretch_uw": 20.0, "power_target_uw": None, "decision_gate_first_max": 0.1,
          "decision_gate_end_min": 0.9, "source": "spec/decision-records/0002 and 0003"}
# Rows 3a to 3c of the same bench (corroboration only): id, measurement, Target, unit, gates, as rows.json has them.
ROW3 = (("3a", "td_od50_ns", 1.5, "ns", ("dout_od50_first", "dout_od50_end")),
        ("3b", "tau_ps", 250.0, "ps", ("dout_od1_first", "dout_od1_end", "dout_od01_first", "dout_od01_end")),
        ("3c", "td_od01_ns", 2.0, "ns", ("dout_od01_first", "dout_od01_end")))
ROW3_MEAS = tuple(name for _, name, _, _, _ in ROW3)
INSTRUMENT = ("p_avg", "p_avg_uw")
PROBES = ("vdd_meas", "vdda_meas", "temp_meas")
GATE_MEAS = ("dout_od50_first", "dout_od50_end", "dout_od1_first", "dout_od1_end", "dout_od01_first", "dout_od01_end")
NEED = (*INSTRUMENT, "i_static_ua", *PROBES, *GATE_MEAS, *ROW3_MEAS)
GRADED = (*INSTRUMENT, *GATE_MEAS, "td_od50_ns", "td_od01_ns", "tau_ps")
# The klt-port schematic record (klt 0.5.0, 2026-10-09) and what the decision records quote of it.
PORT_RECORD = "sim/klt-corner-verification/campaigns/20261009-d73a9ac/regeneration.envelope.json"
PORT_POINT = re.compile(r"mos_(\w+)/vsup=([0-9.]+)_vsupa=([0-9.]+)V/(-?\d+)C")
PORT_KEYS = ("p_avg_uw", "i_static_ua")
PORT_TOL = 0.002  # relative, per quantity per corner: the fleet's engine build is not the record's
DR0003 = "spec/decision-records/0003-evidence-state-update-rows-1-4-5.md"
DR0002 = "spec/decision-records/0002-target-spec-ratification.md"
# key -> (quoted value, nd, source, the corner it is quoted at or None)
QUOTED = {"p_avg_uw_min": (27.90, 2, DR0003, canonical("ss/1.08V/-40C")),  # `ss_-40c_1.08v` in the port's grading
          "p_avg_uw_max": (38.78, 2, DR0003, canonical("ff/1.32V/125C")),  # `ff_125c_1.32v`
          "i_static_ua_min": (20.22, 2, DR0002, canonical("ss/1.32V/-40C")),  # `ss_-40c_1.32v`
          "i_static_ua_max": (20.83, 2, DR0002, canonical("ff/1.32V/125C"))}  # `ff_125c_1.32v`
NO_VALUE = re.compile(r"measurement '(\w+)' produced no value")
# ngspice prints this around any command of a .control block that failed, cause on the next line. klt keeps the
# first line as `ngspice_fatal` and drops the cause, so a `.meas ... param` card that depends on a measurement
# without a value ("Undefined parameter [td_c]") reads like a simulator crash in the envelope. It is the echo of the
# `measurement` diagnostic beside it, not an engine failure; any other code is.
WRAPPER = re.compile(r"Error in netlist line no\. \d+, new internal line no\. \d+:")
# The one demonstrated failed chain on this bench: `.meas td_c` finds no crossing at the 0.1 mV overdrive, and the
# `.meas ... param` cards computed from it (td_od01_ns, tau_ps, resolve_decades) cannot be evaluated. The wrapper is
# an echo only beside this measurement's own `measurement` diagnostic; anywhere else it is an unexplained fatal.
CHAIN_ROOT = "td_c"
RAW = re.compile(r"\w+/novdd/-?\d+C/params:vdd_val=[0-9.]+")  # klt's corner id on the vdd_val param axis


def verdict(values, limit, unit):
    """make_mc_grid.bound_verdict, each corner written the way this table writes it."""
    return RAW.sub(lambda m: short(m[0]), bound_verdict(values, limit, unit)) if values else "not established: no valid point"


def gate_limits(name):
    """The bench's own polarity check for one `dout_*_first` / `dout_*_end` gate."""
    return {"max": FIRST_MAX} if name.endswith("_first") else {"min": END_MIN}


def within(v, limits):
    return v is not None and all(v <= b if how == "max" else v >= b for how, b in limits.items())


def classes(diagnostics):
    """klt's diagnostics of one corner, by what they say: (engine codes, measurements without a value, wrappers)."""
    engine, no_value, wrapped = [], [], 0
    for d in diagnostics:
        if not isinstance(d, dict):
            engine.append("unknown")
            continue
        code, message = d.get("code") or "unknown", d.get("message") or ""
        if code == "measurement":
            m = NO_VALUE.match(message)
            no_value.append(m[1] if m else message)
        elif code == "ngspice_fatal" and WRAPPER.fullmatch(message):
            wrapped += 1
        else:
            engine.append(code)
    if wrapped and CHAIN_ROOT not in no_value:  # a header with no failed td_c chain beside it explains nothing
        engine.append("ngspice_fatal")
        wrapped = 0
    return sorted(set(engine)), sorted(set(no_value)), wrapped


def leg_entry(rows, cid, value, status, p, diagnostics=()):
    got = {m: rows.get(m, {}).get(cid) for m in NEED}
    x = {m: r[value] if r is not None else None for m, r in got.items()}
    static = None if x["i_static_ua"] is None or p["vdd"] is None else x["i_static_ua"] * p["vdd"]
    above = None if x["p_avg_uw"] is None or static is None else x["p_avg_uw"] - static
    gates = {g: x[g] for g in GATE_MEAS}
    engine, no_value, wrapped = classes(diagnostics)
    return {
        "p_avg_uw": x["p_avg_uw"], "p_avg_w": x["p_avg"],
        "instrument_consistent": all(x[m] is not None for m in INSTRUMENT)
                                 and abs(x["p_avg_uw"] - x["p_avg"] * 1e6) <= UW_TOL,
        "i_static_ua": x["i_static_ua"], "static_power_uw": static, "above_static_uw": above,
        "gates_v_over_v": gates, "gates_ok": {g: within(v, gate_limits(g)) for g, v in gates.items()},
        "vdd_meas": x["vdd_meas"], "vdda_meas": x["vdda_meas"], "temp_meas": x["temp_meas"],
        "supply_verified": all(p["vdd"] is not None and x[m] is not None
                               and abs(x[m] - p["vdd"]) <= SUPPLY_TOL_V for m in ("vdd_meas", "vdda_meas")),
        "temperature_verified": p["temp"] is not None and x["temp_meas"] is not None
                                and abs(x["temp_meas"] - p["temp"]) <= TEMP_TOL_C,
        "row3": {m: x[m] for m in ROW3_MEAS},
        "klt_status": {m: got[m][status] if got[m] is not None else None for m in GRADED},
        "engine_diagnostics": engine, "measurements_without_a_value": no_value,
        "failed_measurement_commands": wrapped,
        "missing": [m for m in NEED if x[m] is None],
    }


def corners(rows, sides):
    """The per-corner entries, each leg carrying what klt reported for that corner's unit."""
    units = {leg: {c["corner_id"]: c for c in ((sides.get(leg) or {}).get("corners") or [])} for leg, _, _ in LEGS}
    pts = points(rows)
    for p in pts:
        for leg, value, status in LEGS:
            unit = units[leg].get(p["corner"]) or {}
            p[leg] = leg_entry(rows, p["corner"], value, status, p, unit.get("diagnostics") or [])
            p[leg]["unit_status"] = unit.get("status")
    return pts


def rng(pairs):
    """The least and the greatest of [(corner, value)], each with its corner."""
    return {"min": min(pairs, key=lambda t: t[1]), "max": max(pairs, key=lambda t: t[1])} if pairs else None


def available_range(entries, key):
    """Range of one quantity over the entries that supplied it."""
    return rng([(c, x[key]) for c, x in entries if x[key] is not None])


def missing_problem(x, names):
    missing = [m for m in x["missing"] if m in names]
    return "no value for " + ", ".join(missing) if missing else None


def probe_problem(x):
    if not x["supply_verified"]:
        return "supply probe disagrees with the corner"
    return None if x["temperature_verified"] else "temperature probe disagrees with the corner"


def gate_problem(x, gates):
    failed = [g for g in gates if not x["gates_ok"][g]]
    return f"decision gate {', '.join(failed)} outside the bench's limits" if failed else None


def power_problem(x):
    missing = missing_problem(x, (*INSTRUMENT, *PROBES, *POWER_GATES))
    if missing:
        return missing
    if not x["instrument_consistent"]:
        return "p_avg_uw disagrees with p_avg x 1e6"
    why = probe_problem(x) or gate_problem(x, POWER_GATES)
    if why:
        return why
    return engine_problem(x)


def engine_problem(x):
    """A value read from a unit whose simulator run is unexplained, or unreported, is not evidence."""
    if x["unit_status"] is None:
        return "klt reported no unit diagnostics for this corner"
    return "engine diagnostic " + ", ".join(x["engine_diagnostics"]) if x["engine_diagnostics"] else None


def row3_problem(x, name, gates):
    missing = missing_problem(x, (name, *PROBES, *gates))
    if missing:
        return missing
    return probe_problem(x) or gate_problem(x, gates) or engine_problem(x)


def both_valid(pts, problem):
    """[(corner, schematic entry, extracted entry)] at the in-grid points valid on both legs."""
    return [(p["corner"], p["schematic"], p["extracted"]) for p in pts
            if p["in_grid"] and all(problem(p[leg]) is None for leg, _, _ in LEGS)]


def row5b(pts):
    out = {"out_of_grid": [p["corner"] for p in pts if not p["in_grid"]],
           "points_in_grid": sum(p["in_grid"] for p in pts)}
    for leg, _, _ in LEGS:
        ok, bad = split(pts, leg, power_problem)
        p = [(c, x["p_avg_uw"]) for c, x in ok]
        out[leg] = {
            "statistic": "p_avg_uw at every PVT point: the average of -v(vdda) x i(vsupa) over 30 ... 60 ns, one full "
                         "33.3 MHz cycle on instance A's own supply, core plus its own dut_ib reference branch; a point "
                         "is valid only with the instrument consistent, both supply probes and the temperature probe "
                         f"agreeing with the corner, {POWER_GATES[0]} <= {FIRST_MAX:g} and {POWER_GATES[1]} >= "
                         f"{END_MIN:g} (the cycle's one decision flips the held output), and no engine diagnostic",
            "points_valid": len(ok), "invalid": bad, "p_avg_uw": rng(p),
            "target_verdict": "not specified: DR-0002 ratifies no Target-column power bound (DR-0003, Row 5)",
            "stretch_verdict": verdict(p, POWER["stretch_uw"], "uW"),
            "points_over_stretch": sum(v > POWER["stretch_uw"] for _, v in p),
            "i_static_ua": available_range(ok, "i_static_ua"),
            "static_power_uw": available_range(ok, "static_power_uw"),
            "above_static_uw": available_range(ok, "above_static_uw"),
        }
    paired = both_valid(pts, power_problem)
    diff = lambda key: rng([(c, x[key] - s[key]) for c, s, x in paired if s[key] is not None and x[key] is not None])  # noqa: E731
    out["paired"] = {
        "statistic": "extracted minus schematic at the points valid on both legs: p_avg_uw, and the same difference "
                     "split into the static part (i_static_ua x supply) and the cycle average above it",
        "points": len(paired), "p_avg_uw": diff("p_avg_uw"), "static_power_uw": diff("static_power_uw"),
        "above_static_uw": diff("above_static_uw"),
        "p_avg_uw_ratio": rng([(c, x["p_avg_uw"] / s["p_avg_uw"]) for c, s, x in paired
                               if s["p_avg_uw"] and x["p_avg_uw"] is not None]),
        "corners_with_extracted_higher": sum(x["p_avg_uw"] > s["p_avg_uw"] for _, s, x in paired
                                             if s["p_avg_uw"] is not None and x["p_avg_uw"] is not None)}
    return out


def at(point):
    return f"{point[0]} / {point[1]} V / {point[2]} C"


def versus_decision_records(r5):
    """Does the schematic leg reproduce the figures DR-0003 and DR-0002 quote for the klt-port schematic record?"""
    s, out = r5["schematic"], {}
    for key, (quoted, nd, source, corner) in QUOTED.items():
        quantity, end = key.rsplit("_", 1)
        r = s[quantity]
        got, where = (None, None) if r is None else (r[end][1], canonical(r[end][0]))
        out[key] = {"dr": source.rsplit("/", 1)[1][:4], "quoted": quoted, "compared_at": 10 ** -nd, "nd": nd,
                    "schematic_leg": got, "within": got is not None and round(got, nd) == quoted,
                    "quoted_at": at(corner), "schematic_leg_at": None if where is None or len(where) != 3 else at(where),
                    "same_corner": None if where is None else where == corner}
    return {"sources": sorted({source for _, _, source, _ in QUOTED.values()}), **out}


def port_record(path):
    """`{(process, volts, temp): {p_avg_uw, i_static_ua}}` of the klt-port schematic record."""
    out = {}
    for c in load(path)["corners"]:
        m = PORT_POINT.fullmatch(c["corner_id"])
        if not m or float(m[2]) != float(m[3]):
            raise ValueError(f"{path.name}: unparseable or split-supply corner {c['corner_id']!r}")
        out[(m[1], float(m[2]), int(m[4]))] = {x["name"]: x["value"] for x in c["measurements"]
                                               if x["name"] in PORT_KEYS}
    return out


def versus_port(pts, path, r5):
    """The schematic leg's power and static current against the klt-port record, corner by corner."""
    rec = port_record(path)
    devs, outside, missing = [], [], []
    for p in pts:
        x = p["schematic"]
        ref = rec.get((canonical(p["corner"])[0], p["vdd"], p["temp"])) or {}
        absent = [k for k in PORT_KEYS if x[k] is None or not ref.get(k)]
        for k in PORT_KEYS:
            if k in absent:
                continue
            deviation = (x[k] - ref[k]) / ref[k]
            devs.append((abs(deviation), p["corner"], k))
            if abs(deviation) > PORT_TOL:
                outside.append({"corner": p["corner"], "quantity": k, "relative_deviation": deviation})
        if absent:
            missing.append({"corner": p["corner"], "quantities": absent})
    worst = max(devs, default=None)
    return {"source": path.relative_to(ROOT).as_posix(),
            "source_sha256": "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest(),
            "tolerance_relative": PORT_TOL, "values_compared": len(devs),
            "corners_without_a_comparison": [m["corner"] for m in missing if len(m["quantities"]) == len(PORT_KEYS)],
            "uncompared_values": missing, "outside_tolerance": outside,
            "largest_relative_deviation": None if worst is None else {
                "quantity": worst[2], "corner": worst[1], "value": worst[0]},
            "points_over_stretch": {"klt_port_record": sum(r["p_avg_uw"] > POWER["stretch_uw"] for r in rec.values()
                                                           if r.get("p_avg_uw")),
                                    "schematic_leg": r5["schematic"]["points_over_stretch"]}}


def row3(pts):
    """Rows 3a to 3c from the same envelope, each with the gates rows.json names for it."""
    out = {"note": "corroboration only: the statement of record for Row 3 on the extracted netlist is "
                   "batch-extracted-grid.pvt.20261206.md, from the harness-bench body"}
    for key, name, limit, unit, gates in ROW3:
        row = {"measurement": name, "target_max": limit, "unit": unit, "gates": list(gates)}
        for leg, _, _ in LEGS:
            ok, bad = split(pts, leg, lambda x, n=name, g=gates: row3_problem(x, n, g))
            vals = [(c, x["row3"][name]) for c, x in ok]
            row[leg] = {"points_valid": len(ok), "invalid": bad, name: rng(vals),
                        "target_verdict": verdict(vals, limit, unit)}
        out[key] = row
    return out


def tally(rows):
    """Per measurement and leg, how many corners klt itself passed, failed or errored."""
    return {m: {leg: dict(sorted(Counter(r[status] for r in d.values()).items())) for leg, _, status in LEGS}
            for m, d in rows.items()}


def coverage(pts):
    out = {"note": "in-grid points where the bench's own probes read the corner back: vdd_meas and vdda_meas at 25 ns "
                   "against the corner's supply, temp_meas (temper) against its temperature",
           "points_in_grid": sum(p["in_grid"] for p in pts)}
    for leg, _, _ in LEGS:
        ok, _ = split(pts, leg)
        both = sum(all(x[m] is not None for m in PROBES) for _, x in ok)
        out[leg] = {"with_a_value": both, "supply_verified": sum(x["supply_verified"] for _, x in ok),
                    "temperature_verified": sum(x["temperature_verified"] for _, x in ok)}
    return out


def diagnostics(pts):
    """klt's diagnostics of the units, by class, over the in-grid points."""
    out = {"note": "klt's unit status and diagnostics per corner, by class: an engine code (any code that is neither "
                   "`measurement` nor the wrapper); a measurement that produced no value; and the wrapper ngspice "
                   "prints around a failed .control command, `Error in netlist line no. N, new internal line no. "
                   "M:`, which klt codes `ngspice_fatal` with the cause dropped (klayout-tools#6401)",
           "points_in_grid": sum(p["in_grid"] for p in pts)}
    for leg, _, _ in LEGS:
        ok, _ = split(pts, leg)
        no_value = Counter(m for _, x in ok for m in x["measurements_without_a_value"])
        out[leg] = {
            "unit_status": dict(sorted(Counter(x["unit_status"] or "not reported" for _, x in ok).items())),
            "corners_with_an_engine_diagnostic": [{"corner": c, "codes": x["engine_diagnostics"]}
                                                  for c, x in ok if x["engine_diagnostics"]],
            "corners_with_the_wrapper": sum(x["failed_measurement_commands"] > 0 for _, x in ok),
            "corners_by_measurement_without_a_value": dict(sorted(no_value.items())),
        }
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
    if set(rows) - set(names) or any("." in n for n in names) or set(NEED) - set(names):
        raise ValueError("delta[] rows are not named as the request's measurements")
    pts = corners(rows, tb.get("sides") or {})
    r5 = row5b(pts)
    prov, ext, bb = env.get("provenance") or {}, env.get("extraction") or {}, env.get("body_bias") or {}
    return {
        "issue": 61,
        "purpose": "DR-0002 Row 5b, the average power, on the extracted netlist by the p_avg instrument of the klt sim "
                   "port bench `regeneration`, read from a klt pex envelope; nothing simulated",
        "basis": "deterministic corner matrix, mismatch off: no Monte Carlo, no seed, no sigma",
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
        "row5b_power": r5,
        "schematic_leg_vs_decision_records": versus_decision_records(r5),
        "schematic_leg_vs_klt_port_record": versus_port(pts, ROOT / PORT_RECORD, r5),
        "row3_corroboration": row3(pts),
        "klt_status_tally": tally(rows),
        "coverage_5a": coverage(pts),
        "diagnostics": diagnostics(pts),
        "corners": pts,
    }


def span(r, unit, nd=2):
    return "none" if r is None else (
        f"{r['min'][1]:.{nd}f} {unit} ({short(r['min'][0])}) to {r['max'][1]:.{nd}f} {unit} ({short(r['max'][0])})")


def short(cid):
    point = canonical(cid)
    return f"{point[0]} / {point[1]} V / {point[2]} C" if len(point) == 3 else cid


def number(value, nd=2):
    return "-" if value is None else f"{value:.{nd}f}"


def signed(value, nd=2):
    return "-" if value is None else f"{value:+.{nd}f}"


def grouped(bad):
    """The invalid points of one row, by reason."""
    counts = Counter(x["why"] for x in bad)
    return "; ".join(f"`{why}` at {n} of them" for why, n in sorted(counts.items(), key=lambda t: str(t[0])))


def gate_status(entry):
    if any(entry["gates_v_over_v"][g] is None for g in POWER_GATES):
        return "-"
    return "ok" if all(entry["gates_ok"][g] for g in POWER_GATES) else "FAILED"


def klt(entry):
    """One leg's own klt verdict on the two power gates, with the engine diagnostics of that corner."""
    verdict = "/".join(entry["klt_status"][g] or "unavailable" for g in POWER_GATES)
    return verdict + (f" ({', '.join(entry['engine_diagnostics'])})" if entry["engine_diagnostics"] else "")


def render_md(r, stem):
    r5, cov, bb = r["row5b_power"], r["coverage_5a"], r["body_bias"]
    c = r["envelope_counts"]
    mismatch = (" (device counts differ between the two netlists: representation effects ride in the deltas "
                "with the parasitics)" if r["model_mismatch"] == "count_only" else "")
    L = ["# DR-0002 Row 5b on the extracted netlist: the average power by the full-cycle instrument (issue #61)", "",
         f"Derived only from `{r['source_envelope']}` (sha256 `{r['source_envelope_sha256']}`); nothing was simulated "
         "for this file. Regenerate with `python3 sim/comparator-pex/make_row5b_table.py "
         f"--check <fetched envelope> sim/comparator-pex/reports/{stem}`. Envelope: klt {r['klt_version']} (git "
         f"`{r['klt_git_commit']}`), status `{r['envelope_status']}`, {c['corner_count']} corners, {c['passed']} passed / "
         f"{c['failed']} failed / {c['errored']} errored, layout content hash `{r['layout_content_hash']}`, extracted "
         f"netlist sha256 `{r['extracted_netlist_sha256']}`, `body_bias` {bb['status']} ({bb['unbiased_device_count']} "
         f"unbiased devices), `model_mismatch` `{r['model_mismatch']}`{mismatch}. Basis: {r['basis']}.", "",
         "The bench is the klt sim port `regeneration` (`sim/kltsim/benches.py`) on the klt-pex body "
         "`dut/tb_regeneration_pavg.sp`. Instance A (50 mV overdrive) alone sits on the supply source `vsupa`, so "
         "`p_avg` is the average of -v(vdda) x i(vsupa) over 30 ... 60 ns: one full 33.3 MHz cycle holding the input "
         "flip at 20 ns (a 1 ns ramp, before the window) and the clock's second rising edge at 40 ns, with the core "
         "and its own `dut_ib` reference branch both inside. "
         "`p_avg_uw` is that average in uW.", "",
         "## Row 5b, average power", "",
         f"Stretch <= {POWER['stretch_uw']:g} uW, at every PVT point; met only if the worst valid point meets it. "
         "DR-0002 ratifies no Target-column power bound. No bound is changed.", ""]
    for leg, _, _ in LEGS:
        s = r5[leg]
        L.append(f"- **{leg}**: {span(s['p_avg_uw'], 'uW')} at {s['points_valid']} valid points. "
                 f"**Stretch: {s['stretch_verdict']}.** Over the Stretch at {s['points_over_stretch']} of them.")
        if s["invalid"]:
            L.append(f"  - invalid points ({len(s['invalid'])}): {grouped(s['invalid'])}.")
    if r5["out_of_grid"]:
        L.append(f"- Out of grid, ungraded: {', '.join(r5['out_of_grid'])}.")
    paired = r5["paired"]
    L.append(f"- Extracted minus schematic at the {paired['points']} points valid on both legs, `p_avg_uw`: "
             f"{span(paired['p_avg_uw'], 'uW')}; extracted over schematic "
             f"{span(paired['p_avg_uw_ratio'], 'x', 4)}. The extracted netlist draws more at "
             f"{paired['corners_with_extracted_higher']} of them.")
    v, w = r["schematic_leg_vs_decision_records"], r["schematic_leg_vs_klt_port_record"]
    worst = w["largest_relative_deviation"]
    L += ["", "## The schematic leg is the instrument the decision records measured with", "",
          "- Against the decision records' own text: "
          + "; ".join(f"`{key}` {v[key]['schematic_leg']} against DR-{v[key]['dr']}'s "
                      f"{v[key]['quoted']:.{v[key]['nd']}f} at {v[key]['quoted_at']} "
                      f"({'within' if v[key]['within'] else 'OUTSIDE'}; this envelope reads it "
                      f"{'there' if v[key]['same_corner'] else 'at ' + str(v[key]['schematic_leg_at'])})"
                      for key in QUOTED) + "."]
    comparison = (f"{w['values_compared']} values compared, {len(w['outside_tolerance'])} outside "
                  f"the {w['tolerance_relative']:g} relative tolerance. The largest deviation is {worst['value']:.4%} "
                  f"on `{worst['quantity']}` at `{short(worst['corner'])}`."
                  if worst else "No schematic value could be compared.")
    L.append(f"- Against the klt-port schematic record (`{w['source']}`), `p_avg_uw` and `i_static_ua`: {comparison} "
             f"Points over the Stretch: {w['points_over_stretch']['klt_port_record']} in the record, "
             f"{w['points_over_stretch']['schematic_leg']} on this leg.")
    if w["uncompared_values"]:
        L.append("  - Unavailable comparisons: " + "; ".join(
            f"`{short(m['corner'])}` ({', '.join(m['quantities'])})" for m in w["uncompared_values"]) + ".")
    L += ["", "## The static part and the cycle average above it (reported, not the row's statistic)", "",
          "The static part is `i_static_ua` x the corner's supply, the 25 ... 29 ns current; the part above it is the "
          f"cycle average less that product (1 uW over the {CYCLE_NS:g} ns cycle is {CYCLE_NS:g} fJ).", ""]
    for leg, _, _ in LEGS:
        s = r5[leg]
        L.append(f"- **{leg}**: static current {span(s['i_static_ua'], 'uA', 3)}; static power "
                 f"{span(s['static_power_uw'], 'uW')}; above it {span(s['above_static_uw'], 'uW')}.")
    L.append(f"- The extracted-minus-schematic difference of `p_avg_uw` split the same way at the {paired['points']} "
             f"points: static part {span(paired['static_power_uw'], 'uW')}; above it "
             f"{span(paired['above_static_uw'], 'uW')}.")
    dg = r["diagnostics"]
    L += ["", "## What the units' diagnostics say", ""]
    if any(dg[leg]["corners_with_the_wrapper"] for leg, _, _ in LEGS):
        L += ["A point counts for Row 5b only with no engine diagnostic. klt's `ngspice_fatal` entry `Error in netlist "
              "line no. N, new internal line no. M:` is not one: it is the wrapper ngspice prints around a `.control` "
              "command that failed, with the cause on the next log line, which klt drops (klayout-tools#6401, closed "
              "after the pinned build). In this envelope it accompanies the measurements that have no value, listed "
              "below per leg; it is counted per corner as `failed_measurement_commands`, never as an engine code.", ""]
    for leg, _, _ in LEGS:
        s = dg[leg]
        L.append(f"- **{leg}**: unit status {s['unit_status']}; the wrapper at {s['corners_with_the_wrapper']} of "
                 f"{dg['points_in_grid']} points; measurements without a value, by number of points: "
                 + (", ".join(f"`{m}` {n}" for m, n in s["corners_by_measurement_without_a_value"].items())
                    or "none") + ".")
        for x in s["corners_with_an_engine_diagnostic"]:
            L.append(f"  - `{short(x['corner'])}` carries the engine diagnostic `{', '.join(x['codes'])}`.")
    L += ["", "## Row 3 from the same envelope (corroboration; the statement of record is "
           "`batch-extracted-grid.pvt.20261206.md`)", ""]
    for key, name, limit, unit, gates in ROW3:
        row = r["row3_corroboration"][key]
        L.append(f"- **{key}** `{name}` (Target <= {limit:g} {unit}; gates {', '.join(gates)}):")
        for leg, _, _ in LEGS:
            s = row[leg]
            L.append(f"  - **{leg}**: {span(s[name], unit, 3)} at {s['points_valid']} valid points. "
                     f"Target: {s['target_verdict']}"
                     + (f"; invalid: {grouped(s['invalid'])}." if s["invalid"] else "."))
    L += ["", "## Row 5a coverage from this bench", "",
          f"- Of {cov['points_in_grid']} in-grid points, both supply probes agree with the corner at "
          f"{cov['schematic']['supply_verified']} (schematic) and {cov['extracted']['supply_verified']} (extracted), "
          f"the temperature probe at {cov['schematic']['temperature_verified']} and "
          f"{cov['extracted']['temperature_verified']}.", "", "## Run", ""]
    for leg, _, _ in LEGS:
        lg = r["legs"][leg]
        location = lg["engine_host"] or ("remote" if lg["jobs"] else "unknown")
        run = f"- **{leg}** leg: execution location `{location}`."
        providers = sorted({j["provider"] for j in lg["jobs"] if j["provider"]})
        backend = lg["backend"] or ", ".join(providers)
        if backend:
            run += f" Backend `{backend}`."
        engine = " ".join(str(x) for x in (lg["engine"], lg["engine_version"]) if x is not None)
        if engine:
            run += f" Engine {engine}."
        if lg["jobs"]:
            run += (f" Runner klt {lg['runner_klt_version']} (`{lg['runner_compatibility']}`, request features "
                    f"`{lg['request_features']}`), jobs "
                    + ", ".join(f"`{j['job_id']}` {j['state']} exit {j['exit_code']} in {j['elapsed_seconds']} s "
                                f"({j['instance_type']} {j['lifecycle']}, {j['availability_zone']})" for j in lg["jobs"])
                    + ".")
        L.append(run)
    L += ["", "| corner | P sch (uW) | P ext (uW) | ext - sch (uW) | static sch / ext (uW) | above sch / ext (uW) | "
           "decision gates sch / ext | klt's own gate verdict sch / ext |", "|---|---|---|---|---|---|---|---|"]
    for p in r["corners"]:
        s, x = p["schematic"], p["extracted"]
        d = None if s["p_avg_uw"] is None or x["p_avg_uw"] is None else x["p_avg_uw"] - s["p_avg_uw"]
        cells = [short(p["corner"]), number(s["p_avg_uw"]), number(x["p_avg_uw"]), signed(d),
                 f"{number(s['static_power_uw'])} / {number(x['static_power_uw'])}",
                 f"{number(s['above_static_uw'])} / {number(x['above_static_uw'])}",
                 f"{gate_status(s)} / {gate_status(x)}", f"{klt(s)} / {klt(x)}"]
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
