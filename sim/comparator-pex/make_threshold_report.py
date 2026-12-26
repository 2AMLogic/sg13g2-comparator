#!/usr/bin/env python3
"""Reduce the static-threshold grids of `make_threshold.py` (issue #662). DIAGNOSTIC.

    python3 sim/comparator-pex/make_threshold_report.py [--check] <envelope_dir> <out_stem>
    python3 sim/comparator-pex/make_threshold_report.py --probe <envelope_dir>

<envelope_dir> holds `klt sim` envelopes named `<leg>.pvt.json` (45 corners,
required for all three legs) and, optionally, the single-corner numerics checks
`<leg>.nominal.json`, `<leg>.fine.json`, `<leg>.history.json`. Writes (or with
--check, verifies) `<out_stem>.json` and `<out_stem>.md`. The stem ends in
the YYYYMMDD of the artifact manifest (see README.md).
For a single-corner smoke test, --probe needs the three nominal envelopes
and prints their brackets and control verdicts without writing a record.

A threshold comes only from recorded (vd, decision) pairs: the highest vd that
read below the threshold and the lowest that read above it. It is valid only if
that bracket is at most 0.05 mV wide and positive. Anything
else is reported as unresolved, never filled in.
"""

import hashlib
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))  # also under `python3 -I`
import make_threshold as mt  # noqa: E402
from make_delta_table import load_hashed  # noqa: E402
from make_reference import ROOT  # noqa: E402
from report_writer import write_pair  # noqa: E402

BRACKET_MV = 0.05
MC_MEAN_MV = -0.91  # paired MC shift, extracted minus schematic (mc-grid.20261206-b)
MC_RANGE_MV = (-1.30, -0.45)
NOMINAL_ID = "tt/novdd/27C/params:vdd_val=1.2"
LEG_NAMES = {"schematic": "schematic", "devonly": "device-only", "pex": "full PEX"}
SPLITS = (("sch_to_dev", "devonly", "schematic"), ("dev_to_pex", "pex", "devonly"), ("sch_to_pex", "pex", "schematic"))
PROBES = ("nominal", "fine", "history")


def grid_ids() -> list:
    m = mt.corners(True)
    return [
        f"{p['name']}/novdd/{t}C/params:vdd_val={v}"
        for p in m["process"]
        for t in m["temperature_c"]
        for v in m["params"]["vdd_val"]
    ]


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def decision(core, out):
    """True/False for a resolved high/low latch decision agreed by core and dout, else None."""
    if not (finite(core) and finite(out)):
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
        if not finite(vd) or d is None:
            unresolved += 1
            continue
        is_above = d if mt.POLARITY[inst] > 0 else not d
        (above if is_above else below).append(vd * 1e3)
    res = {
        "valid": False,
        "lo_mv": None,
        "hi_mv": None,
        "threshold_mv": None,
        "unresolved_cycles": unresolved,
        "reason": None,
    }
    if below:
        res["lo_mv"] = round(max(below), 4)
    if above:
        res["hi_mv"] = round(min(above), 4)
    if not below or not above:
        res["reason"] = "no decision of both polarities"
    elif not 0 < min(above) - max(below) <= BRACKET_MV or res["lo_mv"] >= res["hi_mv"]:
        res["reason"] = "bracket not positive or wider than 0.05 mV"
    else:
        res["valid"] = True
        res["threshold_mv"] = round((res["lo_mv"] + res["hi_mv"]) / 2, 5) + 0.0
    return res


def controls(b: dict) -> dict:
    """Positive (0.5 mV series) and negative (swapped inputs) control verdicts."""
    a, p, s = (b[i]["threshold_mv"] for i in "aps")
    pos = {"shift_mv": None, "pass": None}
    neg = {"sum_mv": None, "kind": None, "pass": None}
    if a is None:
        return {"positive": pos, "negative": neg}
    width = round(b["a"]["hi_mv"] - b["a"]["lo_mv"], 4)
    if p is not None:
        pos["shift_mv"] = round(p - a, 5) + 0.0
        pos["pass"] = abs(round(p - a + mt.INJECT_MV, 5)) <= width
    if s is not None:
        neg["sum_mv"] = round(a + s, 5) + 0.0
        if abs(a) > width:
            neg["kind"] = "sign_reversal"
            neg["pass"] = a * s < 0 and abs(neg["sum_mv"]) <= width
        else:
            neg["kind"] = "within_bracket_of_zero"
            neg["pass"] = abs(s) <= width
    return {"positive": pos, "negative": neg}


def corner_values(corner: dict) -> dict:
    if corner.get("status") != "pass":
        return {}
    values = {}
    for m in corner.get("measurements") or []:
        name = m["name"]
        if name in values:
            raise ValueError(f"duplicate measurement {name}")
        values[name] = m.get("value") if m.get("status") == "pass" else None
    return values


def reduce_values(values: dict) -> dict:
    b = {i: bracket(values, i) for i in mt.INSTANCES}
    return {**b, "controls": controls(b)}


def stats(values: list) -> dict:
    if not values:
        return {"n": 0, "min": None, "mean": None, "max": None}
    return {
        "n": len(values),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
        "mean": round(sum(values) / len(values), 3) + 0.0,
    }


def read_envelope(path: Path, leg: str, kind: str):
    """Bind the parsed values to the generated bench, its include and its run."""
    env, digest = load_hashed(path)
    envir = env.get("environment") or {}
    expected = [
        hashlib.sha256(mt.bench(leg).encode()).hexdigest(),
        hashlib.sha256((HERE / "dut" / mt.LEGS[leg]).read_bytes()).hexdigest(),
    ]
    if [item["sha256"] for item in envir.get("netlist_closure", [])] != expected:
        raise ValueError(f"{path.name}: netlist or include does not match {leg}")
    backend = (envir.get("backend") or {}).get("resolved")
    remote = envir.get("remote") or {}
    fleet = remote.get("fleet") or ([remote] if remote.get("job_id") else [])
    jobs = sorted({f["job_id"] for f in fleet if f.get("job_id")})
    if kind == "pvt" and (backend != "batch" or not jobs):
        raise ValueError(f"{path.name}: expected batch grid with job IDs")
    corners = env.get("corners") or []
    if any(c.get("monte_carlo") is not None for c in corners):
        raise ValueError(f"{path.name}: expected deterministic corners")
    by_id = {c["corner_id"]: c for c in corners}
    if not by_id or len(by_id) != len(corners):
        raise ValueError(f"{path.name}: empty or duplicate corners")
    if kind == "pvt":
        if set(by_id) - set(grid_ids()):
            raise ValueError(f"{path.name}: corner outside the grid")
    else:
        suffix = f",vstart_mv={mt.VSTART_HISTORY_MV}" if kind == "history" else ""
        if set(by_id) != {NOMINAL_ID + suffix}:
            raise ValueError(f"{path.name}: expected one nominal corner")
    prov = {
        "file": path.name,
        "sha256": digest.removeprefix("sha256:"),
        "status": env.get("status"),
        "where": backend,
        "jobs": jobs,
        "klt_version": (env.get("provenance") or {}).get("klt_version"),
        "runner_compatibility": sorted({f["runner_compatibility"] for f in fleet if f.get("runner_compatibility")}),
    }
    return by_id, prov


def probes(envdir: Path, require_nominal=False):
    for leg in mt.LEGS:
        for kind in PROBES:
            path = envdir / f"{leg}.{kind}.json"
            if path.is_file() or (require_nominal and kind == "nominal"):
                by_id, source = read_envelope(path, leg, kind)
                res = reduce_values(corner_values(next(iter(by_id.values()))))
                yield leg, kind, res, source


def interval(b):
    return f"[{b['lo_mv']:+.4f}, {b['hi_mv']:+.4f}]" if b["valid"] else "unresolved"


def probe_summary(envdir: Path) -> int:
    print("Diagnostic only, tt / 27 C / 1.20 V. Brackets in mV (direct, injected, swapped)")
    passed = True
    for leg, kind, res, _ in probes(envdir, require_nominal=True):
        pos, neg = res["controls"]["positive"], res["controls"]["negative"]
        ok = pos["pass"] is True and neg["pass"] is True
        passed &= ok
        print(
            leg,
            kind,
            *(interval(res[i]) for i in mt.INSTANCES),
            f"shift={pos['shift_mv']}",
            neg["kind"],
            "PASS" if ok else "FAIL",
        )
    return 0 if passed else 1


def reduce_dir(envdir: Path) -> dict:
    ids = grid_ids()
    grid, prov = {}, []
    for leg in mt.LEGS:
        path = envdir / f"{leg}.pvt.json"
        by_id, source = read_envelope(path, leg, "pvt")
        grid[leg] = {cid: reduce_values(corner_values(by_id.get(cid, {}))) for cid in ids}
        prov.append(source)

    rows, unresolved = [], []
    for cid in ids:
        row = {"corner_id": cid, "legs": {leg: grid[leg][cid] for leg in mt.LEGS}, "split_mv": {}}
        for leg in mt.LEGS:
            for i in mt.INSTANCES:
                if not grid[leg][cid][i]["valid"]:
                    unresolved.append(
                        {"corner_id": cid, "leg": leg, "instance": i, "reason": grid[leg][cid][i]["reason"]}
                    )
        for key, hi, lo in SPLITS:
            a, b = grid[hi][cid]["a"]["threshold_mv"], grid[lo][cid]["a"]["threshold_mv"]
            row["split_mv"][key] = None if a is None or b is None else round(a - b, 5) + 0.0
        rows.append(row)

    summary = {
        "threshold_mv": {
            leg: stats([r["legs"][leg]["a"]["threshold_mv"] for r in rows if r["legs"][leg]["a"]["valid"]])
            for leg in mt.LEGS
        },
        "split_mv": {
            key: stats([r["split_mv"][key] for r in rows if r["split_mv"][key] is not None]) for key, _, _ in SPLITS
        },
        "controls": {},
    }
    for leg in mt.LEGS:
        cs = [r["legs"][leg]["controls"] for r in rows]
        shifts = [c["positive"]["shift_mv"] for c in cs if c["positive"]["shift_mv"] is not None]
        entry = {
            "positive_pass": sum(c["positive"]["pass"] is True for c in cs),
            "positive_fail": sum(c["positive"]["pass"] is False for c in cs),
            "positive_shift_mv": stats(shifts),
        }
        for kind in ("sign_reversal", "within_bracket_of_zero"):
            sel = [c["negative"] for c in cs if c["negative"]["kind"] == kind]
            entry[kind] = {"pass": sum(n["pass"] for n in sel), "fail": sum(not n["pass"] for n in sel)}
        summary["controls"][leg] = entry

    checks = []
    for leg, kind, res, source in probes(envdir):
        prov.append(source)
        ref = grid[leg][NOMINAL_ID]
        checks.append(
            {
                "leg": leg,
                "kind": kind,
                "brackets": res,
                "grid_threshold_mv": {i: ref[i]["threshold_mv"] for i in mt.INSTANCES},
            }
        )

    return {
        "issue": 662,
        "diagnostic_only": True,
        "settings": {
            "tmax_ps": mt.TSTEP_PS,
            "fine_tmax_ps": mt.TSTEP_FINE_PS,
            "options": mt.OPTIONS,
            "bracket_mv": BRACKET_MV,
            "steps_mv": list(mt.STEPS_MV),
            "inject_mv": mt.INJECT_MV,
            "corner_count": len(ids),
        },
        "inputs": prov,
        "summary": summary,
        "checks": checks,
        "rows": rows,
        "unresolved": unresolved,
    }


def bind_manifest(result: dict, stem: Path):
    """Use the run date in the output name and verify the exact stored inputs."""
    day = stem.name.split(".")[-1]
    if len(day) != 8 or not day.isdigit():
        raise ValueError("report stem must end in .YYYYMMDD")
    run = f"{day}-issue662-threshold"
    manifest = f"manifests/artifacts/comparator-pex-{run}.manifest.json"
    doc, _ = load_hashed(ROOT / manifest)
    entries = doc["entries"]
    recorded = {e["name"]: e["sha256"] for e in entries}
    prefix = f"sim/comparator-pex/reports/{run}"
    expected = {f"{prefix}/{p['file']}": p["sha256"] for p in result["inputs"]}
    if len(recorded) != len(entries) or recorded != expected:
        raise ValueError(f"envelopes do not match {manifest}")
    result["manifest"] = manifest
    result["store_prefix"] = prefix


def num(v):
    return "unresolved" if v is None else f"{v:+.5f}"


def rng(s):
    if not s["n"]:
        return "no value"
    return f"{s['min']:+.3f} .. {s['max']:+.3f} (mean {s['mean']:+.3f}, n = {s['n']})"


def render(r: dict, name: str) -> str:
    st, sm = r["settings"], r["summary"]
    total = sm["split_mv"]["sch_to_pex"]
    out = [
        "# Static switching threshold of the whole latch (issue #662)",
        "",
        "**Diagnostic only. This is not compliance evidence for Row 1** or any other row. "
        "The deterministic transients disable mismatch and give one threshold per corner. "
        "They do not estimate sigma. DR-0002 bounds and the T1 verdicts are unchanged.",
        "",
        "## Method",
        "",
        "The three benches generated by `make_threshold.py` differ only in their `.include` line. "
        "Each bisects `vd = vinp - vinn` with the same sign convention as the Monte Carlo bench's `vos_mv`. "
        f"Each {mt.PERIOD_NS} ns cycle starts with a 10 ns reset. At {mt.SAMPLE_NS} ns the latch core and "
        "`dout` must agree. A high needs (lp − ln)/VDD ≥ 0.9 and dout/VDD ≥ 0.9. "
        "A low needs (lp − ln)/VDD ≤ −0.9 and dout/VDD ≤ 0.1.",
        "",
        f"The last adjustment is {st['steps_mv'][-1]} mV. The measured bracket must be positive and "
        f"at most {st['bracket_mv']} mV wide before rounding. Its midpoint gives the threshold, with "
        "at most ±0.025 mV quantisation per threshold and ±0.05 mV per difference. "
        f"The maximum time step is {st['tmax_ps']} ps with `{st['options']}`.",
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
        out += [
            f"The [paired Monte Carlo study](devonly-attribution.pvt.20261213.md) reported a mean shift "
            f"of {MC_MEAN_MV} mV ({MC_RANGE_MV[0]} to {MC_RANGE_MV[1]} mV over 45 corners, N = 60, "
            f"3 mV staircase). The deterministic total averages {total['mean']:+.3f} mV over "
            f"{total['n']} paired corners, a difference of {total['mean'] - MC_MEAN_MV:+.3f} mV. "
            "The measurements differ in mismatch sampling and resolution. The two increments are conditional "
            "differences in a nonlinear circuit. They cannot isolate independent causes. The device-only "
            "step changes finger count and junction geometry together.",
            "",
        ]
    out += [
        "## Controls",
        "",
        f"Adding +{st['inject_mv']} mV in series with `vinp` must move the threshold by −{st['inject_mv']} mV "
        "to within one direct bracket width. Swapping the inputs must reverse the sign and preserve the magnitude "
        "within that width when the direct magnitude exceeds it. Elsewhere the swapped value must also lie "
        "within that width of zero and no sign reversal is claimed. Unresolved controls appear separately below.",
        "",
        "| Leg | positive pass / fail | positive shift (mV) | sign reversal pass / fail | "
        "within one bracket of 0 (no reversal claimed) pass / fail |",
        "|---|---|---|---|---|",
    ]
    for leg in mt.LEGS:
        c = sm["controls"][leg]
        out.append(
            f"| {LEG_NAMES[leg]} | {c['positive_pass']} / {c['positive_fail']} | "
            f"{rng(c['positive_shift_mv'])} | {c['sign_reversal']['pass']} / {c['sign_reversal']['fail']} | "
            f"{c['within_bracket_of_zero']['pass']} / {c['within_bracket_of_zero']['fail']} |"
        )
    out += ["", "## Numerics and history checks (tt / 27 C / 1.20 V)", ""]
    if r["checks"]:
        out += [
            f"The nominal probe repeats the grid settings. The fine probe limits steps to {st['fine_tmax_ps']} ps. "
            f"The history probe starts at {mt.VSTART_HISTORY_MV} mV instead of {mt.VSTART_MV} mV. "
            "Values are in direct, injected and swapped order.",
            "",
            "| Leg | check | probe brackets (mV) | grid midpoints (mV) |",
            "|---|---|---|---|",
        ]
        for c in r["checks"]:
            out.append(
                f"| {LEG_NAMES[c['leg']]} | {c['kind']} | "
                + " / ".join(interval(c["brackets"][i]) for i in mt.INSTANCES)
                + " | "
                + " / ".join(num(c["grid_threshold_mv"][i]) for i in mt.INSTANCES)
                + " |"
            )
    else:
        out.append("No single-corner check envelopes were supplied.")
    out += ["", "## Unresolved points", ""]
    if r["unresolved"]:
        out += ["| Corner | leg | instance | reason |", "|---|---|---|---|"]
        out += [
            f"| `{u['corner_id']}` | {LEG_NAMES[u['leg']]} | {u['instance']} | {u['reason']} |"
            for u in r["unresolved"]
        ]
    else:
        out.append("Every corner, leg and instance has a valid bracket.")
    out += [
        "",
        "## Per corner (mV)",
        "",
        "Brackets are `[lo, hi]` of the direct instance: `lo` read low, `hi` read high.",
        "",
        "| Corner | schematic | device-only | full PEX | sch -> dev | dev -> pex | total |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in r["rows"]:
        cells = [interval(row["legs"][leg]["a"]) for leg in mt.LEGS]
        out.append(
            f"| `{row['corner_id']}` | "
            + " | ".join(cells)
            + " | "
            + " | ".join(num(row["split_mv"][k]) for k, _, _ in SPLITS)
            + " |"
        )
    out += ["", "## Inputs", "", "| envelope | sha256 | where | jobs | klt | status |", "|---|---|---|---|---|---|"]
    for p in r["inputs"]:
        out.append(
            f"| `{p['file']}` | `{p['sha256'][:16]}...` | {p['where']} | "
            f"{', '.join(f'`{j}`' for j in p['jobs']) or '-'} | {p['klt_version']} | {p['status']} |"
        )
    if "manifest" in r:
        out += [
            "",
            "To fetch the stored inputs and verify the report, run from the repository root.",
            "",
            "```sh",
            "set -e",
            'dir="$(mktemp -d)"',
            f'manifest="{r["manifest"]}"',
            f'prefix="{r["store_prefix"]}"',
            "for file in " + " ".join(p["file"] for p in r["inputs"]) + "; do",
            '  klt artifact get "$manifest#$prefix/$file" -o "$dir/$file"',
            "done",
            f'python3 sim/comparator-pex/make_threshold_report.py --check "$dir" sim/comparator-pex/reports/{name}',
            "```",
            "",
        ]
    return "\n".join(out)


def main(argv) -> int:
    check = "--check" in argv
    args = [a for a in argv if a != "--check"]
    if len(args) != 2:
        print(
            "usage: make_threshold_report.py [--check] <envelope_dir> <out_stem> | --probe <envelope_dir>",
            file=sys.stderr,
        )
        return 2
    try:
        if args[0] == "--probe" and not check:
            return probe_summary(Path(args[1]))
        result = reduce_dir(Path(args[0]))
        bind_manifest(result, Path(args[1]))
    except (OSError, ValueError, KeyError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return write_pair(result, render, Path(args[1]), check)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
