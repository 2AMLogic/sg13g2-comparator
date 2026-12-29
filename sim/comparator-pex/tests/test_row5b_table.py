"""Issue #61: make_row5b_table.py states DR-0002 Row 5b from a klt pex envelope of the klt-port regeneration bench.

The envelope's bytes live in the artifact store (issue #318), so CI cannot re-derive the committed statement from
them. The committed record therefore carries every per-corner value it rests on, and these tests (a) grade that
table again with the tool's own rules, (b) tie it to what is committed beside it (the manifest, the inputs, the
klt-port record, the decision records' text, the cited item-7 envelope) and (c) exercise the rules on synthetic
envelopes. `make_row5b_table.py --check <fetched envelope> <stem>` is the out-of-band freshness check.

The record was minted by `MINTED`, klt 0.9.2: the repo pin from #438 until #654 moved it to 0.10.0 without
re-running it. That build is stated here as the dated fact it is rather than read back from `manifests/klt-pin.json`.

    python3 -m unittest discover -s sim/comparator-pex/tests -p 'test_*.py'
"""
import contextlib
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[3]
PEX = REPO / "sim/comparator-pex"
sys.dont_write_bytecode = True
sys.path.insert(0, str(PEX))
sys.path.insert(0, str(REPO / "sim"))
import make_row5b_table as mqt  # noqa: E402
from kltsim import benches  # noqa: E402
from make_delta_table import canonical  # noqa: E402

# Latest Row 5b statement. Nothing earlier is re-checked; `sim/` is append-only.
RUN = "20261206-issue61-pavg"
STEM = PEX / "reports/row5b-pavg.pvt.20261206"
MANIFEST = REPO / f"manifests/artifacts/comparator-pex-{RUN}.manifest.json"
GRID_NAME = f"sim/comparator-pex/reports/{RUN}/pex.pavg.pvt.20261206.json"
MINTED = {"klt_version": "0.9.2", "klt_commit": "046ba74652fc096bd97071fc3237f7159dd40183"}
PROBE_NAME = f"sim/comparator-pex/reports/{RUN}/pex.pavg.nominal.20261206.json"
SS = "ss/novdd/-40C/params:vdd_val=1.08"  # the least power on both legs
FF = "ff/novdd/125C/params:vdd_val=1.32"  # the worst power on both legs
LEAST_DIFF = "ss/novdd/27C/params:vdd_val=1.08"  # the least extracted-minus-schematic difference
WITHIN = (15.0, 16.0)  # both legs under the Stretch
OVER = (28.0, 30.0)  # both legs over the Stretch
LOW, HIGH = 1e-6, 1.0  # a held output before the flip, a decided one after
LIMITS = {"dout_od50_first": ("max", 0.1), "dout_od1_first": ("max", 0.1), "dout_od01_first": ("max", 0.1),
          "dout_od50_end": ("min", 0.9), "dout_od1_end": ("min", 0.9), "dout_od01_end": ("min", 0.9),
          "td_od50_ns": ("max", 1.5), "td_od01_ns": ("max", 2.0), "tau_ps": ("max", 250.0)}
WRAPPER = {"severity": "error", "code": "ngspice_fatal",
           "message": "Error in netlist line no. 564, new internal line no. 19:"}
TD_C = {"severity": "error", "code": "measurement",
        "message": "measurement 'td_c' produced no value -- ngspice reported: out of interval"}
CHAIN = [WRAPPER, TD_C]  # the demonstrated failed td_c chain of this bench


def grid():
    return [f"{p}/novdd/{t}C/params:vdd_val={v}" for p in ("tt", "ff", "ss", "fs", "sf")
            for t in (-40, 27, 125) for v in ("1.08", "1.2", "1.32")]  # the request's own order


def sha256(path):
    return "sha256:" + hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ends(r):
    return None if r is None else (r["min"][1], r["max"][1])


def rt(x):
    """`x` as the committed JSON holds it: the record's tuples are lists on disk."""
    return json.loads(json.dumps(x))


def values(p, scale=1.0):
    """One leg's measurements of a healthy corner from its `p_avg_uw`; `scale` moves `p_avg` off it."""
    return {"vdd_meas": None, "vdda_meas": None, "temp_meas": None, "td_a": 7e-10, "td_b": 9.6e-10, "td_c": 1.1e-09,
            "dout_od50_first": LOW, "dout_od1_first": LOW, "dout_od01_first": LOW, "dout_od50_end": HIGH,
            "dout_od1_end": HIGH, "dout_od01_end": HIGH, "td_od50_ns": 0.7, "td_od1_ns": 0.96, "td_od01_ns": 1.1,
            "tau_ps": 62.0, "resolve_decades": 15.0, "i_stat": -2e-05, "i_static_ua": 20.0,
            "p_avg": p * 1e-6 * scale, "p_avg_uw": p}


def corner_rows(cid, p=OVER, legs=(True, True), vdd=None, vdda=None, temp=None, klt=None, prefix="", scale=1.0,
                first=LOW, end=HIGH, od01_first=LOW, **overrides):
    """The delta rows of one corner. `p` is `p_avg_uw`, one value for both legs or (schematic, extracted); `legs`
    says whether the schematic and the extracted side carry a value; `scale` leaves a p_avg_uw that disagrees with
    p_avg x 1e6; `first`, `end`
    and `od01_first` set instance A's two decision gates and instance C's first one; `vdd`, `vdda` and `temp` move
    a probe off its corner; any other measurement is overridden by name, per leg as a pair or for both at once;
    `klt` overrides a leg's own klt status, `{(leg, name): status}`."""
    p = (p, p) if not isinstance(p, tuple) else p
    vdd = float(cid.rsplit("=", 1)[1]) if vdd is None else vdd
    vdda = vdd if vdda is None else vdda
    temp = int(re.search(r"/(-?\d+)C/", cid)[1]) if temp is None else temp
    per_leg = []
    for power in p:
        v = values(power, scale)
        v.update(vdd_meas=vdd, vdda_meas=vdda, temp_meas=temp, dout_od50_first=first, dout_od50_end=end,
                 dout_od01_first=od01_first)
        per_leg.append(v)
    for name, override in overrides.items():
        for i in (0, 1):
            per_leg[i][name] = override[i] if isinstance(override, tuple) else override
    out = []
    for name in per_leg[0]:
        how, bound = LIMITS.get(name, (None, None))
        row = {"spec_row": prefix + name, "corner_id": cid, "delta_pct": 0.0}
        for i, leg in enumerate(("schematic", "extracted")):
            x = per_leg[i][name]
            own = "pass" if how is None or x is None or (x <= bound if how == "max" else x >= bound) else "fail"
            row[f"{leg}_value"] = x if legs[i] else None
            row[f"{leg}_status"] = ((klt or {}).get((leg, name)) or own) if legs[i] else "error"
        row["status"] = "error" if not all(legs) else "fail" if row["extracted_status"] == "fail" else "pass"
        out.append(row)
    return out


def grid_rows(p=OVER, at=None, **kw):
    """Every grid corner's rows. `p`, `kw` and `legs` apply to all of them; `at` maps a corner to the
    overrides that replace them there."""
    at = at or {}
    return [r for c in grid() for r in corner_rows(c, **{"p": p, "legs": (True, True), **kw, **at.get(c, {})})]


def envelope(rows, diagnostics=None, **kw):
    """A klt pex envelope of `rows`; `diagnostics` maps (leg, corner) to the diagnostics of that unit."""
    env = {"delta": rows, "status": "error", "unfinished": [], "backend_failure": None, "pin_count_mismatch": None,
           "pin_order_mismatch": None, "flat_dut_mismatch": None, "model_mismatch": {"kind": "count_only"},
           "testbenches": [{"measurement_names": sorted({r["spec_row"].split(".")[-1] for r in rows}),
                            "sides": {leg: {"corners": [{"corner_id": c, "status": "error",
                                                         "diagnostics": (diagnostics or {}).get((leg, c), [])}
                                                        for c in dict.fromkeys(r["corner_id"] for r in rows)]}
                                      for leg in ("schematic", "extracted")}}]}
    env.update(kw)
    return env


def build(env):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "envelope.json"
        path.write_text(json.dumps(env))
        return mqt.build(path)


@contextlib.contextmanager
def counted_reads():
    """Every file read while active is recorded, and a repeat read of a file returns its content with a newline
    appended: the same JSON document, another digest (issue #651)."""
    reads, real = [], {"read_bytes": Path.read_bytes, "read_text": Path.read_text}

    def read(self, how):
        reads.append(self)
        data = real[how](self)
        return data if reads.count(self) == 1 else data + ("\n" if how == "read_text" else b"\n")

    with mock.patch.object(Path, "read_bytes", lambda self: read(self, "read_bytes")), \
            mock.patch.object(Path, "read_text", lambda self: read(self, "read_text")):
        yield reads


def power(rows, **kw):
    return build(envelope(rows, **kw))["row5b_power"]


def legs_of(r):
    return [r[leg] for leg, _, _ in mqt.LEGS]


class Committed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(STEM.with_name(STEM.name + ".json").read_text())
        cls.r5 = cls.d["row5b_power"]

    def test_bounds_and_definitions_are_the_dr0002_row_and_the_bench(self):
        rows = {r["id"]: r for r in json.loads((REPO / "sim/klt-corner-verification/rows.json").read_text())["rows"]}
        row = rows["5b"]
        self.assertIsNone(row["target"])
        self.assertEqual(row["stretch"], {"max": 20.0})
        self.assertEqual(mqt.POWER, {"stretch_uw": 20.0})
        self.assertEqual(self.d["bounds_quoted"], mqt.BOUNDS)
        self.assertIsNone(mqt.BOUNDS["power_target_uw"])
        self.assertEqual((row["evidence"]["measurement"], row["evidence"]["reduction"]), ("p_avg_uw", "per_corner"))
        self.assertEqual(row["evidence"].get("gates"), None)  # the grader gates Row 5b on the probes only
        self.assertIn("30 ... 60 ns", row["condition"])
        self.assertIn("INCLUDING the tail-bias reference branch", row["sub_bound"])
        for key, name, limit, unit, gates in mqt.ROW3:
            self.assertEqual((rows[key]["evidence"]["measurement"], rows[key]["target"]["max"],
                              rows[key]["evidence"]["gates"], rows[key]["unit"]), (name, limit, list(gates), unit))
        bench = benches.REGENERATION
        cards = {m.name: m.spice for m in bench.measurements}
        self.assertEqual(cards["p_avg"], ".meas tran p_avg avg par('-v(vdda)*i(vsupa)') from=30n to=60n")
        self.assertEqual(cards["p_avg_uw"], ".meas tran p_avg_uw param='p_avg*1e6'")
        self.assertEqual(cards["i_static_ua"], ".meas tran i_static_ua param='abs(i_stat)*1e6'")
        self.assertEqual(bench.supply_keys, ("vsup", "vsupa"))
        self.assertEqual(bench.probes, {"supply": ("vdd_meas", "vdda_meas"), "temperature": "temp_meas"})
        self.assertEqual(tuple(mqt.PROBES), ("vdd_meas", "vdda_meas", "temp_meas"))
        for name in mqt.GATE_MEAS:
            self.assertEqual(bench.measurement(name).limits, mqt.gate_limits(name))
            self.assertEqual(bench.measurement(name).role, "gate")
        self.assertEqual(bench.measurement("p_avg_uw").limits, None)  # no Target: klt never grades the power
        body = (PEX / "dut/tb_regeneration_pavg.sp").read_text()
        for line in ("iba  vdda ibna dc {dut_ib}", "Xa   apa ana clk ibna douta doutba vdda 0 comparator_dut",
                     "vsupa vdda 0 dc {vdd_val}"):
            self.assertIn(line, body)

    def test_the_quoted_figures_are_in_the_decision_records(self):
        dr3 = (REPO / mqt.DR0003).read_text()
        self.assertIn("27.90 … 38.78 µW klt", dr3)
        self.assertIn("**no Target-column power bound**", dr3)
        self.assertIn("18.69, 20.58, 23.27, 26.22, 32.41, 38.78, 64.75 µW respectively", dr3)  # the bias sweep
        dr2 = (REPO / mqt.DR0002).read_text()
        self.assertIn("Static 20.22 µA (`ss_-40c_1.32v`) … 20.83 µA (`ff_125c_1.32v`)", dr2)
        self.assertIn("≤ 20 µW average at 33.3 MHz, **including the tail-bias reference branch**", dr2)
        graded = next(r for r in json.loads((REPO / "sim/klt-corner-verification/campaigns/20261009-d73a9ac/grading.json")
                                           .read_text())["rows"] if r["id"] == "5b")  # the klt-port campaign's own grade
        self.assertEqual((graded["measurement"], graded["target_bound"], graded["stretch_bound"]),
                         ("p_avg_uw", "not specified", "<= 20"))
        self.assertEqual((graded["target"]["range"]["min"]["value"], graded["target"]["range"]["min"]["point"]),
                         (27.9043, "ss_-40c_1.08v"))
        self.assertEqual((graded["target"]["range"]["max"]["value"], graded["target"]["range"]["max"]["point"]),
                         (38.7798, "ff_125c_1.32v"))
        self.assertEqual(graded["stretch"]["points_failing"], 45)
        self.assertEqual({k: (v[0], v[2]) for k, v in mqt.QUOTED.items()},
                         {"p_avg_uw_min": (27.90, mqt.DR0003), "p_avg_uw_max": (38.78, mqt.DR0003),
                          "i_static_ua_min": (20.22, mqt.DR0002), "i_static_ua_max": (20.83, mqt.DR0002)})
        for key, (_, _, _, corner) in mqt.QUOTED.items():
            self.assertEqual(mqt.QUOTED[key][3], {"p_avg_uw_min": canonical("ss/1.08V/-40C"),
                                                  "p_avg_uw_max": canonical("ff/1.32V/125C"),
                                                  "i_static_ua_min": canonical("ss/1.32V/-40C"),
                                                  "i_static_ua_max": canonical("ff/1.32V/125C")}[key])

    def test_the_table_grades_again_to_the_committed_statement(self):
        """The per-corner values are the evidence; the tool's rules applied to them give the committed verdicts."""
        pts = self.d["corners"]
        self.assertEqual([p["corner"] for p in pts], grid())
        self.assertEqual(rt(mqt.row5b(pts)), self.r5)
        self.assertEqual(rt(mqt.versus_decision_records(self.r5)), self.d["schematic_leg_vs_decision_records"])
        self.assertEqual(rt(mqt.versus_port(pts, REPO / mqt.PORT_RECORD, self.r5)), self.d["schematic_leg_vs_klt_port_record"])
        self.assertEqual(rt(mqt.row3(pts)), self.d["row3_corroboration"])
        self.assertEqual(rt(mqt.coverage(pts)), self.d["coverage_5a"])
        self.assertEqual(rt(mqt.diagnostics(pts)), self.d["diagnostics"])
        self.assertEqual(mqt.render_md(self.d, STEM.name), STEM.with_name(STEM.name + ".md").read_text())

    def test_every_point_is_valid_and_the_instrument_consistent(self):
        for leg in legs_of(self.r5):
            self.assertEqual((leg["points_valid"], leg["invalid"]), (45, []))
        self.assertEqual((self.r5["points_in_grid"], self.r5["out_of_grid"]), (45, []))
        for p in self.d["corners"]:
            for leg, x in ((leg, p[leg]) for leg, _, _ in mqt.LEGS):
                self.assertEqual(x["missing"], [] if leg == "schematic" else ["tau_ps", "td_od01_ns"], p["corner"])
                self.assertEqual(x["unit_status"], "pass" if leg == "schematic" else "error", p["corner"])
                self.assertTrue(x["instrument_consistent"] and x["supply_verified"] and x["temperature_verified"], p["corner"])
                self.assertTrue(all(x["gates_ok"][g] for g in mqt.POWER_GATES), p["corner"])
                self.assertEqual(x["engine_diagnostics"], [])
                self.assertAlmostEqual(x["p_avg_uw"], x["p_avg_w"] * 1e6, places=6)
                self.assertAlmostEqual(x["static_power_uw"], x["i_static_ua"] * x["vdda_meas"], places=9)
                self.assertAlmostEqual(x["above_static_uw"], x["p_avg_uw"] - x["static_power_uw"], places=9)
                self.assertEqual(x["klt_status"]["p_avg_uw"], "pass")

    def test_the_stretch_is_not_met_on_both_legs(self):
        s, x = self.r5["schematic"], self.r5["extracted"]
        self.assertEqual(s["p_avg_uw"], {"min": [SS, 27.9043], "max": [FF, 38.7798]})
        self.assertEqual(x["p_avg_uw"], {"min": [SS, 29.5625], "max": [FF, 42.4672]})
        for leg, worst in ((s, 38.78), (x, 42.4672)):
            self.assertEqual(leg["stretch_verdict"], f"NOT MET at 45 of 45 valid points (worst {worst:.3f} uW at "
                                                     "ff / 1.32 V / 125 C; limit 20 uW)")
            self.assertEqual(leg["points_over_stretch"], 45)
            self.assertEqual(leg["target_verdict"], "not specified: DR-0002 ratifies no Target-column power bound "
                                                   "(DR-0003, Row 5)")
        self.assertLess(x["p_avg_uw"]["min"][1], s["p_avg_uw"]["max"][1])  # the ranges overlap
        self.assertGreater(x["p_avg_uw"]["min"][1], s["p_avg_uw"]["min"][1])

    def test_extracted_draws_more_and_all_of_it_above_the_static_part(self):
        paired = self.r5["paired"]
        self.assertEqual((paired["points"], paired["corners_with_extracted_higher"]), (45, 45))
        self.assertEqual([paired["p_avg_uw"][k][0] for k in ("min", "max")], [LEAST_DIFF, FF])
        self.assertEqual([round(v, 4) for v in ends(paired["p_avg_uw"])], [1.6527, 3.6874])
        self.assertEqual(ends(paired["p_avg_uw_ratio"]), (1.0579736464375893, 1.0974400744080022))
        self.assertEqual(paired["p_avg_uw_ratio"]["min"][0], "ss/novdd/125C/params:vdd_val=1.08")
        self.assertEqual(paired["p_avg_uw_ratio"]["max"][0], "ff/novdd/27C/params:vdd_val=1.32")
        self.assertLess(paired["static_power_uw"]["min"][1], 0)
        self.assertGreater(paired["static_power_uw"]["max"][1], 0)
        self.assertLess(abs(paired["static_power_uw"]["min"][1]), 0.25)
        self.assertLess(abs(paired["static_power_uw"]["max"][1]), 0.03)
        self.assertGreater(paired["above_static_uw"]["min"][1], 1.6)
        self.assertLess(paired["above_static_uw"]["max"][1], 4.0)
        for leg, static, above in ((self.r5["schematic"], (21.835764, 27.50022), (6.068536, 11.27958)),
                                   (self.r5["extracted"], (21.849588, 27.260112), (7.712912, 15.207088))):
            self.assertEqual([round(v, 6) for v in ends(leg["static_power_uw"])], list(static))
            self.assertEqual([round(v, 6) for v in ends(leg["above_static_uw"])], list(above))
            self.assertAlmostEqual(leg["static_power_uw"]["max"][1] + leg["above_static_uw"]["max"][1],
                                   leg["p_avg_uw"]["max"][1], places=9)
        self.assertEqual(ends(self.r5["schematic"]["i_static_ua"]), (20.2177, 20.8335))
        self.assertEqual(ends(self.r5["extracted"]["i_static_ua"]), (20.2303, 20.6516))
        for p in self.d["corners"]:
            s, x = legs_of(p)
            self.assertGreater(x["p_avg_uw"], s["p_avg_uw"])
            self.assertGreater(x["above_static_uw"], s["above_static_uw"])

    def test_schematic_leg_is_the_instrument_the_decision_records_measured_with(self):
        v = self.d["schematic_leg_vs_decision_records"]
        self.assertEqual(v["sources"], sorted([mqt.DR0002, mqt.DR0003]))
        self.assertEqual({k: (x["quoted"], x["schematic_leg"], x["within"], x["same_corner"]) for k, x in v.items()
                          if isinstance(x, dict)},
                         {"p_avg_uw_min": (27.9, 27.9043, True, True), "p_avg_uw_max": (38.78, 38.7798, True, True),
                          "i_static_ua_min": (20.22, 20.2177, True, True), "i_static_ua_max": (20.83, 20.8335, True, True)})
        w = self.d["schematic_leg_vs_klt_port_record"]
        self.assertEqual((w["values_compared"], w["outside_tolerance"], w["corners_without_a_comparison"]), (90, [], []))
        self.assertEqual(w["largest_relative_deviation"]["value"], 0.0)
        self.assertEqual(w["largest_relative_deviation"]["quantity"], "p_avg_uw")
        self.assertEqual(w["points_over_stretch"], {"klt_port_record": 45, "schematic_leg": 45})
        self.assertEqual(w["source_sha256"], sha256(REPO / mqt.PORT_RECORD))
        self.assertEqual(w["tolerance_relative"], mqt.PORT_TOL)

    def test_row3_corroboration(self):
        r3 = self.d["row3_corroboration"]
        self.assertEqual(ends(r3["3a"]["schematic"]["td_od50_ns"]), (0.596482, 0.850185))
        self.assertTrue(r3["3a"]["schematic"]["target_verdict"].startswith("met at every PVT grid point"))
        self.assertEqual(r3["3a"]["extracted"]["td_od50_ns"], {"min": ["ff/novdd/125C/params:vdd_val=1.08", 1.33771],
                                                              "max": ["ss/novdd/-40C/params:vdd_val=1.32", 2.9943]})
        self.assertTrue(r3["3a"]["extracted"]["target_verdict"].startswith("NOT MET at 43 of 45 valid points"))
        for key, name in (("3b", "tau_ps"), ("3c", "td_od01_ns")):
            self.assertEqual(r3[key]["schematic"]["points_valid"], 45)
            self.assertEqual((r3[key]["extracted"]["points_valid"], r3[key]["extracted"][name]), (0, None))
            self.assertEqual(r3[key]["extracted"]["target_verdict"], "not established: no valid point")
            self.assertEqual(len(r3[key]["extracted"]["invalid"]), 45)
        self.assertTrue(r3["3b"]["extracted"]["invalid"][0]["why"].startswith("no value for tau_ps"))
        self.assertIn("batch-extracted-grid.pvt.20261206.md", r3["note"])

    def test_the_units_diagnostics_and_the_envelope_counts(self):
        dg = self.d["diagnostics"]
        self.assertEqual(dg["points_in_grid"], 45)
        self.assertEqual(dg["schematic"], {"unit_status": {"pass": 45}, "corners_with_an_engine_diagnostic": [],
                                           "corners_with_the_wrapper": 0,
                                           "corners_by_measurement_without_a_value": {}})
        self.assertEqual(dg["extracted"], {
            "unit_status": {"error": 45}, "corners_with_an_engine_diagnostic": [], "corners_with_the_wrapper": 45,
            "corners_by_measurement_without_a_value": {"resolve_decades": 45, "tau_ps": 45, "td_c": 45, "td_od01_ns": 45}})
        c = self.d["envelope_counts"]
        self.assertEqual(c, {"corner_count": 45, "passed": 677, "failed": 88, "errored": 180, "schematic_failed": 0})
        tally = self.d["klt_status_tally"]
        self.assertEqual(sum(v["extracted"].get("fail", 0) for v in tally.values()), c["failed"])
        self.assertEqual(sum(v["schematic"].get("error", 0) + v["extracted"].get("error", 0) for v in tally.values()),
                         c["errored"])
        self.assertEqual(sum(v["schematic"].get("fail", 0) for v in tally.values()), 0)
        self.assertEqual(tally["dout_od01_first"], {"schematic": {"pass": 45}, "extracted": {"fail": 45}})
        self.assertEqual(tally["td_od50_ns"], {"schematic": {"pass": 45}, "extracted": {"pass": 2, "fail": 43}})
        self.assertEqual(tally["p_avg_uw"], {"schematic": {"pass": 45}, "extracted": {"pass": 45}})
        rows = c["passed"] + c["failed"] + c["errored"]
        self.assertEqual((rows, len(tally)), (945, 21))

    def test_the_record_is_pinned_to_the_stored_bytes_and_the_committed_inputs(self):
        entries = {e["name"]: e for e in json.loads(MANIFEST.read_text())["entries"]}
        self.assertEqual(self.d["source_envelope"], Path(GRID_NAME).name)
        self.assertEqual(self.d["source_envelope_sha256"], "sha256:" + entries[GRID_NAME]["sha256"])
        self.assertEqual(entries[GRID_NAME]["size"], 4771109)
        self.assertEqual(entries[PROBE_NAME]["size"], 81150)
        r = self.d["request"]
        self.assertEqual(r["request"], {"path": "sim/comparator-pex/requests/regeneration_pavg.pvt.json", "scope": "repo"})
        self.assertEqual(r["request_sha256"], sha256(PEX / "requests/regeneration_pavg.pvt.json"))
        self.assertEqual(r["netlist_sha256"], sha256(PEX / "dut/tb_regeneration_pavg.sp"))
        self.assertEqual(r["schematic_netlist_sha256"], sha256(PEX / "dut/comparator.schematic.sp"))
        self.assertEqual((self.d["spec_row_prefix"], self.d["envelope_status"]), ("", "error"))
        self.assertEqual(self.d["basis"], "deterministic corner matrix, mismatch off: no Monte Carlo, no seed, no sigma")

    def test_the_extraction_is_the_cited_one_at_the_client_that_minted_it(self):
        cited = json.loads((PEX / "reports/pex.grid.pvt.20261206.json").read_text())
        self.assertEqual((self.d["klt_version"], self.d["klt_git_commit"]), (MINTED["klt_version"], MINTED["klt_commit"]))
        self.assertEqual(self.d["layout_content_hash"], sha256(REPO / "layout/comparator/comparator.gds"))
        self.assertEqual(self.d["layout_content_hash"], cited["provenance"]["input"]["content_hash"])
        self.assertEqual(self.d["extracted_netlist_sha256"], cited["extraction"]["netlist_sha256"])
        self.assertEqual(self.d["extraction_model"], {k: cited["extraction"]["model"][k]
                                                       for k in ("capacitance", "coupling", "resistance", "frequency")})
        self.assertEqual(self.d["body_bias"], {"status": "biased", "unbiased_device_count": 0})
        self.assertEqual(self.d["model_mismatch"], "count_only")
        self.assertEqual(self.d["model_mismatch_counts"], cited["model_mismatch"]["counts"])
        for leg, _, _ in mqt.LEGS:
            lg = self.d["legs"][leg]
            self.assertEqual((lg["runner_klt_version"], lg["runner_compatibility"], lg["request_features"]),
                             ("0.9.0", "match", "supported"))
            self.assertEqual(len(lg["jobs"]), 3)
            for j in lg["jobs"]:
                self.assertEqual((j["instance_type"], j["lifecycle"], j["provider"], j["availability_zone"]),
                                 ("m6i.4xlarge", "spot", "aws-batch-fleet", "us-east-1b"))
            self.assertEqual({j["state"] for j in lg["jobs"]}, {"done"} if leg == "schematic" else {"failed"})
            self.assertEqual({j["exit_code"] for j in lg["jobs"]}, {"0"} if leg == "schematic" else {"4"})

    def test_row5a_coverage_is_complete_on_both_legs(self):
        cov = self.d["coverage_5a"]
        self.assertEqual(cov["points_in_grid"], 45)
        for leg, _, _ in mqt.LEGS:
            self.assertEqual(cov[leg], {"with_a_value": 45, "supply_verified": 45, "temperature_verified": 45})

    def test_the_cli_refuses_a_non_envelope_and_writes_nothing_in_check_mode(self):
        """`--check <fetched envelope> <stem>` is the out-of-band freshness check (it reads `fresh` on the committed
        pair); CI cannot fetch the envelope, so only the refusal path runs here."""
        self.assertEqual(subprocess.run([sys.executable, str(PEX / "make_row5b_table.py")], capture_output=True,
                                        text=True).returncode, 2)
        with tempfile.TemporaryDirectory() as tmp:
            stem = Path(tmp) / "out"
            res = subprocess.run([sys.executable, str(PEX / "make_row5b_table.py"), "--check",
                                  str(STEM.with_name(STEM.name + ".json")), str(stem)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 2)
            self.assertIn("no delta[] rows", res.stderr)
            self.assertFalse(stem.with_name(stem.name + ".json").exists())  # --check never writes


class Rules(unittest.TestCase):
    def test_met_only_when_every_point_is_valid_and_within(self):
        for leg, worst in zip(legs_of(power(grid_rows(p=WITHIN))), WITHIN):
            self.assertEqual((leg["points_valid"], leg["invalid"]), (45, []))
            self.assertEqual(leg["stretch_verdict"], f"met at every PVT grid point (worst {worst:.3f} uW at "
                                                     "tt / 1.08 V / -40 C, within 20 uW)")
            self.assertEqual(leg["points_over_stretch"], 0)

    def test_a_violation_is_not_met(self):
        for leg, worst in zip(legs_of(power(grid_rows(p=OVER))), OVER):
            self.assertEqual(leg["stretch_verdict"], f"NOT MET at 45 of 45 valid points (worst {worst:.3f} uW at "
                                                     "tt / 1.08 V / -40 C; limit 20 uW)")
            self.assertEqual(leg["points_over_stretch"], 45)

    def test_one_point_over_the_stretch_is_named(self):
        r = power(grid_rows(p=WITHIN, at={FF: {"p": (15.0, 20.5)}}))
        self.assertEqual(r["schematic"]["stretch_verdict"], "met at every PVT grid point (worst 15.000 uW at "
                                                            "tt / 1.08 V / -40 C, within 20 uW)")
        self.assertEqual(r["extracted"]["stretch_verdict"], "NOT MET at 1 of 45 valid points (worst 20.500 uW at "
                                                             "ff / 1.32 V / 125 C; limit 20 uW)")

    def test_no_violation_with_an_invalid_point_is_not_established(self):
        r = power(grid_rows(p=WITHIN, at={FF: {"end": 0.5}}))
        for x in legs_of(r):
            self.assertEqual((x["points_valid"], [i["corner"] for i in x["invalid"]]), (44, [FF]))
            self.assertEqual(x["invalid"][0]["why"], "decision gate dout_od50_end outside the bench's limits")
            self.assertTrue(x["stretch_verdict"].startswith("not established: no violation at the 44 valid points of 45"))
        self.assertEqual(r["paired"]["points"], 44)

    def test_a_violation_stays_not_met_beside_an_invalid_point(self):
        r = power(grid_rows(p=OVER, at={SS: {"end": 0.5}}))
        for x in legs_of(r):
            self.assertEqual(x["points_valid"], 44)
            self.assertTrue(x["stretch_verdict"].startswith("NOT MET at 44 of 44 valid points"), x["stretch_verdict"])

    def test_a_leg_with_every_point_invalid_has_no_verdict(self):
        r = power(grid_rows(end=0.5))
        for x in legs_of(r):
            self.assertEqual((x["points_valid"], len(x["invalid"])), (0, 45))
            self.assertEqual(x["stretch_verdict"], "not established: no valid point")
            self.assertEqual((x["p_avg_uw"], x["points_over_stretch"]), (None, 0))
        self.assertEqual((r["paired"]["points"], r["paired"]["p_avg_uw"]), (0, None))

    def test_probes_disagreeing_with_the_corner_make_the_point_invalid(self):
        for kw, why in (({"vdd": 1.25}, "supply probe"), ({"vdda": 1.25}, "supply probe"),
                        ({"temp": 27}, "temperature probe")):
            for x in legs_of(power(grid_rows(at={SS: kw}))):
                self.assertEqual([i["corner"] for i in x["invalid"]], [SS], kw)
                self.assertTrue(x["invalid"][0]["why"].startswith(why + " disagrees with the corner"), kw)

    def test_both_decision_gates_of_instance_a_are_required_and_instance_c_is_not(self):
        for kw, gate in (({"first": 0.5}, "dout_od50_first"), ({"end": 0.5}, "dout_od50_end")):
            r = power(grid_rows(at={FF: kw}))
            for x in legs_of(r):
                self.assertEqual(x["invalid"][0]["why"], f"decision gate {gate} outside the bench's limits")
        r = build(envelope(grid_rows(od01_first=1.0)))
        for x in legs_of(r["row5b_power"]):
            self.assertEqual(x["points_valid"], 45)
        for key in ("3b", "3c"):
            self.assertEqual(r["row3_corroboration"][key]["extracted"]["points_valid"], 0)

    def test_an_inconsistent_instrument_is_invalid(self):
        for x in legs_of(power(grid_rows(scale=1.4))):
            self.assertEqual(x["points_valid"], 0)
            self.assertEqual(x["invalid"][0]["why"], "p_avg_uw disagrees with p_avg x 1e6")

    def test_an_engine_diagnostic_is_invalid_and_the_known_chain_is_not(self):
        diag = {("extracted", c): list(CHAIN) for c in grid()}
        r = build(envelope(grid_rows(), diagnostics=diag))
        self.assertEqual(r["row5b_power"]["extracted"]["points_valid"], 45)
        self.assertEqual(r["row5b_power"]["extracted"]["invalid"], [])
        self.assertEqual(r["diagnostics"]["extracted"]["corners_with_the_wrapper"], 45)
        for code in ("timestep_too_small", "nonconvergence", "unknown"):
            diag[("extracted", SS)] = [*CHAIN, {"severity": "error", "code": code, "message": "x"}]
            r = power(grid_rows(), diagnostics=diag)
            self.assertEqual([i["corner"] for i in r["extracted"]["invalid"]], [SS], code)
            self.assertEqual(r["extracted"]["invalid"][0]["why"], f"engine diagnostic {code}")
            self.assertEqual(r["schematic"]["points_valid"], 45)
        fatal = {("extracted", c): [{"severity": "error", "code": "ngspice_fatal", "message": "Error: bad deck"}]
                 for c in grid()}
        r = power(grid_rows(), diagnostics=fatal)
        self.assertEqual(r["extracted"]["points_valid"], 0)
        self.assertEqual(r["extracted"]["invalid"][0]["why"], "engine diagnostic ngspice_fatal")

    def test_a_standalone_wrapper_is_an_unexplained_fatal_whatever_its_line_numbers(self):
        for message in ("Error in netlist line no. 564, new internal line no. 19:",
                        "Error in netlist line no. 750, new internal line no. 42:"):
            wrapper = dict(WRAPPER, message=message)
            diag = {("extracted", c): [wrapper] for c in grid()}
            r = build(envelope(grid_rows(), diagnostics=diag))
            self.assertEqual(r["row5b_power"]["extracted"]["points_valid"], 0)
            self.assertEqual(r["row5b_power"]["extracted"]["invalid"][0]["why"], "engine diagnostic ngspice_fatal")
            self.assertEqual(r["row5b_power"]["schematic"]["points_valid"], 45)
            self.assertEqual(r["diagnostics"]["extracted"]["corners_with_the_wrapper"], 0)
            for key in ("3a", "3b", "3c"):
                self.assertEqual(r["row3_corroboration"][key]["extracted"]["points_valid"], 0, key)
        other = {("extracted", c): [WRAPPER, dict(TD_C, message="measurement 'tau_ps' produced no value")]
                 for c in grid()}  # a failed chain, but not the td_c one
        self.assertEqual(power(grid_rows(), diagnostics=other)["extracted"]["points_valid"], 0)

    def test_a_corner_with_no_reported_unit_is_invalid(self):
        env = envelope(grid_rows())
        side = env["testbenches"][0]["sides"]["extracted"]
        side["corners"] = [u for u in side["corners"] if u["corner_id"] != SS]
        r = build(env)
        self.assertEqual([i["corner"] for i in r["row5b_power"]["extracted"]["invalid"]], [SS])
        self.assertEqual(r["row5b_power"]["extracted"]["invalid"][0]["why"],
                         "klt reported no unit diagnostics for this corner")
        self.assertEqual(r["row5b_power"]["schematic"]["points_valid"], 45)
        for key in ("3a", "3b", "3c"):
            self.assertEqual(r["row3_corroboration"][key]["extracted"]["points_valid"], 44, key)
        del env["testbenches"][0]["sides"]["extracted"]
        self.assertEqual(build(env)["row5b_power"]["extracted"]["points_valid"], 0)

    def test_an_engine_failure_invalidates_the_timing_rows_and_a_measurement_only_one_does_not(self):
        diag = {("extracted", c): [{"severity": "error", "code": "nonconvergence", "message": "x"}] for c in grid()}
        r = build(envelope(grid_rows(), diagnostics=diag))
        for key in ("3a", "3b", "3c"):
            row = r["row3_corroboration"][key]
            self.assertEqual(row["extracted"]["points_valid"], 0, key)
            self.assertEqual(row["extracted"]["invalid"][0]["why"], "engine diagnostic nonconvergence")
            self.assertEqual(row["schematic"]["points_valid"], 45, key)
        diag = {("extracted", c): [TD_C] for c in grid()}
        r = build(envelope(grid_rows(), diagnostics=diag))
        for key in ("3a", "3b", "3c"):
            self.assertEqual(r["row3_corroboration"][key]["extracted"]["points_valid"], 45, key)

    def test_a_measurement_without_a_value_is_not_an_engine_diagnostic(self):
        diag = {("extracted", c): [{"severity": "error", "code": "measurement",
                                    "message": "measurement 'td_c' produced no value -- ngspice reported: out of "
                                               "interval"}] for c in grid()}
        r = build(envelope(grid_rows(**{"tau_ps": (62.0, None), "td_od01_ns": (1.1, None)}), diagnostics=diag))
        self.assertEqual(r["row5b_power"]["extracted"]["points_valid"], 45)
        self.assertEqual(r["diagnostics"]["extracted"]["corners_by_measurement_without_a_value"], {"td_c": 45})
        self.assertEqual(r["diagnostics"]["extracted"]["corners_with_an_engine_diagnostic"], [])
        for key in ("3b", "3c"):
            self.assertTrue(r["row3_corroboration"][key]["extracted"]["invalid"][0]["why"].startswith("no value for"))

    def test_a_leg_without_a_value_is_invalid_there_and_graded_on_the_other(self):
        r = power(grid_rows(legs=(True, False)))
        self.assertEqual(r["schematic"]["stretch_verdict"], "NOT MET at 45 of 45 valid points (worst 28.000 uW at "
                                                             "tt / 1.08 V / -40 C; limit 20 uW)")
        self.assertEqual(r["extracted"]["points_valid"], 0)
        self.assertIn("no value for", r["extracted"]["invalid"][0]["why"])
        self.assertEqual((r["paired"]["points"], r["paired"]["p_avg_uw"]), (0, None))

    def test_the_verdicts_follow_each_leg(self):
        r = power(grid_rows(p=(15.0, 28.0)))
        self.assertEqual(r["schematic"]["stretch_verdict"], "met at every PVT grid point (worst 15.000 uW at "
                                                             "tt / 1.08 V / -40 C, within 20 uW)")
        self.assertEqual(r["extracted"]["stretch_verdict"], "NOT MET at 45 of 45 valid points (worst 28.000 uW at "
                                                             "tt / 1.08 V / -40 C; limit 20 uW)")
        paired = r["paired"]
        self.assertEqual((paired["corners_with_extracted_higher"], ends(paired["p_avg_uw"])), (45, (13.0, 13.0)))
        self.assertEqual(ends(paired["p_avg_uw_ratio"]), (28 / 15, 28 / 15))
        self.assertEqual(ends(paired["static_power_uw"]), (0.0, 0.0))
        self.assertEqual(ends(paired["above_static_uw"]), ends(paired["p_avg_uw"]))

    def test_klt_own_gate_verdict_disagreeing_with_the_limits_is_carried_not_followed(self):
        r = power(grid_rows(klt={("extracted", "dout_od50_end"): "fail"}))
        self.assertEqual(r["extracted"]["points_valid"], 45)  # the tool reads the gate values, not klt's word

    def test_out_of_grid_corners_are_ungraded_and_repeats_are_refused(self):
        r = power(grid_rows() + corner_rows("tt/novdd/27C/params:vdd_val=1.3", p=(99.0, 99.0)))
        self.assertEqual(r["out_of_grid"], ["tt/novdd/27C/params:vdd_val=1.3"])
        self.assertEqual(r["points_in_grid"], 45)
        self.assertEqual(r["extracted"]["stretch_verdict"], "NOT MET at 45 of 45 valid points (worst 30.000 uW at "
                                                             "tt / 1.08 V / -40 C; limit 20 uW)")
        with self.assertRaisesRegex(ValueError, "repeats the physical point"):
            power(grid_rows() + corner_rows("tt/1.200V/27C", vdd=1.2, temp=27))

    def test_envelopes_that_are_not_one_complete_comparison_are_refused(self):
        for kw, msg in (({"unfinished": ["x"]}, "unfinished leg"), ({"pin_order_mismatch": {"a": 1}}, "netlist mismatch"),
                        ({"model_mismatch": {"kind": "flavour"}}, "instantiate the same models")):
            with self.assertRaisesRegex(ValueError, msg):
                power(grid_rows(), **kw)
        with self.assertRaisesRegex(ValueError, "more than one request prefix"):
            power(grid_rows() + corner_rows("tt/novdd/27C/params:vdd_val=1.3", prefix="other.pvt."))
        env = envelope(grid_rows())
        env["testbenches"][0]["measurement_names"] = sorted(mqt.NEED)[:-1]
        with self.assertRaisesRegex(ValueError, "not named as the request's measurements"):
            build(env)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            power(grid_rows() + grid_rows()[0:1])

    def test_each_source_is_read_once_and_each_digest_is_of_the_buffer_parsed(self):
        """One read per source, and each digest is of the bytes that were parsed: a file replaced between the parse
        and a later hash used to publish the replacement's digest (issue #651)."""
        port = mqt.ROOT / mqt.PORT_RECORD
        partial = {"tau_ps": (62.0, None), "td_od01_ns": (1.1, None)}
        for name, rows in (("full grid", grid_rows()), ("one leg without a value", grid_rows(legs=(True, False))),
                           ("measurements without a value", grid_rows(**partial))):
            with self.subTest(rows=name), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "envelope.json"
                path.write_text(json.dumps(envelope(rows)))
                with counted_reads() as reads:
                    r = mqt.build(path)
                self.assertEqual(sorted(map(str, reads)), sorted(map(str, (path, port))))
                self.assertEqual(r["source_envelope_sha256"], sha256(path))
                self.assertEqual(r["schematic_leg_vs_klt_port_record"]["source_sha256"], sha256(port))

    def test_malformed_and_non_finite_inputs_are_refused_before_any_digest(self):
        """A document that is not finite JSON is refused on the envelope and on the port record alike."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.json"
            for text, msg in (('{"delta": [', "Expecting"), ('{"x": NaN}', "non-finite JSON constant NaN"),
                              ('{"x": Infinity}', "non-finite JSON constant Infinity")):
                with self.subTest(text=text):
                    path.write_text(text)
                    with self.assertRaisesRegex(ValueError, msg):
                        mqt.build(path)
                    with self.assertRaisesRegex(ValueError, msg):
                        mqt.port_record(path)


if __name__ == "__main__":
    unittest.main()
