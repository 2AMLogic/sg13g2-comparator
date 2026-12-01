"""N = 200 whole-latch offset populations at the DR-0004 band edges (issue #577).

DR-0004 (draft, PR #166) proposes extending the 15 mV whole-latch 3sigma
offset bound to 0.55 V and 0.65 V absolute input common mode. Its evidence
gate asks, per edge, for a `klt yield` report over all 45 PVT corners with
N >= 200 usable draws per corner (`sample_size.verdict = sufficient`, the
over-limit control `detected` everywhere) and an upper confidence bound below
15 mV on the quantization-corrected 3sigma offset at the binding corner.

This module runs that as two separately identified `klt sim` campaigns, one
per edge, on the committed DR-0001 geometry (`design/comparator.spice`, the
12 um / 0.34 um input pair PR #166 proposes to qualify; the 8 um pair of
#476 / PR #490 is not adopted). Each campaign is the issue #167 offset-only
N = 200 workflow unchanged -- the `offset_mc` bench, base seed 20260916, five
process parts x 9 PVT points x 200 draws -- with ONE declared difference from
the nominal N = 200 campaign `20261010-n200`: `sim/dut.json`'s `dut_vcm` is
overridden to the edge's absolute common mode (the same override mechanism as
the issue #80 bias sweep, stated in the hashed body header). The DUT block,
measurements, limits, analysis, Monte-Carlo basis and request contract are
identical, so `kltsim.declared_n` grades the campaign and
`kltsim.yield_reports` mints its `klt yield` report with no adaptation.

The envelopes are too large to commit under the evidence-size budget
(`sim/README.md` "Evidence size budget"), so the series bytes are staged in
git-ignored scratch (`--root`, e.g. `sim/.work/<name>`) and stored through
the fleet artifact store (`sim/run_store_evidence.py`); git keeps the
manifest, the `klt yield` campaign directory and a dated summary.

Statistics (:func:`corrected_3sigma_bounds`). The per-point statistic is the
grader's own (`grade.three_sigma_dr_basis`): 3 x the population sigma net of
the 3 mV staircase's quantization variance, ``s**2 (n - 1) / n - step**2 /
12``. Its upper confidence bound assumes independent normal draws, under which
``(n - 1) s**2 / sigma**2`` is chi-square with ``n - 1`` degrees of freedom,
so a ONE-SIDED ``1 - alpha`` bound on the population variance is
``(n - 1) s**2 / chi2_{alpha, n - 1}`` (the chi-square quantile is computed
here in stdlib, :func:`chi2_quantile`); the quantization term is a known
constant and is subtracted after bounding. Coverage is PER CORNER; a
simultaneous bound over the 45 corners of one edge uses the Bonferroni
correction ``alpha / 45`` and is reported beside it. Both are stated with the
assumption; a population the engine's own Anderson-Darling test flags as
non-normal is listed, because the bound's calibration rests on that
assumption. This interval bounds the 3sigma STATISTIC; the per-draw yield
interval in the `klt yield` report answers a different question and is kept
in its own column.

Stdlib only.
"""

from __future__ import annotations

import concurrent.futures
import json
import math
import os
import re
import statistics
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from . import artifacts
from . import build as build_mod
from . import cmband
from . import declared_n
from . import grade
from . import yield_reports

ISSUE = 577
#: Draws per PVT point: the DR-0004 evidence gate's N >= 200, exactly the
#: issue #167 nominal campaign's draw count.
EDGE_N = 200
#: The `klt sim` capacity wait on every batch submit (host rule, 2am#6872).
CAPACITY_WAIT_S = 600
#: The 15 mV Row 1 Target, quoted as the bound the edges are graded against.
TARGET_3SIGMA_MV = 15.0
#: One-sided confidence levels reported: per corner, and simultaneous over
#: the 45 corners of one edge (Bonferroni).
CONFIDENCE = 0.95
GRID_POINTS = 45
#: Logical bench the stored bytes belong to (the CM-band study's home).
STORED_BENCH = "comparator-offset-cm-band"
#: Retry a part the fleet refuses for capacity (never for any other failure).
CAPACITY_RETRY_WAIT_S = 300
CAPACITY_RETRIES = 6
_REFUSALS = ("batch_no_capacity", "batch_concurrency_cap",
             "exceeds BATCH_MAX_CONCURRENT_INSTANCES")

EDGE_NAMES = ("vcm-m050", "vcm-p050")
CONDITIONS = tuple(cmband.condition(name) for name in EDGE_NAMES)


class EdgeError(RuntimeError):
    pass


def edge(name: str) -> cmband.Condition:
    if name not in EDGE_NAMES:
        raise EdgeError(f"unknown edge {name!r}; known: {list(EDGE_NAMES)}")
    return cmband.condition(name)


def edge_bench():
    """The issue #62 `offset_mc` bench at the declared edge draw count."""
    from . import benches

    return benches.offset_mc_with_n(EDGE_N)


def part_tags() -> list[str]:
    return build_mod.part_tags(edge_bench())


def dut_geometry() -> dict:
    """The committed DUT as the edge campaigns instantiate it: netlist
    revision identity, input-pair dimensions and bias, read from the files."""
    binding = build_mod.load_dut_binding()
    path: Path = binding["_netlist_path"]
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    pair = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) > 1 and parts[0] in ("XM1", "XM2") and parts[1] in ("np", "nn"):
            fields = dict(tok.split("=", 1) for tok in parts if "=" in tok)
            pair[parts[0]] = {k: fields[k] for k in ("w", "l") if k in fields}
    params = binding.get("params") or {}
    return {
        "netlist": path.resolve().relative_to(build_mod.REPO_ROOT).as_posix(),
        "netlist_sha256": build_mod.sha256_bytes(raw),
        "dut_id": binding.get("id"),
        "provenance": binding.get("provenance"),
        "input_pair": pair,
        "dut_ib_a": params.get("dut_ib"),
        "dut_vcm_nominal_v": params.get("dut_vcm"),
    }


def edge_metadata(cond: cmband.Condition) -> dict:
    return {
        "issue": ISSUE,
        "name": cond.name,
        "vcm_delta_v": cond.delta_v,
        "vcm_v": cond.vcm_v(),
        "mechanism": "sim/dut.json param override dut_vcm=<absolute common mode>; "
                     "the DUT block, measurements, limits, analysis and Monte-Carlo "
                     "basis are the issue #167 N = 200 campaign's, unchanged",
        "n_per_point": EDGE_N,
        "scope": "evidence for the DR-0004 edge gate (PR #166); no common-mode "
                 "range is ratified",
        "geometry": dut_geometry(),
    }


def _edge_request(base: dict, cond: cmband.Condition) -> dict:
    request = dict(base)
    request["_comment"] = [
        f"sg13g2-comparator -- klt sim request, DR-0004 band edge `{cond.name}` "
        f"(issue #{ISSUE}).",
        "GENERATED by `python3 sim/run_offset_cm_band.py edge-build`; the stored "
        "copy is byte-for-byte what was submitted.",
        f"Whole-latch input-referred offset at ABSOLUTE input common mode "
        f"{cond.vcm_v()} V, one mismatch draw per klt sim Monte-Carlo sample, "
        f"N = {EDGE_N} per PVT point -- DR-0004 edge evidence (PR #166).",
        "The issue #62 offset_mc bench at N = 200 with dut_vcm overridden to the "
        "edge's absolute common mode; measurements, limits, analysis and "
        "monte_carlo are unchanged.",
    ]
    request["_edge"] = edge_metadata(cond)
    return request


def plan_edge_inputs(cond: cmband.Condition, out_dir: Path) -> list[tuple[Path, bytes]]:
    """Every (destination, bytes) pair of the edge campaign's inputs, body
    first -- for ``commit_inputs``' append-only write into a staged root."""
    bench = edge_bench()
    files = build_mod.plan_bench_inputs(
        bench, out_dir, target="batch",
        param_overrides={"dut_vcm": cond.vcm_v()})[2]
    planned: list[tuple[Path, bytes]] = []
    for path, data in files:
        if path.name.endswith(".request.json"):
            data = (json.dumps(_edge_request(json.loads(data), cond), indent=2)
                    + "\n").encode("utf-8")
        planned.append((path, data))
    return planned


def edge_extra(cond: cmband.Condition) -> dict:
    """Caller-side metadata merged into every invocation record."""
    return {"condition": cmband.condition_metadata(cond), "kind": "edge-n200",
            "issue": ISSUE, "edge": edge_metadata(cond)}


#: The issue #167 preflight tag: the name `yield_reports.smoke_control` looks
#: for first, so the yield index cites the edge campaign's own control.
SMOKE_TAG = "offset_mc-preflight-seed-mismatch"


def plan_smoke_inputs(cond: cmband.Condition, out_dir: Path) -> list[tuple[Path, bytes]]:
    """The N = 4 mismatch-on/off fleet preflight (issue #167's seed check) at
    the edge's common mode: `mos_tt_mismatch` beside plain `mos_tt` at
    1.20 V / 27 C, into the staged campaign's ``smoke/``."""
    _, _, files = build_mod.plan_bench_inputs(
        edge_bench(), out_dir, target="batch", split=False,
        param_overrides={"dut_vcm": cond.vcm_v()})
    body_name = f"{SMOKE_TAG}.body.spice"
    request = json.loads(files[1][1].decode("utf-8"))
    request["netlist"] = body_name
    request["_comment"].append(
        f"FLEET SMOKE `{SMOKE_TAG}`: a reduced grid for verifying the batch path "
        "and the seed/mismatch injection at this edge's common mode, not spec "
        "evidence (sim/kltsim/edge_offset.py).")
    request["corners"]["process"] = ["mos_tt_mismatch", "mos_tt"]
    request["corners"]["supply_v"] = {"vsup": [1.2]}
    request["corners"]["temperature_c"] = [27]
    request["monte_carlo"]["n"] = 4
    request["_edge"] = edge_metadata(cond)
    return [(out_dir / body_name, files[0][1]),
            (out_dir / f"{SMOKE_TAG}.request.json",
             (json.dumps(request, indent=2) + "\n").encode("utf-8"))]


def _check_inputs(out_dir: Path, cond: cmband.Condition, tags: list[str]) -> None:
    """Compare the staged SPICE (including its embedded DUT) and selected requests
    to the bytes the edge builder would submit for this condition."""
    if tags == [SMOKE_TAG]:
        files = plan_smoke_inputs(cond, out_dir)
    else:
        selected = {f"{tag}.request.json" for tag in tags}
        files = [(p, data) for p, data in plan_edge_inputs(cond, out_dir)
                 if p.name.endswith(".body.spice") or p.name in selected]
    problems = artifacts.check(files)
    if problems:
        raise EdgeError(f"{cond.name}: staged inputs differ from edge-build: {problems[0]}")


def _read_pair(out_dir: Path, tag: str, cond: cmband.Condition,
               envelope: Path, invocation: Path) -> dict:
    """Bind the simulated body and the invocation to the verified edge inputs."""
    for path in (envelope, invocation):
        if path.is_symlink() or not path.is_file():
            raise EdgeError(f"missing or unsafe evidence file: {path}")
    request = out_dir / f"{tag}.request.json"
    raw = envelope.read_bytes()
    try:
        env = json.loads(raw)
        inv = json.loads(invocation.read_bytes())
        if not isinstance(env, dict) or not isinstance(inv, dict):
            raise ValueError("expected JSON objects")
        recorded_body = env["provenance"]["input"]["content_hash"]
    except (ValueError, KeyError, TypeError) as exc:
        raise EdgeError(f"{tag}: invalid evidence pair: {exc}") from exc
    request_bytes = request.read_bytes()
    body = out_dir / json.loads(request_bytes)["netlist"]
    body_sha = build_mod.sha256_file(body)
    environment = env.get("environment", {})
    if (recorded_body != "sha256:" + body_sha or not isinstance(environment, dict)
            or environment.get("netlist_sha256", body_sha) != body_sha):
        raise EdgeError(f"{envelope.name}: simulated netlist differs from {body.name}")
    expected = {"tag": tag, **edge_extra(cond)}
    if any(inv.get(k) != value for k, value in expected.items()):
        raise EdgeError(f"{invocation.name}: invocation does not identify {tag} at {cond.name}")
    problems = []
    grade.check_invocation_digests(tag, inv, {"request_sha256": build_mod.sha256_bytes(request_bytes)},
                                   build_mod.sha256_bytes(raw), problems)
    if problems:
        raise EdgeError(problems[0])
    return env


def _pair(out_dir: Path, tag: str, suffix: str = "") -> tuple[Path, Path]:
    return (out_dir / f"{tag}.envelope{suffix}.json", out_dir / f"{tag}.invocation{suffix}.json")


def _check_campaign(out_dir: Path, cond: cmband.Condition, tags: list[str]) -> None:
    _check_inputs(out_dir, cond, tags)
    for tag in tags:
        _read_pair(out_dir, tag, cond, *_pair(out_dir, tag))


@contextmanager
def _claim_part(request: Path):
    """Serialize submission and resume of this part without changing staged files."""
    import fcntl  # advisory lock on the fleet submission host

    with request.open("rb") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise EdgeError(f"{request.name}: another submission is in progress") from exc
        yield


def run_smoke(out_dir: Path, cond: cmband.Condition, args) -> int:
    """Submit the staged preflight to the batch fleet (append-only)."""
    from . import cli as kcli

    staged = [tag for tag in part_tags() if (out_dir / f"{tag}.request.json").exists()]
    if staged or (out_dir / "offset_mc.body.spice").exists():
        _check_inputs(out_dir, cond, staged)
    smoke_dir = out_dir / "smoke"
    pair = _pair(smoke_dir, SMOKE_TAG)
    if any(os.path.lexists(p) for p in pair):
        _check_campaign(smoke_dir, cond, [SMOKE_TAG])
        print(f"{SMOKE_TAG}: verified existing envelope", file=sys.stderr)
        return 0
    code = kcli.commit_build("edge-smoke", lambda: plan_smoke_inputs(cond, smoke_dir),
                             evidence="campaign evidence")
    if code:
        return code
    request = smoke_dir / f"{SMOKE_TAG}.request.json"
    with _claim_part(request):
        return kcli_submit(request, smoke_dir, SMOKE_TAG, args, cond)


def staged_campaign(root: Path | None, campaign_id: str) -> Path:
    """The campaign directory under a staged root (git-ignored scratch for
    the stored-evidence workflow)."""
    if root is None:
        raise EdgeError("an edge campaign is stored evidence: pass --root "
                        "(git-ignored scratch such as sim/.work/<name>)")
    root = Path(root)
    if not root.is_absolute():
        root = build_mod.REPO_ROOT / root
    return root / campaign_id


def _refused_for_capacity(out_dir: Path, tag: str) -> bool:
    path = out_dir / "attempts.jsonl"
    if not path.is_file():
        return False
    mine = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and json.loads(line).get("tag") == tag]
    if not mine:
        return False
    tail = mine[-1].get("stderr_tail") or ""
    return any(token in tail for token in _REFUSALS)


def submit_part(request: Path, out_dir: Path, tag: str, args, cond: cmband.Condition) -> int:
    """Submit one part to the batch fleet and wait for its envelope.

    The capacity wait goes to ``klt sim`` on every attempt (host rule); a
    refusal for fleet CAPACITY alone is retried after a pause, up to
    ``CAPACITY_RETRIES`` times -- any other failure is reported, never run
    locally and never retried."""
    for attempt in range(CAPACITY_RETRIES + 1):
        with _claim_part(request):
            code = kcli_submit(request, out_dir, tag, args, cond)
        if code == 0:
            return 0
        if attempt < CAPACITY_RETRIES and _refused_for_capacity(out_dir, tag):
            print(f"{tag}: fleet at capacity; retry {attempt + 1}/{CAPACITY_RETRIES} "
                  f"in {CAPACITY_RETRY_WAIT_S}s", flush=True)
            time.sleep(CAPACITY_RETRY_WAIT_S)
            continue
        return code
    return 1


def kcli_submit(request: Path, out_dir: Path, tag: str, args, cond: cmband.Condition) -> int:
    from . import cli as kcli

    # Recheck inside the part lock in case another run interrupted or completed
    # after this run preflighted its selected parts.
    if any(os.path.lexists(p) for p in _pair(out_dir, tag)):
        raise EdgeError(f"{tag}: evidence already exists")
    if any(out_dir.glob(f"{tag}.*.interrupted-*.json")):
        raise EdgeError(f"{tag}: interrupted evidence exists; use --resume-job")
    return kcli._submit(request, out_dir, tag, args, extra=edge_extra(cond), backend="batch")


INTERRUPTED = "batch_job_interrupted"


def wholly_interrupted(envelope: dict) -> bool:
    """True when every unit of ``envelope`` is a batch-job interruption (Spot
    reclaimed, never re-launched) -- a fleet event with no measurement in it."""
    corners = envelope.get("corners") or []
    return bool(corners) and all(
        c.get("status") == "error"
        and any(d.get("code") == INTERRUPTED for d in c.get("diagnostics") or [])
        for c in corners)


def _archive_pair(live: tuple[Path, Path], archive: tuple[Path, Path]) -> None:
    """Reserve both archive names exclusively before removing either original."""
    linked = []
    removed = []
    try:
        for src, dst in zip(live, archive):
            os.link(src, dst)
            linked.append(dst)
        for src, dst in zip(live, archive):
            src.unlink()
            removed.append((src, dst))
    except OSError:
        for src, dst in removed:
            os.link(dst, src)
        for dst in linked:
            dst.unlink()
        raise


def resume_part(request: Path, out_dir: Path, tag: str, args, cond: cmband.Condition,
                job_id: str) -> int:
    """Recover a part whose fleet job was Spot-reclaimed.

    The existing envelope must be wholly interrupted (above); it and its
    invocation are kept beside the attempt log under ``.interrupted-<job>``,
    then the SAME request is re-run into the same ``-o`` with ``--resume``
    (klt's own recovery, named in the diagnostic) and its envelope recorded
    with the resumed job id. Nothing is re-run for any other failure."""
    from . import cli as kcli

    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", job_id):
        raise EdgeError("invalid interrupted job ID")
    live = _pair(out_dir, tag)
    archive = _pair(out_dir, tag, f".interrupted-{job_id}")
    with _claim_part(request):
        have_live = any(os.path.lexists(p) for p in live)
        if have_live and any(os.path.lexists(p) for p in archive):
            raise EdgeError(f"refusing to resume {tag}: archive destination already exists")
        env = _read_pair(out_dir, tag, cond, *(live if have_live else archive))
        remote = env.get("environment", {}).get("remote")
        if (not isinstance(remote, dict) or remote.get("job_id") != job_id
                or not wholly_interrupted(env)):
            raise EdgeError(f"{tag}: expected a wholly interrupted envelope for job {job_id}")
        if have_live:
            _archive_pair(live, archive)
        try:
            return kcli._submit(request, out_dir, tag, args, backend="batch",
                                extra={**edge_extra(cond), "resumed_from_job": job_id}, resume=True)
        except BaseException:
            # Only this submit could have created either live file under the lock.
            # Keep the verified archive as the retry source if a write failed.
            for path in live:
                path.unlink(missing_ok=True)
            raise


def run_edge(out_dir: Path, cond: cmband.Condition, args, *, parallel: int = 5,
             skip_existing: bool = False, resume_job: str | None = None) -> int:
    """Submit every selected part, in parallel (one fleet job each).

    Parts run concurrently on purpose: each N = 200 part is ~35 minutes of
    fleet wall clock and the five parts of an edge are independent jobs.
    ``resume_job`` recovers ONE selected part from that interrupted job
    (:func:`resume_part`) instead of submitting it anew."""
    selected = list(part_tags())
    if getattr(args, "part", None):
        wanted = set(args.part)
        unknown = wanted.difference(selected)
        if unknown:
            raise EdgeError(f"unknown part(s): {', '.join(sorted(unknown))}")
        selected = [t for t in selected if t in wanted]
    _check_inputs(out_dir, cond, selected)
    smoke_dir = out_dir / "smoke"
    if any(os.path.lexists(p) for p in _pair(smoke_dir, SMOKE_TAG)):
        _check_campaign(smoke_dir, cond, [SMOKE_TAG])
    if resume_job is not None:
        if len(selected) != 1:
            raise EdgeError("--resume-job recovers exactly one --part")
        tag = selected[0]
        request = out_dir / f"{tag}.request.json"
        return resume_part(request, out_dir, tag, args, cond, resume_job)
    todo = []
    for tag in selected:
        pair = _pair(out_dir, tag)
        if any(os.path.lexists(p) for p in pair):
            if not skip_existing:
                raise EdgeError(f"{tag}.envelope.json exists -- campaign evidence is "
                                "append-only; resume with --skip-existing or use a new "
                                "--campaign id")
            _read_pair(out_dir, tag, cond, *pair)
            print(f"{tag}: verified existing envelope, skipped", flush=True)
            continue
        request = out_dir / f"{tag}.request.json"
        if any(out_dir.glob(f"{tag}.*.interrupted-*.json")):
            raise EdgeError(f"{tag}: interrupted evidence exists; use --resume-job")
        todo.append((tag, request))
    if not todo:
        return 0
    if len(todo) == 1 or parallel <= 1:
        codes = [submit_part(request, out_dir, tag, args, cond) for tag, request in todo]
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(parallel, len(todo))) as pool:
            codes = list(pool.map(
                lambda item: submit_part(item[1], out_dir, item[0], args, cond), todo))
    return max(codes)


# --------------------------------------------------------------------------- #
# grading and the yield report
# --------------------------------------------------------------------------- #


def grade_edge(out_dir: Path, cond: cmband.Condition) -> dict:
    """The declared-N grader on the staged campaign (its chain checks, DUT,
    probes, validity gates and malformed/duplicate measurement rules). Fails
    closed: every part's envelope must be present and the grader's chain and
    DUT checks must be clean, else nothing is reported."""
    _check_campaign(out_dir, cond, part_tags())
    result = declared_n.grade_campaign(out_dir, EDGE_N)
    bench = result["benches"].get("offset_mc") or {}
    problems = list(bench.get("dut_problems") or []) + list(bench.get("chain_problems") or [])
    if problems:
        raise EdgeError(f"campaign does not grade: {problems[:3]}")
    return result


def source_rel(out_dir: Path) -> str:
    """Repo-relative path of the staged campaign, or its absolute path when
    staged outside the repository."""
    try:
        return out_dir.resolve().relative_to(build_mod.REPO_ROOT).as_posix()
    except ValueError:
        return out_dir.resolve().as_posix()


def prepare_edge_report(out_dir: Path, cond: cmband.Condition, campaign_id: str,
                        klt_cmd: list[str] | None, *, check: bool) -> tuple[Path, dict]:
    """Bind both the grid and smoke control to the selected edge before using
    them to generate or check the native yield artifacts and the edge report."""
    _check_campaign(out_dir, cond, part_tags())
    _check_campaign(out_dir / "smoke", cond, [SMOKE_TAG])
    source = source_rel(out_dir)
    if check:
        problems = yield_reports.check(campaign_id, source, offset_n=EDGE_N)
        if problems:
            raise EdgeError("\n".join(problems))
        yield_dir = yield_reports.REPO_ROOT / yield_reports.OUT_ROOT / campaign_id
    else:
        yield_dir = yield_reports.generate(campaign_id, klt_cmd, source, EDGE_N,
                                           yield_reports.ROWS_OFFSET)
    return yield_dir, _edge_report(out_dir, cond, yield_dir)


# --------------------------------------------------------------------------- #
# the 3sigma upper confidence bound
# --------------------------------------------------------------------------- #


def _gammainc_lower(a: float, x: float) -> float:
    """Regularized lower incomplete gamma P(a, x) (series / continued
    fraction, Abramowitz & Stegun 6.5)."""
    if x <= 0.0:
        return 0.0
    log_front = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        ap, term, total = a, 1.0 / a, 1.0 / a
        for _ in range(10000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-16:
                break
        return total * math.exp(log_front)
    tiny = 1e-300
    b, c, d, h = x + 1.0 - a, 1.0 / tiny, 1.0 / (x + 1.0 - a), 1.0 / (x + 1.0 - a)
    for i in range(1, 10000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-16:
            break
    return 1.0 - math.exp(log_front) * h


def chi2_quantile(p: float, k: int) -> float:
    """The chi-square quantile ``x`` with ``P(chi2_k <= x) = p``, by
    inverting the regularized incomplete gamma (bisection to full double
    precision; k a positive integer)."""
    if not 0.0 < p < 1.0:
        raise EdgeError(f"chi2 quantile needs 0 < p < 1, got {p!r}")
    if k < 1:
        raise EdgeError(f"chi2 quantile needs k >= 1, got {k!r}")
    a = k / 2.0
    lo, hi = 0.0, max(1.0, float(k))
    while _gammainc_lower(a, hi / 2.0) < p:
        hi *= 2.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if _gammainc_lower(a, mid / 2.0) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def corrected_3sigma_bounds(values: list[float], step_mv: float, alpha: float) -> dict:
    """The grader's quantization-corrected 3sigma statistic from the usable
    draws and its one-sided ``1 - alpha`` upper confidence bound (see the
    module docstring for the interval method and its assumptions)."""
    n = len(values)
    if n < 2:
        raise EdgeError("a 3sigma bound needs at least 2 usable draws")
    s = statistics.stdev(values)
    var_pop_hat = s * s * (n - 1) / n
    q = step_mv * step_mv / 12.0
    sigma2_ucb = (n - 1) * s * s / chi2_quantile(alpha, n - 1)
    return {
        "n": n,
        "mean_mv": statistics.fmean(values),
        "sample_sigma_mv": s,
        "quantization_step_mv": step_mv,
        "quantization_variance_mv2": q,
        "corrected_3sigma_mv": 3.0 * math.sqrt(max(var_pop_hat - q, 0.0)),
        "corrected_3sigma_upper_mv": 3.0 * math.sqrt(max(sigma2_ucb - q, 0.0)),
        "sigma_scale_upper": math.sqrt((n - 1) / chi2_quantile(alpha, n - 1)),
        "chi2_quantile": chi2_quantile(alpha, n - 1),
        "alpha": alpha,
        "confidence": 1.0 - alpha,
    }


def edge_statistics(pops: dict, step_mv: float, confidence: float = CONFIDENCE) -> dict:
    """Per-corner 3sigma statistics with two one-sided upper bounds: per
    corner at ``confidence``, and simultaneous over the edge's corners
    (Bonferroni, ``alpha / corners``)."""
    alpha = 1.0 - confidence
    corners = len(pops)
    bonf_alpha = alpha / corners
    points = {}
    for label, pop in pops.items():
        rec = corrected_3sigma_bounds(list(pop.values), step_mv, alpha)
        rec["corrected_3sigma_upper_simultaneous_mv"] = corrected_3sigma_bounds(
            list(pop.values), step_mv, bonf_alpha)["corrected_3sigma_upper_mv"]
        points[label] = rec
    worst = max(points, key=lambda k: points[k]["corrected_3sigma_upper_mv"])
    worst_sim = max(points, key=lambda k: points[k]["corrected_3sigma_upper_simultaneous_mv"])
    return {
        "confidence": confidence,
        "corners": corners,
        "interval_method": {
            "statistic": "3 x population sigma net of staircase quantization: "
                         "3*sqrt(s^2*(n-1)/n - step^2/12), s = Bessel sample sigma "
                         "(grade.three_sigma_dr_basis, step = 3 mV)",
            "upper_bound": "one-sided chi-square: sigma^2 <= (n-1)s^2 / chi2_{alpha,n-1}; "
                           "the quantization variance step^2/12 is a known constant and "
                           "is subtracted after bounding the population variance",
            "assumptions": "independent identically distributed normal draws per corner; "
                           "the bound's calibration rests on normality, which the "
                           "engine's Anderson-Darling test assesses per corner",
            "per_corner": {"confidence": confidence, "alpha": alpha,
                           "coverage": "each corner's bound holds at this confidence on its own"},
            "simultaneous": {"confidence": confidence, "alpha": bonf_alpha,
                             "coverage": f"all {corners} corners of this edge at once "
                                         "(Bonferroni)"},
        },
        "target_mv": TARGET_3SIGMA_MV,
        "points": points,
        "binding_corner": {
            "point": worst,
            "corrected_3sigma_upper_mv": points[worst]["corrected_3sigma_upper_mv"],
            "criterion": f"strictly below {TARGET_3SIGMA_MV} mV",
            "below_target": points[worst]["corrected_3sigma_upper_mv"] < TARGET_3SIGMA_MV,
        },
        "binding_corner_simultaneous": {
            "point": worst_sim,
            "corrected_3sigma_upper_mv": points[worst_sim]["corrected_3sigma_upper_simultaneous_mv"],
            "below_target": points[worst_sim]["corrected_3sigma_upper_simultaneous_mv"]
            < TARGET_3SIGMA_MV,
        },
        "corners_below_target_per_corner": sum(
            1 for r in points.values() if r["corrected_3sigma_upper_mv"] < TARGET_3SIGMA_MV),
        "corners_below_target_simultaneous": sum(
            1 for r in points.values()
            if r["corrected_3sigma_upper_simultaneous_mv"] < TARGET_3SIGMA_MV),
    }


# --------------------------------------------------------------------------- #
# the per-edge report
# --------------------------------------------------------------------------- #


def _point_label(pop) -> str:
    return pop.point


def _edge_report(out_dir: Path, cond: cmband.Condition, yield_dir: Path) -> dict:
    """Everything DR-0004's offset gate asks of one edge, from the staged
    campaign (per-corner populations and seeds via the same validation the
    yield workflow applies) and its `klt yield` report."""
    derived = yield_reports.derive_inputs(out_dir, EDGE_N, yield_reports.ROWS_OFFSET)
    index = json.loads((yield_dir / "index.json").read_text(encoding="utf-8"))
    report = json.loads((yield_dir / "offset.yield.json").read_text(encoding="utf-8"))
    by_name = {m["name"]: m for m in report["measurements"]}
    pops = derived["offset_pops"]
    stats = edge_statistics(pops, derived["step_mv"])
    populations = []
    for label, pop in pops.items():
        name = f"{yield_reports.OFFSET['prefix']}@{label}"
        m = by_name[name]
        seeds = list(pop.seeds)
        distinct = len(set(seeds))
        st = stats["points"][label]
        non_normal = [w for w in (m.get("warnings") or []) if "not consistent with a normal" in w]
        populations.append({
            "point": label,
            "source_corner": pop.corner_id,
            "attempted": pop.attempted,
            "usable": len(pop.values),
            "usable_meets_requirement": len(pop.values) >= EDGE_N,
            "errored": pop.count("errored"),
            "inconclusive": pop.count("inconclusive"),
            "excluded": list(pop.excluded),
            "seeds": seeds,
            "distinct_seeds": distinct,
            "mean_mv": st["mean_mv"],
            "sample_sigma_mv": st["sample_sigma_mv"],
            "corrected_3sigma_mv": st["corrected_3sigma_mv"],
            "corrected_3sigma_upper_mv": st["corrected_3sigma_upper_mv"],
            "corrected_3sigma_upper_simultaneous_mv": st["corrected_3sigma_upper_simultaneous_mv"],
            "per_draw_yield": {
                "empirical": (m.get("yield") or {}).get("empirical"),
                "limits": m.get("limits"),
            },
            "sample_size_verdict": (m.get("sample_size") or {}).get("verdict"),
            "required_n": (m.get("sample_size") or {}).get("required_n"),
            "negative_control_verdict": (m.get("negative_control") or {}).get("verdict")
            if isinstance(m.get("negative_control"), dict) else None,
            "engine_non_normal_warning": bool(non_normal),
        })
    populations.sort(key=lambda r: r["point"])
    valid = [r for r in populations if r["usable"] >= EDGE_N]
    verdicts = {
        "corners": len(populations),
        "corners_with_min_usable": len(valid),
        "min_usable_required": EDGE_N,
        "min_usable_draws": min((r["usable"] for r in populations), default=None),
        "max_attempted": max((r["attempted"] for r in populations), default=None),
        "total_excluded": sum(len(r["excluded"]) for r in populations),
        "sample_size_sufficient": sum(1 for r in populations if r["sample_size_verdict"] == "sufficient"),
        "control_detected": sum(1 for r in populations if r["negative_control_verdict"] == "detected"),
        "engine_non_normal_corners": sum(1 for r in populations if r["engine_non_normal_warning"]),
        "distinct_seeds_everywhere": all(r["distinct_seeds"] == EDGE_N for r in populations),
        "corners_short_of_min_usable": [
            {"point": r["point"], "usable": r["usable"], "attempted": r["attempted"],
             "excluded": r["excluded"]}
            for r in populations if not r["usable_meets_requirement"]],
    }
    verdicts["usable_gate_met"] = not verdicts["corners_short_of_min_usable"]
    verdicts["population_complete"] = (
        verdicts["corners"] == GRID_POINTS and verdicts["corners_with_min_usable"] == GRID_POINTS
        and verdicts["total_excluded"] == 0)
    verdicts["yield_gate_met"] = (
        verdicts["sample_size_sufficient"] == GRID_POINTS
        and verdicts["control_detected"] == GRID_POINTS)
    verdicts["bound_gate_met"] = stats["binding_corner"]["below_target"]
    verdicts["bound_gate_met_simultaneous"] = stats["binding_corner_simultaneous"]["below_target"]
    verdicts["binding_corner_meets_usable"] = any(
        r["point"] == stats["binding_corner"]["point"] and r["usable_meets_requirement"]
        for r in populations)
    # DR-0004 gate item 1 (klt yield at every corner, N >= 200 usable, control
    # detected) and item 2 (upper bound below 15 mV at the binding corner).
    verdicts["dr0004_offset_gate_met"] = (
        verdicts["yield_gate_met"] and verdicts["usable_gate_met"]
        and verdicts["bound_gate_met"] and verdicts["binding_corner_meets_usable"])
    return {
        "schema": "sg13g2-comparator/edge-offset-report/1",
        "issue": ISSUE,
        "edge": edge_metadata(cond),
        "condition": cmband.condition_metadata(cond),
        "source_campaign": source_rel(out_dir),
        "yield_campaign": yield_dir.resolve().relative_to(build_mod.REPO_ROOT).as_posix(),
        "yield_tool": index.get("tool"),
        "yield_report_sha256": build_mod.sha256_file(yield_dir / "offset.yield.json"),
        "samples_sha256": build_mod.sha256_file(yield_dir / "inputs" / "offset.samples.json"),
        "verdicts": verdicts,
        "statistics": stats,
        "populations": populations,
        "limitations": [
            "The 3sigma upper bounds assume normal draws per corner; corners the "
            "engine flags as non-normal are marked and their bounds are indicative.",
            "A corner with fewer than 200 usable draws has its bound computed on the "
            "usable draws and is reported as short of the DR-0004 requirement; its "
            "bound is indicative and the edge is unqualified at that corner.",
            "The per-draw yield interval (fraction of draws inside +/-15 mV) is a "
            "different quantity from the 3sigma statistic and bounds nothing about it.",
            "Monte Carlo over the PDK's shipped mismatch models at one base seed per "
            "campaign; a different seed schedule is a different realization.",
            "Evidence for the DR-0004 draft (PR #166) only: no common-mode range is "
            "ratified by this report, and it covers the sampled common mode alone.",
        ],
    }


def _fmt(value, nd=3) -> str:
    return "n/a" if value is None else f"{value:.{nd}f}"


def render_report_md(report: dict) -> str:
    edge = report["edge"]
    v = report["verdicts"]
    s = report["statistics"]
    b = s["binding_corner"]
    bs = s["binding_corner_simultaneous"]
    lines = [
        f"# DR-0004 edge offset evidence at {edge['vcm_v']} V (`{edge['name']}`, issue #{ISSUE})",
        "",
        "**Supplementary evidence for the DR-0004 draft ([PR #166]"
        "(https://github.com/2AMLogic/sg13g2-comparator/pull/166)); no spec change, "
        "no ratification.** The 15 mV Row 1 Target and the 3 mV staircase are applied "
        "unchanged. The #79 parent (`20261009-5185f52`, N = 60) and the historical "
        "nominal ratification (N = 60) stay identifiable; this campaign is separate.",
        "",
        "## What ran",
        "",
        f"- DUT: `{edge['geometry']['netlist']}` sha256 `{edge['geometry']['netlist_sha256']}`, "
        f"input pair {json.dumps(edge['geometry']['input_pair'], sort_keys=True)} "
        f"(the DR-0001 geometry PR #166 proposes to qualify), `dut_ib = "
        f"{edge['geometry']['dut_ib_a']} A`, absolute input common mode **{edge['vcm_v']} V** "
        f"(`dut_vcm` override; nominal {edge['geometry']['dut_vcm_nominal_v']} V "
        f"{edge['vcm_delta_v'] * 1e3:+.0f} mV).",
        f"- Bench: the issue #62 `offset_mc` at N = {EDGE_N} per PVT point, base seed "
        "20260916, five process parts x 9 PVT points, `klt sim` on the batch fleet with "
        "`--wait-for-capacity 600`. Source campaign (stored, see the summary beside this "
        f"report): `{report['source_campaign']}`.",
        f"- `klt yield`: `{report['yield_campaign']}`, engine "
        f"`{(report.get('yield_tool') or {}).get('klt_version_reported', 'n/a')}`.",
        "",
        "## Verdict",
        "",
        "| check | result |",
        "|---|---|",
        f"| distinct PVT corners | {v['corners']}/{GRID_POINTS} |",
        f"| corners with >= {v['min_usable_required']} usable draws | {v['corners_with_min_usable']}/{v['corners']} "
        f"(min usable {v['min_usable_draws']}, max attempted {v['max_attempted']}, excluded draws {v['total_excluded']}) |",
        f"| usable-draw gate ({v['min_usable_required']} at every corner) | "
        f"**{'met' if v['usable_gate_met'] else 'NOT met'}** |",
        f"| 200 distinct recorded seeds per corner | {'yes' if v['distinct_seeds_everywhere'] else 'NO'} |",
        f"| `sample_size.verdict = sufficient` | {v['sample_size_sufficient']}/{v['corners']} |",
        f"| over-limit control `detected` | {v['control_detected']}/{v['corners']} |",
        f"| yield gate (both 45/45) | **{'met' if v['yield_gate_met'] else 'NOT met'}** |",
        f"| population complete | **{'yes' if v['population_complete'] else 'NO'}** |",
        f"| binding corner, per-corner {s['confidence']:.0%} upper bound | `{b['point']}` "
        f"{_fmt(b['corrected_3sigma_upper_mv'])} mV vs strictly below {s['target_mv']} mV: "
        f"**{'below' if b['below_target'] else 'NOT below'}** |",
        f"| binding corner, simultaneous {s['confidence']:.0%} upper bound (Bonferroni, 45) | `{bs['point']}` "
        f"{_fmt(bs['corrected_3sigma_upper_mv'])} mV: "
        f"**{'below' if bs['below_target'] else 'NOT below'}** |",
        f"| corners with per-corner bound below {s['target_mv']} mV | {s['corners_below_target_per_corner']}/{v['corners']} |",
        f"| corners with simultaneous bound below {s['target_mv']} mV | {s['corners_below_target_simultaneous']}/{v['corners']} |",
        f"| engine non-normal warnings | {v['engine_non_normal_corners']}/{v['corners']} |",
        f"| DR-0004 offset gate (yield 45/45, {v['min_usable_required']} usable everywhere, bound below "
        f"{s['target_mv']} mV) | **{'met' if v['dr0004_offset_gate_met'] else 'NOT met: unqualified edge'}** |",
        "",
    ]
    if v["corners_short_of_min_usable"]:
        lines += [f"### Corners short of {v['min_usable_required']} usable draws", "",
                  "| point | attempted / usable | excluded draw(s) |", "|---|---|---|"]
        for c in v["corners_short_of_min_usable"]:
            ex = "; ".join(f"mc{e.get('sample_index')}: {e.get('reason')}"
                           for e in c["excluded"]) or "none"
            lines.append(f"| `{c['point']}` | {c['attempted']} / {c['usable']} | {ex} |")
        lines += ["", "Each excluded draw aborted in ngspice and produced no value; it is excluded "
                  "and counted, never substituted. The population at such a corner is short of the "
                  "DR-0004 requirement, so the edge is unqualified at it whatever its bound says.",
                  ""]
    lines += [
        "## Interval method",
        "",
        f"- Statistic: {s['interval_method']['statistic']}.",
        f"- Upper bound: {s['interval_method']['upper_bound']}.",
        f"- Assumptions: {s['interval_method']['assumptions']}.",
        f"- Per corner: confidence {s['interval_method']['per_corner']['confidence']:.0%} "
        f"(alpha = {s['interval_method']['per_corner']['alpha']:.6f}); coverage is per corner.",
        f"- Simultaneous: confidence {s['interval_method']['simultaneous']['confidence']:.0%} "
        f"(alpha = {s['interval_method']['simultaneous']['alpha']:.6f}); coverage: "
        f"{s['interval_method']['simultaneous']['coverage']}.",
        "- The per-draw yield interval (fraction of draws inside +/-15 mV, Clopper-Pearson) "
        "is a separate column: it answers a different question and bounds nothing about 3sigma.",
        "",
        "## Per-corner populations",
        "",
        "| point | attempted / usable | excl. | seeds | sigma (mV) | corrected 3sigma (mV) | "
        "upper, per corner (mV) | upper, simult. (mV) | per-draw yield (95% CP) | sample size | control | non-normal |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in report["populations"]:
        y = (r["per_draw_yield"].get("empirical") or {})
        ci = y.get("confidence_interval") or {}
        lines.append(
            f"| `{r['point']}` | {r['attempted']} / {r['usable']}{' *' if not r['usable_meets_requirement'] else ''} | "
            f"{len(r['excluded'])} | "
            f"{r['distinct_seeds']} | {_fmt(r['sample_sigma_mv'])} | {_fmt(r['corrected_3sigma_mv'])} | "
            f"{_fmt(r['corrected_3sigma_upper_mv'])} | {_fmt(r['corrected_3sigma_upper_simultaneous_mv'])} | "
            f"{_fmt(ci.get('low'), 4)} .. {_fmt(ci.get('high'), 4)} | {r['sample_size_verdict']} | "
            f"{r['negative_control_verdict']} | {'yes' if r['engine_non_normal_warning'] else ''} |")
    lines += ["", "`*` short of the usable-draw requirement (see above). Per-corner seeds (200 "
              "each, every excluded draw with its sample index and reason) are in "
              "`edge-report.json`.", "", "## Limitations", ""]
    lines += [f"- {item}" for item in report["limitations"]]
    lines.append("")
    return "\n".join(lines)
