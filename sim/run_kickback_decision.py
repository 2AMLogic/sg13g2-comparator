#!/usr/bin/env python3
"""Decision-qualified kickback on both input-pair widths (issue #634).

    python3 sim/run_kickback_decision.py build  --campaign ID --root DIR [--width W]
    python3 sim/run_kickback_decision.py run    --campaign ID --root DIR --width W [--klt KLT]
    python3 sim/run_kickback_decision.py report --campaign ID --root DIR [--report-dir DIR] [--check]

    python3 sim/run_kickback_decision.py run --campaign ID --root DIR --width W --resume-job JOB_ID

Arms: ``w12`` (the committed 12 um / 0.34 um input pair) and ``w8`` (exactly
the archived issue #92 ``XM1.w=8u XM2.w=8u`` override on the inlined DUT).
Each arm is ONE deterministic 45-point `klt sim` request of the issue #62
``kickback`` bench at the 20 uA bias and ``dut_vcm``, with the #578
bench-only initialization phase and its decision observables. The campaign is
stored evidence (sim/README.md "Stored evidence"): every byte is staged under
the git-ignored ``--root`` as ``<root>/<campaign>/<arm>/`` and nothing is
written under the committed campaign tree; `python3 sim/run_store_evidence.py`
then stores the staged directory and commits its manifest and summary.

Evidence is append-only: `build` refuses to change an existing input, `run`
refuses to resubmit an arm whose envelope exists (it verifies and skips it) and
retries ONLY a fleet-capacity refusal, a failed batch submit is reported and
never run locally, and `report` writes ``decision-report.{json,md}`` offline
from the staged envelopes (`--check` is the read-only twin; `--report-dir`
publishes into a new, citing namespace). `--resume-job` recovers an arm whose
fleet job was Spot-reclaimed: the interrupted envelope is kept beside the
attempt log and the same request is re-run with `--resume`.

See sim/kltsim/kickback_decision.py and sim/kltsim/staged_run.py.
Run from the repository root.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kltsim import cli as kcli  # noqa: E402
from kltsim import kickback_decision as kd  # noqa: E402


def _campaign(args) -> Path:
    return kd.staged_campaign(args.root, args.campaign)


def cmd_build(args) -> int:
    # Plan every selected arm first, then commit the whole build as one batch:
    # a conflict on any arm writes nothing (no partial build).
    campaign = _campaign(args)
    planned: list[tuple[Path, bytes]] = []
    try:
        for name in args.width or list(kd.WIDTHS):
            planned += kd.plan_inputs(campaign / name, name)
    except kd.KickbackDecisionError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return kcli.commit_build("build", planned, evidence="campaign evidence")


def cmd_run(args) -> int:
    """Submit one arm to the batch fleet (capacity wait on the command line
    and in the request). A failed submit is reported, never run locally."""
    try:
        return kd.run_width(_campaign(args) / args.width, args.width, args,
                            resume_job=args.resume_job)
    except (kd.KickbackDecisionError, OSError) as exc:
        print(f"run: {exc}", file=sys.stderr)
        return 1


def cmd_report(args) -> int:
    campaign = _campaign(args)
    names = tuple(args.width) if args.width else tuple(kd.WIDTHS)
    try:
        result = kd.report(campaign, names)
    except (kd.KickbackDecisionError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"report: {exc}", file=sys.stderr)
        return 2
    rc = kcli.publish_report_pair("report", args, campaign, "decision-report", result,
                                  kd.render_markdown(result), "campaign")
    if rc or args.check:
        return rc
    for p in result["problems"]:
        print("problem:", p, file=sys.stderr)
    for name, w in result["widths"].items():
        for row_id, s in w["summary"].items():
            print(f"{name} {row_id}: {s['coverage']} qualified, {s['verdict']}, "
                  f"{s['min']} .. {s['max']} {s['unit']}")
    return 1 if result["problems"] else 0


def main(argv: list[str] | None = None) -> int:
    default_klt = shutil.which("klt") or "klt"
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    root_help = ("git-ignored scratch root (e.g. sim/.work/<name>); the campaign is "
                 "staged as <root>/<campaign>")

    b = sub.add_parser("build", help="write both arms' body + request, staged for the "
                        "stored-evidence workflow")
    b.add_argument("--campaign", required=True)
    b.add_argument("--root", required=True, type=Path, help=root_help)
    b.add_argument("--width", action="append", choices=list(kd.WIDTHS))
    b.set_defaults(func=cmd_build)

    r = sub.add_parser("run", help="submit one arm's 45-corner request to the batch fleet")
    r.add_argument("--campaign", required=True)
    r.add_argument("--root", required=True, type=Path, help=root_help)
    r.add_argument("--width", required=True, choices=list(kd.WIDTHS))
    r.add_argument("--klt", default=default_klt)
    r.add_argument("--capacity-wait-s", type=int, default=kd.CAPACITY_WAIT_S,
                   help="passed to klt sim as --wait-for-capacity (the request also carries "
                        "batch.capacity_wait_s)")
    r.add_argument("--resume-job", default=None, metavar="JOB_ID",
                   help="recover an arm whose fleet job was Spot-reclaimed: keep the "
                        "interrupted envelope, re-run the same request with --resume")
    r.set_defaults(func=cmd_run, force=False)

    g = sub.add_parser("report", help="offline decision-qualified grading of the staged "
                        "envelopes (decision-report.{json,md})")
    g.add_argument("--campaign", required=True)
    g.add_argument("--root", required=True, type=Path, help=root_help)
    g.add_argument("--width", action="append", choices=list(kd.WIDTHS))
    kcli.add_report_pair_args(g, "decision-report", "campaign")
    g.set_defaults(func=cmd_report)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
