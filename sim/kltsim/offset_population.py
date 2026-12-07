"""N = 200 whole-latch offset population on the 8 um input pair (issue #634).

PRE-ADOPTION EVIDENCE FOR DRAFT DR-0033 ([PR #490]), NOT RATIFICATION. DR-0033
proposes moving the input pair from the committed 12 um / 0.34 um to 8 um /
0.34 um at the 20 uA bias. The EE key's F4 asks, before adoption, for an N =
200 population on the proposed geometry with distribution checks, yield and
simultaneous uncertainty reported alongside the ratified point estimate: the
archived 8 um grade (N = 60) passes Row 1 by 1.07 mV, and both of its
conditional upper bounds exceed 15 mV.

This campaign is the issue #167 offset-only N = 200 workflow unchanged -- the
``offset_mc`` bench, base seed 20260916, five process parts x 9 PVT points x
200 draws -- with ONE declared difference from the nominal N = 200 campaign
``20261010-n200`` (the 12 um pair): the issue #92 geometry override
``XM1.w=8u XM2.w=8u`` applied to the inlined DUT (``design/comparator.spice``
is untouched; ``kltsim.grade`` re-derives the body as today's DUT plus
exactly that override). ``dut_vcm`` is the nominal 0.60 V, so the DUT block
differs from ``20261010-n200``'s by the two width fields alone.

The envelopes are stored evidence (``sim/README.md`` "Stored evidence"):
staged under git-ignored ``--root``, submitted through ``kltsim.staged_run``
on the batch fleet with the capacity wait, graded by the declared-N grader
(``kltsim.declared_n``), reported by ``klt yield`` (``kltsim.yield_reports``)
and by :func:`report` here, and stored through ``sim/run_store_evidence.py``.

Statistics. The per-point statistic is the grader's own
(:func:`edge_offset.edge_statistics`, issue #577): 3 x the population sigma
net of the 3 mV staircase's quantization variance. Its one-sided upper
confidence bound assumes independent normal draws (a chi-square bound on the
variance, the quantization term subtracted after bounding), per corner at
95 % and, separately, simultaneous over the 45 corners (Bonferroni). The
assumption is stated and TESTED, not assumed away: each corner carries the
engine's Anderson-Darling verdict with its statistic and critical value, and
its sample skewness and excess kurtosis. The per-draw yield (fraction of
draws inside +/-15 mV, Clopper-Pearson) answers a different question and is
kept in its own column.

Stdlib only (the native ``klt yield`` engine is invoked by the driver).
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import sys
from pathlib import Path

from . import artifacts
from . import build as build_mod
from . import declared_n
from . import edge_offset
from . import grade
from . import staged_run
from . import yield_reports
from .benches import offset_mc_with_n

ISSUE = 634
#: Draws per PVT point (the EE key's request; the issue #167 nominal count).
N = 200
#: The issue #92 ``full_w8_l034`` candidate override, applied to the inlined DUT.
GEOMETRY = {"XM1.w": "8u", "XM2.w": "8u"}
CAPACITY_WAIT_S = 600
TARGET_3SIGMA_MV = edge_offset.TARGET_3SIGMA_MV
CONFIDENCE = edge_offset.CONFIDENCE
GRID_POINTS = edge_offset.GRID_POINTS
#: The issue #167 preflight tag: the name ``yield_reports.smoke_control`` looks
#: for first, so the yield index cites this campaign's own control.
SMOKE_TAG = edge_offset.SMOKE_TAG

REPORT_SCHEMA = "sg13g2-comparator/offset-population-report/1"


class PopulationError(RuntimeError):
    pass


def bench():
    """The issue #62 ``offset_mc`` bench at the declared draw count."""
    return offset_mc_with_n(N)


def part_tags() -> list[str]:
    return build_mod.part_tags(bench())


def expected_body() -> str:
    return build_mod.compose_body(bench(), build_mod.BATCH_OSDI_DIR,
                                  geometry_overrides=GEOMETRY)


def input_pair(body_text: str) -> dict:
    """The input pair as the body instantiates it (after the override)."""
    _, _, embedded = build_mod.extract_dut_block(body_text)
    pair = {}
    for line in (embedded or "").splitlines():
        parts = line.split()
        if len(parts) > 1 and parts[0] in ("XM1", "XM2") and parts[1] in ("np", "nn"):
            fields = dict(tok.split("=", 1) for tok in parts if "=" in tok)
            pair[parts[0]] = {k: fields[k] for k in ("w", "l") if k in fields}
    return pair


def metadata() -> dict:
    binding = build_mod.load_dut_binding()
    params = binding.get("params") or {}
    return {
        "issue": ISSUE,
        "n_per_point": N,
        "geometry_override": dict(GEOMETRY),
        "base_dut": edge_offset.dut_geometry(),
        "input_pair_as_simulated": input_pair(expected_body()),
        "dut_ib_a": params.get("dut_ib"),
        "dut_vcm_v": params.get("dut_vcm"),
        "mechanism": "issue #92 geometry override on the inlined DUT; the DUT block "
                     "otherwise, measurements, limits, analysis and Monte-Carlo basis "
                     "are the issue #167 N = 200 campaign's, unchanged",
        "scope": "pre-adoption evidence for draft DR-0033 (PR #490); no row is ratified",
    }


def extra() -> dict:
    """Caller-side metadata merged into every invocation record."""
    return {"kind": "offset-population-n200", "issue": ISSUE, "population": metadata()}


def _population_request(base: dict) -> dict:
    request = dict(base)
    request["_comment"] = [
        f"sg13g2-comparator -- klt sim request, N = {N} whole-latch offset on the 8 um "
        f"input pair (issue #{ISSUE}).",
        "GENERATED by `python3 sim/run_offset_population.py build`; the stored copy is "
        "byte-for-byte what was submitted.",
        f"Whole-latch input-referred offset, one mismatch draw per klt sim Monte-Carlo "
        f"sample, N = {N} per PVT point at dut_vcm and the 20 uA bias -- pre-adoption "
        "evidence for draft DR-0033 (PR #490).",
        "The issue #62 offset_mc bench at N = 200 with the issue #92 geometry override "
        f"{GEOMETRY} applied to the inlined DUT; measurements, limits, analysis and "
        "monte_carlo are unchanged.",
    ]
    request["_population"] = metadata()
    return request


def plan_inputs(out_dir: Path) -> list[tuple[Path, bytes]]:
    """Every (destination, bytes) pair of the campaign's inputs, body first --
    for ``commit_inputs``' append-only write into a staged root."""
    files = build_mod.plan_bench_inputs(bench(), out_dir, target="batch",
                                        geometry_overrides=GEOMETRY)[2]
    planned: list[tuple[Path, bytes]] = []
    for path, data in files:
        if path.name.endswith(".request.json"):
            data = (json.dumps(_population_request(json.loads(data)), indent=2)
                    + "\n").encode("utf-8")
        planned.append((path, data))
    return planned


def plan_smoke_inputs(out_dir: Path) -> list[tuple[Path, bytes]]:
    """The N = 4 mismatch-on/off fleet preflight (issue #167's seed check) on
    the SAME body: `mos_tt_mismatch` beside plain `mos_tt` at 1.20 V / 27 C,
    into the staged campaign's ``smoke/``."""
    _, _, files = build_mod.plan_bench_inputs(bench(), out_dir, target="batch", split=False,
                                              geometry_overrides=GEOMETRY)
    body_name = f"{SMOKE_TAG}.body.spice"
    request = json.loads(files[1][1].decode("utf-8"))
    request["netlist"] = body_name
    request["_comment"].append(
        f"FLEET SMOKE `{SMOKE_TAG}`: a reduced grid for verifying the batch path and "
        "the seed/mismatch injection on this body, not spec evidence "
        "(sim/kltsim/offset_population.py).")
    request["corners"]["process"] = ["mos_tt_mismatch", "mos_tt"]
    request["corners"]["supply_v"] = {"vsup": [1.2]}
    request["corners"]["temperature_c"] = [27]
    request["monte_carlo"]["n"] = 4
    request["_population"] = metadata()
    return [(out_dir / body_name, files[0][1]),
            (out_dir / f"{SMOKE_TAG}.request.json",
             (json.dumps(request, indent=2) + "\n").encode("utf-8"))]


def check_inputs(out_dir: Path, tags: list[str]) -> None:
    """Compare the staged SPICE (including its embedded DUT) and selected requests
    to the bytes this builder would submit."""
    if tags == [SMOKE_TAG]:
        files = plan_smoke_inputs(out_dir)
    else:
        selected = {f"{tag}.request.json" for tag in tags}
        files = [(p, data) for p, data in plan_inputs(out_dir)
                 if p.name.endswith(".body.spice") or p.name in selected]
    problems = artifacts.check(files)
    if problems:
        raise PopulationError(f"staged inputs differ from build: {problems[0]}")


def _read_pair(out_dir: Path, tag: str, envelope: Path, invocation: Path) -> dict:
    """Bind the simulated body and the invocation to the verified inputs."""
    for path in (envelope, invocation):
        if path.is_symlink() or not path.is_file():
            raise PopulationError(f"missing or unsafe evidence file: {path}")
    request = out_dir / f"{tag}.request.json"
    raw = envelope.read_bytes()
    try:
        env = json.loads(raw)
        inv = json.loads(invocation.read_bytes())
        if not isinstance(env, dict) or not isinstance(inv, dict):
            raise ValueError("expected JSON objects")
        recorded_body = env["provenance"]["input"]["content_hash"]
    except (ValueError, KeyError, TypeError) as exc:
        raise PopulationError(f"{tag}: invalid evidence pair: {exc}") from exc
    request_bytes = request.read_bytes()
    body = out_dir / json.loads(request_bytes)["netlist"]
    body_sha = build_mod.sha256_file(body)
    environment = env.get("environment", {})
    if (recorded_body != "sha256:" + body_sha or not isinstance(environment, dict)
            or environment.get("netlist_sha256", body_sha) != body_sha):
        raise PopulationError(f"{envelope.name}: simulated netlist differs from {body.name}")
    expected = {"tag": tag, **extra()}
    if any(inv.get(k) != value for k, value in expected.items()):
        raise PopulationError(f"{invocation.name}: invocation does not identify {tag}")
    problems = []
    grade.check_invocation_digests(tag, inv, {"request_sha256": build_mod.sha256_bytes(request_bytes)},
                                   build_mod.sha256_bytes(raw), problems)
    if problems:
        raise PopulationError(problems[0])
    return env


def _pair(out_dir: Path, tag: str, suffix: str = "") -> tuple[Path, Path]:
    return staged_run.pair(out_dir, tag, suffix)


def _check_campaign(out_dir: Path, tags: list[str]) -> None:
    check_inputs(out_dir, tags)
    for tag in tags:
        _read_pair(out_dir, tag, *_pair(out_dir, tag))


def staged_campaign(root: Path | None, campaign_id: str) -> Path:
    """The campaign directory under a staged root (git-ignored scratch for
    the stored-evidence workflow)."""
    if root is None:
        raise PopulationError("this campaign is stored evidence: pass --root "
                              "(git-ignored scratch such as sim/.work/<name>)")
    root = Path(root)
    if not root.is_absolute():
        root = build_mod.REPO_ROOT / root
    return root / campaign_id


def source_rel(out_dir: Path) -> str:
    """Repo-relative path of the staged campaign, or its absolute path when
    staged outside the repository."""
    try:
        return out_dir.resolve().relative_to(build_mod.REPO_ROOT).as_posix()
    except ValueError:
        return out_dir.resolve().as_posix()


def run_smoke(out_dir: Path, args) -> int:
    """Submit the staged preflight to the batch fleet (append-only)."""
    from . import cli as kcli

    staged = [tag for tag in part_tags() if (out_dir / f"{tag}.request.json").exists()]
    if staged or (out_dir / "offset_mc.body.spice").exists():
        check_inputs(out_dir, staged)
    smoke_dir = out_dir / "smoke"
    if any(os.path.lexists(p) for p in _pair(smoke_dir, SMOKE_TAG)):
        _check_campaign(smoke_dir, [SMOKE_TAG])
        print(f"{SMOKE_TAG}: verified existing envelope", file=sys.stderr)
        return 0
    code = kcli.commit_build("smoke", lambda: plan_smoke_inputs(smoke_dir),
                             evidence="campaign evidence")
    if code:
        return code
    request = smoke_dir / f"{SMOKE_TAG}.request.json"
    return staged_run.submit_part(request, smoke_dir, SMOKE_TAG, args, extra())


def run(out_dir: Path, args, *, parallel: int = 5, skip_existing: bool = False,
        resume_job: str | None = None) -> int:
    """Submit every selected part, in parallel (one fleet job each).

    Parts run concurrently on purpose: each N = 200 part is tens of minutes
    of fleet wall clock and the five parts are independent jobs.
    ``resume_job`` recovers ONE selected part (``args.part``) from that
    interrupted job (:func:`staged_run.resume_part`)."""
    selected = list(part_tags())
    if getattr(args, "part", None):
        wanted = set(args.part)
        unknown = wanted.difference(selected)
        if unknown:
            raise PopulationError(f"unknown part(s): {', '.join(sorted(unknown))}")
        selected = [t for t in selected if t in wanted]
    check_inputs(out_dir, selected)
    smoke_dir = out_dir / "smoke"
    if any(os.path.lexists(p) for p in _pair(smoke_dir, SMOKE_TAG)):
        _check_campaign(smoke_dir, [SMOKE_TAG])
    if resume_job is not None:
        if len(selected) != 1:
            raise PopulationError("--resume-job recovers exactly one --part")
        tag = selected[0]
        request = out_dir / f"{tag}.request.json"
        return staged_run.resume_part(
            request, out_dir, tag, args, extra(), resume_job,
            lambda env_path, inv_path: _read_pair(out_dir, tag, env_path, inv_path))
    todo = []
    for tag in selected:
        if any(os.path.lexists(p) for p in _pair(out_dir, tag)):
            if not skip_existing:
                raise PopulationError(f"{tag}.envelope.json exists -- campaign evidence is "
                                      "append-only; resume with --skip-existing or use a new "
                                      "--campaign id")
            _read_pair(out_dir, tag, *_pair(out_dir, tag))
            print(f"{tag}: verified existing envelope, skipped", flush=True)
            continue
        request = out_dir / f"{tag}.request.json"
        if any(out_dir.glob(f"{tag}.*.interrupted-*.json")):
            raise PopulationError(f"{tag}: interrupted evidence exists; use --resume-job")
        todo.append((tag, request))
    if not todo:
        return 0
    if len(todo) == 1 or parallel <= 1:
        codes = [staged_run.submit_part(request, out_dir, tag, args, extra())
                 for tag, request in todo]
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(parallel, len(todo))) as pool:
            codes = list(pool.map(
                lambda item: staged_run.submit_part(item[1], out_dir, item[0], args, extra()),
                todo))
    return max(codes)


def grade_campaign(out_dir: Path) -> dict:
    """The declared-N grader on the staged campaign (its chain checks, DUT,
    probes, validity gates and malformed/duplicate measurement rules). Fails
    closed: every part's envelope must be present and the grader's chain and
    DUT checks must be clean, else nothing is reported."""
    _check_campaign(out_dir, part_tags())
    result = declared_n.grade_campaign(out_dir, N)
    bench_evidence = result["benches"].get("offset_mc") or {}
    problems = (list(bench_evidence.get("dut_problems") or [])
                + list(bench_evidence.get("chain_problems") or []))
    if problems:
        raise PopulationError(f"campaign does not grade: {problems[:3]}")
    return result


def prepare_report(out_dir: Path, campaign_id: str, klt_cmd: list[str] | None, *,
                   check: bool) -> tuple[Path, dict]:
    """Bind the grid and smoke control to this campaign before using them to
    generate or check the native yield artifacts and the population report."""
    _check_campaign(out_dir, part_tags())
    _check_campaign(out_dir / "smoke", [SMOKE_TAG])
    source = source_rel(out_dir)
    if check:
        problems = yield_reports.check(campaign_id, source, offset_n=N)
        if problems:
            raise PopulationError("\n".join(problems))
        yield_dir = yield_reports.REPO_ROOT / yield_reports.OUT_ROOT / campaign_id
    else:
        yield_dir = yield_reports.generate(campaign_id, klt_cmd, source, N,
                                           yield_reports.ROWS_OFFSET)
    return yield_dir, report(out_dir, yield_dir)


# --------------------------------------------------------------------------- #
# the population report
# --------------------------------------------------------------------------- #


def report(out_dir: Path, yield_dir: Path) -> dict:
    """Everything the EE key's F4 asks, from the staged campaign (per-corner
    populations and seeds via the same validation the yield workflow applies),
    its `klt yield` report and the declared-N grader's Row 1 verdict."""
    derived = yield_reports.derive_inputs(out_dir, N, yield_reports.ROWS_OFFSET)
    index = json.loads((yield_dir / "index.json").read_text(encoding="utf-8"))
    yreport = json.loads((yield_dir / "offset.yield.json").read_text(encoding="utf-8"))
    by_name = {m["name"]: m for m in yreport["measurements"]}
    pops = derived["offset_pops"]
    stats = edge_offset.edge_statistics(pops, derived["step_mv"])
    # the shared interval method's wording names the #577 edges; this is a campaign
    stats["interval_method"]["simultaneous"]["coverage"] = (
        f"all {stats['corners']} corners of this campaign at once (Bonferroni)")
    grader = grade_campaign(out_dir)
    row1 = next(r for r in grader["rows"] if r["id"] == "1")
    populations = []
    for label, pop in pops.items():
        name = f"{yield_reports.OFFSET['prefix']}@{label}"
        m = by_name[name]
        seeds = list(pop.seeds)
        st = stats["points"][label]
        dist = m.get("distribution") or {}
        normality = dist.get("normality") or {}
        y = (m.get("yield") or {}).get("empirical") or {}
        ci = y.get("confidence_interval") or {}
        populations.append({
            "point": label,
            "source_corner": pop.corner_id,
            "attempted": pop.attempted,
            "usable": len(pop.values),
            "usable_meets_requirement": len(pop.values) >= N,
            "errored": pop.count("errored"),
            "inconclusive": pop.count("inconclusive"),
            "excluded": list(pop.excluded),
            "seeds": seeds,
            "distinct_seeds": len(set(seeds)),
            "mean_mv": st["mean_mv"],
            "sample_sigma_mv": st["sample_sigma_mv"],
            "corrected_3sigma_mv": st["corrected_3sigma_mv"],
            "corrected_3sigma_upper_mv": st["corrected_3sigma_upper_mv"],
            "corrected_3sigma_upper_simultaneous_mv": st["corrected_3sigma_upper_simultaneous_mv"],
            "per_draw_yield": {"empirical": y.get("estimate"), "confidence": y.get("confidence"),
                               "ci_low": ci.get("low"), "ci_high": ci.get("high"),
                               "n": y.get("n"), "method": y.get("method"),
                               "limits_mv": m.get("limits")},
            "distribution": {
                "normality_test": normality.get("test"),
                "statistic": normality.get("statistic"),
                "critical_value": normality.get("critical_value"),
                "significance": normality.get("significance"),
                "normal_verdict": normality.get("verdict"),
                "skewness": dist.get("skewness"),
                "excess_kurtosis": dist.get("excess_kurtosis"),
                "min_mv": dist.get("min"), "max_mv": dist.get("max"), "median_mv": dist.get("median"),
            },
            "sample_size_verdict": (m.get("sample_size") or {}).get("verdict"),
            "required_n": (m.get("sample_size") or {}).get("required_n"),
            "negative_control_verdict": (m.get("negative_control") or {}).get("verdict")
            if isinstance(m.get("negative_control"), dict) else None,
            "engine_warnings": list(m.get("warnings") or []),
        })
    populations.sort(key=lambda r: r["point"])
    verdicts = {
        "corners": len(populations),
        "corners_with_n_usable": sum(1 for r in populations if r["usable_meets_requirement"]),
        "min_usable_required": N,
        "min_usable_draws": min((r["usable"] for r in populations), default=None),
        "max_attempted": max((r["attempted"] for r in populations), default=None),
        "total_excluded": sum(len(r["excluded"]) for r in populations),
        "sample_size_sufficient": sum(1 for r in populations if r["sample_size_verdict"] == "sufficient"),
        "control_detected": sum(1 for r in populations if r["negative_control_verdict"] == "detected"),
        "distinct_seeds_everywhere": all(r["distinct_seeds"] == N for r in populations),
        "non_normal_corners": sum(1 for r in populations if r["distribution"]["normal_verdict"] == "rejected"),
        "corners_short_of_n_usable": [
            {"point": r["point"], "usable": r["usable"], "attempted": r["attempted"],
             "excluded": r["excluded"]} for r in populations if not r["usable_meets_requirement"]],
    }
    verdicts["population_complete"] = (
        verdicts["corners"] == GRID_POINTS
        and verdicts["corners_with_n_usable"] == GRID_POINTS and verdicts["total_excluded"] == 0)
    target = row1["target"]
    point_estimates = [(r["corrected_3sigma_mv"], r["point"]) for r in populations
                       if r["usable_meets_requirement"]]
    return {
        "schema": REPORT_SCHEMA,
        "issue": ISSUE,
        "population": metadata(),
        "source_campaign": source_rel(out_dir),
        "yield_campaign": source_rel(yield_dir),
        "yield_tool": index.get("tool"),
        "yield_report_sha256": build_mod.sha256_file(yield_dir / "offset.yield.json"),
        "samples_sha256": build_mod.sha256_file(yield_dir / "inputs" / "offset.samples.json"),
        "verdicts": verdicts,
        "ratified_point_estimate": {
            "statistic": "DR-0002 Row 1: the largest quantization-corrected 3sigma point "
                         "estimate across the 45 corners vs the 15 mV Target",
            "grader_target_verdict": row1["target_verdict"],
            "grader_stretch_verdict": row1["stretch_verdict"],
            "points_expected": target.get("points_expected"),
            "points_valid": target.get("points_valid"),
            "points_missing_or_invalid": target.get("points_missing_or_invalid"),
            "failing_points": target.get("failing_points"),
            "range": target.get("range"),
            "binding": target.get("binding"),
            "worst_usable_point": max(point_estimates)[1] if point_estimates else None,
            "worst_usable_corrected_3sigma_mv": max(point_estimates)[0] if point_estimates else None,
        },
        "statistics": stats,
        "populations": populations,
        "limitations": [
            "The 3sigma upper bounds assume independent normal draws per corner; each "
            "corner's Anderson-Darling verdict is reported beside its bound, and a corner "
            "the engine rejects as non-normal has an indicative bound.",
            "A corner with fewer than 200 usable draws has its statistics computed on the "
            "usable draws; it is reported short of the requested population whatever its "
            "bound says, and the ratified grade treats it as invalid.",
            "The per-draw yield interval (fraction of draws inside +/-15 mV) is a different "
            "quantity from the 3sigma statistic and bounds nothing about it.",
            "Monte Carlo over the PDK's shipped mismatch models at one base seed per "
            "campaign; a different seed schedule is a different realization.",
            "Pre-adoption evidence for draft DR-0033 (PR #490) only: nothing is adopted or "
            "ratified by this report.",
        ],
    }


def _fmt(value, nd=3) -> str:
    return "n/a" if value is None else f"{value:.{nd}f}"


def render_report_md(rep: dict) -> str:
    meta = rep["population"]
    v = rep["verdicts"]
    s = rep["statistics"]
    b = s["binding_corner"]
    bs = s["binding_corner_simultaneous"]
    pe = rep["ratified_point_estimate"]
    lines = [
        f"# N = {N} whole-latch offset on the 8 um input pair (issue #{ISSUE})",
        "",
        "**Pre-adoption evidence for draft DR-0033 ([PR #490]"
        "(https://github.com/2AMLogic/sg13g2-comparator/pull/490)); no spec change, no "
        "ratification.** The 15 mV Row 1 Target and the 3 mV staircase are applied "
        "unchanged. This campaign is separate from the nominal N = 200 campaign "
        "`20261010-n200` (the committed 12 um pair).",
        "",
        "## What ran",
        "",
        f"- DUT: `{meta['base_dut']['netlist']}` sha256 `{meta['base_dut']['netlist_sha256']}` "
        f"(committed input pair {json.dumps(meta['base_dut']['input_pair'], sort_keys=True)}), "
        f"with the issue #92 override {json.dumps(meta['geometry_override'], sort_keys=True)} "
        f"applied to the inlined DUT: input pair as simulated "
        f"{json.dumps(meta['input_pair_as_simulated'], sort_keys=True)}, "
        f"`dut_ib = {meta['dut_ib_a']} A`, `dut_vcm = {meta['dut_vcm_v']} V` (nominal).",
        f"- Bench: the issue #62 `offset_mc` at N = {N} per PVT point, base seed 20260916, "
        "five process parts x 9 PVT points, `klt sim` on the batch fleet with "
        f"`--wait-for-capacity {CAPACITY_WAIT_S}`. Source campaign (stored, see the summary "
        f"beside this report): `{rep['source_campaign']}`.",
        f"- `klt yield`: `{rep['yield_campaign']}`, engine "
        f"`{(rep.get('yield_tool') or {}).get('klt_version_reported', 'n/a')}`.",
        "",
        "## Verdict",
        "",
        "| check | result |",
        "|---|---|",
        f"| distinct PVT corners | {v['corners']}/{GRID_POINTS} |",
        f"| corners with {N} usable draws | {v['corners_with_n_usable']}/{v['corners']} "
        f"(min usable {v['min_usable_draws']}, max attempted {v['max_attempted']}, excluded "
        f"draws {v['total_excluded']}) |",
        f"| {N} distinct recorded seeds per corner | {'yes' if v['distinct_seeds_everywhere'] else 'NO'} |",
        f"| `sample_size.verdict = sufficient` | {v['sample_size_sufficient']}/{v['corners']} |",
        f"| over-limit control `detected` | {v['control_detected']}/{v['corners']} |",
        f"| population complete | **{'yes' if v['population_complete'] else 'NO'}** |",
        f"| ratified 3sigma point estimate, worst over valid corners | "
        f"`{pe['worst_usable_point']}` {_fmt(pe['worst_usable_corrected_3sigma_mv'])} mV vs "
        f"<= {s['target_mv']:g} mV: **{pe['grader_target_verdict']}** "
        f"(grader: {pe['points_valid']}/{pe['points_expected']} valid points) |",
        f"| binding corner, per-corner {s['confidence']:.0%} upper bound | `{b['point']}` "
        f"{_fmt(b['corrected_3sigma_upper_mv'])} mV vs strictly below {s['target_mv']} mV: "
        f"**{'below' if b['below_target'] else 'NOT below'}** |",
        f"| binding corner, simultaneous {s['confidence']:.0%} upper bound (Bonferroni, 45) | "
        f"`{bs['point']}` {_fmt(bs['corrected_3sigma_upper_mv'])} mV: "
        f"**{'below' if bs['below_target'] else 'NOT below'}** |",
        f"| corners with per-corner bound below {s['target_mv']} mV | "
        f"{s['corners_below_target_per_corner']}/{v['corners']} |",
        f"| corners with simultaneous bound below {s['target_mv']} mV | "
        f"{s['corners_below_target_simultaneous']}/{v['corners']} |",
        f"| corners the engine rejects as non-normal (Anderson-Darling, 5 %) | "
        f"{v['non_normal_corners']}/{v['corners']} |",
        "",
    ]
    if v["corners_short_of_n_usable"]:
        lines += [f"### Corners short of {N} usable draws", "",
                  "| point | attempted / usable | excluded draw(s) |", "|---|---|---|"]
        for c in v["corners_short_of_n_usable"]:
            ex = "; ".join(f"mc{e.get('sample_index')}: {e.get('reason')}" for e in c["excluded"]) or "none"
            lines.append(f"| `{c['point']}` | {c['attempted']} / {c['usable']} | {ex} |")
        lines += ["", "Each excluded draw produced no value; it is excluded and counted, never "
                  "substituted.", ""]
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
        "upper, per corner (mV) | upper, simult. (mV) | per-draw yield (95% CP) | "
        "Anderson-Darling A2* | normal | skew | ex. kurt. | sample size | control |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rep["populations"]:
        d = r["distribution"]
        y = r["per_draw_yield"]
        lines.append(
            f"| `{r['point']}` | {r['attempted']} / {r['usable']}"
            f"{'' if r['usable_meets_requirement'] else ' *'} | {len(r['excluded'])} | "
            f"{r['distinct_seeds']} | {_fmt(r['sample_sigma_mv'])} | {_fmt(r['corrected_3sigma_mv'])} | "
            f"{_fmt(r['corrected_3sigma_upper_mv'])} | {_fmt(r['corrected_3sigma_upper_simultaneous_mv'])} | "
            f"{_fmt(y['empirical'], 4)} ({_fmt(y['ci_low'], 4)} .. {_fmt(y['ci_high'], 4)}) | "
            f"{_fmt(d['statistic'], 3)} vs {_fmt(d['critical_value'], 3)} | {d['normal_verdict']} | "
            f"{_fmt(d['skewness'], 3)} | {_fmt(d['excess_kurtosis'], 3)} | "
            f"{r['sample_size_verdict']} | {r['negative_control_verdict']} |")
    lines += ["", f"`*` short of {N} usable draws (see above). Per-corner seeds ({N} each, every "
              "excluded draw with its sample index and reason) and each corner's engine "
              "warnings are in `population-report.json`.", "", "## Limitations", ""]
    lines += [f"- {item}" for item in rep["limitations"]]
    lines.append("")
    return "\n".join(lines)
