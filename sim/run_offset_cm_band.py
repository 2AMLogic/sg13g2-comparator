#!/usr/bin/env python3
"""Whole-latch offset across a bounded input common-mode band (issue #79).

    python3 sim/run_offset_cm_band.py build   --series ID [--condition C ...]
    python3 sim/run_offset_cm_band.py run     --series ID --condition C [--klt KLT]
    python3 sim/run_offset_cm_band.py control --series ID --condition C [--klt KLT]
    python3 sim/run_offset_cm_band.py repeat  --series ID --condition C --process SECTION
    python3 sim/run_offset_cm_band.py smoke   --condition C --osdi-dir DIR [--klt KLT]
    python3 sim/run_offset_cm_band.py compare --series ID
    python3 sim/run_offset_cm_band.py supplement-build --series ID [--condition C ...]
    python3 sim/run_offset_cm_band.py supplement-run  --series ID [--condition C] [--klt KLT]
    python3 sim/run_offset_cm_band.py supplement-report --series ID [--parent ID]
        [--report-dir DIR] [--check]

    python3 sim/run_offset_cm_band.py edge-build --edge E --campaign ID --root DIR
    python3 sim/run_offset_cm_band.py edge-run   --edge E --campaign ID --root DIR [--klt KLT]
    python3 sim/run_offset_cm_band.py edge-smoke --edge E --campaign ID --root DIR [--klt KLT]
    python3 sim/run_offset_cm_band.py edge-grade --edge E --campaign ID --root DIR
    python3 sim/run_offset_cm_band.py edge-yield --edge E --campaign ID --root DIR
        --yield-campaign ID [--klt KLT]

Conditions: vcm-m050 (dut_vcm - 50 mV), vcm-nom (dut_vcm), vcm-p050
(dut_vcm + 50 mV). Each condition is one campaign under
sim/comparator-offset-cm-band/campaigns/ID/<condition>/: one body, five
per-process requests (backend: batch, so the grid runs on the batch fleet),
their envelopes, invocations and every attempt. ``run`` refuses when any
selected part's envelope already exists (evidence is append-only);
``--skip-existing`` is the explicit resume mode, and redoing a recorded
result takes a new ``--series``. ``control`` submits the
mismatch-off negative control (plain mos_tt, one PVT point) for a
condition; ``repeat`` resubmits the first grid point of one process at full
N as a same-seed repeatability check; both land in ID/controls/. ``smoke``
runs ONE corner, N = 1, locally (a debug probe) in a scratch dir and writes
nothing under sim/. ``compare`` writes ID/comparison.json + comparison.md.

The ``supplement-*`` verbs (issue #89) build, run and report a separately
labelled max-step supplementary campaign for the two grid points whose
vcm-m050 populations the 20261009-5185f52 campaign rejected: one tighter
documented max step, both points at all three conditions, the parent's seed
contract kept (see sim/kltsim/cmband.py). ``supplement-run`` refuses to
resubmit a part whose envelope exists; ``supplement-report`` writes
ID/supplement-report.json + .md and never merges anything into the parent
campaign. With ``--report-dir DIR`` the report pair is published into a NEW
citing directory (the historical reports are never rewritten); ``--check``
is the read-only twin.

The ``edge-*`` verbs (issue #577) run the DR-0004 band edges (`vcm-m050`,
`vcm-p050`) at N = 200 draws per PVT point on the committed DR-0001
geometry: the issue #167 offset-only workflow with `dut_vcm` overridden to
the edge's absolute common mode, staged under git-ignored ``--root`` for the
stored-evidence workflow (sim/README.md "Stored evidence"), submitted in
parallel on the batch fleet with ``--wait-for-capacity``, graded by the
declared-N grader and reported by ``klt yield`` plus a per-corner 3sigma
upper-confidence-bound report. See sim/kltsim/edge_offset.py.

See sim/kltsim/cmband.py and sim/comparator-offset-cm-band/README.md.
Run from the repository root.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kltsim import build as build_mod  # noqa: E402
from kltsim import cli as kcli  # noqa: E402
from kltsim import cmband  # noqa: E402
from kltsim import edge_offset  # noqa: E402
from kltsim import grade as grade_mod  # noqa: E402
from kltsim import yield_reports  # noqa: E402
from kltsim.benches import OFFSET_MC, SUPPLIES_V, TEMPERATURES_C  # noqa: E402


def _series(args) -> Path:
    return cmband.SERIES_DIR / args.series


def _extra(cond: cmband.Condition, kind: str) -> dict:
    return {"condition": cmband.condition_metadata(cond), "kind": kind}


def cmd_build(args) -> int:
    # Plan every selected condition first, then commit the whole build as one
    # batch: a conflict on any condition writes nothing (no partial build).
    series = _series(args)

    def plan() -> list[tuple[Path, bytes]]:
        planned: list[tuple[Path, bytes]] = []
        for name in args.condition or [c.name for c in cmband.CONDITIONS]:
            cond = cmband.condition(name)
            planned += cmband.plan_condition_inputs(cond, series / cond.name)
        return planned

    return kcli.commit_build("build", plan)


def cmd_run(args) -> int:
    cond = cmband.condition(args.condition)
    out_dir = _series(args) / cond.name
    selected = [t for t in cmband.part_tags() if not args.part or t in args.part]
    # Preflight every selected part BEFORE submitting anything (issue #194):
    # envelopes are append-only evidence, so an existing selected envelope
    # refuses the whole run unless --skip-existing resumes; a part that would
    # be submitted must have its request on disk. --force never reaches an
    # existing envelope here -- that stays _submit's scratch-only escape.
    enveloped = [t for t in selected if (out_dir / f"{t}.envelope.json").exists()]
    if enveloped and not args.skip_existing:
        for t in enveloped:
            print(f"{out_dir / (t + '.envelope.json')} exists -- campaign evidence "
                  "is append-only; resume unenveloped parts with --skip-existing, "
                  "or redo the condition under a new --series", file=sys.stderr)
        return 1
    todo, missing = [], []
    for t in selected:
        if t in enveloped:  # resume mode: skip before requiring the request
            print(f"{t}: envelope present, skipped", file=sys.stderr)
            continue
        request = out_dir / f"{t}.request.json"
        if request.is_file():
            todo.append((t, request))
        else:
            missing.append(request)
    if missing:
        for request in missing:
            print(f"no request at {request}; run `build` first", file=sys.stderr)
        return 1
    rc = 0
    for tag, request in todo:
        code = kcli._submit_with_retry(request, out_dir, tag, args, _extra(cond, "campaign"))
        if code:
            print(f"{tag}: part failed with final code {code}", file=sys.stderr)
        rc = max(rc, code)
    return rc


def _reduced_request(cond: cmband.Condition, out_dir: Path, tag: str, *, section: str,
                     supply: float, temperature: float, n: int,
                     note: str) -> tuple[Path, list[tuple[Path, bytes]]]:
    """The control/repeat inputs as ``(request path, planned files)``: the
    shared condition body plus the reduced request, composed without touching
    disk (the caller commits them append-only)."""
    body_name = f"{cmband.BENCH_NAME}.{cond.name}.body.spice"
    req = cmband.compose_cm_request(cond, body_name, section)
    req["corners"]["process"] = [section]
    req["corners"]["supply_v"] = {k: [supply] for k in OFFSET_MC.supply_keys}
    req["corners"]["temperature_c"] = [temperature]
    req["monte_carlo"]["n"] = n
    req["_comment"].append(note)
    path = out_dir / f"{tag}.request.json"
    planned = [
        (out_dir / body_name,
         cmband.compose_cm_body(cond, build_mod.BATCH_OSDI_DIR).encode("utf-8")),
        (path, (json.dumps(req, indent=2) + "\n").encode("utf-8")),
    ]
    return path, planned


def cmd_control(args) -> int:
    cond = cmband.condition(args.condition)
    out_dir = _series(args) / "controls"
    tag = f"negctrl.{cond.name}"
    if (out_dir / f"{tag}.envelope.json").exists():
        print(f"{tag}: envelope present (append-only)", file=sys.stderr)
        return 1
    request, planned = _reduced_request(
        cond, out_dir, tag, section=args.process, supply=args.supply,
        temperature=args.temperature, n=args.n,
        note=(f"MISMATCH-OFF NEGATIVE CONTROL: plain `{args.process}` section, so every "
              "sample must report the same offset (sigma = 0). Not spec evidence."))
    # force=False on purpose: --force never clobbers the shared controls/ inputs.
    if not kcli._commit_planned(planned, argparse.Namespace(force=False), tag):
        return 1
    return kcli._submit_with_retry(request, out_dir, tag, args, _extra(cond, "negative-control"))


def cmd_repeat(args) -> int:
    cond = cmband.condition(args.condition)
    out_dir = _series(args) / "controls"
    tag = f"repeat.{cond.name}.{args.process}"
    if (out_dir / f"{tag}.envelope.json").exists():
        print(f"{tag}: envelope present (append-only)", file=sys.stderr)
        return 1
    # The FIRST grid point of the per-process request (lowest supply, lowest
    # temperature) is corner_index 0 there and here, so klt derives the same
    # per-sample seeds: a same-seed repeat of the campaign's draws.
    request, planned = _reduced_request(
        cond, out_dir, tag, section=args.process, supply=SUPPLIES_V[0],
        temperature=TEMPERATURES_C[0], n=OFFSET_MC.monte_carlo["n"],
        note=("SAME-SEED REPEAT: the campaign's first grid point of this process (corner "
              "index 0 in both requests), full N, resubmitted as a separate batch job; every "
              "draw must reproduce the campaign's. Not additional spec evidence."))
    # force=False on purpose: --force never clobbers the shared controls/ inputs.
    if not kcli._commit_planned(planned, argparse.Namespace(force=False), tag):
        return 1
    return kcli._submit_with_retry(request, out_dir, tag, args, _extra(cond, "same-seed-repeat"))


def cmd_smoke(args) -> int:
    cond = cmband.condition(args.condition)
    work = Path(args.work or tempfile.mkdtemp(prefix=f"cmband-smoke-{cond.name}-"))
    body = work / cmband.BODY_NAME
    body.write_text(cmband.compose_cm_body(cond, args.osdi_dir), encoding="utf-8")
    req = cmband.compose_cm_request(cond, cmband.BODY_NAME, args.process, backend="local")
    req["corners"]["supply_v"] = {k: [args.supply] for k in OFFSET_MC.supply_keys}
    req["corners"]["temperature_c"] = [args.temperature]
    req["monte_carlo"]["n"] = 1
    return kcli.run_local_smoke(req, work, args.klt)


def cmd_compare(args) -> int:
    series = _series(args)
    result = cmband.compare_series(series, reference_campaign=args.reference_campaign,
                                   harness_record=cmband.HARNESS_RECORD)
    rc = kcli.publish_report_pair("compare", args, series, "comparison", result,
                                  cmband.render_markdown(result), "series")
    if rc or getattr(args, "check", False):
        return rc
    for name, c in result["conditions"].items():
        t = c["three_sigma_mv"]
        print(f"{name}: {c['points_valid']}/{c['points_expected']} valid, clipped "
              f"{c['clipped_draws']}, 3sigma {t['min']} .. {t['max']} mV (mean {t['mean']})")
    return 0


def cmd_supplement_build(args) -> int:
    # Plan every selected condition first, then commit the whole build as one
    # batch: a conflict on any condition writes nothing (no partial build).
    series = _series(args)

    def plan() -> list[tuple[Path, bytes]]:
        planned: list[tuple[Path, bytes]] = []
        for name in args.condition or [c.name for c in cmband.CONDITIONS]:
            cond = cmband.condition(name)
            planned += cmband.plan_supplement_inputs(cond, series / cond.name)
        return planned

    return kcli.commit_build("supplement-build", plan)


def cmd_supplement_run(args) -> int:
    rc = 0
    for name in args.condition or [c.name for c in cmband.CONDITIONS]:
        cond = cmband.condition(name)
        out_dir = _series(args) / cond.name
        for section in cmband.supplement_sections():
            tag = f"{cmband.BENCH_NAME}.{section}"
            request = out_dir / f"{tag}.request.json"
            if not request.is_file():
                print(f"no request at {request}; run `supplement-build` first",
                      file=sys.stderr)
                return 1
            if (out_dir / f"{tag}.envelope.json").exists() and not args.force:
                print(f"{cond.name}/{tag}: envelope present -- supplementary evidence "
                      "is append-only; use a new --series", file=sys.stderr)
                return 1
            rc = max(rc, kcli._submit_with_retry(request, out_dir, tag, args,
                                                 _extra(cond, "max-step-supplement")))
    return rc


def cmd_supplement_report(args) -> int:
    series = _series(args)
    result = cmband.compare_supplement(series, parent_campaign=args.parent)
    rc = kcli.publish_report_pair("supplement-report", args, series, "supplement-report",
                                  result, cmband.render_supplement_markdown(result),
                                  "series")
    if rc or getattr(args, "check", False):
        return rc
    c = result["conclusion"]
    print(f"targets complete: {sum(1 for t in c['targets_complete'] if t['valid'])}"
          f"/{c['targets_expected']}; pairs identical {c['pairs_identical']}"
          f"/{c['pairs_compared']}, max |delta| "
          f"{c['max_abs_delta_mv'] if c['max_abs_delta_mv'] is not None else 'n/a'} mV")
    for p in result["populations"]:
        st = p["stats"]
        print(f"  {p['condition']} {p['point']}: {p['n_valid']}/"
              f"{result['basis']['n_per_point']} valid"
              + (f", REJECTED ({st['rejected']})" if st.get("rejected") else ""))
    if result["missing_envelopes"]:
        for m in result["missing_envelopes"]:
            print(f"missing: {m}", file=sys.stderr)
        return 1
    return 0


# --------------------------------------------------------------------------- #
# issue #577: N = 200 offset populations at the DR-0004 band edges
# --------------------------------------------------------------------------- #


def _edge_out(args) -> tuple[cmband.Condition, Path]:
    cond = edge_offset.edge(args.edge)
    return cond, edge_offset.staged_campaign(args.root, args.campaign)


def cmd_edge_build(args) -> int:
    cond, out_dir = _edge_out(args)
    return kcli.commit_build("edge-build", lambda: edge_offset.plan_edge_inputs(cond, out_dir),
                             evidence="campaign evidence")


def cmd_edge_run(args) -> int:
    cond, out_dir = _edge_out(args)
    try:
        return edge_offset.run_edge(out_dir, cond, args, parallel=args.parallel,
                                    skip_existing=args.skip_existing,
                                    resume_job=getattr(args, "resume_job", None))
    except (edge_offset.EdgeError, OSError) as exc:
        print(f"edge-run: {exc}", file=sys.stderr)
        return 1


def cmd_edge_smoke(args) -> int:
    cond, out_dir = _edge_out(args)
    try:
        return edge_offset.run_smoke(out_dir, cond, args)
    except (edge_offset.EdgeError, OSError) as exc:
        print(f"edge-smoke: {exc}", file=sys.stderr)
        return 1


def cmd_edge_grade(args) -> int:
    cond, out_dir = _edge_out(args)
    try:
        result = edge_offset.grade_edge(out_dir, cond)
    except (edge_offset.EdgeError, OSError) as exc:
        print(f"edge-grade: {exc}", file=sys.stderr)
        return 2
    rc = kcli.publish_report_pair("edge-grade", args, out_dir, "grading", result,
                                  grade_mod.render_markdown(result), "campaign")
    if rc == 0 and not getattr(args, "check", False):
        print(grade_mod.render_summary(result))
    return rc


def cmd_edge_yield(args) -> int:
    """`klt yield` over the staged edge campaign (its own campaign directory)
    plus the per-corner 3sigma upper-bound report beside it."""
    cond, out_dir = _edge_out(args)
    klt_cmd = shlex.split(args.klt) if args.klt else None
    try:
        yield_dir, report = edge_offset.prepare_edge_report(
            out_dir, cond, args.yield_campaign, klt_cmd, check=args.check)
    except (edge_offset.EdgeError, yield_reports.YieldInputError,
            yield_reports.EngineError, OSError, ValueError, KeyError, TypeError, IndexError,
            AttributeError) as exc:
        print(f"edge-yield: {exc}", file=sys.stderr)
        return 1 if args.check else 2
    return kcli.publish_report_pair(
        "edge-yield", args, yield_dir, "edge-report", report,
        edge_offset.render_report_md(report), "campaign",
        json_kw={"indent": 2, "sort_keys": True})


def main(argv: list[str] | None = None) -> int:
    default_klt = shutil.which("klt") or "klt"
    names = [c.name for c in cmband.CONDITIONS]
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def submit_opts(p):
        p.add_argument("--klt", default=default_klt)
        p.add_argument("--retry-refused", type=int, default=0)
        p.add_argument("--retry-wait", type=int, default=120)
        p.add_argument("--force", action="store_true", help=argparse.SUPPRESS)

    b = sub.add_parser("build")
    b.add_argument("--series", required=True)
    b.add_argument("--condition", action="append", choices=names)
    b.set_defaults(func=cmd_build)

    r = sub.add_parser("run")
    r.add_argument("--series", required=True)
    r.add_argument("--condition", required=True, choices=names)
    r.add_argument("--part", action="append", choices=cmband.part_tags())
    r.add_argument("--skip-existing", action="store_true",
                   help="resume mode: skip selected parts whose envelope already "
                        "exists. Default refuses the run when any selected "
                        "envelope exists (append-only evidence; redo a recorded "
                        "result under a new --series).")
    submit_opts(r)
    r.set_defaults(func=cmd_run)

    c = sub.add_parser("control")
    c.add_argument("--series", required=True)
    c.add_argument("--condition", required=True, choices=names)
    c.add_argument("--process", default="mos_tt")
    c.add_argument("--supply", type=float, default=1.2)
    c.add_argument("--temperature", type=float, default=27)
    c.add_argument("--n", type=int, default=4)
    submit_opts(c)
    c.set_defaults(func=cmd_control)

    rp = sub.add_parser("repeat")
    rp.add_argument("--series", required=True)
    rp.add_argument("--condition", required=True, choices=names)
    rp.add_argument("--process", required=True, choices=list(OFFSET_MC.process_sections))
    submit_opts(rp)
    rp.set_defaults(func=cmd_repeat)

    s = sub.add_parser("smoke")
    s.add_argument("--condition", required=True, choices=names)
    s.add_argument("--osdi-dir", required=True)
    s.add_argument("--process", default="mos_tt_mismatch")
    s.add_argument("--supply", type=float, default=1.2)
    s.add_argument("--temperature", type=float, default=27)
    s.add_argument("--work")
    s.add_argument("--klt", default=default_klt)
    s.set_defaults(func=cmd_smoke)

    g = sub.add_parser("compare")
    g.add_argument("--series", required=True)
    g.add_argument("--reference-campaign", default=cmband.REFERENCE_CAMPAIGN)
    kcli.add_report_pair_args(g, "comparison", "series")
    g.set_defaults(func=cmd_compare)

    sb = sub.add_parser("supplement-build")
    sb.add_argument("--series", required=True)
    sb.add_argument("--condition", action="append", choices=names)
    sb.set_defaults(func=cmd_supplement_build)

    sr = sub.add_parser("supplement-run")
    sr.add_argument("--series", required=True)
    sr.add_argument("--condition", action="append", choices=names)
    submit_opts(sr)
    sr.set_defaults(func=cmd_supplement_run)

    sg = sub.add_parser("supplement-report")
    sg.add_argument("--series", required=True)
    sg.add_argument("--parent", default=cmband.SUPPLEMENT_PARENT)
    kcli.add_report_pair_args(sg, "supplement-report", "series")
    sg.set_defaults(func=cmd_supplement_report)

    eb = sub.add_parser("edge-build", help="issue #577: N = 200 offset inputs for one "
                        "DR-0004 band edge, staged for the stored-evidence workflow")
    eb.add_argument("--edge", required=True, choices=list(edge_offset.EDGE_NAMES))
    eb.add_argument("--campaign", required=True)
    eb.add_argument("--root", required=True, type=Path,
                    help="git-ignored scratch root (e.g. sim/.work/<name>); the campaign "
                         "is staged as <root>/<campaign>")
    eb.set_defaults(func=cmd_edge_build)

    er = sub.add_parser("edge-run", help="issue #577: submit one edge's five parts to the "
                        "batch fleet, in parallel")
    er.add_argument("--edge", required=True, choices=list(edge_offset.EDGE_NAMES))
    er.add_argument("--campaign", required=True)
    er.add_argument("--root", required=True, type=Path)
    er.add_argument("--part", action="append", choices=edge_offset.part_tags())
    er.add_argument("--skip-existing", action="store_true")
    er.add_argument("--parallel", type=int, default=5,
                    help="parts in flight at once (default 5: one fleet job each)")
    er.add_argument("--klt", default=default_klt)
    er.add_argument("--capacity-wait-s", type=int, default=edge_offset.CAPACITY_WAIT_S,
                    help="passed to klt sim as --wait-for-capacity on every submit")
    er.add_argument("--retry-refused", type=int, default=0)
    er.add_argument("--retry-wait", type=int, default=120)
    er.add_argument("--resume-job", default=None, metavar="JOB_ID",
                    help="recover one --part whose fleet job was Spot-reclaimed: keep the "
                         "interrupted envelope, re-run the same request with --resume")
    er.set_defaults(func=cmd_edge_run, force=False)

    es = sub.add_parser("edge-smoke", help="issue #577: the N = 4 mismatch-on/off fleet "
                        "preflight at one edge's common mode, staged under smoke/")
    es.add_argument("--edge", required=True, choices=list(edge_offset.EDGE_NAMES))
    es.add_argument("--campaign", required=True)
    es.add_argument("--root", required=True, type=Path)
    es.add_argument("--klt", default=default_klt)
    es.add_argument("--capacity-wait-s", type=int, default=edge_offset.CAPACITY_WAIT_S)
    es.add_argument("--retry-refused", type=int, default=0)
    es.add_argument("--retry-wait", type=int, default=120)
    es.set_defaults(func=cmd_edge_smoke, force=False)

    eg = sub.add_parser("edge-grade", help="issue #577: declared-N grading of a staged "
                        "edge campaign")
    eg.add_argument("--edge", required=True, choices=list(edge_offset.EDGE_NAMES))
    eg.add_argument("--campaign", required=True)
    eg.add_argument("--root", required=True, type=Path)
    kcli.add_report_pair_args(eg, "grading", "campaign")
    eg.set_defaults(func=cmd_edge_grade)

    ey = sub.add_parser("edge-yield", help="issue #577: klt yield report and the per-corner "
                        "3sigma upper-bound report for a staged edge campaign")
    ey.add_argument("--edge", required=True, choices=list(edge_offset.EDGE_NAMES))
    ey.add_argument("--campaign", required=True)
    ey.add_argument("--root", required=True, type=Path)
    ey.add_argument("--yield-campaign", required=True,
                    help="new sim/klt-yield/campaigns/<id> (append-only)")
    ey.add_argument("--klt", default=os.environ.get("KLT_YIELD_CMD"),
                    help="pinned klt yield engine command (default: $KLT_YIELD_CMD)")
    kcli.add_report_pair_args(ey, "edge-report", "campaign")
    ey.set_defaults(func=cmd_edge_yield)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
