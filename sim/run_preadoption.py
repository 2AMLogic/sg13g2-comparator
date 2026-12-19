#!/usr/bin/env python3
"""The issue #634 comparison note: the 8 um against the 12 um input pair.

    python3 sim/run_preadoption.py compare --kickback-report PATH --offset-report PATH \
        [--report-dir DIR] [--check]

Derives `sim/klt-corner-verification/campaigns/20261207-issue634-comparison.{json,md}`
from the decision-qualified kickback campaign's `decision-report.json`, the N = 200
offset population's `population-report.json` (committed beside its `klt yield`
report), and the matched 12 um N = 200 reference computed from the committed
`20261010-n200` campaign. The pair is append-only evidence: an identical rerun
writes nothing, a different regeneration is refused (`--report-dir` publishes
into a new, citing namespace) and `--check` is the read-only twin. The note
reports the numbers as measured and makes no ratification claim.

See sim/kltsim/preadoption.py. Run from the repository root.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kltsim import build as build_mod  # noqa: E402
from kltsim import cli as kcli  # noqa: E402
from kltsim import preadoption  # noqa: E402


def cmd_compare(args) -> int:
    source = build_mod.EXPERIMENT_DIR / "campaigns"
    try:
        result = preadoption.note(args.kickback_report, args.offset_report)
    except (preadoption.ComparisonError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"compare: {exc}", file=sys.stderr)
        return 2
    md = preadoption.render_markdown(result, args.report_dir)
    rc = kcli.publish_report_pair("compare", args, source, preadoption.NOTE_STEM, result, md,
                                  "campaign")
    if rc or args.check:
        return rc
    print(md)
    return 0 if not result["kickback"]["problems"] else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("compare", help="derive the issue #634 comparison note")
    c.add_argument("--kickback-report", required=True, type=Path,
                   help="decision-report.json of the decision-qualified kickback campaign")
    c.add_argument("--offset-report", required=True, type=Path,
                   help="population-report.json of the N = 200 offset campaign")
    kcli.add_report_pair_args(c, preadoption.NOTE_STEM, "campaign")
    c.set_defaults(func=cmd_compare)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
