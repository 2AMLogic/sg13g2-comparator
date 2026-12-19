"""Issue #61: make_mc_grid.py reads DR-0002 Rows 1 and 2 as grid results from committed records."""
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PEX = REPO / "sim/comparator-pex"
sys.dont_write_bytecode = True
sys.path.insert(0, str(PEX))
sys.path.insert(0, str(REPO / "sim"))
import make_mc_grid as mg  # noqa: E402
from kltsim import grade  # noqa: E402

ROLLUP = PEX / "reports/mc-rollup.20261206-b.json"
# Latest grid statement. Nothing earlier is re-checked; `sim/` is append-only.
STEM = PEX / "reports/mc-grid.20261206-b"


def rungs(hp, n, hm=None, hz=None):
    hm = hp if hm is None else hm
    return {"d_plus": {"high": hp, "n": n}, "d_minus": {"high": hm, "n": n},
            "d_zero": {"high": n // 2 if hz is None else hz, "n": n}}


def record(e):
    return json.loads((PEX / "reports" / e["file"]).read_text())


class Committed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(STEM.with_name(STEM.name + ".json").read_text())
        cls.o, cls.n = cls.d["row1_offset"], cls.d["row2_noise"]

    def test_committed_statement_is_fresh(self):
        r = subprocess.run([sys.executable, "-B", str(PEX / "make_mc_grid.py"), "--check", str(ROLLUP), str(STEM)],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_bounds_are_the_dr0002_rows(self):
        rows = {r["id"]: r for r in json.loads((REPO / "sim/klt-corner-verification/rows.json").read_text())["rows"]}
        one, two = rows["1"], rows["2"]
        self.assertEqual(mg.OFFSET["target_mv"], one["target"]["max"])
        self.assertEqual(mg.OFFSET["stretch_mv"], one["stretch"]["max"])
        self.assertEqual(mg.OFFSET["n"], one["evidence"]["expected_n"])
        self.assertEqual(mg.OFFSET["step_mv"], one["evidence"]["quantization_step"])
        self.assertEqual(mg.NOISE["target_mv"], two["target"]["max"])
        self.assertEqual(mg.NOISE["stretch_mv"], two["stretch"]["max"])
        self.assertEqual(mg.NOISE["n"], two["evidence"]["expected_n"])
        self.assertEqual(mg.NOISE["od_x_mv"], two["evidence"]["od_x_mv"])
        self.assertEqual(mg.NOISE["zero_guard"], (two["evidence"]["zero_guard"]["min"], two["evidence"]["zero_guard"]["max"]))
        self.assertEqual(self.d["bounds_quoted"], mg.BOUNDS)

    def test_row1_extracted_target_met_stretch_not(self):
        x, s = self.o["extracted"], self.o["schematic"]
        self.assertEqual((self.o["points_expected"], self.o["points_valid"], self.o["invalid"]), (45, 45, []))
        self.assertTrue(all(e["n_compared"] == 60 for e in self.o["points"]))
        self.assertTrue(x["target_verdict"].startswith("met at every PVT grid point"), x["target_verdict"])
        self.assertEqual(x["three_sigma_mv"]["max"], ["tt/125C/1.08V", 10.9397])
        self.assertEqual(x["points_within_target"], 45)
        self.assertEqual(x["stretch_verdict"], "NOT MET at 45 of 45 valid points (worst 10.940 mV at tt/125C/1.08V; limit 8 mV)")
        self.assertTrue(s["target_verdict"].startswith("met at every PVT grid point"))
        self.assertEqual(s["points_within_stretch"], 2)
        self.assertTrue(s["stretch_verdict"].startswith("NOT MET at 43 of 45"))

    def test_row1_statistic_is_the_graders(self):
        """Every committed value equals grade.three_sigma_dr_basis on the record's own samples."""
        from make_mc_rollup import _vos_pairs
        for e in self.o["points"]:
            d = record(e)
            both = [(s, x) for s, x in _vos_pairs(d).values() if s is not None and x is not None]
            for leg, i in (("schematic", 0), ("extracted", 1)):
                v = [p[i] for p in both]
                want = grade.three_sigma_dr_basis(len(v), grade.finite(_stdev(v)), 3.0)
                with self.subTest(point=e["point"], leg=leg):
                    self.assertAlmostEqual(e[f"three_sigma_{leg}_mv"], round(want, 4), places=4)
                    self.assertLess(e[f"three_sigma_{leg}_mv"], 3 * _stdev(v))  # net of the quantization variance

    def test_row1_shift_negative_at_every_point(self):
        p = self.o["paired_shift_extracted_minus_schematic"]
        self.assertEqual((p["points_negative"], p["points_positive"]), (45, 0))
        self.assertEqual(p["points_beyond_two_standard_errors"], 3)
        self.assertTrue(all(e["paired_shift_mv"] < 0 for e in self.o["points"]))
        self.assertEqual(self.o["clients"], {"released 0.9.2": 45})  # one client at every point since 2026-12-06
        self.assertEqual(self.o["seed_scope"], {"per_corner": 45})
        self.assertEqual(self.o["seeds"], ["20260916"])

    def test_row2_statistic_is_the_graders(self):
        """Every two-rung value equals grade.probit_slope_sigma on the record's distinct counts, and the
        record's own two-rung estimate where no trial repeats."""
        for e in self.n["points"]:
            c = record(e)["counts_distinct"]
            for leg in mg.LEGS:
                plus, minus = c[leg]["d_plus"], c[leg]["d_minus"]
                p_plus, p_minus = plus["high"] / plus["n"], minus["high"] / minus["n"]
                if e[f"two_rung_{leg}_mv"] is None:
                    self.assertTrue(p_plus in (0.0, 1.0) or p_minus in (0.0, 1.0) or p_plus <= p_minus, (e["point"], leg))
                    self.assertTrue(e[f"invalid_tags_{leg}"], (e["point"], leg))
                    continue
                with self.subTest(point=e["point"], leg=leg):
                    self.assertAlmostEqual(e[f"two_rung_{leg}_mv"], grade.probit_slope_sigma(p_plus, p_minus, 1.0), places=4)
                    if e[f"n_distinct_{leg}"] == e["n_compared"]:
                        self.assertAlmostEqual(e[f"two_rung_{leg}_mv"], record(e)["two_rung"][leg]["sigma_mv"], places=3)

    def test_row2_extracted_not_established(self):
        x = self.n["extracted"]
        self.assertTrue(x["target_verdict"].startswith("not established: 12 of 45 points valid"), x["target_verdict"])
        self.assertTrue(x["stretch_verdict"].startswith("not established: 12 of 45"))
        self.assertEqual((x["valid"]["points"], x["lenient"]["points_with_value"]), (12, 30))
        self.assertFalse(x["lenient"]["complete_grid"])
        self.assertTrue(x["lenient"]["above_target"])
        none = [e for e in self.n["points"] if e["two_rung_extracted_mv"] is None]
        self.assertEqual(len(none), 15)
        self.assertTrue(all({"S+", "S-"} & set(e["invalid_tags_extracted"]) for e in none))
        flat = [e for e in self.n["points"] if e["two_rung_extracted_mv"] is not None
                and "S" not in "".join(e["invalid_tags_extracted"]) and e["two_rung_extracted_mv"] > 5]
        self.assertEqual([e["point"] for e in flat], ["ss/-40C/1.20V"])
        self.assertEqual(x["lenient"]["range_mv"]["max"], ["ss/-40C/1.20V", 14.0534])

    def test_row2_schematic_lenient_grid_is_complete_and_above_the_target(self):
        s, x = self.n["schematic"], self.n["extracted"]
        self.assertEqual((s["lenient"]["points_with_value"], s["lenient"]["complete_grid"]), (45, True))
        self.assertTrue(s["lenient"]["above_target"])
        self.assertEqual(s["valid"]["points"], 19)
        self.assertTrue(s["target_verdict"].startswith("not established: 19 of 45"))
        for leg in mg.LEGS:  # the lenient reading and the three-rung fit grade nothing
            for k in ("lenient", "three_rung_fit_not_the_designated_statistic"):
                self.assertFalse([f for f in self.n[leg][k] if "verdict" in f])
        self.assertAlmostEqual(x["three_rung_fit_not_the_designated_statistic"]["mean_mv"], 0.6407, places=4)

    def test_row2_three_rung_means_match_the_rollup(self):
        """The labelled three-rung block is the roll-up's own sigma column; on the extracted side over
        the points whose slope is resolved (the roll-up's 45-point mean also counts 3 unresolved fits)."""
        r = json.loads(ROLLUP.read_text())
        pts = [e for e in r["noise"]["points"] if e["usable"]]
        v = [e["sigma_sch_mv"] for e in pts]
        self.assertAlmostEqual(sum(v) / len(v), self.n["schematic"]["three_rung_fit_not_the_designated_statistic"]["mean_mv"],
                               places=2)
        v = [e["sigma_ext_mv"] for e in pts if e["ext_slope_resolved"]]
        self.assertEqual(len(v), 42)
        self.assertAlmostEqual(sum(v) / len(v), self.n["extracted"]["three_rung_fit_not_the_designated_statistic"]["mean_mv"],
                               places=2)


def _stdev(v):
    m = sum(v) / len(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))


class Rules(unittest.TestCase):
    def test_three_sigma_nets_out_the_staircase(self):
        self.assertAlmostEqual(mg.three_sigma(60, 3.0, 3.0), 3 * math.sqrt(9 * 59 / 60 - 0.75), places=12)
        self.assertEqual(mg.three_sigma(60, 0.2, 3.0), 0.0)  # quantization dominated: reported as 0

    def test_two_rung(self):
        self.assertAlmostEqual(mg.two_rung(rungs(66, 80, hm=20))[0], 1.2429, places=4)
        self.assertEqual(mg.two_rung(rungs(80, 80, hm=20))[1][0], "S+")
        self.assertEqual(mg.two_rung(rungs(66, 80, hm=0))[1][0], "S-")
        self.assertEqual(mg.two_rung(rungs(20, 80, hm=66))[1][0], "O")
        self.assertEqual(mg.two_rung(rungs(20, 80, hm=20))[1][0], "O")
        self.assertEqual(mg.two_rung(rungs(0, 0, hm=0)), (None, ("-", "no trials compared")))

    def test_a_violation_is_not_met_whatever_else_is_missing(self):
        vals = [("a", 1.0), ("b", 2.0)]
        self.assertEqual(mg.bound_verdict(vals, 1.5), "NOT MET at 1 of 2 valid points (worst 2.000 mV at b; limit 1.5 mV)")
        self.assertTrue(mg.bound_verdict(vals, 3.0).startswith("not established: no violation at the 2 valid points of 45"))
        full = [(f"p{i}", 1.0) for i in range(45)]
        self.assertTrue(mg.bound_verdict(full, 1.5).startswith("met at every PVT grid point"))

    def test_grid_mean_is_graded_only_on_a_complete_valid_grid(self):
        self.assertEqual(mg.mean_verdict([("a", 0.5)], 1.0),
                         "not established: 1 of 45 points valid; partial mean 0.500 mV over them, not graded (limit 1 mV)")
        full = [(f"p{i}", 1.2) for i in range(45)]
        self.assertEqual(mg.mean_verdict(full, 1.0), "grid-wide mean 1.200 mV: NOT MET, exceeds 1 mV")
        self.assertEqual(mg.mean_verdict([(p, 0.5) for p, _ in full], 1.0), "grid-wide mean 0.500 mV: within 1 mV")

    @staticmethod
    def _rollup_file(section, index=0):
        return json.loads(ROLLUP.read_text())[section]["points"][index]["file"]

    def test_short_n_is_not_the_ratified_basis(self):
        d = json.loads((ROLLUP.parent / self._rollup_file("offset")).read_text())
        d["n"] = 61  # a record that asked for a draw it does not carry
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "r.json"
            p.write_text(json.dumps(d))
            e = mg.offset_point("p", p)
        self.assertEqual(e["problem"], "sampling basis is not N = 61: 60 samples with a value on both sides")

    def test_noise_point_reasons(self):
        d = json.loads((ROLLUP.parent / self._rollup_file("noise")).read_text())
        d["n_compared"] = 79
        d["errored_extracted_samples"] = [3]
        d["trials"]["schematic"]["distinct"] = 78
        d["counts_distinct"]["extracted"]["d_plus"] = {"high": 79, "n": 79}
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "r.json"
            p.write_text(json.dumps(d))
            e = mg.noise_point("p", p)
        self.assertEqual(e["invalid_tags_schematic"], ["N", "R"])
        self.assertEqual(e["invalid_tags_extracted"], ["N", "S+"])  # a repeat on one side voids that side only        self.assertIsNone(e["two_rung_extracted_mv"])
        self.assertIn("errored: schematic 0, extracted 1", e["invalid_extracted"][0])
        self.assertIn("saturated d_plus: 79 of 79 HIGH", e["invalid_extracted"][-1])


class Cli(unittest.TestCase):
    def test_refuses_overwrite_and_bad_arguments(self):
        r = subprocess.run([sys.executable, "-B", str(PEX / "make_mc_grid.py"), str(ROLLUP), str(STEM)],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 2)
        self.assertIn("refusing to overwrite", r.stderr)
        r = subprocess.run([sys.executable, "-B", str(PEX / "make_mc_grid.py"), str(ROLLUP)],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
