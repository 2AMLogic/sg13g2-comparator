#!/usr/bin/env python3
"""Reduce the static-threshold grids of `make_threshold.py` (issue #662). DIAGNOSTIC.

    python3 sim/comparator-pex/make_threshold_report.py [--check] <envelope_dir> <out_stem>

<envelope_dir> holds `klt sim` envelopes named `<leg>.pvt.json` (45 PVT points,
required for all three legs) and, optionally, the single-corner numerics checks
`<leg>.nominal.json`, `<leg>.fine.json`, `<leg>.history.json`. Every envelope
must match its generated bench, included DUT and invocation from run_threshold.py.
The dated manifest must bind both files. Comparisons require the same MOS
library, its includes and the ordered OSDI binaries loaded by ngspice.
Each returned corner must record the expected transient arguments and each
passing run must prove precision.
Writes (or with --check, verifies) `<out_stem>.json` and `<out_stem>.md`,
where the stem ends in the manifest's date and optional rerun suffix.

A threshold comes only from recorded (vd, decision) pairs: the highest vd that
read below the threshold and the lowest that read above it. It is valid only if
the measured, unrounded bracket is at most 0.05 mV wide and positive;
anything else is reported as unresolved, never filled in.
"""
import hashlib
import math
import re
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
SPLITS = (("sch_to_dev", "devonly", "schematic"), ("dev_to_pex", "pex", "devonly"),
          ("sch_to_pex", "pex", "schematic"))
PROBES = ("nominal", "fine", "history")


def grid_ids() -> list:
    m = mt.corners(True)
    return [f"{p['name']}/novdd/{t}C/params:vdd_val={v}" for p in m["process"]
            for t in m["temperature_c"] for v in m["params"]["vdd_val"]]


def run_ids(kind: str) -> dict:
    """Map klt's separate mode runs to the PVT point and control they measure."""
    ids = grid_ids() if kind == "pvt" else [NOMINAL_ID]
    runs = {}
    for point in ids:
        for inst, mode in mt.MODES.items():
            cid = point.replace("params:", f"params:mode={mode},")
            if kind == "history":
                cid += f",vstart_mv={mt.VSTART_HISTORY_MV}"
            runs[cid] = (point, inst)
    return runs


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def within(value, limit, *operands):
    """Allow only floating-point representation error in the measured bound.

    The scale includes the operands of any subtraction or addition, so a
    small difference between two larger voltages gets the appropriate ULP.
    No physical or measurement tolerance is added.
    """
    return math.isfinite(value) and value <= limit + 4 * math.ulp(max(abs(v) for v in (limit, *operands)))


def decision(core, out):
    """True/False for a resolved high/low latch decision agreed by core and dout, else None."""
    if not (finite(core) and finite(out)):
        return None
    if core >= 0.9 and out >= 0.9:
        return True
    if core <= -0.9 and out <= 0.1:
        return False
    return None


def bracket(values: dict, inst: str, model_issue: str | None = None) -> dict:
    """Threshold of one instance from a corner's measurement values."""
    if model_issue:
        return {"valid": False, "lo_mv": None, "hi_mv": None, "threshold_mv": None,
                "unresolved_cycles": mt.N_CYCLES, "reason": model_issue}
    below, above, unresolved = [], [], 0
    for k in range(mt.N_CYCLES):
        vd = values.get(f"v{k}")
        d = decision(values.get(f"c{k}"), values.get(f"d{k}"))
        if not finite(vd) or d is None:
            unresolved += 1
            continue
        vd_mv = vd * 1e3
        if not math.isfinite(vd_mv):
            unresolved += 1
            continue
        is_above = d if mt.POLARITY[inst] > 0 else not d
        (above if is_above else below).append(vd_mv)
    res = {"valid": False, "lo_mv": None, "hi_mv": None, "threshold_mv": None,
           "unresolved_cycles": unresolved, "reason": None}
    if below:
        res["lo_mv"] = max(below)
    if above:
        res["hi_mv"] = min(above)
    if not below or not above:
        res["reason"] = "no decision of both polarities"
    elif not (res["lo_mv"] < res["hi_mv"] and
              within(res["hi_mv"] - res["lo_mv"], BRACKET_MV, res["hi_mv"], res["lo_mv"])):
        res["reason"] = "bracket not positive or wider than 0.05 mV"
    else:
        res["valid"] = True
        res["threshold_mv"] = (res["lo_mv"] + res["hi_mv"]) / 2
    return res


def controls(b: dict) -> dict:
    """Positive (0.5 mV series) and negative (swapped inputs) control verdicts."""
    a, p, s = (b[i]["threshold_mv"] for i in "aps")
    pos = {"shift_mv": None, "pass": None}
    neg = {"sum_mv": None, "kind": None, "pass": None}
    if a is None:
        return {"positive": pos, "negative": neg}
    lo, hi = b["a"]["lo_mv"], b["a"]["hi_mv"]
    width = min(hi - lo, BRACKET_MV)
    if p is not None:
        pos["shift_mv"] = p - a
        pos["pass"] = within(abs(pos["shift_mv"] + mt.INJECT_MV), width, p, a, mt.INJECT_MV, lo, hi)
    if s is not None:
        neg["sum_mv"] = a + s
        if not within(abs(a), width, lo, hi):
            neg["kind"] = "sign_reversal"
            neg["pass"] = a * s < 0 and within(abs(a + s), width, a, s, lo, hi)
        else:
            neg["kind"] = "within_bracket_of_zero"
            neg["pass"] = within(abs(s), width, lo, hi)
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


def reduce_values(values: dict, model_issue: str | None = None) -> dict:
    # A mixed worker fleet can put the control modes on different libraries.
    b = {i: bracket(values.get(i, {}), i, model_issue) for i in mt.INSTANCES}
    return {**b, "controls": controls(b)}


def stats(values: list) -> dict:
    if not values:
        return {"n": 0, "min": None, "mean": None, "max": None}
    return {"n": len(values), "min": round(min(values), 3), "max": round(max(values), 3),
            "mean": round(sum(values) / len(values), 3) + 0.0}


def verify_invocation(path: Path, leg: str, kind: str, digest: str) -> dict:
    """Verify the submitted request, including sections klt omits from corner IDs."""
    source = path.with_suffix(".invocation.json")
    record, invocation_digest = load_hashed(source)
    expected = mt.request(leg, kind)["corners"]["process"]
    if record.get("process") != expected:
        raise ValueError(f"{source.name}: expected plain MOS sections {expected}")
    request_digest = hashlib.sha256(mt.request_text(leg, kind).encode()).hexdigest()
    if record.get("request_sha256") != request_digest or record.get("envelope_sha256") != digest:
        raise ValueError(f"{source.name}: request or envelope hash mismatch")
    return {"invocation": source.name, "invocation_sha256": invocation_digest.removeprefix("sha256:"),
            "request_sha256": request_digest, "process": expected, "model_inputs": record.get("model_inputs")}


def verify_precision(path: Path, environment: dict):
    """Check the effective init file, including klt's optional thread pin."""
    init = environment.get("ngspice_init") or {}
    lines = [f"set measureprec={mt.MEASUREPREC}"]
    threads = environment.get("threads_per_worker")
    if threads is not None:
        lines.insert(0, f"set num_threads={threads}")
    digest = hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest()
    if init.get("source") != "request" or init.get("lines") != lines or init.get("sha256") != "sha256:" + digest:
        raise ValueError(f"{path.name}: expected ngspice init with measureprec={mt.MEASUREPREC}")


def is_sha256(value) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def osdi_identity(entries):
    """Keep preload order and ignore host-specific paths."""
    if not isinstance(entries, list) or not all(
            isinstance(item, dict) and is_sha256(item.get("sha256")) for item in entries):
        return None
    if [item.get("name") for item in entries] != [Path(path).name for path in mt.OSDI]:
        return None
    return tuple((item["name"], item["sha256"]) for item in entries)


def model_identity(envir: dict, fleet: list, bound) -> tuple:
    """One digest over every resolved model file, backed by every worker's executed bytes.

    `bound` is the SPICE closure run_threshold.py recorded at collection.
    Klt reports the ordered OSDI binaries separately on the executing host.
    """
    digest = envir.get("models_lib_sha256")
    if not is_sha256(digest):
        return None, "missing or invalid models_lib_sha256"
    if not isinstance(bound, list) or not all(
            isinstance(item, dict) and isinstance(item.get("name"), str) and item.get("kind") in ("library", "dependency")
            and is_sha256(item.get("source_sha256")) and is_sha256(item.get("sha256")) for item in bound):
        return None, "missing or invalid model file inventory"
    names = [item["name"] for item in bound]
    libraries = [item for item in bound if item["kind"] == "library"]
    if (len(set(names)) != len(names) or len(libraries) != 1 or libraries[0]["name"] != "cornerMOSlv.lib" or
            libraries[0]["source_sha256"] != digest):
        return None, "model file inventory does not match the MOS library"
    identity = hashlib.sha256()
    for item in sorted(bound, key=lambda item: item["name"]):
        identity.update(f"{item['source_sha256']}  {item['name']}\n".encode())
    # The batch client's preload list can describe a different installation.
    # Only the runner reports the binaries that executed the transient.
    osdi = None
    for job in fleet or [envir]:
        loaded = osdi_identity(job.get("runner_osdi_preload" if fleet else "osdi_preload"))
        if loaded is None or (osdi is not None and loaded != osdi):
            where = f"worker {job.get('job_id')}" if fleet else "local run"
            return None, f"missing or mismatched OSDI preload on {where}"
        osdi = loaded
    for name, sha in osdi:
        identity.update(f"OSDI {sha}  {name}\n".encode())
    if not fleet:
        if envir.get("models_lib_sha256_scope", "local") != "local":
            return None, "missing local MOS library evidence"
        return identity.hexdigest(), None

    # klt rewrites include paths, so a staged hash can differ from the source
    # hash. A client inventory alone cannot prove execution.
    def files(items):
        return sorted((str(item.get("name")), str(item.get("source_sha256")), str(item.get("sha256")))
                      for item in items if item.get("field", "models.lib") == "models.lib")

    if files(envir.get("staged_model_inputs") or []) != files(bound):
        return None, "staged model files differ from the collected inventory"
    staged = {item["name"]: item["sha256"] for item in bound}
    for job in fleet:
        worker = job.get("worker_environment") or {}
        inputs = worker.get("model_inputs")
        reported = job.get("runner_model_inputs")
        if inputs is None:
            inputs = reported
        for name in names:
            if [item.get("sha256") for item in inputs or [] if item.get("name") == name] != [staged[name]]:
                return None, f"missing or mismatched model file {name} on worker {job.get('job_id')}"
        if ((reported is not None and reported != inputs) or
                job.get("runner_models_lib_sha256") not in (None, staged["cornerMOSlv.lib"])):
            return None, f"missing or mismatched MOS library on worker {job.get('job_id')}"
    return identity.hexdigest(), None


def read_envelope(path: Path, leg: str, kind: str) -> tuple:
    """Verify the invocation and group independent runs by PVT point."""
    env, digest = load_hashed(path)
    envir = env.get("environment") or {}
    expected = [hashlib.sha256(mt.bench(leg).encode()).hexdigest(),
                hashlib.sha256((HERE / "dut" / mt.LEGS[leg]).read_bytes()).hexdigest()]
    if [item["sha256"] for item in envir.get("netlist_closure") or []] != expected:
        raise ValueError(f"{path.name}: netlist or include does not match {leg}")

    backend = (envir.get("backend") or {}).get("resolved")
    remote = envir.get("remote") or {}
    fleet = remote.get("fleet") or ([remote] if remote.get("job_id") else [])
    jobs = sorted({f["job_id"] for f in fleet if f.get("job_id")})
    if kind == "pvt" and (backend != "batch" or not jobs):
        raise ValueError(f"{path.name}: expected batch grid with job IDs")
    # klt distinguishes the staged closure from a closure read only during
    # --attach. The latter can describe a different job's collection request.
    if backend == "batch" and envir.get("netlist_closure_scope") != "staged":
        raise ValueError(f"{path.name}: batch netlist closure is not verified against staged inputs")
    if backend == "batch":
        if not fleet:
            raise ValueError(f"{path.name}: missing batch workers")
        if "job_ids" in remote and remote["job_ids"] != [job.get("job_id") for job in fleet]:
            raise ValueError(f"{path.name}: incomplete batch worker inventory")
        for job in fleet:
            verify_precision(path, job.get("worker_environment") or {})
    elif backend == "local":
        verify_precision(path, envir)
    else:
        raise ValueError(f"{path.name}: expected local or batch backend")

    corners = env.get("corners") or []
    if any(c.get("monte_carlo") is not None for c in corners):
        raise ValueError(f"{path.name}: expected deterministic corners")
    by_id = {c["corner_id"]: c for c in corners}
    if not by_id or len(by_id) != len(corners):
        raise ValueError(f"{path.name}: no corners or duplicate corner IDs")
    runs = run_ids(kind)
    if set(by_id) - runs.keys() or (kind != "pvt" and by_id.keys() != runs.keys()):
        raise ValueError(f"{path.name}: unexpected {kind} corner or missing probe mode")

    expected_args = mt.tran_args(kind)
    grouped = {}
    for cid, corner in by_id.items():
        args = corner.get("analysis_args")
        if args != expected_args:
            raise ValueError(f"{path.name} ({cid}): expected executed transient arguments {expected_args!r}, "
                             f"got {args!r}")
        point, inst = runs[cid]
        if corner.get("process") != point.split("/")[0] or (corner.get("params") or {}).get("mode") != mt.MODES[inst]:
            raise ValueError(f"{path.name} ({cid}): process or mode mismatch")
        values = corner_values(corner)
        if corner.get("status") == "pass" and values.get("precision") != mt.PRECISION_CHECK:
            raise ValueError(f"{path.name} ({cid}): insufficient .meas precision")
        grouped.setdefault(point, {})[inst] = values

    digest = digest.removeprefix("sha256:")
    invocation = verify_invocation(path, leg, kind, digest)
    models, issue = model_identity(envir, fleet if backend == "batch" else [], invocation.pop("model_inputs"))
    prov = {"file": path.name, "analysis_args": expected_args, "sha256": digest, **invocation,
            "models_lib_sha256": envir.get("models_lib_sha256"), "models_sha256": models, "model_issue": issue,
            "status": env.get("status"), "where": backend,
            "klt_version": (env.get("provenance") or {}).get("klt_version"), "jobs": jobs,
            "netlist_closure_sha256": expected, "netlist_closure_scope": envir.get("netlist_closure_scope"),
            "runner_compatibility": sorted({f["runner_compatibility"] for f in fleet
                                            if f.get("runner_compatibility")})}
    return grouped, prov


def comparable(left, right, incomparable):
    """Record a withheld comparison once, even for a full grid."""
    if left["models_sha256"] and left["models_sha256"] == right["models_sha256"]:
        return True
    reason = "unverified model files" if left["model_issue"] or right["model_issue"] else "different model files"
    incomparable.append({"inputs": [left["file"], right["file"]], "reason": reason})
    return False


def reduce_dir(envdir: Path) -> dict:
    ids = grid_ids()
    grid, sources = {}, {}
    for leg in mt.LEGS:
        path = envdir / f"{leg}.pvt.json"
        by_id, source = read_envelope(path, leg, "pvt")
        grid[leg] = {cid: reduce_values(by_id.get(cid, {}), source["model_issue"]) for cid in ids}
        sources[leg] = source

    prov = list(sources.values())
    incomparable = []
    allowed = {key: comparable(sources[hi], sources[lo], incomparable) for key, hi, lo in SPLITS}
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
            row["split_mv"][key] = a - b if allowed[key] and a is not None and b is not None else None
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
                 "positive_unresolved": sum(c["positive"]["pass"] is None for c in cs),
                 "negative_unresolved": sum(c["negative"]["pass"] is None for c in cs),
                 "positive_shift_mv": stats(shifts)}
        for kind in ("sign_reversal", "within_bracket_of_zero"):
            sel = [c["negative"] for c in cs if c["negative"]["kind"] == kind]
            entry[kind] = {"pass": sum(n["pass"] for n in sel), "fail": sum(not n["pass"] for n in sel)}
        summary["controls"][leg] = entry

    checks = []
    for leg in mt.LEGS:
        for kind in PROBES:
            path = envdir / f"{leg}.{kind}.json"
            if not path.is_file():
                continue
            by_id, source = read_envelope(path, leg, kind)
            prov.append(source)
            if not comparable(source, sources[leg], incomparable):
                continue
            res = reduce_values(by_id[NOMINAL_ID])
            ref = grid[leg][NOMINAL_ID]
            checks.append({"leg": leg, "kind": kind,
                           "brackets": res,
                           "grid_threshold_mv": {i: ref[i]["threshold_mv"] for i in mt.INSTANCES}})

    return {"issue": 662, "diagnostic_only": True,
            "settings": {"tmax_ps": mt.TSTEP_PS, "fine_tmax_ps": mt.TSTEP_FINE_PS, "options": mt.OPTIONS,
                         "measureprec": mt.MEASUREPREC, "bracket_mv": BRACKET_MV, "steps_mv": list(mt.STEPS_MV),
                         "inject_mv": mt.INJECT_MV, "corner_count": len(ids)},
            "inputs": prov, "summary": summary, "checks": checks, "rows": rows,
            "unresolved": unresolved, "incomparable": incomparable}


def bind_manifest(result: dict, stem: Path):
    """Require the exact set of named, hash-verified inputs for the report date."""
    date = re.fullmatch(r"([0-9]{8})(-[a-z])?", stem.suffix[1:])
    if not date:
        raise ValueError("report stem must end in .YYYYMMDD, optionally followed by a rerun suffix such as -b")
    day, revision = date.groups(default="")
    run = f"{day}-issue662-threshold{revision}"
    manifest = f"manifests/artifacts/comparator-pex-{run}.manifest.json"
    doc, _ = load_hashed(ROOT / manifest)
    entries = doc["entries"]
    recorded = {e["name"]: e["sha256"] for e in entries}
    prefix = f"sim/comparator-pex/reports/{run}"
    expected = {}
    for p in result["inputs"]:
        expected[f"{prefix}/{p['file']}"] = p["sha256"]
        expected[f"{prefix}/{p['invocation']}"] = p["invocation_sha256"]
    if len(recorded) != len(entries) or recorded != expected:
        raise ValueError(f"envelopes do not match {manifest}")
    result["manifest"] = manifest
    result["store_prefix"] = prefix


def num(v, signed=True):
    return "unresolved" if v is None else (f"{v:+.3f}" if signed else f"{v:.3f}")


def rng(s):
    if not s["n"]:
        return "no value"
    return f"{s['min']:+.3f} .. {s['max']:+.3f} (mean {s['mean']:+.3f}, n = {s['n']})"


def interval(b):
    return f"[{b['lo_mv']:+.6f}, {b['hi_mv']:+.6f}]" if b["valid"] else "unresolved"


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
        "At each PVT point, a (direct), p (injected) and s (swapped) run in separate transients, each with one "
        "latch and its own substrate. Bisection of `vd = vinp - vinn` uses one reset-and-evaluate clock cycle per decision, "
        f"final step {st['steps_mv'][-1]} mV. Each threshold is the midpoint of the bracket between the highest tested "
        "`vd` that read low and the lowest that read high (latch core and `dout` must agree). Same sign as `vos_mv` "
        f"of the Monte-Carlo offset bench. Measured endpoints must enclose a positive interval no wider than "
        f"{st['bracket_mv']} mV before rounding. Quantisation: each threshold is at most +-0.025 mV, each difference of two "
        f"thresholds +-0.05 mV. Solver: maximum time step {st['tmax_ps']} ps, `{st['options']}`. "
        f"Each passing transient returned the full precision check with `set measureprec={st['measureprec']}`.",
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
    if r["incomparable"]:
        out += ["## Incomparable inputs", "",
                "The following shifts and probe comparisons were withheld because the model files "
                "could not be matched.", ""]
        for item in r["incomparable"]:
            left, right = item["inputs"]
            out.append(f"- `{left}` and `{right}` ({item['reason']})")
        out.append("")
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
        "to within the measured direct bracket width. Negative: with the inputs swapped the threshold must reverse sign "
        "and match the magnitude within that width where the direct magnitude exceeds it; elsewhere the swapped value must "
        "also lie within that width of "
        "0, and no sign reversal is claimed.",
        "",
        "| Leg | positive pass / fail / unresolved | positive shift (mV) | sign reversal pass / fail | "
        "within one bracket of 0 (no reversal claimed) pass / fail | negative unresolved |",
        "|---|---|---|---|---|---|",
    ]
    for leg in mt.LEGS:
        c = sm["controls"][leg]
        out.append(f"| {LEG_NAMES[leg]} | {c['positive_pass']} / {c['positive_fail']} / {c['positive_unresolved']} | "
                   f"{rng(c['positive_shift_mv'])} | {c['sign_reversal']['pass']} / {c['sign_reversal']['fail']} | "
                   f"{c['within_bracket_of_zero']['pass']} / {c['within_bracket_of_zero']['fail']} | "
                   f"{c['negative_unresolved']} |")
    out += ["", "## Numerics and history checks (tt / 27 C / 1.20 V)", ""]
    if r["checks"]:
        out += [f"`nominal`: the grid settings run alone. `fine`: maximum time step {st['fine_tmax_ps']} ps. "
                f"`history`: first tested point {mt.VSTART_HISTORY_MV} mV instead of {mt.VSTART_MV} mV.", "",
                "| Leg | check | a / p / s brackets (mV) | 45-corner grid a / p / s midpoints (mV) |", "|---|---|---|---|"]
        for c in r["checks"]:
            out.append(f"| {LEG_NAMES[c['leg']]} | {c['kind']} | "
                       + " / ".join(interval(c["brackets"][i]) for i in mt.INSTANCES) + " | "
                       + " / ".join(num(c["grid_threshold_mv"][i]) for i in mt.INSTANCES) + " |")
    elif any(not p["file"].endswith(".pvt.json") for p in r["inputs"]):
        out.append("No comparable single-corner checks.")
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
            cells.append(interval(a))
        out.append(f"| `{row['corner_id']}` | " + " | ".join(cells) + " | "
                   + " | ".join(num(row["split_mv"][k]) for k, _, _ in SPLITS) + " |")
    out += ["", "## Inputs", "",
            f"Raw envelopes and invocation records are in the artifact store (`{r['manifest']}`). "
            "Each invocation binds the submitted request and envelope by SHA-256. The reducer verified the "
            "plain `mos_<process>` section for each process.", "",
            "The model files column combines the source hashes of `cornerMOSlv.lib` and its includes with "
            "the names and hashes of the OSDI binaries in ngspice preload order. For batch runs the reducer "
            "checks each staged library file and the executed preload list on every worker.", "",
            "| envelope | SHA-256 | request SHA-256 | model files SHA-256 | where | jobs | klt | status |",
            "|---|---|---|---|---|---|---|---|"]
    for p in r["inputs"]:
        model = p["models_sha256"]
        library = f"`{model}`" if model else p["model_issue"]
        out.append(f"| `{p['file']}` | `{p['sha256'][:16]}...` | `{p['request_sha256'][:16]}...` | {library} | {p['where']} | "
                   f"{', '.join(f'`{j}`' for j in p['jobs']) or '-'} | {p['klt_version']} | {p['status']} |")
    gets = " && ".join(f'klt artifact get "{r["manifest"]}#{r["store_prefix"]}/{file}" -o "sim/.work/t662/{file}"'
                       for p in r["inputs"] for file in (p["file"], p["invocation"]))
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
        bind_manifest(result, Path(args[1]))
    except (OSError, ValueError, KeyError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return write_pair(result, render, Path(args[1]), check)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
