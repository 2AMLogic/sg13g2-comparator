#!/usr/bin/env python3
"""N = 200 whole-latch offset population on the 8 um input pair (issue #634).

    python3 sim/run_offset_population.py build --campaign ID --root DIR
    python3 sim/run_offset_population.py smoke --campaign ID --root DIR [--klt KLT]
    python3 sim/run_offset_population.py run   --campaign ID --root DIR [--klt KLT]
    python3 sim/run_offset_population.py grade --campaign ID --root DIR
    python3 sim/run_offset_population.py yield --campaign ID --root DIR --yield-campaign ID
        [--klt KLT]

    python3 sim/run_offset_population.py run --campaign ID --root DIR --part TAG --resume-job JOB_ID

The issue #167 offset-only N = 200 workflow with the issue #92 ``XM1.w=8u
XM2.w=8u`` geometry override on the inlined DUT (the committed 12 um pair
narrowed to the draft DR-0033 candidate; `design/comparator.spice` and
`sim/dut.json` untouched), at `dut_vcm` and the 20 uA bias. The campaign is
stored evidence (sim/README.md "Stored evidence"): every byte is staged under
the git-ignored ``--root`` as ``<root>/<campaign>/`` and nothing is written
under the committed campaign tree; `python3 sim/run_store_evidence.py` then
stores the staged directory and commits its manifest and summary.

`smoke` is the N = 4 mismatch-on/off fleet preflight on the campaign's own
body (issue #167's seed check; `klt yield` cites it). `run` submits the five
process parts to the batch fleet in parallel, each with ``--wait-for-capacity``
on the command line, retrying ONLY a fleet-capacity refusal; it refuses to
resubmit a part whose envelope exists (append-only; ``--skip-existing`` is the
explicit resume mode) and ``--resume-job`` recovers one part whose fleet job
was Spot-reclaimed. A failed batch submit is reported, never run locally.
`grade` is the declared-N grader (``--offset-n 200``); `yield` generates the
`klt yield` campaign under sim/klt-yield/campaigns/<yield-campaign>/ and the
per-corner 3sigma upper-bound report beside it (``--check`` is the read-only
twin of both).

See sim/kltsim/offset_population.py and sim/kltsim/staged_run.py.
Run from the repository root.
"""

from __future__ import annotations

import argparse
import shlex
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kltsim import cli as kcli  # noqa: E402
from kltsim import grade as grade_mod  # noqa: E402
from kltsim import offset_population as op  # noqa: E402
from kltsim import yield_reports  # noqa: E402


def _out(args) -> Path:
    return op.staged_campaign(args.root, args.campaign)


def cmd_build(args) -> int:
    out_dir = _out(args)
    return kcli.commit_build("build", lambda: op.plan_inputs(out_dir),
                             evidence="campaign evidence")


def cmd_smoke(args) -> int:
    try:
        return op.run_smoke(_out(args), args)
    except (op.PopulationError, op.staged_run.StagedRunError, OSError) as exc:
        print(f"smoke: {exc}", file=sys.stderr)
        return 1


def cmd_run(args) -> int:
    try:
        return op.run(_out(args), args, parallel=args.parallel,
                      skip_existing=args.skip_existing, resume_job=args.resume_job)
    except (op.PopulationError, op.staged_run.StagedRunError, OSError) as exc:
        print(f"run: {exc}", file=sys.stderr)
        return 1


def cmd_grade(args) -> int:
    out_dir = _out(args)
    try:
        result = op.grade_campaign(out_dir)
    except (op.PopulationError, op.staged_run.StagedRunError, OSError) as exc:
        print(f"grade: {exc}", file=sys.stderr)
        return 2
    rc = kcli.publish_report_pair("grade", args, out_dir, "grading", result,
                                  grade_mod.render_markdown(result), "campaign")
    if rc == 0 and not args.check:
        print(grade_mod.render_summary(result))
    return rc


def cmd_yield(args) -> int:
    """`klt yield` over the staged campaign (its own campaign directory) plus
    the per-corner 3sigma upper-bound report beside it."""
    out_dir = _out(args)
    klt_cmd = shlex.split(args.klt) if args.klt else None
    try:
        yield_dir, rep = op.prepare_report(out_dir, args.yield_campaign, klt_cmd, check=args.check)
    except (op.PopulationError, op.staged_run.StagedRunError, yield_reports.YieldInputError,
            yield_reports.EngineError, OSError, ValueError, KeyError, TypeError, IndexError,
            AttributeError) as exc:
        print(f"yield: {exc}", file=sys.stderr)
        return 1 if args.check else 2
    return kcli.publish_report_pair(
        "yield", args, yield_dir, "population-report", rep,
        op.render_report_md(rep), "campaign", json_kw={"indent": 2, "sort_keys": True})


def main(argv: list[str] | None = None) -> int:
    default_klt = shutil.which("klt") or "klt"
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    root_help = ("git-ignored scratch root (e.g. sim/.work/<name>); the campaign is "
                 "staged as <root>/<campaign>")

    def opts(p):
        p.add_argument("--campaign", required=True)
        p.add_argument("--root", required=True, type=Path, help=root_help)

    b = sub.add_parser("build", help="write the N = 200 offset inputs on the 8 um pair, "
                        "staged for the stored-evidence workflow")
    opts(b)
    b.set_defaults(func=cmd_build)

    s = sub.add_parser("smoke", help="the N = 4 mismatch-on/off fleet preflight on the "
                        "campaign's own body, staged under smoke/")
    opts(s)
    s.add_argument("--klt", default=default_klt)
    s.add_argument("--capacity-wait-s", type=int, default=op.CAPACITY_WAIT_S)
    s.set_defaults(func=cmd_smoke, force=False)

    r = sub.add_parser("run", help="submit the five process parts to the batch fleet, "
                        "in parallel")
    opts(r)
    r.add_argument("--part", action="append", choices=op.part_tags())
    r.add_argument("--skip-existing", action="store_true")
    r.add_argument("--parallel", type=int, default=5,
                   help="parts in flight at once (default 5: one fleet job each)")
    r.add_argument("--klt", default=default_klt)
    r.add_argument("--capacity-wait-s", type=int, default=op.CAPACITY_WAIT_S,
                   help="passed to klt sim as --wait-for-capacity on every submit")
    r.add_argument("--resume-job", default=None, metavar="JOB_ID",
                   help="recover one --part whose fleet job was Spot-reclaimed: keep the "
                        "interrupted envelope, re-run the same request with --resume")
    r.set_defaults(func=cmd_run, force=False)

    g = sub.add_parser("grade", help="declared-N grading of the staged campaign")
    opts(g)
    kcli.add_report_pair_args(g, "grading", "campaign")
    g.set_defaults(func=cmd_grade)

    y = sub.add_parser("yield", help="klt yield report and the per-corner 3sigma "
                       "upper-bound report for the staged campaign")
    opts(y)
    y.add_argument("--yield-campaign", required=True,
                   help="new sim/klt-yield/campaigns/<id> (append-only)")
    y.add_argument("--klt", default=None,
                   help="pinned klt yield engine command (default: the uvx command built "
                        "from manifests/klt-pin.json)")
    kcli.add_report_pair_args(y, "population-report", "campaign")
    y.set_defaults(func=cmd_yield)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
