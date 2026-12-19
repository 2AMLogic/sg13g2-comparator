"""Issue #625: ``cli.add_submit_args`` is the one definition of the ``args``
attributes ``_submit`` / ``_submit_with_retry`` read on a campaign driver's
submit subcommand (``retry_refused``, ``retry_wait``, ``force``), so a new
subcommand cannot forget one and fail with ``AttributeError`` mid-campaign.

Every driver keeps the flags it accepted before the consolidation (recorded
invocations cite them): ``--retry-refused`` / ``--retry-wait`` with the same
defaults, the hidden ``--force`` scratch override only where it existed, and
``--force`` still rejected where a driver pins ``force`` off (the memory
campaign, issue #601)."""

from __future__ import annotations

import argparse
import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

from kltsim import cli
from kltsim import cmband, cmdecision as cd, clocksupply as cs
from kltsim import kickback_cmband as kb, kickback_init_probe as kip
from kltsim.benches import OFFSET_MC

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import run_clock_supply_sensitivity as rcs  # noqa: E402
import run_decision_cm_band as rcd  # noqa: E402
import run_kickback_cm_band as rkb  # noqa: E402
import run_memory as rm  # noqa: E402
import run_offset_cm_band as rcb  # noqa: E402

SERIES = "series-x"
CD, CS, CB = cd.CONDITIONS[0].name, cs.CONDITIONS[0].name, cmband.CONDITIONS[0].name
KB = kb.CONDITIONS[0].name
PROCESS = next(iter(OFFSET_MC.process_sections))

#: (driver, one valid submit-subcommand argv, accepts the hidden ``--force``,
#: ``--retry-refused`` default) -- the reachability each driver had before #625.
SUBMIT_SUBCOMMANDS = (
    (rcd, ["run", "--series", SERIES, "--condition", CD], True, 0),
    (rcs, ["run", "--series", SERIES, "--condition", CS], True, 0),
    (rcb, ["run", "--series", SERIES, "--condition", CB], True, 0),
    (rcb, ["control", "--series", SERIES, "--condition", CB], True, 0),
    (rcb, ["repeat", "--series", SERIES, "--condition", CB, "--process", PROCESS], True, 0),
    (rcb, ["supplement-run", "--series", SERIES], True, 0),
    (rkb, ["run", "--series", SERIES, "--condition", KB], False, 0),
    (rkb, ["probe-run", "--series", SERIES, "--condition", KB,
           "--arm", kb.ALL_PROBE_ARMS[0]], False, 0),
    (rkb, ["sf-run", "--series", SERIES, "--arm", kip.ARMS[0]], False, 0),
    (rm, ["auto", "--series", SERIES], False, 3),
    (rm, ["round", "--series", SERIES, "--arm", "nominal", "--round", "1"], False, 3),
    (rm, ["repeat", "--series", SERIES], False, 3),
)


class _Parsed(BaseException):
    """Carries the parsed namespace out of ``main()`` before any command runs."""

    def __init__(self, namespace):
        super().__init__()
        self.namespace = namespace


def parse_through(driver, argv):
    """Run ``driver.main(argv)`` up to (and not past) ``parse_args``."""
    real = argparse.ArgumentParser.parse_args

    def spy(parser, args=None, namespace=None):
        raise _Parsed(real(parser, args, namespace))

    with mock.patch.object(argparse.ArgumentParser, "parse_args", spy), \
            contextlib.redirect_stderr(io.StringIO()):
        try:
            driver.main(argv)
        except _Parsed as caught:
            return caught.namespace
    raise AssertionError("main() never reached parse_args")


class SubmitArgsHelperTests(unittest.TestCase):
    def parser(self, **kw):
        parser = argparse.ArgumentParser(prog="driver run")
        cli.add_submit_args(parser, **kw)
        return parser

    def test_force_is_pinned_off_by_default(self):
        args = self.parser().parse_args([])
        self.assertEqual((args.retry_refused, args.retry_wait), (0, 120))
        self.assertIs(args.force, False)

    def test_retry_refused_default_is_per_caller(self):
        args = self.parser(retry_refused=3).parse_args([])
        self.assertEqual((args.retry_refused, args.retry_wait), (3, 120))

    def test_pinned_force_is_rejected_on_the_cli(self):
        with self.assertRaises(SystemExit) as raised, \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.parser().parse_args(["--force"])
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("--force", err.getvalue())

    def test_force_flag_parses_the_three_attributes(self):
        args = self.parser(force_flag=True).parse_args(
            ["--retry-refused", "2", "--retry-wait", "5", "--force"])
        self.assertEqual((args.retry_refused, args.retry_wait, args.force), (2, 5, True))
        self.assertIs(self.parser(force_flag=True).parse_args([]).force, False)

    def test_force_flag_stays_hidden_from_help(self):
        parser = self.parser(force_flag=True)
        self.assertNotIn("--force", parser.format_help())
        self.assertIn("--retry-refused RETRY_REFUSED", parser.format_help())
        self.assertIn("--retry-wait RETRY_WAIT", parser.format_help())


class DriverSubmitSubcommandTests(unittest.TestCase):
    def test_defaults_reach_every_submit_subcommand(self):
        for driver, argv, _, retry_refused in SUBMIT_SUBCOMMANDS:
            with self.subTest(driver=driver.__name__, sub=argv[0]):
                args = parse_through(driver, argv)
                self.assertEqual(args.retry_refused, retry_refused)
                self.assertEqual(args.retry_wait, 120)
                self.assertIs(args.force, False)

    def test_flags_parse_on_every_submit_subcommand(self):
        for driver, argv, _, _ in SUBMIT_SUBCOMMANDS:
            with self.subTest(driver=driver.__name__, sub=argv[0]):
                args = parse_through(driver, argv + ["--retry-refused", "2", "--retry-wait", "5"])
                self.assertEqual((args.retry_refused, args.retry_wait), (2, 5))

    def test_force_reachability_is_unchanged(self):
        for driver, argv, accepts_force, _ in SUBMIT_SUBCOMMANDS:
            with self.subTest(driver=driver.__name__, sub=argv[0]):
                if accepts_force:
                    self.assertIs(parse_through(driver, argv + ["--force"]).force, True)
                    continue
                with self.assertRaises(SystemExit) as raised:
                    parse_through(driver, argv + ["--force"])
                self.assertEqual(raised.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
