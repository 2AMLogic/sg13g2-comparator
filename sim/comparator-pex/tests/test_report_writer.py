"""Issue #628: the PEX evidence generators publish their JSON / Markdown pair through one writer.

    python3 -m unittest discover -s sim/comparator-pex/tests -p 'test_*.py'
"""
import contextlib
import importlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PEX = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(PEX))
import report_writer  # noqa: E402

SOURCE_ARGS = {"make_mc_rollup": (), "make_mc_grid": ("rollup.json",), "make_row45_table": ("envelope.json",),
               "make_row4a_table": ("envelope.json",), "make_row5b_table": ("envelope.json",)}
STEM = "table.grid.20261206"
RESULT = {"b": 1, "a": [1, 2]}
JSON = '{\n "a": [\n  1,\n  2\n ],\n "b": 1\n}\n'


def render(r, name):
    return f"# {name}\n\nb is {r['b']}\n"


def argv_of(name, stem, check):
    """One generator's command line without the program name: the source it reads, then the output stem."""
    source = SOURCE_ARGS[name]
    return ["--check", *source, str(stem)] if check else [*source, str(stem)]


class WritePair(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.stem = self.d / STEM
        self.jp, self.mp = self.d / f"{STEM}.json", self.d / f"{STEM}.md"

    def write_pair(self, check):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = report_writer.write_pair(RESULT, render, self.stem, check)
        return rc, out.getvalue(), err.getvalue()

    def tree(self):
        return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.d.iterdir()}

    def remove_pair(self):
        for p in (self.jp, self.mp):
            p.unlink(missing_ok=True)

    def assert_stale_and_untouched(self):
        before = self.tree()
        self.assertEqual(self.write_pair(check=True), (1, "STALE\n", ""))
        self.assertEqual(self.tree(), before)

    def assert_refused_and_untouched(self):
        before = self.tree()
        self.assertEqual(self.write_pair(check=False), (2, "", f"refusing to overwrite {self.jp} {self.mp}\n"))
        self.assertEqual(self.tree(), before)

    def test_writes_a_new_pair_under_the_full_dated_stem(self):
        self.assertEqual(self.write_pair(check=False), (0, "", ""))
        self.assertEqual(sorted(p.name for p in self.d.iterdir()), [f"{STEM}.json", f"{STEM}.md"])
        self.assertEqual(self.jp.read_text(), JSON)
        self.assertEqual(self.mp.read_text(), "# table.grid.20261206\n\nb is 1\n")

    def test_check_of_a_fresh_pair_reads_and_writes_nothing(self):
        self.write_pair(check=False)
        before = self.tree()
        self.assertEqual(self.write_pair(check=True), (0, "fresh\n", ""))
        self.assertEqual(self.tree(), before)

    def test_check_of_a_missing_or_edited_member_is_stale_and_writes_nothing(self):
        with self.subTest(state="no file"):
            self.assert_stale_and_untouched()
            self.assertEqual(list(self.d.iterdir()), [])
        for member in (self.jp, self.mp):
            self.remove_pair()
            self.write_pair(check=False)
            member.write_text("edited\n")
            with self.subTest(member=member.name, state="edited"):
                self.assert_stale_and_untouched()
            member.unlink()
            with self.subTest(member=member.name, state="missing"):
                self.assert_stale_and_untouched()

    def test_refuses_when_either_member_exists_and_writes_nothing(self):
        self.write_pair(check=False)
        with self.subTest(existing="both members, an identical rerun"):
            self.assert_refused_and_untouched()
        for existing in (self.jp, self.mp):
            self.remove_pair()
            existing.write_text("evidence\n")
            with self.subTest(existing=existing.name):
                self.assert_refused_and_untouched()
                self.assertEqual([p.name for p in self.d.iterdir()], [existing.name])


class Generators(unittest.TestCase):
    """Each command keeps its argument parsing, input-error handling and grading and hands the rest to the writer."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.stem = Path(tmp.name) / STEM

    def main(self, name, argv, written=0, **build):
        """One generator's `main(argv)` with `build` replaced by a mock (configured by `build`) and the writer by a spy
        that returns `written`: (module, exit status, build mock, writer spy, stderr)."""
        gen = importlib.import_module(name)
        err = io.StringIO()
        with mock.patch.object(gen, "build", **build) as built, \
                mock.patch.object(gen, "write_pair", return_value=written) as spy, \
                contextlib.redirect_stderr(err):
            rc = gen.main(argv)
        return gen, rc, built, spy, err.getvalue()

    def test_each_generator_hands_its_result_renderer_stem_and_flag_to_the_one_writer(self):
        for name in SOURCE_ARGS:
            for check in (False, True):
                with self.subTest(generator=name, check=check):
                    gen, rc, built, spy, _ = self.main(name, argv_of(name, self.stem, check), return_value=RESULT)
                    self.assertIs(gen.write_pair, report_writer.write_pair)
                    self.assertEqual(rc, 0)
                    self.assertEqual(built.call_args_list, [mock.call(*(Path(s) for s in SOURCE_ARGS[name]))])
                    self.assertEqual(spy.call_args_list, [mock.call(RESULT, gen.render_md, self.stem, check)])

    def test_the_writer_decides_the_exit_status(self):
        for name in SOURCE_ARGS:
            for check in (False, True):
                for status in (0, 1, 2):
                    with self.subTest(generator=name, check=check, status=status):
                        gen, rc, _, spy, _ = self.main(name, argv_of(name, self.stem, check), written=status,
                                                       return_value=RESULT)
                        self.assertEqual(rc, status)
                        self.assertEqual(spy.call_args, mock.call(RESULT, gen.render_md, self.stem, check))

    def test_bad_arguments_print_the_usage_and_never_build_or_write(self):
        for name in SOURCE_ARGS:
            with self.subTest(generator=name):
                gen = importlib.import_module(name)
                args = argv_of(name, self.stem, False)
                for argv in (args[1:], [*args, "extra"], ["--check", *args[1:]], ["--check", *args, "extra"]):
                    _, rc, built, spy, err = self.main(name, argv)
                    self.assertEqual((rc, err), (2, gen.__doc__ + "\n"), argv)
                    built.assert_not_called()
                    spy.assert_not_called()

    def test_an_input_error_is_reported_before_the_writer(self):
        for name in ("make_row45_table", "make_row4a_table", "make_row5b_table"):
            with self.subTest(generator=name):
                for error in (OSError("missing envelope"), ValueError("envelope has no delta[] rows")):
                    _, rc, _, spy, err = self.main(name, argv_of(name, self.stem, False), side_effect=error)
                    self.assertEqual((rc, err), (2, f"error: envelope.json: {type(error).__name__}: {error}\n"))
                    spy.assert_not_called()


if __name__ == "__main__":
    unittest.main()
