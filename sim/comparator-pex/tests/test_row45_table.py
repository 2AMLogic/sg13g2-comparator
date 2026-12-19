"""Issue #61: make_row45_table.py rebuilds DR-0002 Rows 4 and 5 from the node rows of a klt pex envelope."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PEX = REPO / "sim/comparator-pex"
sys.dont_write_bytecode = True
sys.path.insert(0, str(PEX))
import make_row45_table as mrt  # noqa: E402

ENVELOPE = PEX / "reports/pex.grid.pvt.20261206.json"
# Latest Row 4 and 5 statement. Nothing earlier is re-checked; `sim/` is append-only.
STEM = PEX / "reports/row45-grid.pvt.20261206"
SS = "ss/novdd/-40C/params:vdd_val=1.08"
FF = "ff/novdd/125C/params:vdd_val=1.32"


def grid():
    return [f"{p}/novdd/{t}C/params:vdd_val={v}" for p in ("tt", "ff", "ss", "fs", "sf")
            for v in ("1.08", "1.2", "1.32") for t in (-40, 27, 125)]


def node_rows(cid, peak_v=0.1, resid_v=1e-5, gates=(1.0, 1.0, 1.0), cm_v=0.0, legs=(0, 1)):
    """The kickback node rows of one corner from the composite quantities (the inverse of the rebuild).
    `legs` is (schematic, extracted): None leaves that leg without a value."""
    nodes = {"ad_pos": peak_v, "ad_neg": -0.03, "ap0": 0.6, "bd0": 0.001, "bd1": 0.001, "cd0": 0.0995,
             "cd1": 0.0995 + resid_v, "bc0": 0.0, "bc1": cm_v, "da_end": gates[0], "db_end": gates[1], "dc_end": gates[2]}
    return [{"spec_row": f"kickback.pvt.{m}", "corner_id": cid,
             "schematic_value": v if legs[0] is not None else None,
             "extracted_value": v if legs[1] is not None else None, "delta_pct": 0.0, "status": "pass"}
            for m, v in nodes.items()]


def regen_rows(cid, i_stat=-2e-5, vsup=None):
    vsup = float(cid.rsplit("=", 1)[1]) if vsup is None else vsup
    return [{"spec_row": f"regeneration.pvt.{m}", "corner_id": cid, "schematic_value": v, "extracted_value": v,
             "delta_pct": 0.0, "status": "pass"} for m, v in (("i_stat", i_stat), ("vsup_v", vsup))]


class Committed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(STEM.with_name(STEM.name + ".json").read_text())
        cls.r4, cls.r5 = cls.d["row4_kickback"], cls.d["row5_supply_power"]

    def test_committed_statement_is_fresh(self):
        r = subprocess.run([sys.executable, "-B", str(PEX / "make_row45_table.py"), "--check", str(ENVELOPE), str(STEM)],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_bounds_are_the_dr0002_rows(self):
        rows = {r["id"]: r for r in json.loads((REPO / "sim/klt-corner-verification/rows.json").read_text())["rows"]}
        self.assertEqual(mrt.RESIDUE, {"target_uv": rows["4b"]["target"]["max"], "stretch_uv": rows["4b"]["stretch"]["max"]})
        self.assertEqual((mrt.CHARGE["target_fc"], mrt.CHARGE["stretch_fc"]),
                         (rows["4a"]["target"]["max"], rows["4a"]["stretch"]["max"]))
        self.assertIsNone(rows["4c"]["target"])
        self.assertEqual(mrt.POWER["stretch_uw"], rows["5b"]["stretch"]["max"])
        self.assertIsNone(rows["5b"]["target"])
        self.assertEqual(self.d["bounds_quoted"], mrt.BOUNDS)

    def test_definitions_are_the_benches(self):
        """C_in is the committed bench's, and the quoted schematic figures are in DR-0002's own text."""
        for sp in (PEX / "dut/tb_kickback.sp", REPO / "sim/comparator-kickback/testbench/tb_kickback.spice"):
            self.assertEqual(re.findall(r"^\.param cin=(\S+)", sp.read_text(), re.M), ["100f"])
        self.assertEqual(mrt.C_IN_F, 100e-15)
        dr = (REPO / "spec/decision-records/0002-target-spec-ratification.md").read_text()
        want, tol = mrt.QUOTED["kick_1k_peak_mv"]
        self.assertIn(f"**+{want[0]} mV**", dr)
        self.assertIn(f"**+{want[1]} mV**", dr)
        self.assertIn("**15.40 µV**", dr)
        self.assertIn("1.70 µV", dr)
        self.assertIn("`dout_1k_end` ≥ 0.99998", dr)
        self.assertIn("up to 1.67 mV", dr)
        self.assertIn("8.8 … **14.3 fC/side**", dr)
        self.assertIn("Static 20.22 µA", dr)
        self.assertIn("20.83 µA", dr)

    def test_residue_met_on_both_legs(self):
        for leg, worst in (("schematic", 15.422), ("extracted", 16.441)):
            s = self.r4[leg]["residue_4b"]
            self.assertEqual((s["points_valid"], s["invalid"]), (45, []))
            self.assertEqual(s["kick_sigdep_uv"]["max"], [SS, worst])
            self.assertTrue(s["target_verdict"].startswith("met at every PVT grid point"), s["target_verdict"])
            self.assertTrue(s["stretch_verdict"].startswith("met at every PVT grid point"), s["stretch_verdict"])
        self.assertEqual(self.r4["extracted"]["residue_4b"]["kick_sigdep_uv"]["min"], [FF, 3.184])
        self.assertEqual(self.r4["points_in_grid"], 45)
        self.assertEqual(self.r4["out_of_grid"], [])

    def test_charge_is_not_certified_and_the_peak_is_reported(self):
        for leg, est in (("schematic", (8.7658, 14.3297)), ("extracted", (7.9369, 13.3787))):
            c, p = self.r4[leg]["charge_4a"], self.r4[leg]["peak_excursion_4c"]
            self.assertEqual(mrt.ends(c["estimator_fc"]), est)
            self.assertTrue(c["target_verdict"].startswith("not certified"), c["target_verdict"])
            self.assertIn("straddles the 25 fC Target", c["target_verdict"])
            self.assertTrue(c["stretch_verdict"].startswith("not certified"))
            self.assertTrue(p["status"].startswith("REPORTED"))
            self.assertGreaterEqual(p["dout_1k_end_min"], 0.99998)
        self.assertEqual(mrt.ends(self.r4["schematic"]["peak_excursion_4c"]["kick_1k_peak_mv"]), (87.6581, 143.297))
        self.assertEqual(mrt.ends(self.r4["extracted"]["peak_excursion_4c"]["kick_1k_peak_mv"]), (79.3692, 133.787))
        self.assertEqual(self.r4["schematic"]["charge_4a"]["with_dr0002_bias_range_fc"], [11.4, 41.56])
        for p in self.d["kickback_corners"]:  # every gate, every corner, both legs
            for leg in mrt.LEGS:
                self.assertTrue(all(v >= mrt.GATE_MIN for v in p[leg]["gates_v_over_v"].values()), (p["corner"], leg))
                self.assertAlmostEqual(p[leg]["q_kick_est_fc"], p[leg]["kick_1k_peak_mv"] * 0.1, places=3)

    def test_schematic_leg_is_the_quantity_dr0002_recorded(self):
        v = self.d["schematic_leg_vs_dr0002"]
        self.assertTrue(all(x["within"] for x in v.values()), {k: x for k, x in v.items() if not x["within"]})
        self.assertLessEqual(max(abs(d) for d in v["kick_1k_peak_mv"]["schematic_leg_minus_dr0002"]), 0.05)
        self.assertLessEqual(max(abs(d) for d in v["kick_sigdep_uv"]["schematic_leg_minus_dr0002"]), 0.05)

    def test_row5(self):
        cov = self.r5["coverage_5a"]
        self.assertEqual(cov["kickback_points"], 45)
        for leg in mrt.LEGS:
            s = self.r5[leg]
            self.assertEqual((s["regeneration_points"], s["points_supply_verified"], s["invalid"]), (45, 45, []))
            self.assertTrue(s["power_5b"]["stretch_verdict"].startswith(
                "not established as the designated statistic; the static part alone is"), s["power_5b"]["stretch_verdict"])
            self.assertTrue(s["power_5b"]["stretch_verdict"].endswith("above the 20 uW Stretch at 45 of 45 supply-verified points"))
        self.assertEqual(mrt.ends(self.r5["schematic"]["i_static_ua"]), (20.2177, 20.8335))
        self.assertEqual(mrt.ends(self.r5["extracted"]["static_power_uw"]), (21.8496, 27.2601))

    def test_disclosures_travel_with_the_statement(self):
        env = json.loads(ENVELOPE.read_text())
        self.assertEqual(self.d["layout_content_hash"], env["provenance"]["input"]["content_hash"])
        self.assertEqual(self.d["extracted_netlist_sha256"], env["extraction"]["netlist_sha256"])
        self.assertEqual(self.d["body_bias"], {"status": "biased", "unbiased_device_count": 0})
        self.assertEqual(self.d["model_mismatch"], "count_only")
        self.assertEqual(self.d["extraction_model"]["frequency"], env["extraction"]["model"]["frequency"])


class Rules(unittest.TestCase):
    def env(self, rows):
        return {"delta": rows}

    def test_rebuild_is_the_inverse_of_the_node_rows(self):
        rows = node_rows("tt/novdd/27C/params:vdd_val=1.2", peak_v=0.1433, resid_v=15.4e-6, cm_v=-1.673e-3)
        p = mrt.kickback(mrt.gather(self.env(rows)))[0]
        for leg in mrt.LEGS:
            self.assertAlmostEqual(p[leg]["kick_1k_peak_mv"], 143.3, places=3)
            self.assertAlmostEqual(p[leg]["q_kick_est_fc"], 14.33, places=3)
            self.assertAlmostEqual(p[leg]["kick_sigdep_uv"], 15.4, places=3)
            self.assertAlmostEqual(p[leg]["kick_cm_uv"], -1673.0, places=2)
            self.assertTrue(p[leg]["residue_gates_ok"] and p[leg]["charge_gate_ok"])
        self.assertTrue(p["in_grid"])
        self.assertEqual(p["vdd"], 1.2)

    def test_residue_verdicts(self):
        good = mrt.kickback(mrt.gather(self.env(sum((node_rows(c) for c in grid()), []))))
        r4 = mrt.row4(good)
        for leg in mrt.LEGS:
            self.assertTrue(r4[leg]["residue_4b"]["target_verdict"].startswith("met at every PVT grid point"))
            self.assertTrue(r4[leg]["residue_4b"]["stretch_verdict"].startswith("met at every PVT grid point"))
        bad = [node_rows(c) for c in grid()[:-1]] + [node_rows(grid()[-1], resid_v=150e-6)]
        r4 = mrt.row4(mrt.kickback(mrt.gather(self.env(sum(bad, [])))))
        for leg in mrt.LEGS:
            self.assertTrue(r4[leg]["residue_4b"]["target_verdict"].startswith("NOT MET at 1 of 45 valid points"))
            self.assertTrue(r4[leg]["residue_4b"]["stretch_verdict"].startswith("NOT MET at 1 of 45 valid points"))
        wrong = [node_rows(c, gates=(1.0, 0.5, 1.0)) if c == grid()[3] else node_rows(c) for c in grid()]
        r4 = mrt.row4(mrt.kickback(mrt.gather(self.env(sum(wrong, [])))))
        for leg in mrt.LEGS:
            s = r4[leg]["residue_4b"]
            self.assertEqual(s["points_valid"], 44)
            self.assertEqual(s["invalid"], [{"corner": grid()[3], "why": "decision gate dout_float_small_end below 0.9"}])
            self.assertTrue(s["target_verdict"].startswith("not established: no violation at the 44 valid points of 45"))
            self.assertEqual(r4[leg]["peak_excursion_4c"]["invalid"], [])  # the peak has no decision gate

    def test_a_violation_outranks_a_failed_gate(self):
        rows = sum([node_rows(grid()[0], resid_v=150e-6)] + [node_rows(c, gates=(1.0, 0.5, 1.0)) for c in grid()[1:]], [])
        s = mrt.row4(mrt.kickback(mrt.gather(self.env(rows))))["extracted"]["residue_4b"]
        self.assertEqual(s["points_valid"], 1)
        self.assertTrue(s["target_verdict"].startswith("NOT MET at 1 of 1 valid points"))

    def test_legs_are_graded_apart(self):
        rows = node_rows(grid()[0], legs=(0, None)) + sum([node_rows(c, legs=(None, 1)) for c in grid()[1:]], [])
        pts = mrt.kickback(mrt.gather(self.env(rows)))
        r4 = mrt.row4(pts)
        self.assertTrue(r4["schematic"]["residue_4b"]["target_verdict"].startswith(
            "not established: no violation at the 1 valid points of 45"))
        self.assertTrue(r4["extracted"]["residue_4b"]["target_verdict"].startswith(
            "not established: no violation at the 44 valid points of 45"))
        self.assertEqual(pts[1]["schematic"]["problem"],
                         "no value for ad_pos, ad_neg, bd0, bd1, cd0, cd1, bc0, bc1, da_end, db_end, dc_end")
        self.assertEqual(pts[0]["extracted"]["problem"], pts[1]["schematic"]["problem"])
        none = mrt.row4(mrt.kickback(mrt.gather(self.env(sum([node_rows(c, legs=(0, None)) for c in grid()], [])))))
        self.assertEqual(none["extracted"]["residue_4b"]["target_verdict"], "not established: no valid point")
        self.assertEqual(none["extracted"]["charge_4a"]["target_verdict"],
                         "not certified: no point with a correct decision")
        self.assertIsNone(none["extracted"]["peak_excursion_4c"]["kick_1k_peak_mv"])

    def test_out_of_grid_and_ambiguous_corners(self):
        rows = sum((node_rows(c) for c in grid()), []) + node_rows("tt/novdd/85C/params:vdd_val=1.2", resid_v=9e-3)
        r4 = mrt.row4(mrt.kickback(mrt.gather(self.env(rows))))
        self.assertEqual(r4["out_of_grid"], ["tt/novdd/85C/params:vdd_val=1.2"])
        self.assertTrue(r4["extracted"]["residue_4b"]["target_verdict"].startswith("met at every PVT grid point"))
        dup = sum((node_rows(c) for c in grid()), []) + node_rows("tt/1.200V/27C")
        with self.assertRaisesRegex(ValueError, "repeats the physical point"):
            mrt.kickback(mrt.gather(self.env(dup)))

    def test_bad_rows_are_refused(self):
        r = node_rows("tt/novdd/27C/params:vdd_val=1.2")
        with self.assertRaisesRegex(ValueError, "missing one of"):
            mrt.gather(self.env([{k: v for k, v in r[0].items() if k != "status"}]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            mrt.gather(self.env(r + r[:1]))
        with self.assertRaises(ValueError):
            mrt.load(_write("NaN"))

    def test_row5_rules(self):
        rows = sum((regen_rows(c) for c in grid()), [])
        kick = mrt.kickback(mrt.gather(self.env(sum((node_rows(c) for c in grid()), []))))
        r5, pts = mrt.row5(mrt.gather(self.env(rows)), kick)
        for leg in mrt.LEGS:
            self.assertEqual((r5[leg]["points_supply_verified"], r5[leg]["invalid"]), (45, []))
            self.assertEqual(mrt.ends(r5[leg]["i_static_ua"]), (20.0, 20.0))
            self.assertEqual(mrt.ends(r5[leg]["static_power_uw"]), (21.6, 26.4))
            self.assertTrue(r5[leg]["power_5b"]["stretch_verdict"].endswith(
                "above the 20 uW Stretch at 45 of 45 supply-verified points"))
        rows[3]["extracted_value"] = 1.1  # supply probe disagrees on one corner, extracted leg
        r5, _ = mrt.row5(mrt.gather(self.env(rows)), kick)
        self.assertEqual(r5["schematic"]["points_supply_verified"], 45)
        self.assertEqual(r5["extracted"]["invalid"], [{"corner": grid()[1], "why": "supply probe disagrees with the corner"}])
        self.assertTrue(r5["extracted"]["power_5b"]["stretch_verdict"].endswith("at 44 of 44 supply-verified points"))

    def test_cli_roundtrip_and_refusals(self):
        rows = sum((node_rows(c) for c in grid()), []) + sum((regen_rows(c) for c in grid()), [])
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            env = d / "env.json"
            env.write_text(json.dumps({"delta": rows, "provenance": {"klt_version": "x"}, "status": "pass"}))
            cli = [sys.executable, "-B", str(PEX / "make_row45_table.py")]
            r = subprocess.run(cli + [str(env), str(d / "out.grid.20261206")], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            got = json.loads((d / "out.grid.20261206.json").read_text())
            self.assertTrue(got["row4_kickback"]["extracted"]["residue_4b"]["target_verdict"].startswith("met at every"))
            self.assertIn("# DR-0002 Rows 4 and 5 on the extracted netlist", (d / "out.grid.20261206.md").read_text())
            r = subprocess.run(cli + ["--check", str(env), str(d / "out.grid.20261206")], capture_output=True, text=True, timeout=60)
            self.assertEqual((r.returncode, r.stdout.strip()), (0, "fresh"))
            r = subprocess.run(cli + [str(env), str(d / "out.grid.20261206")], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 2)
            self.assertIn("refusing to overwrite", r.stderr)
            (d / "e.json").write_text('{"delta": [{"spec_row": "kickback.pvt.ad_pos"}]}')
            for bad in ([str(env)], [str(d / "missing.json"), str(d / "x")], [str(d / "e.json"), str(d / "x")]):
                r = subprocess.run(cli + bad, capture_output=True, text=True, timeout=60)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertNotIn("Traceback", r.stderr)


def _write(text):
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    f.write(text)
    f.close()
    return f.name


if __name__ == "__main__":
    unittest.main()
