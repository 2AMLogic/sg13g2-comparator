#!/usr/bin/env python3
"""Reduce the static-threshold grids of `make_threshold.py` (issue #662). DIAGNOSTIC.

    python3 sim/comparator-pex/make_threshold_report.py [--check] <envelope_dir> <out_stem>

<envelope_dir> holds `klt sim` envelopes named `<leg>.pvt.json` (45 corners,
required for all three legs) and, optionally, the single-corner numerics checks
`<leg>.nominal.json`, `<leg>.fine.json`, `<leg>.history.json`. Writes (or with
--check, verifies) `<out_stem>.json` and `<out_stem>.md`.

A threshold comes only from recorded (vd, decision) pairs: the highest vd that
read below the threshold and the lowest that read above it. It is valid only if
that bracket is at most one final step (0.05 mV) wide and positive; anything
else is reported as unresolved, never filled in.
"""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))  # also under `python3 -I`
import make_threshold as mt  # noqa: E402
from report_writer import write_pair  # noqa: E402

BRACKET_MV = mt.STEPS_MV[-1]
TOL_MV = 0.001  # float slack on a bracket or control comparison
MC_MEAN_MV = -0.91  # paired MC shift, extracted minus schematic (mc-grid.20261206-b)
MC_RANGE_MV = (-1.30, -0.45)
MANIFEST = "manifests/artifacts/comparator-pex-20261226-issue662-threshold.manifest.json"
STORE_PREFIX = "sim/comparator-pex/reports/20261226-issue662-threshold"
LEG_NAMES = {"schematic": "schematic", "devonly": "device-only", "pex": "full PEX"}
SPLITS = (("sch_to_dev", "devonly", "schematic"), ("dev_to_pex", "pex", "devonly"),
          ("sch_to_pex", "pex", "schematic"))
PROBES = ("nominal", "fine", "history")


def grid_ids() -> list:
    m = mt.corners(True)
    return [f"{p['name']}/novdd/{t}C/params:vdd_val={v}" for p in m["process"]
            for t in m["temperature_c"] for v in m["params"]["vdd_val"]]


def decision(core, out):
    """True/False for a resolved high/low latch decision agreed by core and dout, else None."""
    if core is None or out is None:
        return None
    if core >= 0.9 and out >= 0.9:
        return True
    if core <= -0.9 and out <= 0.1:
        return False
    return None


def bracket(values: dict, inst: str) -> dict:
    """Threshold of one instance from a corner's measurement values."""
    below, above, unresolved = [], [], 0
    for k in range(mt.N_CYCLES):
        vd = values.get(f"v{inst}{k}")
        d = decision(values.get(f"c{inst}{k}"), values.get(f"d{inst}{k}"))
        if vd is None or d is None:
            unresolved += 1
            continue
        is_above = d if mt.POLARITY[inst] > 0 else not d
        (above if is_above else below).append(vd * 1e3)
    res = {"valid": False, "lo_mv": None, "hi_mv": None, "threshold_mv": None,
           "unresolved_cycles": unresolved, "reason": None}
    if below:
        res["lo_mv"] = round(max(below), 4)
    if above:
        res["hi_mv"] = round(min(above), 4)
    if not below or not above:
        res["reason"] = "no decision of both polarities"
    elif not 0 < min(above) - max(below) <= BRACKET_MV + TOL_MV:
        res["reason"] = "bracket not positive or wider than one step"
    else:
        res["valid"] = True
        res["threshold_mv"] = round((max(below) + min(above)) / 2, 3) + 0.0
    return res


def controls(b: dict) -> dict:
    """Positive (0.5 mV series) and negative (swapped inputs) control verdicts."""
    a, p, s = (b[i]["threshold_mv"] for i in "aps")
    pos = {"shift_mv": None, "pass": None}
    neg = {"sum_mv": None, "kind": None, "pass": None}
    if a is not None and p is not None:
        pos["shift_mv"] = round(p - a, 3) + 0.0
        pos["pass"] = abs(pos["shift_mv"] + mt.INJECT_MV) <= BRACKET_MV + TOL_MV
    if a is not None and s is not None:
        neg["sum_mv"] = round(a + s, 3) + 0.0
        if abs(a) > BRACKET_MV + TOL_MV:
            neg["kind"] = "sign_reversal"
            neg["pass"] = a * s < 0 and abs(a + s) <= BRACKET_MV + TOL_MV
        else:
            neg["kind"] = "within_bracket_of_zero"
            neg["pass"] = abs(s) <= BRACKET_MV + TOL_MV
    return {"positive": pos, "negative": neg}


def corner_values(corner: dict) -> dict:
    return {m["name"]: m.get("value") for m in corner.get("measurements") or []}


def reduce_values(values: dict) -> dict:
    b = {i: bracket(values, i) for i in mt.INSTANCES}
    return {**b, "controls": controls(b)}


def stats(values: list) -> dict:
    if not values:
        return {"n": 0, "min": None, "mean": None, "max": None}
    return {"n": len(values), "min": round(min(values), 3), "max": round(max(values), 3),
            "mean": round(sum(values) / len(values), 3) + 0.0}


def provenance(path: Path, env: dict) -> dict:
    envir = env.get("environment") or {}
    remote = envir.get("remote") or {}
    fleet = remote.get("fleet") or ([remote] if remote.get("job_id") else [])
    return {"file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "status": env.get("status"),
            "klt_version": (env.get("provenance") or {}).get("klt_version"),
            "jobs": sorted({f.get("job_id") for f in fleet if f.get("job_id")}),
            "runner_compatibility": sorted({f.get("runner_compatibility") for f in fleet
                                            if f.get("runner_compatibility")}),
            "where": "batch" if fleet else "local"}


def reduce_dir(envdir: Path) -> dict:
    ids = grid_ids()
    grid, prov = {}, []
    for leg in mt.LEGS:
        path = envdir / f"{leg}.pvt.json"
        env = json.loads(path.read_text())
        by_id = {c["corner_id"]: c for c in env.get("corners") or []}
        unknown = sorted(set(by_id) - set(ids))
        if not by_id or unknown:
            raise ValueError(f"{path.name}: no corners, or corner ids outside the grid: {unknown[:3]}")
        grid[leg] = {cid: reduce_values(corner_values(by_id.get(cid, {}))) for cid in ids}
        prov.append(provenance(path, env))

    rows, unresolved = [], []
    for cid in ids:
        row = {"corner_id": cid, "legs": {leg: grid[leg][cid] for leg in mt.LEGS}, "split_mv": {}}
        for leg in mt.LEGS:
            for i in mt.INSTANCES:
                if not grid[leg][cid][i]["valid"]:
                    unresolved.append({"corner_id": cid, "leg": leg, "instance": i,
                                       "reason": grid[leg][cid][i]["reason"]})
        for key, hi, lo in SPLITS:
            a, b = grid[hi][cid]["a"]["threshold_mv"], grid[lo][cid]["a"]["threshold_mv"]
            row["split_mv"][key] = None if a is None or b is None else round(a - b, 3) + 0.0
        rows.append(row)

    summary = {"threshold_mv": {leg: stats([r["legs"][leg]["a"]["threshold_mv"] for r in rows
                                            if r["legs"][leg]["a"]["valid"]]) for leg in mt.LEGS},
               "split_mv": {key: stats([r["split_mv"][key] for r in rows
                                        if r["split_mv"][key] is not None]) for key, _, _ in SPLITS},
               "controls": {}}
    for leg in mt.LEGS:
        cs = [r["legs"][leg]["controls"] for r in rows]
        shifts = [c["positive"]["shift_mv"] for c in cs if c["positive"]["shift_mv"] is not None]
        entry = {"positive_pass": sum(c["positive"]["pass"] is True for c in cs),
                 "positive_fail": sum(c["positive"]["pass"] is False for c in cs),
                 "positive_shift_mv": stats(shifts)}
        for kind in ("sign_reversal", "within_bracket_of_zero"):
            sel = [c["negative"] for c in cs if c["negative"]["kind"] == kind]
            entry[kind] = {"pass": sum(n["pass"] for n in sel), "fail": sum(not n["pass"] for n in sel)}
        summary["controls"][leg] = entry

    checks = []
    for leg in mt.LEGS:
        nominal_id = "tt/novdd/27C/params:vdd_val=1.2"
        for kind in PROBES:
            path = envdir / f"{leg}.{kind}.json"
            if not path.is_file():
                continue
            env = json.loads(path.read_text())
            res = reduce_values(corner_values((env.get("corners") or [{}])[0]))
            prov.append(provenance(path, env))
            ref = grid[leg][nominal_id]
            checks.append({"leg": leg, "kind": kind,
                           "threshold_mv": {i: res[i]["threshold_mv"] for i in mt.INSTANCES},
                           "grid_threshold_mv": {i: ref[i]["threshold_mv"] for i in mt.INSTANCES}})

    return {"issue": 662, "diagnostic_only": True,
            "settings": {"tmax_ps": mt.TSTEP_PS, "fine_tmax_ps": mt.TSTEP_FINE_PS, "options": mt.OPTIONS,
                         "bracket_mv": BRACKET_MV, "steps_mv": list(mt.STEPS_MV),
                         "inject_mv": mt.INJECT_MV, "corner_count": len(ids)},
            "inputs": prov, "summary": summary, "checks": checks, "rows": rows,
            "unresolved": unresolved}


def num(v, signed=True):
    return "unresolved" if v is None else (f"{v:+.3f}" if signed else f"{v:.3f}")


def rng(s):
    if not s["n"]:
        return "no value"
    return f"{s['min']:+.3f} .. {s['max']:+.3f} (mean {s['mean']:+.3f}, n = {s['n']})"


def render(r: dict, name: str) -> str:
    st, sm = r["settings"], r["summary"]
    total = sm["split_mv"]["sch_to_pex"]
    out = [
        "# Static switching threshold of the whole latch: schematic, device-only, full PEX (issue #662) -- DIAGNOSTIC",
        "",
        "**Diagnostic only. This is not compliance evidence for Row 1** or any other row, not a statistic and not a "
        "sigma: deterministic mismatch-off transients, one value per corner. DR-0002 bounds and the T1 verdicts are "
        "unchanged.",
        "",
        "## Method",
        "",
        "Bench `dut/tb_threshold.<leg>.sp` (`make_threshold.py`); the three legs differ in the `.include` line only. "
        f"Bisection of `vd = vinp - vinn` inside one transient, one reset-and-evaluate clock cycle per decision, "
        f"final step {st['bracket_mv']} mV. Each threshold is the midpoint of the bracket between the highest tested "
        "`vd` that read low and the lowest that read high (latch core and `dout` must agree). Same sign as `vos_mv` "
        "of the Monte-Carlo offset bench. Quantisation: each threshold is +-0.025 mV, each difference of two "
        f"thresholds +-0.05 mV. Solver: maximum time step {st['tmax_ps']} ps, `{st['options']}`.",
        "",
        "## Result",
        "",
        f"| Threshold (mV), {st['corner_count']} corners | min .. max (mean, valid points) |",
        "|---|---|",
        *[f"| {LEG_NAMES[leg]} | {rng(sm['threshold_mv'][leg])} |" for leg in mt.LEGS],
        "",
        "| Shift (mV), per corner | min .. max (mean, valid points) |",
        "|---|---|",
        f"| schematic -> device-only | {rng(sm['split_mv']['sch_to_dev'])} |",
        f"| device-only -> full PEX | {rng(sm['split_mv']['dev_to_pex'])} |",
        f"| schematic -> full PEX (total) | {rng(total)} |",
        "",
    ]
    if total["n"]:
        out += [f"**Comparison with the paired Monte-Carlo shift** (mean {MC_MEAN_MV} mV, "
                f"{MC_RANGE_MV[0]} to {MC_RANGE_MV[1]} mV over 45 corners; N = 60, 3 mV staircase): the deterministic "
                f"total has mean {total['mean']:+.3f} mV, {total['mean'] - MC_MEAN_MV:+.3f} mV from it. The two are "
                "different quantities (a mismatch-off threshold and a mean over mismatch draws), so this is a "
                "comparison, not a validation. The two increments are conditional differences in a nonlinear "
                "circuit, not an additive decomposition; the device-only step changes finger count and junction "
                "geometry together.", ""]
    out += [
        "## Controls",
        "",
        f"Positive: +{st['inject_mv']} mV in series with `vinp` must move the threshold by -{st['inject_mv']} mV "
        "to within one bracket. Negative: with the inputs swapped the threshold must reverse sign where the "
        "direct value is larger than one bracket; elsewhere the swapped value must also lie within one bracket of "
        "0, and no sign reversal is claimed.",
        "",
        "| Leg | positive pass / fail | positive shift (mV) | sign reversal pass / fail | "
        "within one bracket of 0 (no reversal claimed) pass / fail |",
        "|---|---|---|---|---|",
    ]
    for leg in mt.LEGS:
        c = sm["controls"][leg]
        out.append(f"| {LEG_NAMES[leg]} | {c['positive_pass']} / {c['positive_fail']} | "
                   f"{rng(c['positive_shift_mv'])} | {c['sign_reversal']['pass']} / {c['sign_reversal']['fail']} | "
                   f"{c['within_bracket_of_zero']['pass']} / {c['within_bracket_of_zero']['fail']} |")
    out += ["", "## Numerics and history checks (tt / 27 C / 1.20 V)", ""]
    if r["checks"]:
        out += [f"`nominal`: the grid settings run alone. `fine`: maximum time step {st['fine_tmax_ps']} ps. "
                f"`history`: first tested point {mt.VSTART_HISTORY_MV} mV instead of {mt.VSTART_MV} mV.", "",
                "| Leg | check | a / p / s (mV) | 45-corner grid a / p / s (mV) |", "|---|---|---|---|"]
        for c in r["checks"]:
            out.append(f"| {LEG_NAMES[c['leg']]} | {c['kind']} | "
                       + " / ".join(num(c["threshold_mv"][i]) for i in mt.INSTANCES) + " | "
                       + " / ".join(num(c["grid_threshold_mv"][i]) for i in mt.INSTANCES) + " |")
    else:
        out.append("No single-corner check envelopes were supplied.")
    out += ["", "## Unresolved points", ""]
    if r["unresolved"]:
        out += ["| Corner | leg | instance | reason |", "|---|---|---|---|"]
        out += [f"| `{u['corner_id']}` | {LEG_NAMES[u['leg']]} | {u['instance']} | {u['reason']} |"
                for u in r["unresolved"]]
    else:
        out.append("None: every corner, leg and instance has a valid bracket.")
    out += ["", "## Per corner (mV)", "",
            "Brackets are `[lo, hi]` of the direct instance: `lo` read low, `hi` read high.", "",
            "| Corner | schematic | device-only | full PEX | sch -> dev | dev -> pex | total |",
            "|---|---|---|---|---|---|---|"]
    for row in r["rows"]:
        cells = []
        for leg in mt.LEGS:
            a = row["legs"][leg]["a"]
            cells.append(f"[{a['lo_mv']:+.3f}, {a['hi_mv']:+.3f}]" if a["valid"] else "unresolved")
        out.append(f"| `{row['corner_id']}` | " + " | ".join(cells) + " | "
                   + " | ".join(num(row["split_mv"][k]) for k, _, _ in SPLITS) + " |")
    out += ["", "## Inputs", "",
            f"Raw envelopes are in the artifact store (`{MANIFEST}`).", "",
            "| envelope | sha256 | where | jobs | klt | status |", "|---|---|---|---|---|---|"]
    for p in r["inputs"]:
        out.append(f"| `{p['file']}` | `{p['sha256'][:16]}...` | {p['where']} | "
                   f"{', '.join(f'`{j}`' for j in p['jobs']) or '-'} | {p['klt_version']} | {p['status']} |")
    gets = " && ".join(f'klt artifact get "{MANIFEST}#{STORE_PREFIX}/{p["file"]}" -o "sim/.work/t662/{p["file"]}"'
                       for p in r["inputs"])
    out += ["", "Verify freshness (read-only):", "", "```sh",
            f"mkdir -p sim/.work/t662 && {gets} && \\",
            f"python3 sim/comparator-pex/make_threshold_report.py --check sim/.work/t662 sim/comparator-pex/reports/{name}",
            "```", ""]
    return "\n".join(out)


def main(argv) -> int:
    check = "--check" in argv
    args = [a for a in argv if a != "--check"]
    if len(args) != 2:
        print("usage: make_threshold_report.py [--check] <envelope_dir> <out_stem>", file=sys.stderr)
        return 2
    try:
        result = reduce_dir(Path(args[0]))
    except (OSError, ValueError, KeyError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return write_pair(result, render, Path(args[1]), check)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
