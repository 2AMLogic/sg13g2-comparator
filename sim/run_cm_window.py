#!/usr/bin/env python3
"""Stage inputs and submit a selected part of the #609 common-mode campaign."""

import argparse
import json
from pathlib import Path

from kltsim import (
    artifacts,
    cli,
    cm_window,
    cm_window_report,
    cmdecision,
    edge_offset,
    kickback_cmband,
)
from kltsim.benches import OFFSET_MC
from run_kickback_cm_band import _graded_attempts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("build", "run"):
        p = actions.add_parser(action)
        p.add_argument(
            "--root", type=Path, required=True, help="scratch root for this series"
        )
        p.add_argument(
            "--uv",
            type=int,
            choices=cm_window.LATTICE_UV,
            required=action == "run",
            help="absolute common mode in µV (build default: initial grid)",
        )
        p.add_argument(
            "--intermediate-temps",
            action="store_true",
            help="use the two refinement temperatures",
        )
        if action == "run":
            p.add_argument(
                "--part",
                required=True,
                choices=[
                    cmdecision.TAG,
                    kickback_cmband.TAG,
                    "offset-control",
                    *(f"offset_mc.{s}" for s in OFFSET_MC.process_sections),
                ],
            )
            p.add_argument("--klt", default="klt")
            p.set_defaults(force=False, capacity_wait_s=600)
    report = actions.add_parser(
        "report", help="replay all staged cells and intersect supported spans"
    )
    report.add_argument("--root", type=Path, required=True)
    report.add_argument(
        "--enclosures", type=Path, help="reviewed span bounds, see the campaign plan"
    )
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.action == "report":
        if not root.is_dir():
            parser.exit(1, f"missing staged series: {root}\n")
        try:
            bounds = json.loads(args.enclosures.read_bytes()) if args.enclosures else []
            result = cm_window_report.report(root, bounds)
        except (ValueError, KeyError, OSError, TypeError) as exc:
            parser.exit(1, f"window-report: {exc}\n")
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    stratum = "intermediate" if args.intermediate_temps else "graded"

    def planned(uv):
        out = root / cm_window.condition(uv).name / stratum
        return cm_window.inputs(out, uv, intermediate=args.intermediate_temps)

    if args.action == "build":
        voltages = (args.uv,) if args.uv is not None else cm_window.INITIAL_UV
        return cli.commit_build(
            "window-build",
            lambda: [entry for uv in voltages for entry in planned(uv)],
            evidence="campaign evidence",
        )

    files = planned(args.uv)
    problems = artifacts.check(files)
    if problems:
        parser.exit(1, f"window-run: inputs do not match the plan: {problems[0]}\n")
    out = root / cm_window.condition(args.uv).name / stratum
    request = out / f"{args.part}.request.json"
    try:
        with edge_offset._claim_part(request):
            if (out / f"{args.part}.invocation.json").exists() or _graded_attempts(
                out, args.part
            ):
                parser.exit(
                    1,
                    f"existing graded attempt for {args.part}; inspect before retrying\n",
                )
            return cli._submit(
                request,
                out,
                args.part,
                args,
                backend="batch",
                extra={"issue": 609, "vcm_uv": args.uv, "stratum": stratum},
            )
    except edge_offset.EdgeError as exc:
        parser.exit(1, f"window-run: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
