#!/usr/bin/env python3
"""Sizing / bias search around ``w10`` for Row 2 and Row 4a together (issue #665).

Bench overrides only: ``design/``, ``sim/dut.json`` and the ratified table are
not touched, and nothing here ratifies anything. The campaign is stored
evidence: everything is staged under the git-ignored ``--root`` and stored with
``sim/run_store_evidence.py``.

    python3 sim/run_row2_search.py fast   --root DIR [--candidate NAME ...]
    python3 sim/run_row2_search.py noise  --root DIR --candidate NAME ...
    python3 sim/run_row2_search.py full   --root DIR --candidate NAME
    python3 sim/run_row2_search.py report --root DIR [--out JSON --out-md MD]

``fast``   kickback + regeneration on the 18-point screen grid.
``noise``  the Row 2 screen (18 points, N = 80 per rung), three per-process parts.
``full``   Rows 1-5 on the 45-point grid, plus the issue #634
           decision-qualified kickback (initialization phase) on the same grid.
``report`` re-reads the staged envelopes offline: the JSON record and, with
           ``--out``, the campaign summary ``--out-md``. The summary tabulates
           every screened candidate beside ``w10`` as archived in issue #498,
           grades any 45-point finalist with the standard grader, and states
           what was searched and what was not. Report destinations must be
           outside the staged scr_* and full_* directories.

``fast``, ``noise`` and ``full`` build (append-only) and submit to the batch
fleet with the capacity wait. Rerunning a command reuses a verified
envelope/invocation pair and retries missing parts. Run from the repository
root. To recover a wholly interrupted job, repeat the stage command with
exactly one ``--candidate NAME``, ``--part TAG`` and ``--resume-job JOB_ID``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kltsim import artifacts as artifacts_mod  # noqa: E402
from kltsim import build as build_mod  # noqa: E402
from kltsim import grade as grade_mod  # noqa: E402
from kltsim import kickback_decision as kd  # noqa: E402
from kltsim import loadwidth as lw  # noqa: E402
from kltsim import populations  # noqa: E402
from kltsim import sizesweep as sw  # noqa: E402
from kltsim import staged_run  # noqa: E402
from kltsim.benches import KICKBACK, OFFSET_MC, REGENERATION, TRANSIENT_NOISE  # noqa: E402

CAPACITY_WAIT_S = 600
FULL_BENCHES = (KICKBACK, REGENERATION, OFFSET_MC, TRANSIENT_NOISE)
#: the decision-qualified kickback part of a finalist (not a grader input).
INIT_TAG = "kickback-init"
NOISE_TAGS = tuple(f"{TRANSIENT_NOISE.name}.{sec}" for sec in sw.SCREEN_PROCESSES)

W10 = {**lw.candidate_geometry("10u")}
#: the run id this campaign is stored and committed under. It continues the
#: second campaign (PR #677), whose summary and manifest are append-only.
CAMPAIGN_ID = "20261227-issue665-row2-search-closeout"
PREVIOUS_CAMPAIGN = "20261227-issue665-row2-search-continuation"
PREVIOUS_MANIFEST = f"manifests/artifacts/klt-corner-verification-{PREVIOUS_CAMPAIGN}.manifest.json"


def _candidate(pair: str = "8u", ib: float = 1e-05, **widths: str) -> dict:
    """``w10`` with the input pair at ``pair`` and named instance widths."""
    geometry = {**W10, "XM1.w": pair, "XM2.w": pair}
    for inst, value in widths.items():
        geometry[f"{inst}.w"] = value
    return {"geometry": geometry, "params": {"dut_ib": ib}}


#: the declared set (posted on issue #665 before the first submission).
CANDIDATES = {
    "p9": _candidate("9u"),
    "p10": _candidate("10u"),
    "p10_sw16": _candidate("10u", XMSW="16u"),
    "p10_ib9": _candidate("10u", ib=9e-06),
    "p10_sw16_l8": _candidate("10u", XMSW="16u", XM5="8u", XM6="8u"),
    "p10_sw16_n8": _candidate("10u", XMSW="16u", XM3="8u", XM4="8u"),
    "p10_sw16_r4": _candidate("10u", XMSW="16u", XM7="4u", XM8="4u"),
}


def plan_bench(sub: Path, name: str, bench) -> list[tuple[Path, bytes]]:
    c = CANDIDATES[name]
    _body, _requests, files = build_mod.plan_bench_inputs(
        bench, sub, target="batch", param_overrides=c["params"],
        geometry_overrides=c["geometry"])
    return files


def plan_fast(root: Path, name: str) -> list[tuple[Path, bytes]]:
    sub = root / f"scr_{name}"
    out = []
    for bench in (KICKBACK, REGENERATION):
        out += [(p, sw.screen_request(d) if p.name.endswith(".request.json") else d)
                for p, d in plan_bench(sub, name, bench)]
    return out


def plan_noise(root: Path, name: str) -> list[tuple[Path, bytes]]:
    """The #498 Row 2 screen: tt/ff/ss parts derived from the full requests."""
    sub = root / f"scr_{name}"
    files = plan_bench(sub, name, TRANSIENT_NOISE)
    out = [files[0]]
    for section in sw.SCREEN_PROCESSES:
        tag = f"{TRANSIENT_NOISE.name}.{section}"
        full = next(json.loads(d) for p, d in files[1:] if p.name == f"{tag}.request.json")
        request = lw.tn_screen_request(full, section)
        out.append((sub / f"{tag}.request.json",
                    (json.dumps(request, indent=2) + "\n").encode("utf-8")))
    return out


def plan_full(root: Path, name: str) -> list[tuple[Path, bytes]]:
    sub = root / f"full_{name}"
    out = []
    for bench in FULL_BENCHES:
        out += plan_bench(sub, name, bench)
    # decision-qualified kickback: the #634 supplement and observables
    c = CANDIDATES[name]
    body = build_mod.compose_body(KICKBACK, build_mod.BATCH_OSDI_DIR,
                                  param_overrides=c["params"],
                                  geometry_overrides=c["geometry"]) + kd.init_supplement()
    request = build_mod.compose_request(KICKBACK, f"{INIT_TAG}.body.spice", "batch")
    request["measurements"] = list(request["measurements"]) + kd.kip.observables("init")
    out.append((sub / f"{INIT_TAG}.body.spice", body.encode("utf-8")))
    out.append((sub / f"{INIT_TAG}.request.json",
                (json.dumps(request, indent=2) + "\n").encode("utf-8")))
    return out


def check_returned_grid(tag: str, request: dict, env: dict) -> None:
    """Check each part before the grader normalizes sections and pools samples.

    A partial response is valid input. The grader accounts for missing points
    against the full grid.
    """
    grid = request["corners"]
    rails = grid["supply_v"]
    monte_carlo = bool(request.get("monte_carlo"))
    settings = list(product(grid["process"], zip(*rails.values(), strict=True), grid["temperature_c"]))
    bases = {}
    for corner in env["corners"]:
        supplies = corner.get("supply_v")
        if not isinstance(supplies, dict) or supplies.keys() != rails.keys():
            raise ValueError(f"{tag}: unexpected supply rails")
        point = (corner.get("process"), tuple(supplies[rail] for rail in rails),
                 corner.get("temperature_c"))
        if point not in settings:
            raise ValueError(f"{tag}: corner outside requested grid: {point}")
        if (corner.get("monte_carlo") is not None) != monte_carlo:
            raise ValueError(f"{tag}: unexpected Monte Carlo sample type at {point}")
        if monte_carlo:
            base = populations.base_corner_id(corner)
            if base.partition("/")[0] != point[0] or bases.setdefault(base, point) != point:
                raise ValueError(f"{tag}: population {base!r} does not identify {point}")
    # The grader pools population summaries by base ID as well as samples by
    # PVT. A different part must never supply a missing summary for this one.
    measurements = env.get("measurements", [])
    if not isinstance(measurements, list):
        raise ValueError(f"{tag}: malformed measurement summaries")
    for measurement in measurements:
        if not isinstance(measurement, dict):
            raise ValueError(f"{tag}: malformed measurement summary")
        mc = measurement.get("monte_carlo")
        if mc is None:
            continue
        summaries = mc.get("by_corner", []) if isinstance(mc, dict) else None
        if not isinstance(summaries, list):
            raise ValueError(f"{tag}: malformed population summaries")
        for entry in summaries:
            cid = entry.get("corner_id") if isinstance(entry, dict) else None
            if not isinstance(cid, str) or cid not in bases:
                raise ValueError(f"{tag}: summary outside returned grid: {cid!r}")


def read_part(request: Path, planned: dict[Path, bytes],
              envelope: Path, invocation: Path) -> tuple[dict, dict, dict]:
    """Verify one saved result against the exact request and body for its arm."""
    tag = request.name.removesuffix(".request.json")
    request_bytes = planned[request]
    spec = json.loads(request_bytes)
    body = request.parent / spec["netlist"]
    problems = artifacts_mod.check([(request, request_bytes), (body, planned[body])])
    if problems:
        raise ValueError(f"{tag}: staged inputs differ from candidate plan: {problems[0]}")
    for path in (envelope, invocation):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"{tag}: missing or unsafe evidence file: {path.name}")
    raw = envelope.read_bytes()
    env, inv = json.loads(raw), json.loads(invocation.read_bytes())
    if not isinstance(env, dict) or not isinstance(inv, dict):
        raise ValueError(f"{tag}: envelope and invocation must be JSON objects")
    body_sha = build_mod.sha256_bytes(planned[body])
    try:
        recorded_body = env["provenance"]["input"]["content_hash"]
    except (KeyError, TypeError):
        raise ValueError(f"{tag}: envelope has no simulated netlist digest") from None
    environment = env.get("environment", {})
    if (recorded_body != "sha256:" + body_sha or not isinstance(environment, dict)
            or environment.get("netlist_sha256", body_sha) != body_sha):
        raise ValueError(f"{tag}: simulated netlist differs from {body.name}")
    if environment.get("netlist_source") != spec["netlist_source"]:
        raise ValueError(f"{tag}: environment.netlist_source is {environment.get('netlist_source')!r}")
    corners = env.get("corners")
    if not isinstance(corners, list) or not all(isinstance(c, dict) for c in corners):
        raise ValueError(f"{tag}: malformed envelope corners")
    if inv.get("tag") != tag or inv.get("exit_code") not in (0, 3, 4):
        raise ValueError(f"{tag}: invocation has the wrong tag or an invalid simulator exit")
    checked = {"request_sha256": build_mod.sha256_bytes(request_bytes),
               "envelope_sha256": build_mod.sha256_bytes(raw)}
    grade_mod.check_invocation_digests(tag, inv, checked, checked["envelope_sha256"], problems)
    if problems:
        raise ValueError(problems[0])
    check_returned_grid(tag, spec, env)
    return env, inv, checked


def submit_request(path: Path, planned: dict[Path, bytes], *, resume_job: str | None = None) -> int:
    args = argparse.Namespace(klt="klt", force=False, capacity_wait_s=CAPACITY_WAIT_S)
    tag = path.name.removesuffix(".request.json")

    def read_pair(envelope: Path, invocation: Path) -> dict:
        return read_part(path, planned, envelope, invocation)[0]

    def check_finished(envelope: Path, invocation: Path) -> None:
        env = read_pair(envelope, invocation)
        if staged_run.wholly_interrupted(env):
            remote = env["environment"].get("remote")
            job = remote.get("job_id") if isinstance(remote, dict) else None
            if not isinstance(job, str) or not job:
                raise ValueError("fleet part was wholly interrupted and has no recorded job ID")
            candidate = path.parent.name.split("_", 1)[1]
            raise ValueError(f"fleet job {job!r} was wholly interrupted; repeat this stage with "
                             f"--candidate {candidate} --part {tag} --resume-job {job!r}")

    try:
        if resume_job is not None:
            return staged_run.resume_part(path, path.parent, tag, args, {}, resume_job,
                                          read_pair, check_result=check_finished)
        return staged_run.submit_part(path, path.parent, tag, args, {}, retries=3, wait_s=120,
                                      read_existing=check_finished)
    except (OSError, ValueError, staged_run.StagedRunError) as exc:
        print(f"{path.parent.name}/{tag}: {exc}", file=sys.stderr)
        return 1


def submit(planned: dict[Path, bytes], jobs: int) -> int:
    requests = [p for p in planned if p.name.endswith(".request.json")]
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return max(pool.map(lambda path: submit_request(path, planned), requests), default=0)


# --------------------------------------------------------------------------- #
# report
# --------------------------------------------------------------------------- #


#: the archived 18-point screen of ``w10`` (issue #498): its fast benches are
#: deterministic and committed, so they are re-reduced here; its Row 2 screen
#: mean is read from the committed study report (the Monte Carlo envelopes
#: behind it are stored evidence).
W10_CAMPAIGN = "20261121-issue498"
#: the archived 18-point screen of ``w10`` with its stored transient-noise
#: envelopes fetched back (hash-verified against the #498 ``-mc`` manifest)
#: beside the committed requests and invocations; when present, ``w10``'s
#: per-point screen sigmas are recomputed here for the paired comparison.
W10_REF_DIR = build_mod.SIM_DIR / ".work" / "issue665-ref" / "scr_w10"
W10_MC_CAMPAIGN = f"{W10_CAMPAIGN}-mc"
W10_MC_MANIFEST = f"manifests/artifacts/klt-corner-verification-{W10_MC_CAMPAIGN}.manifest.json"

#: fast-bench screen metric -> (DR-0002 row, label, unit); Row 5b has no Target.
SCREEN_METRIC_ROWS = (
    ("qkick_worst", "4a", "injected charge per side, worst", "fC"),
    ("sigdep_worst", "4b", "signal-dependent residue, worst", "uV"),
    ("td50_worst", "3a", "decision time at 50 mV, worst", "ns"),
    ("tau_worst", "3b", "regeneration time constant, worst", "ps"),
    ("td01_worst", "3c", "decision time at 0.1 mV, worst", "ns"),
    ("p_avg_worst", "5b", "average power, worst", "uW"),
)

#: DR-0002 rows of the 45-point grade tabulated beside ``w10``'s archived one
#: (5a is the coverage row; 4c is reporting only).
FULL_ROWS = ("1", "2", "3a", "3b", "3c", "4a", "4b", "4c", "5a", "5b")


def reference() -> dict:
    """``w10`` as measured in issue #498: its 18-point screen and its 45-point grade."""
    camp = build_mod.EXPERIMENT_DIR / "campaigns" / W10_CAMPAIGN
    fast, = sw.screen(camp, subdirs=[camp / "scr_w10"])
    study = json.loads((camp / "loadwidth-final.json").read_text(encoding="utf-8"))
    w10, = [c for c in study["candidates"] if c["name"] == "w10"]
    grade = json.loads((camp / "full_w10" / "grading.json").read_text(encoding="utf-8"))
    out = {"campaign": W10_CAMPAIGN, "metrics": fast["metrics"],
           "row2_screen": w10["row2"]["statistic"], "geometry": fast["geometry"],
           "row2_per_point": None, "row2_envelopes": {},
           "full": {r["id"]: r for r in grade["rows"]}}
    parts = [W10_REF_DIR / f"{tag}.envelope.json" for tag in NOISE_TAGS]
    if all(part.is_file() for part in parts):
        manifest = json.loads((build_mod.REPO_ROOT / W10_MC_MANIFEST).read_bytes())
        archived = {entry["name"]: entry["sha256"] for entry in manifest["entries"]}
        hashes = {part.name: build_mod.sha256_file(part) for part in parts}
        prefix = (camp.with_name(W10_MC_CAMPAIGN) / "scr_w10").relative_to(
            build_mod.REPO_ROOT).as_posix()
        if all(archived.get(f"{prefix}/{part}") == sha for part, sha in hashes.items()):
            noise = lw.screen_row2(W10_REF_DIR)
            if (noise["statistic"] or {}).get("grid_mean") == out["row2_screen"]["grid_mean"]:
                out["row2_per_point"] = noise["monte_carlo_per_point"]
                out["row2_envelopes"] = hashes
    return out


def load_bench(sub: Path, bench: str, tags: tuple[str, ...],
               planned: dict[Path, bytes]) -> tuple[grade_mod.BenchEvidence, dict]:
    """Load the verified parts of a bench and retain any rejected part's reason."""
    body = sub / f"{bench}.body.spice"
    data = planned[body]
    has_body = not artifacts_mod.check([(body, data)])
    evidence = grade_mod.BenchEvidence(
        name=bench, envelopes=[], body_text=data.decode("utf-8") if has_body else None)
    invocations = {}
    for tag in tags:
        envelope, invocation = staged_run.pair(sub, tag)
        if not any(p.exists() or p.is_symlink() for p in (envelope, invocation)):
            continue
        request = sub / f"{tag}.request.json"
        try:
            env, inv, checked = read_part(request, planned, envelope, invocation)
        except (OSError, ValueError) as exc:
            evidence.chain_problems.append(f"{envelope.name}: {exc}")
            continue
        evidence.envelopes.append((tag, env))
        evidence.envelope_files[tag] = checked["envelope_sha256"]
        evidence.chain_checked[tag] = checked
        invocations[tag] = inv
    return evidence, invocations


def screen_rows(root: Path, name: str, dut: grade_mod.DutReference) -> tuple[dict, dict]:
    """The screen row of one candidate and the runtime of each of its verified parts."""
    sub = root / f"scr_{name}"
    planned = dict(plan_fast(root, name) + plan_noise(root, name))
    kickback, inv = load_bench(sub, KICKBACK.name, (KICKBACK.name,), planned)
    regen, regen_inv = load_bench(sub, REGENERATION.name, (REGENERATION.name,), planned)
    runtimes = {tag: environment(env, invocations[tag]) for evidence, invocations in
                ((kickback, inv), (regen, regen_inv)) for tag, env in evidence.envelopes}
    candidate = CANDIDATES[name]
    geometry = {**candidate["geometry"], **candidate["params"]}
    fast = sw.screen_candidate(sub, {ev.name: ev for ev in (kickback, regen)}, dut, geometry, [])
    breaches, unavailable = lw._fast_gates(fast)
    out = {"name": name, **candidate, "metrics": fast["metrics"],
           "geometry_problems": fast["geometry_problems"],
           "benches": {b: {"present": v["present"], "evidence_rejections": v["evidence_rejections"]}
                       for b, v in fast["benches"].items()},
           "fast_breaches": breaches, "fast_unavailable": unavailable,
           "row2_screen": None, "row2_problems": [], "row2_notes": [],
           "row2_partial": [], "units_submitted": planned_units(planned)}
    noise, noise_inv = load_bench(sub, TRANSIENT_NOISE.name, NOISE_TAGS, planned)
    runtimes.update({tag: environment(env, noise_inv[tag]) for tag, env in noise.envelopes})
    out["row2_problems"] = noise.chain_problems
    if not noise.envelopes:
        return out, runtimes
    dut_problems = grade_mod.check_dut(noise, dut)
    if dut_problems:
        out["row2_problems"].extend(dut_problems)
        return out, runtimes
    # Only bound parts enter reduction. Missing or rejected parts leave holes
    # in the expected 18 points even if other processes have valid results.
    details, notes = grade_mod.mc_probit_noise(noise, lw._row2_evidence(), lw.SCREEN_GRID)
    stat = grade_mod.grade_grid_mean(details, {"max": _bound("2")})
    out["row2_screen"], out["row2_notes"] = stat, notes
    points = [{"point": d["point"], "sigma": d["sigma"]} for d in details]
    if len(noise.envelopes) == len(NOISE_TAGS):
        if stat["points_valid"] == stat["points_expected"]:
            out["row2_per_point"] = points
    else:
        parts = [tag.rsplit(".mos_", 1)[1] for tag, _ in noise.envelopes]
        out["row2_partial"] = [{"parts": parts, "problems": [],
                               "points": [d for d in points if d["point"].split("_")[0] in parts]}]
    return out, runtimes


def paired_deltas(points: list[dict], ref: dict) -> dict | None:
    """Mean and paired standard error of ``points`` minus ``w10`` at the same
    points (characterization)."""
    theirs = ref.get("row2_per_point")
    if not theirs or not points:
        return None
    ref_sigma = {d["point"]: d["sigma"] for d in theirs}
    deltas = [d["sigma"] - ref_sigma[d["point"]] for d in points
              if d["sigma"] is not None and ref_sigma.get(d["point"]) is not None]
    n = len(deltas)
    if n < 2:
        return None
    mean = sum(deltas) / n
    sd = (sum((x - mean) ** 2 for x in deltas) / (n - 1)) ** 0.5
    return {"points": n, "mean_delta_mv": mean, "paired_se_mv": sd / n ** 0.5,
            "t": mean / (sd / n ** 0.5) if sd else None}


def paired_row2(screen: dict, ref: dict) -> dict | None:
    """Paired per-point deltas against ``w10``'s archived screen (the complete
    18-point screen only)."""
    return paired_deltas(screen.get("row2_per_point"), ref)


def request_units(request: dict) -> int:
    """Count PVT points times trials. klt sweeps supply rails together by index."""
    corners = request["corners"]
    supply_steps, = {len(voltages) for voltages in corners["supply_v"].values()}
    trials = (request.get("monte_carlo") or {}).get("n", 1)
    return len(corners["process"]) * supply_steps * len(corners["temperature_c"]) * trials


def planned_units(planned: dict[Path, bytes]) -> int:
    return sum(request_units(json.loads(data)) for path, data in planned.items()
               if path.name.endswith(".request.json") and path.is_file()
               and not path.is_symlink() and path.read_bytes() == data)


def selection(screen: list[dict]) -> dict:
    """Candidates inside every fast-bench Target on the screen, and the one
    the Row 2 screen ranks lowest among them."""
    inside = [r for r in screen
              if not (r["fast_breaches"] or r["fast_unavailable"] or r["geometry_problems"])]
    ranked = [r for r in inside if r["row2_screen"] and r["row2_screen"].get("grid_mean") is not None
              and not r["row2_problems"]]
    ranked.sort(key=lambda r: r["row2_screen"]["grid_mean"])
    return {"inside_fast_gates": [r["name"] for r in inside],
            "ranked": [r["name"] for r in ranked],
            "best": ranked[0]["name"] if ranked else None}


def qualified_kickback(evidence: grade_mod.BenchEvidence) -> dict | None:
    if not (evidence.envelopes or evidence.chain_problems):
        return None
    grid = kd.expected_keys()
    corners, notes = {}, list(evidence.chain_problems)
    if evidence.envelopes:
        corners, notes = kd.kb.load_points(evidence.envelopes[0][1])
    records = []
    for key in grid:
        label = kd.point_label(key)
        if key not in corners:
            notes.append(f"{label}: no unambiguous corner in the envelope")
            continue
        records.append({**kd.evaluate_corner(corners[key]), "point": label})
    summary = {row: kd.summarise(records, row, points_expected=len(grid)) for row in kd.ROWS}
    for row in summary.values():
        if notes and row["points_qualified"] == row["points_expected"]:
            row.update(verdict="INCOMPLETE (unexpected grid evidence)", stretch_verdict=None)
    return {"points": len(records), "notes": notes, "summary": summary}


def full_rows(root: Path, name: str, dut: grade_mod.DutReference) -> dict:
    sub = root / f"full_{name}"
    planned = dict(plan_full(root, name))
    loaded = {bench.name: load_bench(sub, bench.name, tuple(build_mod.part_tags(bench)), planned)
              for bench in FULL_BENCHES}
    benches = {bench: evidence for bench, (evidence, _) in loaded.items()}
    spec = json.loads((build_mod.EXPERIMENT_DIR / "rows.json").read_text(encoding="utf-8"))
    result = grade_mod.grade(spec, benches, dut)
    result["campaign"] = sub.name
    init, init_inv = load_bench(sub, INIT_TAG, (INIT_TAG,), planned)
    runtimes = {tag: environment(env, invocations[tag])
                for evidence, invocations in [*loaded.values(), (init, init_inv)]
                for tag, env in evidence.envelopes}
    problems = [f"{bench}: {problem}" for bench, ev in result["benches"].items()
                for problem in ev["chain_problems"] + ev["dut_problems"]]
    return {"name": name, "grading": result, "qualified_kickback": qualified_kickback(init),
            "problems": problems, "units_submitted": planned_units(planned),
            "part_environment": runtimes}


def environment(env: dict, invocation: dict) -> dict:
    """Engine, client and fleet job of one verified envelope."""
    runtime = env.get("environment", {})
    remote = runtime.get("remote") or {}
    return {"klt": invocation.get("klt_version"), "ngspice": runtime.get("engine_version"),
            "job": remote.get("job_id"), "status": env.get("status"),
            "units": env.get("corner_count")}


def restored_from_previous(root: Path, parts: dict[str, dict]) -> dict | None:
    """Compare the files of every accepted part (``parts``: staged directory
    name -> verified tags) with the previous campaign's manifest by sha256. A
    digest match says the bytes are that stored object; a difference says only
    that they are not, not where they came from. Rejected pairs are in neither
    list. ``None`` when that manifest is not committed here."""
    path = build_mod.REPO_ROOT / PREVIOUS_MANIFEST
    if not path.is_file():
        return None
    prefix = f"sim/klt-corner-verification/campaigns/{PREVIOUS_CAMPAIGN}/"
    archived = {entry["name"].removeprefix(prefix): entry["sha256"]
                for entry in json.loads(path.read_bytes())["entries"]}
    identical, differing = [], []
    for directory, runtimes in parts.items():
        sub = root / directory
        for tag in runtimes:
            for part in staged_run.pair(sub, tag):
                key = f"{directory}/{part.name}"
                same = archived.get(key) == build_mod.sha256_file(part)
                (identical if same else differing).append(key)
    return {"campaign": PREVIOUS_CAMPAIGN, "manifest": PREVIOUS_MANIFEST,
            "identical": identical, "differing": differing}


def report(root: Path) -> dict:
    dut = grade_mod.load_dut_reference()
    screen, parts = [], {}
    for name in CANDIDATES:
        if (root / f"scr_{name}").is_dir():
            row, runtimes = screen_rows(root, name, dut)
            screen.append(row)
            parts[name] = runtimes
    full = [full_rows(root, name, dut) for name in CANDIDATES
            if (root / f"full_{name}").is_dir()]
    ref = reference()
    for row in screen:
        row["row2_paired_vs_w10"] = paired_row2(row, ref)
    out = {"schema": "sg13g2-comparator/row2-search-report/1", "issue": 665,
           "campaign": CAMPAIGN_ID, "reference": ref, "screen": screen,
           "selection": selection(screen), "full": full,
           "part_environment": parts,
           "screen_environment": {n: r.get(KICKBACK.name) for n, r in parts.items()
                                  if r.get(KICKBACK.name)},
           "continues": restored_from_previous(root, {
               **{f"scr_{n}": r for n, r in parts.items()},
               **{f"full_{r['name']}": r["part_environment"] for r in full}})}
    out["fast_missing"] = {
        name: [b for b in sw.SCREEN_BENCHES
               if not (root / f"scr_{name}" / f"{b}.envelope.json").is_file()]
        for name in CANDIDATES}
    out["units_submitted"] = sum(r["units_submitted"] for r in screen + full)
    out["outcome"] = outcome(out)
    return out


def _f(x, d=4):
    return "-" if x is None else f"{x:.{d}g}"


def _bound(row_id: str, kind: str = "target"):
    spec = json.loads((build_mod.EXPERIMENT_DIR / "rows.json").read_text(encoding="utf-8"))
    row = next(r for r in spec["rows"] if r["id"] == row_id)
    return (row.get(kind) or {}).get("max") or None


def _cell(cell: dict, d: int = 4) -> str:
    if cell["available"]:
        return f"**{_f(cell['value'], d)}** ({cell['point']})"
    why = next(iter(cell["rejections"]), None)
    return f"unavailable ({cell['valid']}/{cell['expected']} valid{'; ' + why if why else ''})"


def _verdict(value, bound) -> str:
    if value is None or bound is None:
        return "-"
    return grade_mod.PASS if value <= bound else grade_mod.FAIL


#: instance groups whose two halves are always resized together
GROUPS = (("XM1", "XM2", "input pair"), ("XM3", "XM4", "XM3/XM4"), ("XM5", "XM6", "XM5/XM6"),
          ("XM7", "XM8", "XM7/XM8"))


def _um(width: str) -> str:
    return f"{float(width.rstrip('u')):g} um"


def _geometry_label(name: str) -> str:
    """The candidate's departures from ``w10``, in words."""
    c = CANDIDATES[name]
    parts = []
    for a, b, label in GROUPS:
        key = f"{a}.w"
        if c["geometry"].get(key) != W10.get(key):
            parts.append(f"{label} {_um(c['geometry'][key])}")
    if c["geometry"]["XMSW.w"] != W10["XMSW.w"]:
        parts.append(f"switch {_um(c['geometry']['XMSW.w'])}")
    if c["params"]["dut_ib"] != 1e-05:
        parts.append(f"`dut_ib` {c['params']['dut_ib'] * 1e6:g} uA")
    return ", ".join(parts)


REASONS = {
    "p9": "about 22 fC interpolated between the 8 and 12 um pairs; the safe step",
    "p10": "about 25 fC interpolated; the upper edge of Row 4a",
    "p10_sw16": "a smaller switch: less tail-current slew, lower bandwidth and a little less kickback",
    "p10_ib9": "the same aim through the bias",
    "p10_sw16_l8": "narrower loads give back Row 3c time (the `w8` screen: 1.915 vs 1.977 ns)",
    "p10_sw16_n8": "more regeneration gm to offset the slower tail",
    "p10_sw16_r4": "less reset-device capacitance on the latch nodes, for Row 3c",
}


#: rows that must PASS for a candidate to "meet Row 2 and Row 4a together"
#: (issue #665); Row 5b is reported, not gated.
GATED_ROWS = ("1", "2", "3a", "3b", "3c", "4a", "4b", "5a")


def outcome(result: dict) -> dict:
    """Keep measured failures visible while withholding incomplete final grades."""
    out = {"meets": [], "fails": [], "incomplete": []}
    expected_points = len(kd.expected_keys())
    for r in result["full"]:
        rows = {row["id"]: row for row in r["grading"]["rows"]}
        verdicts = {key: rows[key]["target_verdict"] for key in GATED_ROWS}
        qk = ((r.get("qualified_kickback") or {}).get("summary") or {}).get("row4a")
        qualified = qk["verdict"] if qk else "not run"
        if qualified in ("MET", "NOT MET") and qk["points_qualified"] != expected_points:
            qualified = "INCOMPLETE (unexpected grid evidence)"
        verdicts["4a"] = {"MET": grade_mod.PASS, "NOT MET": grade_mod.FAIL}.get(
            qualified, grade_mod.INCOMPLETE)
        failures = [row for row, verdict in verdicts.items() if verdict == grade_mod.FAIL]
        problems = list(r["problems"]) + [
            f"row {row}: {verdict}" for row, verdict in verdicts.items()
            if verdict not in (grade_mod.PASS, grade_mod.FAIL) and row != "4a"]
        # Row 4a uses the qualified bench. Row 5a has its own coverage verdict.
        # A FAIL can coexist with missing points, and 4c and 5b are report-only.
        for row in FULL_ROWS:
            if row in ("4a", "5a"):
                continue
            target = rows[row].get("target") or {}
            valid = target.get("points_valid", 0)
            if valid != expected_points:
                missing = target.get("points_missing_or_invalid") or []
                why = "; ".join(f"{m.get('point')}: {m.get('why')}" for m in missing[:3])
                if len(missing) > 3:
                    why += f"; and {len(missing) - 3} more"
                problems.append(f"row {row}: {valid}/{expected_points} points valid"
                                + (f" ({why})" if why else ""))
        entry = {"name": r["name"], "failing_rows": failures, "problems": problems,
                 "qualified_row4a": qualified,
                 "row2_grid_mean": (rows["2"].get("target") or {}).get("grid_mean")}
        if qk:
            entry["qualified_row4a_max"] = qk["max"]
        if problems or verdicts["4a"] == grade_mod.INCOMPLETE:
            out["incomplete"].append(entry)
        elif failures:
            out["fails"].append(entry)
        else:
            entry["row2_margin_mv"] = _bound("2") - entry["row2_grid_mean"]
            entry["row2_grid_mean_se_mv"] = None  # the full-grid campaign does not estimate this
            out["meets"].append(entry)
    return out


def _paired_text(paired: dict) -> str:
    t = paired["t"]
    t_text = f"{t:.2f}" if t is not None else "undefined"
    return (f"{paired['mean_delta_mv'] * 1e3:+.1f} +/- "
            f"{paired['paired_se_mv'] * 1e3:.1f} uV (t = {t_text}, {paired['points']} points)")


def _scope(result: dict, ver: dict) -> list[str]:
    screen = {r["name"]: r for r in result["screen"]}
    L = ["## Result", ""]
    if ver["meets"]:
        for e in ver["meets"]:
            L.append(f"- **`{e['name']}` meets Row 2 and Row 4a together**: Rows {', '.join(GATED_ROWS)} "
                     f"PASS at 45/45 valid points, Row 2 grid mean {_f(e['row2_grid_mean'], 6)} mV rms "
                     f"against <= {_bound('2'):g} (margin {_f(e['row2_margin_mv'], 5)} mV rms), and "
                     f"decision-qualified worst-side charge {_f(e['qualified_row4a_max'], 4)} fC "
                     f"against <= {_bound('4a'):g} fC. Full-grid Row 2 uncertainty was not measured.")
    elif ver["fails"]:
        L.append("**No candidate graded on the 45-point grid in this campaign meets Row 2 and "
                 "Row 4a together.**")
    elif ver["incomplete"]:
        if all("2" in e["failing_rows"] for e in ver["incomplete"]):
            L.append("**No candidate graded on the 45-point grid in this campaign meets Row 2 and "
                     "Row 4a together: each fails Row 2 with every grid point valid.** No "
                     "finalist's decision-qualified Row 4a is complete, so no final grade is "
                     "published; a measured Row 2 failure does not depend on that qualification.")
        else:
            L.append("**No finalist has a complete 45-point grade in this campaign.**")
    else:
        L.append("**No candidate was graded on the 45-point grid in this campaign, so none is "
                 "reported as meeting Row 2 and Row 4a together.** The screen evidence below is "
                 "what was measured.")
    for e in ver["fails"]:
        L.append(f"- `{e['name']}` does not: fails Rows {', '.join(e['failing_rows'])}"
                 + (f"; Row 2 grid mean {_f(e['row2_grid_mean'], 6)} mV rms" if e["row2_grid_mean"] else "")
                 + f"; decision-qualified Row 4a {e['qualified_row4a']}.")
    for e in ver["incomplete"]:
        reasons = list(e["problems"])
        if e["failing_rows"]:
            reasons.append(f"fails Rows {', '.join(e['failing_rows'])}"
                           + (f" (Row 2 grid mean {_f(e['row2_grid_mean'], 6)} mV rms against "
                              f"<= {_bound('2'):g})" if e["row2_grid_mean"] else ""))
        reasons.append(f"decision-qualified Row 4a {e['qualified_row4a']}")
        L.append(f"- `{e['name']}` is INCOMPLETE on the 45-point grid: {'; '.join(reasons)}.")
    L += ["", "Row 2 screen evidence (18 points unless a part count is given; characterization "
          "at the unchanged injection, not a verdict):", ""]
    has_noise = False
    ref = result["reference"]
    ref_mean = ref["row2_screen"]["grid_mean"]
    for r in result["screen"]:
        stat = r.get("row2_screen") or {}
        valid = stat.get("points_valid", 0)
        if not valid:
            if r["row2_problems"] or stat:
                has_noise = True
                L.append(f"- `{r['name']}`: no valid Row 2 points.")
            continue
        has_noise = True
        mean = stat.get("grid_mean")
        if mean is not None:
            paired = r.get("row2_paired_vs_w10")
            comparison = f" Paired delta {_paired_text(paired)}." if paired else ""
            L.append(f"- `{r['name']}`: 18-point mean {_f(mean, 6)} mV rms against "
                     f"`w10`'s archived {_f(ref_mean, 6)} (x{mean / ref_mean:.3f}).{comparison} "
                     f"Its worst Row 3c decision time is {_f(r['metrics']['td01_worst']['value'])} ns "
                     f"against `w10`'s {_f(ref['metrics']['td01_worst']['value'])} ns.")
        else:
            L.append(f"- `{r['name']}`: {valid} of {stat['points_expected']} points valid. "
                     "No screen mean.")
    if not has_noise:
        L.append("- none: no Row 2 screen part ran.")
    L += ["", "## What was searched, and what was not", "",
          "Every setting below is the DR-0001 topology with one geometry and bias override;",
          "`w10` is the reference and was not re-run.", "",
          "| candidate | change from `w10` | outcome of this campaign |", "|---|---|---|"]
    finalists = {e["name"]: (status, e) for status, entries in ver.items() for e in entries}
    for name in CANDIDATES:
        r = screen.get(name)
        if name in finalists:
            status, entry = finalists[name]
            if status == "meets":
                why = "45-point grade: meets every gated Target"
            elif status == "fails":
                why = f"45-point grade: fails Rows {', '.join(entry['failing_rows'])}"
            else:
                why = "45-point grade: INCOMPLETE"
                if entry["failing_rows"]:
                    why += (f" (fails Rows {', '.join(entry['failing_rows'])}; decision-qualified "
                            f"Row 4a {entry['qualified_row4a']})")
        elif r is None:
            why = "no staged screen evidence"
        elif r["geometry_problems"] or r["fast_unavailable"]:
            why = "screen INCOMPLETE. One or more fast metrics lack valid 18-point coverage"
        elif r["fast_breaches"]:
            why = "eliminated: " + "; ".join(r["fast_breaches"])
        else:
            why = "inside Rows 3 and 4 on the screen"
        if r and name not in finalists:
            stat = r["row2_screen"]
            if stat and stat.get("grid_mean") is not None:
                why += f"; Row 2 screen mean {_f(stat['grid_mean'], 5)} mV rms; not run on the 45-point grid"
            elif stat:
                why += f"; Row 2 screen {stat['points_valid']}/{stat['points_expected']} measured"
            elif not r["row2_problems"] and name in result["selection"]["inside_fast_gates"]:
                why += "; Row 2 screen not measured"
            if r["row2_problems"]:
                why += "; Row 2 evidence rejected"
        L.append(f"| `{name}` | {_geometry_label(name)} | {why} |")
    L += _remaining(result, finalists)
    L += ["", "Not searched here:", "",
          "- input-pair widths other than the ones in the table (the 8 um pair of `w10`, and "
          "the committed 12 um pair, are measured elsewhere);",
          "- PMOS load widths other than `w10`'s 10 um and the listed 8 um: 4, 8, 10 and 12 um "
          "were screened in issue #498 and were not re-run;",
          "- integration-node capacitance (1, 2 and 4 fF per side were eliminated in issue #497), "
          "and any setting that combines capacitance with a geometry change;",
          "- the issue #92 pair W/L, latch, switch and bias settings;",
          "- any combination of the changes above that is not a listed candidate;",
          "- the two topology alternatives DR-0001 names (a double-tail latch, a static preamp);",
          "- Row 2 at each candidate's own noise density (DR-0034, question 4): every Row 2 "
          "figure here is at the unchanged 36.27 nV/rtHz injection.", "",
          "A finite screen does not prove that no DR-0001 sizing meets both Targets. This report "
          "claims only what the table above measures: which of the listed settings meet, fail or "
          "were not reached.", ""]
    return L


def _remaining(result: dict, finalists: dict) -> list[str]:
    """Listed settings the evidence neither grades on 45 points nor eliminates,
    each with its screen rank and paired delta beside the graded finalists."""
    ranked = result["selection"]["ranked"]
    screen = {r["name"]: r for r in result["screen"]}
    graded = [(screen[r["name"]]["row2_screen"] or {}).get("grid_mean")
              for r in result["full"] if r["name"] in screen]
    lowest = min((m for m in graded if m is not None), default=None)
    L = []
    for r in result["screen"]:
        if r["name"] in finalists or r["fast_breaches"]:
            continue
        mean = (r["row2_screen"] or {}).get("grid_mean")
        if mean is None:
            L.append(f"- `{r['name']}`: complete the 18-point screen.")
            continue
        rank = (f"screen rank {ranked.index(r['name']) + 1} of {len(ranked)}"
                if r["name"] in ranked else "unranked")
        text = f"- `{r['name']}`: {rank}, {_f(mean, 6)} mV rms"
        if lowest is not None:
            gap = (mean - lowest) * 1e3
            text += f", {abs(gap):.1f} uV {'above' if gap >= 0 else 'below'} the lowest " \
                    "graded finalist's screen mean"
        paired = r.get("row2_paired_vs_w10")
        if paired:
            text += f"; paired vs `w10` {_paired_text(paired)}"
        L.append(text + "; no 45-point grade.")
    if not L:
        return []
    return ["", "Still open among the listed settings (neither graded on the 45-point grid nor "
            "eliminated by a fast-bench Target, so nothing here says whether they meet both "
            "Targets; a screen mean is not a 45-point verdict):", "", *L]


def render_markdown(result: dict) -> str:
    ref = result["reference"]
    screen = result["screen"]
    full = {r["name"]: r for r in result["full"]}
    sel = result["selection"]
    verdicts = result.get("outcome") or outcome(result)
    complete = {e["name"] for e in verdicts["meets"] + verdicts["fails"]}
    L = [f"# Row 2 noise and Row 4a kickback together: the sizing / bias search from `w10` "
         f"(issue #665, campaign `{result['campaign']}`)", "",
         "**UNRATIFIED. Bench overrides only.** Every candidate below is a geometry and bias "
         "override applied to the inlined DUT of the committed benches. `design/`, `layout/`, "
         "`sim/dut.json`, the ratified table and every earlier `sim/` record are unchanged, no "
         "Target is moved, and nothing here is adopted. A design change still needs its own "
         "decision record, both keys and the operator's approval. Generated by "
         "`python3 sim/run_row2_search.py report`; do not edit.", "",
         "Operator ruling of 2026-12-25 on PR #490 (since closed unmerged): find a sizing or bias "
         "that meets Row 2 (decision noise, grid mean <= 1.0 mV rms) and Row 4a (kickback charge "
         "<= 25 fC per side) together, starting from `w10`. Every bound applied below is the "
         "unchanged DR-0002 Target.", ""]
    previous = result.get("continues")
    if previous:
        total = len(previous["identical"]) + len(previous["differing"])
        L += [f"This campaign continues `{previous['campaign']}` (PR #677), whose fast "
              "screen was complete and which graded one finalist. Its stored evidence was "
              f"restored from `{previous['manifest']}` and the search was completed here. "
              f"Of the {total} envelope and invocation files in the accepted pairs, "
              f"{len(previous['identical'])} match that manifest's object of the same name by "
              f"sha256 and {len(previous['differing'])} do not (the parts measured in this "
              "campaign). The earlier summaries and manifests are unchanged, and this "
              "campaign's manifest re-stores every part under its own id.", ""]
    # ---- starting point
    L += ["## Starting point: `w10` as measured (issue #498)", "",
          f"Source: `sim/klt-corner-verification/campaigns/{ref['campaign']}/full_w10/grading.md` "
          "and its 18-point screen `scr_w10`, read only. `w10` already uses the 8 um / 0.34 um "
          "input pair.", "",
          "| setting | XM1/XM2 | XM3/XM4 | XM5/XM6 | XMSW | `dut_ib` |", "|---|---|---|---|---|---|",
          "| schematic default | 12 um | 3 um | 3 um | 40 um | 20 uA |",
          "| `w8_l034` (1.338 mV rms baseline) | 8 um | 3 um | 3 um | 40 um | 20 uA |",
          "| `w10` | 8 um | 6 um | 10 um | 20 um | 10 uA |", "",
          "| Row | Quantity | `w10`, 45 points | Target | Verdict |", "|---|---|---|---|---|"]
    for rid, label, d in (("1", "offset 3 sigma, worst (N = 60)", 4), ("2", "decision noise, grid mean", 6),
                          ("3a", "decision time at 50 mV, worst", 4), ("3b", "tau, worst", 4),
                          ("3c", "decision time at 0.1 mV, worst", 4), ("4a", "charge per side, worst", 4),
                          ("4b", "residue, worst", 4), ("5a", "PVT coverage", 0), ("5b", "average power, worst", 4)):
        r = ref["full"][rid]
        t = r.get("target") or {}
        if rid == "2":
            measured = f"{_f(t.get('grid_mean'), 6)} mV rms"
        elif rid == "5a":
            measured = "45/45 per bench"
        else:
            b = t.get("binding") or (t.get("range") or {}).get("max") or {}
            measured = f"{_f(b.get('value'), d)} ({b.get('point')})"
        L.append(f"| {rid} | {label} | {measured} | {r['target_bound']} | **{r['target_verdict']}**"
                 + (f" (Stretch {r['stretch_verdict']})" if rid == "5b" else "") + " |")
    L += ["", "Row 2 is the only Target `w10` misses (by 4.1 %). Its Row 3c margin is 0.023 ns and "
          "its Row 4a margin 5.2 fC.", ""]
    # ---- candidates
    L += ["## Candidates (declared on issue #665 before the first submission)", "",
          "Each is `w10` plus the listed change.", "",
          "| candidate | change from `w10` | reason |", "|---|---|---|"]
    for name in CANDIDATES:
        L.append(f"| `{name}` | {_geometry_label(name)} | {REASONS[name]} |")
    # ---- screen
    L += ["", "## Stage 1 and 2: 18-point screen", "",
          "Grid tt/ff/ss x 1.08/1.32 V x -40/27/125 C. Fast benches (kickback, regeneration): "
          "deterministic, one draw per point, the standard `sizesweep` screening reduction "
          "(a worst-of-screen value is published only with 18/18 valid points). Row 2 screen: "
          "transient noise, N = 80 per rung, the DR-designated statistic computed by the grader's "
          "own probit path on the 18 points, at the unchanged 36.27 nV/rtHz injection. A screen "
          "row is not a 45-point verdict.", ""]
    head = ["| candidate | " + " | ".join(f"Row {rid}: {label} [{unit}]" for _, rid, label, unit
                                          in SCREEN_METRIC_ROWS) + " |",
            "|---|" + "---|" * len(SCREEN_METRIC_ROWS)]
    L += head
    L.append("| `w10` (archived #498) | " + " | ".join(
        _cell(ref["metrics"][m]) for m, *_ in SCREEN_METRIC_ROWS) + " |")
    for r in screen:
        L.append(f"| `{r['name']}` | " + " | ".join(
            _cell(r["metrics"][m]) for m, *_ in SCREEN_METRIC_ROWS) + " |")
    L += ["", "Targets: " + "; ".join(
        f"Row {rid} <= {_bound(rid):g} {unit}" for _, rid, _, unit in SCREEN_METRIC_ROWS
        if _bound(rid) is not None) + ". Row 5b has no Target (Stretch <= 20 uW).", ""]
    for r in screen:
        if r["geometry_problems"]:
            L.append(f"- `{r['name']}`: geometry problems {r['geometry_problems']}")
        for bench, b in r["benches"].items():
            if b["evidence_rejections"] and b["evidence_rejections"] != ["no envelope present"]:
                L.append(f"- `{r['name']}` {bench}: {b['present']}/18 points present; "
                         f"{b['evidence_rejections']}")
        for problem in r["fast_breaches"]:
            L.append(f"- `{r['name']}`: **{problem}**")
        for problem in r["fast_unavailable"]:
            if not problem.endswith("(0/18 valid)"):
                L.append(f"- `{r['name']}`: {problem}")
    missing = [n for n, parts in result["fast_missing"].items() if parts]
    L += ["", "### Row 2 screen (18 points, N = 80 per rung)", "",
          "| candidate | valid points | 18-point mean [mV rms] | vs `w10` screen | paired delta vs `w10` [mV rms] | Target 1.0 | inside Rows 3 and 4 |",
          "|---|---|---|---|---|---|---|",
          f"| `w10` (archived #498) | {ref['row2_screen']['points_valid']}/{ref['row2_screen']['points_expected']} "
          f"| {_f(ref['row2_screen']['grid_mean'], 6)} | x1.000 | - | "
          f"{_verdict(ref['row2_screen']['grid_mean'], _bound('2'))} | yes |"]
    for r in screen:
        inside = "yes" if r["name"] in sel["inside_fast_gates"] else "no"
        stat = r["row2_screen"]
        if not stat or stat.get("grid_mean") is None:
            coverage = f"{stat['points_valid']}/{stat['points_expected']}" if stat else "-"
            why = "incomplete" if stat or r["row2_problems"] else "unavailable"
            L.append(f"| `{r['name']}` | {coverage} | - | - | - | - | {inside} ({why}) |")
            continue
        ratio = stat["grid_mean"] / ref["row2_screen"]["grid_mean"]
        paired = r.get("row2_paired_vs_w10")
        paired_text = _paired_text(paired) if paired else "-"
        L.append(f"| `{r['name']}` | {stat['points_valid']}/{stat['points_expected']} | "
                 f"**{_f(stat['grid_mean'], 6)}** | x{ratio:.3f} | {paired_text} | "
                 f"{_verdict(stat['grid_mean'], _bound('2'))} | {inside} |")
    for r in screen:
        for problem in r["row2_problems"]:
            L.append(f"- `{r['name']}`: {problem}")
    L += ["", "Reading the Row 2 screen: the #497 analysis puts the standard error of one 18-point "
          "mean near 3 % (about 0.03 mV rms) at N = 80 per rung, and TRNOISE draws are not "
          "reproducible by seed. A difference smaller than that between two candidates is not "
          "resolved by this screen. The paired column is the mean of the 18 per-point deltas "
          "against `w10`'s archived screen with its paired standard error, the issue #497 method; "
          "it is characterization, not a verdict, and it assumes the two campaigns' noise streams "
          "are independent.", ""]
    if ref.get("row2_per_point"):
        L += [f"`w10`'s per-point screen sigmas were recomputed from its three stored "
              f"transient-noise envelopes (fetched hash-verified from `{W10_MC_MANIFEST}`: "
              + ", ".join(f"`{name}` `{sha[:16]}...`" for name, sha in sorted(ref["row2_envelopes"].items()))
              + ") beside the committed requests and invocations; the recomputed mean equals the "
              "committed study report's.", ""]
    partial = [r for r in screen if r["row2_partial"]]
    if partial:
        L += ["", "### Partial Row 2 screen parts (not a screen row)", "",
              "A part is one process x 1.08/1.32 V x -40/27/125 C = 6 points, N = 80 per rung. "
              "Only the listed parts ran; their points are fewer than the 18 the screen "
              "needs, so no screen mean exists for these candidates and nothing here is "
              "compared with the Target. The delta column is the per-point difference from "
              "`w10`'s archived screen at the same point.", ""]
        for r in partial:
            for part in r["row2_partial"]:
                L.append(f"`{r['name']}`, process {', '.join(part['parts'])}:")
                L.append("")
                if part["problems"]:
                    L += [f"- problems: {'; '.join(part['problems'])}", ""]
                    continue
                L += ["| point | sigma [mV rms] | `w10` [mV rms] | delta [uV] |", "|---|---|---|---|"]
                ref_sigma = {d["point"]: d["sigma"] for d in ref["row2_per_point"]} \
                    if ref.get("row2_per_point") else {}
                for d in part["points"]:
                    w = ref_sigma.get(d["point"])
                    delta = "-" if w is None or d["sigma"] is None else f"{(d['sigma'] - w) * 1e3:+.1f}"
                    L.append(f"| {d['point']} | {_f(d['sigma'], 5)} | {_f(w, 5)} | {delta} |")
                paired = paired_deltas(part["points"], ref)
                if paired:
                    L += ["", f"Paired delta {_paired_text(paired)}. "
                          "Characterization only: six points, and two batch jobs' noise streams "
                          "need not be independent.", ""]
                else:
                    L.append("")
    if missing:
        L += ["Fast-bench envelopes missing for "
              + "; ".join(f"`{n}` ({', '.join(result['fast_missing'][n])})" for n in missing) + ".", ""]
    # ---- full
    L += ["## Stage 3: 45-point grid", ""]
    if not full:
        L += ["No candidate was run on the 45-point grid.", ""]
    for name, r in full.items():
        g = r["grading"]
        L += [f"### `{name}` ({_geometry_label(name)})", "",
              f"Graded by `sim/kltsim/grade.py` against `rows.json` (DR-0002 bounds, copied); "
              f"{g['grid_points']} PVT points; Row 1 N = 60 and Row 2 N = 80 per rung at every "
              "point.",
              (f"The standard-bench grade is `full_{name}/grading.md`." if name in complete
               else "Working grade. This candidate has no published final grade."), "",
              "| Row | Quantity | Target | `" + name + "` | `w10` | Verdict (`" + name + "` / `w10`) |",
              "|---|---|---|---|---|---|"]
        for row in g["rows"]:
            rid = row["id"]
            if rid not in FULL_ROWS:
                continue
            w = ref["full"].get(rid, {})
            L.append(f"| {rid} | {row['sub_bound']} | {row['target_bound']} | "
                     f"{grade_mod._measured(row)} | {grade_mod._measured(w) if w else '-'} | "
                     f"**{row['target_verdict']}** / {w.get('target_verdict', '-')} |")
        for problem in r["problems"]:
            L.append(f"- problem: {problem}")
        qk = r.get("qualified_kickback")
        if qk:
            L += ["", "Decision-qualified kickback (the issue #634 bench-only initialization "
                  "phase on the same 45 points; the grader's Row 4a above is the standard bench):",
                  "", "| row | qualified | min | max (at) | Target | verdict |", "|---|---|---|---|---|---|"]
            for row, s in qk["summary"].items():
                L.append(f"| {row} {s['title']} | {s['coverage']} | {_f(s['min'], 4)} | "
                         f"**{_f(s['max'], 4)}** ({s['max_at']}) | <= {s['target']:g} {s['unit']} | "
                         f"**{s['verdict']}** |")
            L += ["", f"Row 4a by side: p {_f(qk['summary']['row4a']['qkick_p_fc']['max'], 4)} fC "
                      f"({qk['summary']['row4a']['qkick_p_fc']['max_at']}), n "
                      f"{_f(qk['summary']['row4a']['qkick_n_fc']['max'], 4)} fC "
                      f"({qk['summary']['row4a']['qkick_n_fc']['max_at']})."]
            for note in qk["notes"]:
                L.append(f"- {note}")
            for row, s in qk["summary"].items():
                if s["invalid"]:
                    reasons = sorted({reason for corner in s["invalid"] for reason in corner["failed"]})
                    L.append(f"- {row}: {len(s['invalid'])} of {s['points_expected']} corners are "
                             "not qualified: " + "; ".join(reasons) + ".")
        else:
            L += ["", "Decision-qualified kickback: not run."]
        L.append("")
    L += _scope(result, verdicts)
    # ---- environments
    L += ["## Environments", "",
          "| directory | part | klt | ngspice | fleet job | envelope status | units |", "|---|---|---|---|---|---|---|"]
    directories = {f"scr_{name}": runtimes for name, runtimes in result["part_environment"].items()}
    directories.update({f"full_{name}": r["part_environment"] for name, r in full.items()})
    for directory, runtimes in directories.items():
        for tag, r in runtimes.items():
            L.append(f"| `{directory}` | {tag} | {r.get('klt')} | {r.get('ngspice')} | "
                     f"`{r.get('job')}` | {r.get('status')} | {r.get('units')} |")
    klt, ngspice = (", ".join(sorted({str(r[key]) for runtimes in directories.values()
                                      for r in runtimes.values() if r.get(key)}))
                    or "none recorded" for key in ("klt", "ngspice"))
    L += ["", "The archived `w10` rows were measured with klt 0.9.3.dev2575 and ngspice 47. "
          f"The verified screen and 45-point parts listed above record client {klt} and ngspice "
          f"{ngspice}. Each part's own client version and fleet job are in its stored "
          "invocation.", ""]
    L += [f"Batch cost of this campaign: {result['units_submitted']:,} planned fleet units across "
          "the built requests (a unit is one grid point, or one Monte Carlo trial of a grid "
          "point; a refused submission was re-submitted with the same units and is not counted "
          "again). Every attempt, admitted or refused, is in the stored `attempts.jsonl` of each "
          "directory.", ""]
    return "\n".join(L)


def check_report_paths(root: Path, paths: list[Path]) -> None:
    """Reserve whole bench directories, including files a later run may create."""
    reserved = {(root / f"{stage}_{name}").resolve()
                for stage in ("scr", "full") for name in CANDIDATES}
    reserved.add(W10_REF_DIR.resolve())
    destinations = set()
    for path in paths:
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f"{path}: expected a regular report file")
        if path.exists() and path.stat().st_nlink > 1:
            raise ValueError(f"{path}: report file has a hard link")
        resolved = path.resolve()
        if reserved.intersection(resolved.parents) or resolved in destinations:
            raise ValueError(f"{path}: overlapping report or staged evidence destination")
        destinations.add(resolved)


def publish_report(outputs: list[tuple[Path, bytes]], grades: list[tuple[Path, bytes]]) -> None:
    """Stage every file, then install the set with rollback under the campaign lock."""
    existing, new_grades = [], []
    for path, data in grades:
        (existing if os.path.lexists(path) else new_grades).append((path, data))
    problems = artifacts_mod.check(existing)
    if problems:
        raise ValueError(f"grade: {problems[0]} (use a new --root)")

    with ExitStack() as stack:
        def stage(path: Path, data: bytes) -> Path:
            directory = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=path.parent)))
            fresh = directory / "new"
            fresh.write_bytes(data)
            return fresh

        reports = [(path, stage(path, data)) for path, data in outputs]
        additions = [(path, stage(path, data)) for path, data in new_grades]
        with ExitStack() as rollback:
            for path, fresh in reports:
                previous = fresh.with_name("previous")
                if path.exists():
                    os.link(path, previous)
                os.replace(fresh, path)
                if previous.exists():
                    rollback.callback(os.replace, previous, path)
                else:
                    rollback.callback(path.unlink)
            # A hard link installs the complete grade only if its name is free.
            for path, fresh in additions:
                os.link(fresh, path)
                rollback.callback(path.unlink)
            rollback.pop_all()


def write_report(root: Path, out: Path | None, out_md: Path | None) -> None:
    """Serialize the read and all writes on the directory, even through path aliases."""
    import fcntl

    lock = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        check_report_paths(root, [path for path in (out, out_md) if path is not None])
        result = report(root)
        text = grade_mod.dumps_strict(result, indent=2) + "\n"
        outputs = []
        if out:
            outputs.append((out, text.encode("utf-8")))
            if out_md:
                outputs.append((out_md, render_markdown(result).encode("utf-8")))
        complete = {e["name"] for status in ("meets", "fails") for e in result["outcome"][status]}
        grades = []
        for r in result["full"]:
            if r["name"] in complete:
                sub = root / f"full_{r['name']}"
                grading = r["grading"]
                grades.extend([
                    (sub / "grading.json",
                     (grade_mod.dumps_strict(grading, indent=2) + "\n").encode("utf-8")),
                    (sub / "grading.md", grade_mod.render_markdown(grading).encode("utf-8")),
                ])
        publish_report(outputs, grades)
        if not out:
            print(text)
    finally:
        os.close(lock)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("fast", "noise", "full", "report"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--candidate", action="append", choices=list(CANDIDATES))
    parser.add_argument("--resume-job", metavar="JOB_ID", help="recover one wholly interrupted fleet job")
    parser.add_argument("--part", metavar="TAG", help="request tag to recover with --resume-job")
    parser.add_argument("--jobs", type=int, default=4, help="concurrent fleet submissions")
    parser.add_argument("--out", type=Path, help="report: write the JSON here")
    parser.add_argument("--out-md", type=Path, help="report: with --out, write the summary here")
    args = parser.parse_args(argv)
    root = args.root if args.root.is_absolute() else build_mod.REPO_ROOT / args.root

    if args.part is not None or args.resume_job is not None:
        if args.command == "report" or not (args.part and args.resume_job) or len(args.candidate or []) != 1:
            parser.error("recovery requires a fleet stage, one --candidate, --part and --resume-job")

    if args.command == "report":
        try:
            if args.out_md and not args.out:
                raise ValueError("--out-md requires --out")
            write_report(root, args.out, args.out_md)
        except (OSError, ValueError) as exc:
            print(f"report: {exc}", file=sys.stderr)
            return 1
        return 0

    names = args.candidate or (list(CANDIDATES) if args.command == "fast" else [])
    if not names:
        parser.error(f"{args.command} needs --candidate")
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    plan = {"fast": plan_fast, "noise": plan_noise, "full": plan_full}[args.command]
    planned = dict(item for name in names for item in plan(root, name))
    if args.resume_job is not None:
        request = next((path for path in planned if path.name == f"{args.part}.request.json"), None)
        if request is None:
            parser.error(f"{args.part!r} is not a request tag for {args.command}")
        return submit_request(request, planned, resume_job=args.resume_job)
    try:
        build_mod.commit_inputs(list(planned.items()))
    except (OSError, build_mod.BuildError) as exc:
        print(f"{args.command}: {exc}", file=sys.stderr)
        return 1
    return submit(planned, args.jobs)


if __name__ == "__main__":
    sys.exit(main())
