"""Issue #181: make_delta_table.py keeps raw availability, grades only mapped keys."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[3]
PEX = REPO / "sim/comparator-pex"
sys.dont_write_bytecode = True
sys.path.insert(0, str(PEX))
import make_delta_table as mdt  # noqa: E402

ENVELOPE = REPO / "layout/comparator/pex_report.json"
TT, SS = "tt/1.200V/27C", "ss/1.080V/125C"


def row(spec, corner, s, x, status="pass"):
    return {"spec_row": spec, "corner_id": corner, "schematic_value": s,
            "extracted_value": x, "delta_pct": None, "status": status}


def states(ch, pts, first=0.0, end=1.0, bench="regeneration", var="pvt"):
    """Decision-state rows for channel ch (a/c) at the given (proc, volts, temp) points."""
    return [r for p, v, t in pts for r in (row(f"{bench}.{var}.d{ch}_first", f"{p}/{v}V/{t}C", 0.0, first),
                                           row(f"{bench}.{var}.d{ch}_end", f"{p}/{v}V/{t}C", 1.0, end))]


def grid_pts():
    return [(p, v, t) for p in sorted(mdt.GRID[0]) for v in ("1.08", "1.2", "1.32") for t in (-40, 27, 125)]


def td_rows(key="td_a", ex=1e-9, pts=None):
    return [row(f"regeneration.pvt.{key}", f"{p}/{v}V/{t}C", 7e-10, ex) for p, v, t in (pts or grid_pts())]


def by(out):
    return {(r["spec_row"], r["corner_id"]): r for r in out["rows"]}


class CommittedEnvelope(unittest.TestCase):
    def test_nominal(self):
        env = mdt.load(ENVELOPE)
        out, md = mdt.render(env, ENVELOPE)
        rows = by(out)
        dc = rows["regeneration.nominal.dc_first", TT]
        self.assertEqual(dc["delta_pct"], 30126069.28)  # raw kept
        self.assertEqual(dc["status"], "pass")
        i = dc["interpretation"]
        self.assertEqual((i["schematic_state"], i["extracted_state"], i["state_change"]), ("low", "high", True))
        self.assertIn("WRONG STATE", i["verdict"])
        self.assertNotIn("30126069", md)
        self.assertEqual(rows["regeneration.nominal.td_a", TT]["interpretation"]["verdict"], "EXCEEDS")
        self.assertIn("NOT MET", out["delay_compliance_extracted"]["regeneration.td_a"])
        td_c = rows["regeneration.nominal.td_c", TT]
        self.assertEqual((td_c["status"], td_c["extracted_value"]), ("error", None))
        self.assertEqual(td_c["interpretation"]["verdict"], "missing: no verdict")
        self.assertIsNone(rows["regeneration.nominal.td_b", TT]["interpretation"]["kind"])
        self.assertEqual(out["corners"], [TT])
        self.assertIn("1 corner(s); no Monte Carlo, no seeds; no sigma", out["statistical_basis"])
        self.assertEqual(len(out["rows"]), len(env["delta"]))


class Mapping(unittest.TestCase):
    def test_mapped_keys_match_staged_requests(self):
        cards = {("regeneration", "td_a"): "targ v(dan)", ("regeneration", "td_c"): "targ v(dcn)"}
        cards |= {k: ("at=18n" if v == "low" else "at=55n") for k, v in mdt.LOGIC.items()}
        for bench, key in [*mdt.DELAY, *mdt.LOGIC]:
            for var in ("nominal", "pvt"):
                req = json.loads((PEX / f"requests/{bench}.{var}.json").read_text())
                spice = {m["name"]: m["spice"] for m in req["measurements"]}[key]
                self.assertIn(cards[bench, key], spice)
                self.assertIn(f"v(d{key[1]}n)" if key[0] == "d" else "v(clkn)", spice)
        tb = (PEX / "dut/tb_regeneration.sp").read_text()
        for p in ("dv_big=50m", "dv_tiny=0.1m", "Bdan  dan  0 v = 'v(douta)/v(vdda)'"):
            self.assertIn(p, tb)


class Synthetic(unittest.TestCase):
    def render(self, rows):
        return mdt.render({"status": "error", "delta": rows}, "fixture")

    def test_multi_corner_logic_timing_missing_unknown(self):
        out, md = self.render([
            row("regeneration.pvt.td_a", TT, 7e-10, 1.4e-9),
            row("regeneration.pvt.td_a", SS, 8e-10, 1.6e-9),
            row("regeneration.pvt.td_a", "tt/1.500V/27C", 7e-10, 9e-9),
            row("regeneration.pvt.td_c", TT, 1e-9, None, "error"),
            row("regeneration.pvt.td_c", SS, None, None, "error"),
            row("regeneration.pvt.dc_first", SS, 0.99, 1e-6),
            row("regeneration.pvt.db_first", SS, 0.0, 0.5),
            row("kickback.pvt.da_end", SS, 1.0, 0.0),
            row("regeneration.pvt.offset_sigma", TT, 1e-3, 2e-3),
            row("other.pvt.td_a", TT, 1e-9, 9e-9),
        ])
        r = by(out)
        v = lambda k, c: r[k, c]["interpretation"]["verdict"]  # noqa: E731
        self.assertEqual(v("regeneration.pvt.td_a", TT), "within")
        self.assertEqual(v("regeneration.pvt.td_a", SS), "EXCEEDS")
        self.assertIn("outside", v("regeneration.pvt.td_a", "tt/1.500V/27C"))
        self.assertEqual(v("regeneration.pvt.td_c", SS), "missing: no verdict")
        self.assertEqual(r["regeneration.pvt.td_c", SS]["availability"], "neither leg measured")
        self.assertEqual(r["regeneration.pvt.td_c", TT]["availability"], "extracted missing")
        self.assertEqual(v("regeneration.pvt.dc_first", SS), "correct (expected low)")
        self.assertEqual(v("regeneration.pvt.db_first", SS), "indeterminate (expected low)")
        self.assertEqual(v("kickback.pvt.da_end", SS), "WRONG STATE (expected high)")
        for k in ("regeneration.pvt.offset_sigma", "other.pvt.td_a"):
            self.assertEqual(v(k, TT), "ungraded (no mapped criterion)")
        s = out["delay_compliance_extracted"]
        self.assertTrue(s["regeneration.td_a"].startswith("NOT MET: extracted exceeds at 1"))
        self.assertTrue(s["regeneration.td_c"].startswith("not established: 0/45"))
        self.assertEqual((len(out["corners"]), out["pvt_grid_points"]), (3, 2))
        self.assertIn("3 corner(s)", out["statistical_basis"])
        self.assertNotIn("sigma", md.replace("no sigma", "").replace("offset_sigma", ""))

    def test_full_grid_met_only_when_complete(self):
        grid = [f"{p}/{v:.3f}V/{t}C" for p in mdt.GRID[0] for v in (1.08, 1.2, 1.32) for t in (-40, 27, 125)]
        rows = [row("regeneration.pvt.td_a", c, 7e-10, 1e-9) for c in grid] + states("a", [
            (p, f"{v:.3f}", t) for p in mdt.GRID[0] for v in (1.08, 1.2, 1.32) for t in (-40, 27, 125)])
        self.assertTrue(self.render(rows)[0]["delay_compliance_extracted"]["regeneration.td_a"]
                        .startswith("met at every"))
        rows[0]["extracted_value"] = None
        self.assertTrue(self.render(rows)[0]["delay_compliance_extracted"]["regeneration.td_a"]
                        .startswith("not established: 44/45"))

    def grid(self):
        return [(p, v, t) for p in sorted(mdt.GRID[0]) for v in ("1.08", "1.2", "1.32") for t in (-40, 27, 125)]

    def test_45_spellings_of_one_point_rejected(self):
        rows = [row("regeneration.pvt.td_a", "tt/1.2" + "0" * n + "V/27C", 7e-10, 1e-9) for n in range(45)]
        with self.assertRaisesRegex(ValueError, "repeats the physical point"):
            self.render(rows)
        # the same spellings on an unmapped key are not graded, and count as one physical point
        out, _ = self.render([row("regeneration.pvt.offset_sigma", c["corner_id"], 1, 1) for c in rows])
        self.assertEqual(out["pvt_grid_points"], 1)
        self.assertIn("at 1 corner(s)", out["statistical_basis"])

    def test_distinct_spellings_cover_full_grid(self):
        # every point written with a different decimal spelling still counts once each
        rows = [row("regeneration.pvt.td_a", f"{p}/{v}{'0' * (i % 4)}V/{t}C", 7e-10, 1e-9)
                for i, (p, v, t) in enumerate(self.grid())] + states("a", self.grid())
        out, _ = self.render(rows)
        self.assertTrue(out["delay_compliance_extracted"]["regeneration.td_a"].startswith("met at every"))
        self.assertEqual(out["pvt_grid_points"], 45)

    def test_missing_point_not_full_grid(self):
        rows = [row("regeneration.pvt.td_a", f"{p}/{v}V/{t}C", 7e-10, 1e-9) for p, v, t in self.grid()]
        out, _ = self.render(rows[1:] + [row("regeneration.pvt.td_a", "tt/1.5V/27C", 7e-10, 1e-9)])
        self.assertTrue(out["delay_compliance_extracted"]["regeneration.td_a"].startswith("not established: 44/45"))
        self.assertEqual(out["pvt_grid_points"], 44)

    def test_nominal_pvt_alias_rejected(self):
        for ex in (1e-9, 9e-9):  # contradictory or identical evidence: both ambiguous
            with self.subTest(ex=ex), self.assertRaisesRegex(ValueError, "repeats the physical point"):
                self.render([row("regeneration.nominal.td_a", "tt/1.200V/27C", 7e-10, 1e-9),
                             row("regeneration.pvt.td_a", "tt/1.2V/27C", 7e-10, ex)])
        self.render([row("regeneration.nominal.td_a", TT, 7e-10, 1e-9),  # different measurement: fine
                     row("regeneration.pvt.td_c", "tt/1.2V/27C", 7e-10, 1e-9)])

    def test_negative_delay_invalid(self):
        for corner in (TT, "tt/1.500V/27C"):  # in or out of grid
            with self.subTest(corner=corner), self.assertRaises(ValueError) as cm:
                self.render([row("regeneration.pvt.td_a", "ss/1.080V/125C", 7e-10, 1e-9),
                             row("regeneration.pvt.td_a", corner, 7e-10, -1e-9)])
            self.assertIn(f"delta[1]: regeneration.pvt.td_a @ {corner}", str(cm.exception))
            self.assertIn("negative", str(cm.exception))
        grid = [row("regeneration.pvt.td_a", f"{p}/{v}V/{t}C", 7e-10, 1e-9) for p, v, t in self.grid()]
        grid[7]["extracted_value"] = -1e-9
        with self.assertRaisesRegex(ValueError, "delta\\[7\\].*negative"):
            self.render(grid)

    def test_zero_delay_graded_against_upper_bound_only(self):
        out, _ = self.render([row("regeneration.pvt.td_a", TT, 7e-10, 0.0)])
        self.assertEqual(by(out)["regeneration.pvt.td_a", TT]["interpretation"]["verdict"], "within")

    def test_cli_negative_delay_exit_2(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "env.json").write_text(json.dumps({"delta": [row("regeneration.pvt.td_a", TT, 1e-9, -1e-9)]}))
            res = subprocess.run([sys.executable, "-B", str(PEX / "make_delta_table.py"), str(d / "env.json"),
                                  str(d / "out")], capture_output=True, text=True, timeout=60)
            self.assertEqual(res.returncode, 2)
            self.assertIn(f"regeneration.pvt.td_a @ {TT}", res.stderr)
            self.assertEqual(sorted(p.name for p in d.iterdir()), ["env.json"])

    def test_malformed_rejected(self):
        good = row("regeneration.pvt.td_a", TT, 1e-9, 1e-9)
        bad = [{}, {"delta": []}, {"delta": "x"}, {"delta": [{"spec_row": "a.b"}]},
               {"delta": [good, dict(good)]}, {"delta": [dict(good, spec_row="td_a")]},
               {"delta": [dict(good, corner_id=None)]}]
        for k in ("schematic_value", "extracted_value", "delta_pct"):
            bad += [{"delta": [dict(good, **{k: x})]} for x in ("1", True, float("nan"), float("inf"))]
        for env in bad:
            with self.subTest(env=env), self.assertRaises(ValueError):
                mdt.render(env, "fixture")


class DerivedExtract(unittest.TestCase):
    """Issue #445: `rows[]` is the repo's derived-extract input shape; render() output is not.

    `klt pex` writes delta[] for single-request and batch runs alike, so `rows[]` is the
    repo's own derived-extract convention (the shape make_mc_rollup.py reads, committed
    when the envelope JSON is too large) and render() must read it with its provenance
    mapped, not dropped. render()'s own output also carries rows[] and is refused, as is
    an envelope carrying both container keys.
    """

    CLIENT, COMMIT = "0.8.1.dev887+g2e9ee1aa66cf", "2e9ee1aa66cfc273ca174c3ae0b33d7ca46fb336"
    GRID = REPO / "sim/comparator-pex/reports/batch-extracted-grid.regeneration.20261031.json"

    def render(self, rows, **extra):
        return mdt.render({"rows": rows, "client": self.CLIENT, "klt_git_commit": self.COMMIT, **extra}, "fixture")

    def test_rows_twin_renders_as_delta_twin(self):
        rows = [row("regeneration.pvt.td_a", TT, 7e-10, 1e-9),
                row("regeneration.pvt.dc_first", TT, 0.0, 1.0)]
        a, _ = mdt.render({"status": "error", "provenance": {"klt_version": self.CLIENT},
                           "delta": [dict(r) for r in rows], "passed": 1, "failed": 0, "errored": 1}, "fixture")
        b, _ = self.render([dict(r) for r in rows], passed=1, failed=0, errored=1)
        self.assertEqual(b["klt_version"], self.CLIENT)
        self.assertEqual(b["envelope_status"], "error")
        self.assertEqual(b["klt_git_commit"], self.COMMIT)
        for out in (a, b):
            for k in ("klt_version", "envelope_status", "klt_git_commit"):
                out.pop(k, None)  # klt_git_commit is derived-path only by design
        self.assertEqual(a, b)

    def test_provenance_mapped_from_counts(self):
        for counts, want in (((1, 0, 0), "pass"), ((1, 0, 1), "error"), ((1, 2, 0), "error")):
            with self.subTest(counts=counts):
                out, _ = self.render([row("regeneration.pvt.offset_sigma", TT, 1e-3, 2e-3)],
                                     passed=counts[0], failed=counts[1], errored=counts[2])
                self.assertEqual(out["envelope_status"], want)
                self.assertEqual((out["passed"], out["failed"], out["errored"]), counts)
        out, _ = mdt.render({"rows": [row("regeneration.pvt.offset_sigma", TT, 1e-3, 2e-3)]}, "fixture")
        # nothing recorded by the extract, nothing invented by the table
        self.assertEqual((out["klt_version"], out["envelope_status"], out["klt_git_commit"]), (None, None, None))

    def test_rendered_table_refused(self):
        good = row("regeneration.pvt.td_a", TT, 7e-10, 1e-9)
        for extra in ({"source_envelope": "env.json", "spec_row_prefix": None},
                      {"source_envelope": "env.json"},
                      {"spec_row_prefix": "regeneration"}):
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, "rendered delta table"):
                self.render([good], **extra)

    def test_both_container_keys_refused(self):
        good = row("regeneration.pvt.td_a", TT, 7e-10, 1e-9)
        with self.assertRaisesRegex(ValueError, "both delta\\[\\] and rows\\[\\]"):
            mdt.render({"delta": [good], "rows": [good]}, "fixture")

    def test_empty_or_non_list_rows_same_error_path_as_delta(self):
        for env in ({"rows": []}, {"rows": "x"}, {}):
            with self.subTest(env=env), self.assertRaisesRegex(ValueError, "no delta\\[\\] rows"):
                mdt.render(env, "fixture")

    def test_dotted_rows_with_bench_still_refused_by_prefixed(self):
        with self.assertRaisesRegex(ValueError, "already prefixed by klt"):
            mdt.render({"rows": [row("regeneration.pvt.td_a", TT, 7e-10, 1e-9)],
                        "client": self.CLIENT}, "fixture", bench="regeneration")

    def test_committed_grid_renders(self):
        env = mdt.load(self.GRID)
        out, md = mdt.render(env, str(self.GRID), bench="regeneration")
        self.assertEqual(len(out["rows"]), len(env["rows"]))
        self.assertEqual(len(out["corners"]), env["corner_count"])
        self.assertEqual(out["pvt_grid_points"], 45)
        self.assertEqual(out["klt_version"], env["client"])
        self.assertIsNotNone(out["klt_version"])
        self.assertEqual(out["envelope_status"], "error")
        self.assertEqual(out["klt_git_commit"], env["klt_git_commit"])
        self.assertEqual((out["passed"], out["failed"], out["errored"]),
                         (env["passed"], env["failed"], env["errored"]))
        self.assertEqual(out["spec_row_prefix"], "regeneration")
        self.assertTrue(out["delay_compliance_extracted"]["regeneration.td_a"].startswith("NOT MET"))
        self.assertTrue(out["delay_compliance_extracted"]["regeneration.td_c"].startswith("not established: 0/45"))
        td_c = [r for r in out["rows"] if r["spec_row"] == "regeneration.td_c"]
        self.assertEqual(len(td_c), 45)
        self.assertTrue(all(r["extracted_value"] is None and r["interpretation"]["verdict"] == "missing: no verdict"
                            for r in td_c))
        self.assertNotIn("sigma", md.replace("no sigma", "").replace("offset_sigma", ""))

    def test_cli_grid_with_bench(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            res = subprocess.run([sys.executable, "-B", str(PEX / "make_delta_table.py"), "--bench", "regeneration",
                                  str(self.GRID), str(d / "grid.regeneration")],
                                 capture_output=True, text=True, timeout=120)
            self.assertEqual(res.returncode, 0, res.stderr)
            out = json.loads((d / "grid.regeneration.json").read_text())
            self.assertEqual((len(out["rows"]), out["pvt_grid_points"]), (540, 45))
            self.assertIsNotNone(out["klt_version"])
            self.assertEqual(sorted(p.name for p in d.iterdir()),
                             ["grid.regeneration.json", "grid.regeneration.md"])


class CommittedFullGrid(unittest.TestCase):
    """Issue #61: the 45-corner `klt pex` envelope cited for T1 item 7, and its committed table."""

    ENVELOPE = REPO / "sim/comparator-pex/reports/pex.grid.pvt.20261206.json"
    TABLE = REPO / "sim/comparator-pex/reports/batch-extracted-grid.pvt.20261206.json"
    TD_A = ("NOT MET: extracted exceeds at 43 corner(s); decision states valid at 45/45 graded point(s), "
            "invalid at 0 point(s) (state rows: wrong 0, indeterminate 0, missing 0) "
            "(DR-0002 Row 3 Target: <= 1.5 ns at 50 mV overdrive)")

    def render(self):
        env = mdt.load(self.ENVELOPE)
        return env, mdt.render(env, self.ENVELOPE.relative_to(REPO).as_posix())[0]

    def test_both_benches_at_every_grid_point(self):
        env, out = self.render()
        self.assertEqual((env["status"], env["corner_count"]), ("error", 45))
        self.assertEqual((env["passed"], env["failed"], env["errored"]), (1305, 0, 45))
        self.assertEqual((len(env["delta"]), len(out["rows"]), out["pvt_grid_points"]), (1350, 1350, 45))
        self.assertEqual((out["klt_version"], out["envelope_status"]), ("0.9.2", "error"))
        self.assertIsNone(out["spec_row_prefix"])  # klt prefixed the rows itself: two testbenches
        self.assertNotIn("klt_git_commit", out)  # a klt delta[] envelope, not a derived extract
        self.assertEqual(sorted({r["spec_row"].split(".")[0] for r in out["rows"]}), ["kickback", "regeneration"])
        self.assertEqual(len({r["spec_row"] for r in out["rows"]}), 30)
        for corner in out["corners"]:
            self.assertEqual(sum(r["corner_id"] == corner for r in out["rows"]), 30)
        self.assertTrue(all(r["schematic_value"] is not None for r in out["rows"]))

    def test_row_3_verdicts(self):
        _, out = self.render()
        rows = by(out)
        self.assertEqual(out["delay_compliance_extracted"]["regeneration.td_a"], self.TD_A)
        self.assertTrue(out["delay_compliance_extracted"]["regeneration.td_c"].startswith("not established: 0/45"))
        within = sorted(r["corner_id"] for r in out["rows"]
                        if r["spec_row"] == "regeneration.pvt.td_a" and r["interpretation"]["verdict"] == "within")
        self.assertEqual(within, ["ff/novdd/125C/params:vdd_val=1.08", "ff/novdd/125C/params:vdd_val=1.2"])
        td_c = [r for r in out["rows"] if r["spec_row"] == "regeneration.pvt.td_c"]
        self.assertEqual(len(td_c), 45)
        self.assertTrue(all(r["status"] == "error" and r["extracted_value"] is None
                            and r["interpretation"]["verdict"] == "missing: no verdict" for r in td_c))
        self.assertEqual(out["delay_decision_validity"]["regeneration.td_c"]["counts"],
                         {"wrong": 45, "indeterminate": 0, "missing": 0})
        self.assertEqual(out["delay_decision_validity"]["regeneration.td_a"]["invalid"], [])
        tt = "tt/novdd/27C/params:vdd_val=1.2"
        self.assertEqual(rows["regeneration.pvt.dc_first", tt]["interpretation"]["verdict"],
                         "WRONG STATE (expected low)")
        for key in ("da_first", "db_first"):
            self.assertEqual(rows[f"regeneration.pvt.{key}", tt]["interpretation"]["verdict"],
                             "correct (expected low)")
        self.assertNotIn("sigma", json.dumps(out["delay_compliance_extracted"]))

    def test_nominal_corner_equals_the_single_corner_report(self):
        _, out = self.render()
        rows = by(out)
        tt = "tt/novdd/27C/params:vdd_val=1.2"
        single = mdt.load(ENVELOPE)["delta"]
        self.assertEqual(len(single), 30)
        for r in single:
            g = rows[f"{r['spec_row'].split('.')[0]}.pvt.{r['spec_row'].split('.')[-1]}", tt]
            for f in mdt.FIELDS[2:]:  # values and status; the spec_row differs in its request stem
                self.assertEqual(g[f], r[f], (r["spec_row"], f))

    def test_committed_table_is_this_render(self):
        _, out = self.render()
        self.assertEqual(json.loads(self.TABLE.read_text()), out)


class ParamsSupply(unittest.TestCase):
    """Issue #424: the `corners.params` supply spelling is the same physical point.

    A request that puts the supply on the corners.params axis (no supply_v source)
    makes klt emit `ss/novdd/125C/params:vdd_val=1.08`; `canonical()` must map it
    to the identity the `<V>V` spellings already have, while mc samples, variants,
    options, extra params and a conflicting real supply stay raw and ungraded.
    """

    def render(self, rows):
        return mdt.render({"status": "error", "delta": rows}, "fixture")

    def pc(self, p, v, t):
        return f"{p}/novdd/{t}C/params:vdd_val={v}"

    def test_same_identity_as_v_spelling(self):
        self.assertEqual(mdt.canonical("ss/novdd/125C/params:vdd_val=1.08"),
                         ("ss", Decimal("1.08"), 125))
        self.assertTrue(mdt.in_grid("ss/novdd/125C/params:vdd_val=1.08"))
        self.assertTrue(mdt.in_grid("ff/1.080V/-40C"))  # klt's old %.3f spelling, unchanged

    def test_params_spelled_grid_grades(self):
        pts = grid_pts()
        rows = [row("regeneration.pvt.td_a", self.pc(p, v, t), 7e-10, 1e-9) for p, v, t in pts]
        rows += [r for p, v, t in pts
                 for r in (row("regeneration.pvt.da_first", self.pc(p, v, t), 0.0, 0.0),
                           row("regeneration.pvt.da_end", self.pc(p, v, t), 1.0, 1.0))]
        out, _ = self.render(rows)
        self.assertTrue(out["delay_compliance_extracted"]["regeneration.td_a"].startswith("met at every"))
        self.assertEqual(out["pvt_grid_points"], 45)
        rows[0]["extracted_value"] = None
        out, _ = self.render(rows)
        self.assertTrue(out["delay_compliance_extracted"]["regeneration.td_a"]
                        .startswith("not established: 44/45"))

    def test_mixed_spelling_duplicate_rejected(self):
        with self.assertRaisesRegex(ValueError, "repeats the physical point"):
            self.render([row("regeneration.pvt.td_a", "tt/1.200V/27C", 7e-10, 1e-9),
                         row("regeneration.pvt.td_a", "tt/novdd/27C/params:vdd_val=1.2", 7e-10, 1e-9)])
        # the same point on two different measurements, one per spelling: not ambiguous
        self.render([row("regeneration.pvt.td_a", "tt/1.200V/27C", 7e-10, 1e-9),
                     row("regeneration.pvt.offset_sigma", "tt/novdd/27C/params:vdd_val=1.2", 1e-3, 2e-3)])

    def test_suffixes_and_extra_params_stay_raw(self):
        for c in ("tt/1.200V/27C/mc3",
                  "tt/novdd/27C/@sliced/params:vdd_val=1.2",
                  "tt/novdd/27C/params:vdd_val=1.2/options:x=1",
                  "tt/novdd/27C/params:vdd_val=1.2/mc3",
                  "tt/novdd/27C/params:other=5,vdd_val=1.2",
                  "tt/novdd/27C/params:vdd_val=1.2,other=5",
                  "tt/1.080V/27C/params:vdd_val=1.2"):  # a real supply AND a vdd_val param
            with self.subTest(corner=c):
                self.assertEqual(mdt.canonical(c), ("raw", c))
                self.assertFalse(mdt.in_grid(c))

    def test_out_of_grid_params_voltage_ungraded(self):
        c = "tt/novdd/27C/params:vdd_val=1.5"
        out, _ = self.render([row("regeneration.pvt.td_a", c, 7e-10, 9e-9)])
        self.assertIn("outside", by(out)["regeneration.pvt.td_a", c]["interpretation"]["verdict"])
        self.assertEqual(out["pvt_grid_points"], 0)


class DecisionValidity(unittest.TestCase):
    """Issue #240: in-bound delays only establish compliance with matching valid decision states."""

    def summ(self, rows, key="regeneration.td_a"):
        out, md = mdt.render({"status": "error", "delta": rows}, "fixture")
        return out, out["delay_compliance_extracted"][key], md

    def test_wrong_polarity_complete_grid_not_met(self):
        out, s, _ = self.summ(td_rows() + states("a", grid_pts(), first=1.0, end=0.0))
        self.assertTrue(s.startswith("not established: 45/45 grid points within"), s)
        self.assertNotIn("met at every", s)
        self.assertIn("wrong 90", s)
        self.assertIn("invalid at 45 point(s)", s)
        v = by(out)["regeneration.pvt.td_a", "tt/1.08V/-40C"]["interpretation"]
        self.assertEqual(v["verdict"], "within")  # numeric comparison stays visible
        self.assertTrue(v["decision_validity"].startswith("decision state not valid"))
        self.assertEqual(len(out["delay_decision_validity"]["regeneration.td_a"]["invalid"]), 45)

    def test_correct_states_met_for_a_and_c(self):
        for ch in "ac":
            rows = td_rows(f"td_{ch}") + states(ch, grid_pts())
            _, s, _ = self.summ(rows, f"regeneration.td_{ch}")
            self.assertTrue(s.startswith("met at every PVT grid point"), s)

    def test_td_c_wrong_and_channels_not_mixed(self):
        rows = td_rows("td_c") + states("c", grid_pts(), first=1.0, end=0.0)
        self.assertTrue(self.summ(rows, "regeneration.td_c")[1].startswith("not established"))
        # correct a-channel states do not validate td_c
        rows = td_rows("td_c") + states("a", grid_pts())
        s = self.summ(rows, "regeneration.td_c")[1]
        self.assertTrue(s.startswith("not established") and "missing 90" in s, s)

    def test_missing_and_indeterminate_states(self):
        pts = grid_pts()
        rows = td_rows() + states("a", pts[1:]) + states("a", pts[:1], first=0.5, end=None)
        out, s, _ = self.summ(rows)
        self.assertTrue(s.startswith("not established: 45/45"), s)
        self.assertIn("indeterminate 1", s)
        self.assertIn("missing 1", s)
        inv = out["delay_decision_validity"]["regeneration.td_a"]["invalid"]
        self.assertEqual(inv[0]["corner"], "%s/%s/%d" % (pts[0][0], mdt.canonical("%s/%sV/%dC" % pts[0])[1], pts[0][2]))
        self.assertEqual(len(inv), 1)
        # an absent state row is reported with the measurement name
        rows = td_rows() + states("a", pts)[2:]
        out, s, _ = self.summ(rows)
        self.assertIn("missing 2", s)
        self.assertIn("regeneration.da_first missing (no row)",
                      out["delay_decision_validity"]["regeneration.td_a"]["invalid"][0]["reasons"])

    def test_order_and_spelling_do_not_matter(self):
        pts = grid_pts()
        rows = [row("regeneration.pvt.td_a", f"{p}/{v}{'0' * (i % 3)}V/{t}C", 7e-10, 1e-9)
                for i, (p, v, t) in enumerate(pts)]
        st = states("a", [(p, v + "0" * ((i + 1) % 3), t) for i, (p, v, t) in enumerate(pts)])
        st = [r for r in st if r["spec_row"].endswith("end")] + [r for r in st if r["spec_row"].endswith("first")]
        allr = st[::-1] + rows[::-1]
        self.assertTrue(self.summ(allr)[1].startswith("met at every"))

    def test_canonical_duplicate_state_still_rejected(self):
        rows = td_rows() + states("a", grid_pts()) + states("a", [("tt", "1.200", 27)], var="nominal")
        with self.assertRaisesRegex(ValueError, "repeats the physical point"):
            self.summ(rows)

    def test_kickback_states_do_not_validate(self):
        rows = td_rows() + states("a", grid_pts(), bench="kickback")
        s = self.summ(rows)[1]
        self.assertTrue(s.startswith("not established") and "missing 90" in s, s)

    def test_mixed_fixture(self):
        pts = grid_pts()
        rows = td_rows(pts=pts[:20]) + td_rows(ex=3e-9, pts=pts[20:21]) + td_rows(pts=pts[21:])
        rows += states("a", pts[:10]) + states("a", pts[10:20], first=1.0, end=0.0) + states("a", pts[20:])
        out, s, md = self.summ(rows)
        self.assertTrue(s.startswith("NOT MET: extracted exceeds at 1 corner(s)"), s)
        self.assertIn("decision states valid at 35/45", s)
        r = by(out)
        self.assertEqual(r["regeneration.pvt.td_a", "ss/1.32V/125C"]["interpretation"]["verdict"], "within")
        self.assertEqual(r["regeneration.pvt.td_a", "ss/1.32V/125C"]["extracted_value"], 1e-9)
        self.assertEqual(r["regeneration.pvt.td_a", "ff/1.08V/-40C"]["interpretation"]["verdict"], "within")
        self.assertIn("decision state not valid", md)
        # exceeding point with wrong states still reports the over-limit value
        rows = td_rows(ex=3e-9, pts=pts[:1]) + td_rows(pts=pts[1:]) + states("a", pts, first=1.0, end=0.0)
        out, s, _ = self.summ(rows)
        self.assertTrue(s.startswith("NOT MET"))

    def test_mapping_matches_staged_requests(self):
        for (bench, td), sts in mdt.TIMING_STATES.items():
            self.assertIn((bench, td), mdt.DELAY)
            ch = td[-1]
            self.assertEqual({k[1] for k in sts}, {f"d{ch}_first", f"d{ch}_end"})
            for var in ("nominal", "pvt"):
                req = json.loads((PEX / f"requests/{bench}.{var}.json").read_text())
                spice = {m["name"]: m["spice"] for m in req["measurements"]}
                self.assertIn(f"targ v(d{ch}n)", spice[td])
                for b, k in sts:
                    self.assertIn(f"v(d{ch}n)", spice[k])
                    self.assertEqual(b, bench)
        self.assertEqual(set(mdt.TIMING_STATES), set(mdt.DELAY))


class Cli(unittest.TestCase):
    def run_cli(self, src, stem):
        return subprocess.run([sys.executable, "-B", str(PEX / "make_delta_table.py"), str(src), str(stem)],
                              capture_output=True, text=True, timeout=60)

    def test_non_finite_json_and_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for token in ("NaN", "Infinity", "-Infinity"):
                src = d / "env.json"
                src.write_text('{"delta": [{"spec_row": "regeneration.n.td_a", "corner_id": "%s", '
                               '"schematic_value": %s, "extracted_value": 1e-9, "delta_pct": null, '
                               '"status": "pass"}]}' % (TT, token))
                res = self.run_cli(src, d / "out")
                self.assertEqual(res.returncode, 2, res.stderr)
                self.assertIn("non-finite", res.stderr)
                self.assertNotIn("Traceback", res.stderr)
                self.assertEqual(sorted(p.name for p in d.iterdir()), ["env.json"])
            (d / "old.md").write_text("evidence\n")
            res = self.run_cli(ENVELOPE, d / "old")
            self.assertEqual(res.returncode, 1)
            self.assertIn("refusing to overwrite", res.stderr)
            self.assertFalse((d / "old.json").exists())
            self.assertEqual((d / "old.md").read_text(), "evidence\n")
            self.assertEqual(self.run_cli(ENVELOPE, d / "new").returncode, 0)
            self.assertTrue((d / "new.json").exists() and (d / "new.md").exists())


class Loader(unittest.TestCase):
    """Issue #651: load_hashed reads a document once and digests the buffer it parsed; load is unchanged."""

    def test_one_read_and_the_digest_is_of_the_bytes_parsed(self):
        """The digest follows the buffer read_bytes handed over, not a later look at the disk."""
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "env.json"
            path.write_bytes(b'{"a": 1}\r\n')
            real, reads = Path.read_bytes, []

            def read_bytes(self):
                reads.append(self)
                return real(self) + b"\n"

            with mock.patch.object(Path, "read_bytes", read_bytes):
                doc, digest = mdt.load_hashed(path)
            self.assertEqual(reads, [path])
            self.assertEqual(doc, {"a": 1})
            self.assertEqual(digest, "sha256:" + hashlib.sha256(b'{"a": 1}\r\n\n').hexdigest())
            self.assertEqual(mdt.load(path), doc)

    def test_non_finite_and_malformed_documents_are_refused(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "env.json"
            for text, msg in (('{"a": NaN}', "non-finite JSON constant NaN"), ('{"a": Infinity}', "non-finite JSON"),
                              ('{"a": -Infinity}', "non-finite JSON"), ('{"a": ', "Expecting"),
                              ('{\r"a":\r}', "line 3 column 1")):
                with self.subTest(text=text):
                    path.write_text(text)
                    for load in (mdt.load_hashed, mdt.load):
                        with self.assertRaisesRegex(ValueError, msg):
                            load(path)


class OutStem(unittest.TestCase):
    """Issue #417: the two outputs are `<out_stem>.json` / `.md`, dots and all.

    Path.with_suffix() would read the trailing `.20261114` of a dotted evidence stem
    as a suffix and REPLACE it, writing an undated filename while still reporting
    success -- and the overwrite refusal would then guard the wrong path.
    """

    def test_dotted_stem_keeps_every_segment(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "env.json").write_text(json.dumps({"delta": td_rows()}))
            stem = "batch-extracted-ss125.regeneration.20261114"
            res = subprocess.run([sys.executable, "-B", str(PEX / "make_delta_table.py"),
                                  str(d / "env.json"), str(d / stem)],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(sorted(p.name for p in d.iterdir()),
                             sorted(["env.json", f"{stem}.json", f"{stem}.md"]))

    def test_dotted_stem_overwrite_still_refused(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "env.json").write_text(json.dumps({"delta": td_rows()}))
            stem = "grid.regeneration.20261114"
            (d / f"{stem}.md").write_text("evidence\n")
            res = subprocess.run([sys.executable, "-B", str(PEX / "make_delta_table.py"),
                                  str(d / "env.json"), str(d / stem)],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(res.returncode, 1)
            self.assertIn("refusing to overwrite", res.stderr)
            self.assertEqual((d / f"{stem}.md").read_text(), "evidence\n")
            self.assertFalse((d / f"{stem}.json").exists())


class BenchLabel(unittest.TestCase):
    """Issue #417: --bench supplies the bench a single-testbench `klt pex` run omits.

    klt prefixes delta[] `spec_row` with the request stem only for a MULTI-testbench
    run, so a one-request envelope carries bare measurement names that no LOGIC/DELAY
    key -- all (bench, measurement) -- can map. --bench adds that label and nothing else.
    """

    def bare(self, key="td_a", ex=1e-9, pts=None):
        """td_rows(), but with the bare spec_row a single-testbench run emits."""
        return [row(key, f"{p}/{v}V/{t}C", 7e-10, ex) for p, v, t in (pts or grid_pts())]

    def test_bare_rows_ungradeable_without_bench(self):
        with self.assertRaises(ValueError):
            mdt.render({"delta": self.bare()}, "fixture")

    def test_bench_labels_and_grades_bare_rows(self):
        env = {"delta": self.bare(ex=1e-9)}
        out, _ = mdt.render(env, "fixture", "regeneration.ss125")
        self.assertEqual(out["spec_row_prefix"], "regeneration.ss125")
        self.assertIn("single testbench", out["spec_row_prefix_meaning"])
        labelled = by(out)["regeneration.ss125.td_a", "tt/1.2V/27C"]
        self.assertEqual(labelled["interpretation"]["verdict"], "within")
        self.assertIn("regeneration.td_a", out["delay_compliance_extracted"])

    def test_prefix_changes_no_measurement(self):
        rows = self.bare(ex=1e-9)
        out, _ = mdt.render({"delta": [dict(r) for r in rows]}, "fixture", "regeneration.ss125")
        for src, got in zip(rows, out["rows"]):
            self.assertEqual(got["spec_row"], f"regeneration.ss125.{src['spec_row']}")
            for f in ("corner_id", "schematic_value", "extracted_value", "delta_pct", "status"):
                self.assertEqual(got[f], src[f])

    def test_already_prefixed_envelope_refused(self):
        env = {"delta": td_rows()}  # klt-prefixed rows
        with self.assertRaises(ValueError) as cm:
            mdt.render(env, "fixture", "regeneration.ss125")
        self.assertIn("already prefixed", str(cm.exception))

    def test_no_bench_leaves_output_unlabelled(self):
        out, _ = mdt.render({"delta": td_rows()}, "fixture")
        self.assertIsNone(out["spec_row_prefix"])
        self.assertIsNone(out["spec_row_prefix_meaning"])

    def test_cli_bench_roundtrip_and_bad_name(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "env.json").write_text(json.dumps({"delta": self.bare(ex=1e-9)}))
            cli = [sys.executable, "-B", str(PEX / "make_delta_table.py")]
            res = subprocess.run(cli + ["--bench", "regeneration.ss125", str(d / "env.json"),
                                        str(d / "out")], capture_output=True, text=True, timeout=60)
            self.assertEqual(res.returncode, 0, res.stderr)
            got = json.loads((d / "out.json").read_text())
            self.assertEqual(got["spec_row_prefix"], "regeneration.ss125")
            self.assertTrue(all(r["spec_row"].startswith("regeneration.ss125.") for r in got["rows"]))
            for bad in ("", "a..b", "bad name", "a.", ".a"):
                res = subprocess.run(cli + ["--bench", bad, str(d / "env.json"), str(d / "bad")],
                                     capture_output=True, text=True, timeout=60)
                with self.subTest(bench=bad):
                    self.assertEqual(res.returncode, 2, res.stderr)
                    self.assertNotIn("Traceback", res.stderr)
                    self.assertFalse((d / "bad.json").exists())


if __name__ == "__main__":
    unittest.main()
