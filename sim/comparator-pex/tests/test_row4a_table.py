"""Issue #61: make_row4a_table.py states DR-0002 Row 4a from a klt pex envelope of the klt-port kickback bench.

The envelope's bytes live in the artifact store (issue #318), so CI cannot re-derive the committed statement from
them. The committed record therefore carries every per-corner value it rests on, and these tests (a) grade that
table again with the tool's own rules, (b) tie it to what is committed beside it (the manifest, the inputs, the
klt-port record, DR-0003's text, the cited item-7 envelope) and (c) exercise the rules on synthetic envelopes.
`make_row4a_table.py --check <fetched envelope> <stem>` is the out-of-band freshness check.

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
import make_row4a_table as mqt  # noqa: E402
from kltsim import benches  # noqa: E402

# Latest Row 4a statement. Nothing earlier is re-checked; `sim/` is append-only.
RUN = "20261206-issue61-qkick"
STEM = PEX / "reports/row4a-qkick.pvt.20261206"
MANIFEST = REPO / f"manifests/artifacts/comparator-pex-{RUN}.manifest.json"
GRID_NAME = f"sim/comparator-pex/reports/{RUN}/pex.qkick.pvt.20261206.json"
MINTED = {"klt_version": "0.9.2", "klt_commit": "046ba74652fc096bd97071fc3237f7159dd40183"}
SS = "ss/novdd/-40C/params:vdd_val=1.08"
FF = "ff/novdd/125C/params:vdd_val=1.32"
SF = "sf/novdd/-40C/params:vdd_val=1.2"  # the schematic leg's disturbed corner
WITHIN = (7.0, 7.5)  # both sides under the Stretch
OVER = (24.0, 26.0)  # over the Target, far over the Stretch
LIMITS = {"qkick_fc": ("max", 25.0), "kick_sigdep_uv": ("max", 100.0), "dout_1k_end": ("min", 0.9),
          "dout_float_small_end": ("min", 0.9), "dout_float_big_end": ("min", 0.9)}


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


def corner_rows(cid, q=WITHIN, legs=(True, True), gate=1.0, float_gates=(1.0, 1.0), nodes=True, sides=True,
                vdd=None, temp=None, klt=None, prefix=""):
    """The delta rows of one corner from its composite quantities: the inverse of the bench's definitions.
    `q` is (qkick_p_fc, qkick_n_fc), one pair for both legs or a pair of per-leg pairs; `legs` says whether the
    schematic and the extracted side carry a value; `nodes` / `sides` False leave an instrument that disagrees
    with its own definition; `klt` overrides a leg's own status, `{(leg, name): status}`."""
    q = (q, q) if not isinstance(q[0], tuple) else q
    vdd = float(cid.rsplit("=", 1)[1]) if vdd is None else vdd
    temp = int(re.search(r"/(-?\d+)C/", cid)[1]) if temp is None else temp
    per_leg = []
    for sides_q in q:
        vals = {"kick_1k_peak_mv": 100.0, "kick_sigdep_uv": 5.0, "kick_cm_uv": -700.0, "vdd_meas": vdd,
                "temp_meas": temp, "bd0": 0.001, "cd0": 0.1, "bc0": 0.0, "dout_1k_end": gate,
                "dout_float_small_end": float_gates[0], "dout_float_big_end": float_gates[1]}
        scale = 1.0 if nodes else 1.4
        for (side, nodes_), charge in zip(mqt.SIDES, sides_q):
            n29, nmax, nmin = nodes_
            vals.update({n29: -0.001, nmax: -0.001 + charge * scale / 1e3, nmin: -0.001 - charge * 0.5 / 1e3,
                         side: charge})
        vals["qkick_fc"] = max(sides_q) if sides else sides_q[0] + 0.5
        per_leg.append(vals)
    out = []
    for name in per_leg[0]:
        how, bound = LIMITS.get(name, (None, None))
        row = {"spec_row": prefix + name, "corner_id": cid, "delta_pct": 0.0}
        for i, leg in enumerate(("schematic", "extracted")):
            x = per_leg[i][name]
            own = "pass" if how is None or (x <= bound if how == "max" else x >= bound) else "fail"
            row[f"{leg}_value"] = x if legs[i] else None
            row[f"{leg}_status"] = ((klt or {}).get((leg, name)) or own) if legs[i] else "error"
        row["status"] = "error" if not all(legs) else "fail" if row["extracted_status"] == "fail" else "pass"
        out.append(row)
    return out


def grid_rows(q=WITHIN, at=None, **kw):
    """Every grid corner's rows. `q`, `kw` and `legs` apply to all of them; `at` maps a corner to the
    overrides that replace them there."""
    at = at or {}
    return [r for c in grid() for r in corner_rows(c, **{"q": q, "legs": (True, True), **kw, **at.get(c, {})})]


def envelope(rows, **kw):
    env = {"delta": rows, "status": "fail", "unfinished": [], "backend_failure": None, "pin_count_mismatch": None,
           "pin_order_mismatch": None, "flat_dut_mismatch": None, "model_mismatch": {"kind": "count_only"},
           "testbenches": [{"measurement_names": sorted({r["spec_row"].split(".")[-1] for r in rows}), "sides": {}}]}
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


def legs_of(r):
    return [r[leg] for leg, _, _ in mqt.LEGS]


class Committed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(STEM.with_name(STEM.name + ".json").read_text())
        cls.r4 = cls.d["row4a_charge"]

    def test_bounds_are_the_dr0002_rows(self):
        rows = {r["id"]: r for r in json.loads((REPO / "sim/klt-corner-verification/rows.json").read_text())["rows"]}
        self.assertEqual(mqt.CHARGE, {"target_fc": rows["4a"]["target"]["max"], "stretch_fc": rows["4a"]["stretch"]["max"]})
        self.assertEqual(mqt.RESIDUE, {"target_uv": rows["4b"]["target"]["max"], "stretch_uv": rows["4b"]["stretch"]["max"]})
        self.assertEqual(rows["4a"]["evidence"]["gates"], [mqt.CHARGE_GATE])
        self.assertEqual(rows["4b"]["evidence"]["gates"], list(mqt.RESIDUE_GATES))
        self.assertIsNone(rows["4c"]["target"])
        self.assertEqual(self.d["bounds_quoted"], mqt.BOUNDS)

    def test_definitions_are_the_bench_and_the_quoted_figures_are_dr0003(self):
        req = json.loads((PEX / "requests/kickback_qkick.pvt.json").read_text())
        self.assertEqual(req["measurements"], [m.request_entry() for m in benches.KICKBACK.measurements])
        self.assertEqual(mqt.C_IN_F, 100e-15)
        self.assertEqual(re.findall(r"^\.param cin=(\S+)", (PEX / "dut/tb_kickback_qkick.sp").read_text(), re.M), ["100f"])
        cards = {m.name: m.spice for m in benches.KICKBACK.measurements}
        for side, nodes in mqt.SIDES:
            self.assertEqual(cards[side], f".meas tran {side} param='max(abs({nodes[1]}-{nodes[0]}),"
                                          f"abs({nodes[2]}-{nodes[0]}))*1e3'")
        self.assertEqual(cards["qkick_fc"], ".meas tran qkick_fc param='max(qkick_p_fc,qkick_n_fc)'")
        dr = (REPO / "spec/decision-records/0003-evidence-state-update-rows-1-4-5.md").read_text()
        q = mqt.QUOTED
        self.assertIn(f"**{q['qkick_fc_min']:g} … {q['qkick_fc_max']:g} fC**", dr)
        self.assertIn(f"(sides {q['binding_p_fc']:g} / {q['binding_n_fc']:g} fC there)", dr)
        self.assertIn("binding point `ff_125c_1.32v`", dr)
        self.assertIn(f"**{q['points_over_target']} of 45 points exceed 25 fC; {q['points_over_stretch']} of 45 "
                      "exceed the 8 fC Stretch.**", dr)

    def test_the_table_grades_again_to_the_committed_statement(self):
        """The per-corner values are the evidence; the tool's rules applied to them give the committed verdicts."""
        pts = self.d["corners"]
        self.assertEqual([p["corner"] for p in pts], grid())
        self.assertEqual(rt(mqt.row4a(pts)), self.r4)
        self.assertEqual(rt(mqt.row4bc(pts)), self.d["row4bc_corroboration"])
        self.assertEqual(rt(mqt.coverage(pts)), self.d["coverage_5a"])
        self.assertEqual(rt(mqt.versus_dr0003(self.r4, pts)), self.d["schematic_leg_vs_dr0003"])
        self.assertEqual(rt(mqt.versus_port(pts, REPO / mqt.PORT_RECORD)), self.d["schematic_leg_vs_klt_port_record"])
        self.assertEqual(mqt.render_md(self.d, STEM.name), STEM.with_name(STEM.name + ".md").read_text())

    def test_every_point_is_valid_and_the_instrument_consistent(self):
        for leg in legs_of(self.r4):
            self.assertEqual((leg["points_valid"], leg["invalid"]), (45, []))
        self.assertEqual((self.r4["points_in_grid"], self.r4["out_of_grid"]), (45, []))
        for p in self.d["corners"]:
            for x in legs_of(p):
                self.assertNotIn("problem", x)
                self.assertTrue(x["sides_consistent"] and x["nodes_consistent"] and x["charge_gate_ok"], p["corner"])
                self.assertTrue(x["supply_verified"] and x["temperature_verified"], p["corner"])
                self.assertEqual(max(x["qkick_p_fc"], x["qkick_n_fc"]), x["qkick_fc"])
                self.assertAlmostEqual(x["q_kick_est_fc"], x["kick_1k_peak_mv"] * 0.1, places=3)

    def test_charge_target_and_stretch_on_both_legs(self):
        s, x = self.r4["schematic"], self.r4["extracted"]
        self.assertEqual(s["qkick_fc"], {"min": [SS, 23.5817], "max": [FF, 31.4623]})
        self.assertEqual(x["qkick_fc"], {"min": [SS, 23.8623], "max": [FF, 31.5635]})
        self.assertEqual((x["qkick_p_fc"]["max"], x["qkick_n_fc"]["max"]), ([FF, 30.9393], [FF, 31.5635]))
        for leg, over, worst, own in ((s, 39, 31.462, (39, 6)), (x, 41, 31.564, (41, 4))):
            self.assertEqual(leg["target_verdict"], f"NOT MET at {over} of 45 valid points (worst {worst} fC/side at "
                             f"{FF}; limit 25 fC/side)")
            self.assertEqual(leg["stretch_verdict"], f"NOT MET at 45 of 45 valid points (worst {worst} fC/side at {FF}; "
                             "limit 8 fC/side)")
            self.assertEqual((leg["points_over_target"], leg["points_over_stretch"]), (over, 45))
            self.assertEqual((leg["klt_own_limit"]["fail"], leg["klt_own_limit"]["pass"]), own)
            self.assertEqual((leg["klt_own_limit"]["agrees_with_the_bound_at"], leg["klt_own_limit"]["of"]), (45, 45))
            self.assertEqual(leg["klt_own_limit"]["limit_fc"], 25.0)

    def assert_range(self, actual, expected):
        for end, (corner, value) in expected.items():
            self.assertEqual(actual[end][0], corner)
            self.assertAlmostEqual(actual[end][1], value, places=4)

    def test_extracted_injects_more_while_its_estimator_reads_less(self):
        paired = self.r4["paired"]
        self.assertEqual((paired["points"], paired["corners_with_extracted_higher"]), (45, 44))
        self.assert_range(paired["extracted_minus_schematic_fc"],
                         {"min": ["sf/novdd/125C/params:vdd_val=1.08", -0.0242], "max": [SF, 0.8311]})
        s, x = self.r4["schematic"], self.r4["extracted"]
        for entry, low, high in ((s, 8.7663, 14.3284), (x, 7.934, 13.3787)):
            self.assert_range(entry["estimator_fc"], {"min": (SS, low), "max": (FF, high)})
        self.assert_range(s["direct_over_estimator"], {"min": ["ff/novdd/-40C/params:vdd_val=1.32", 2.0914],
                                                      "max": ["ss/novdd/125C/params:vdd_val=1.08", 2.7897]})
        self.assert_range(x["direct_over_estimator"], {"min": ["ff/novdd/-40C/params:vdd_val=1.32", 2.2736],
                                                      "max": ["ss/novdd/125C/params:vdd_val=1.08", 3.0694]})
        for p in self.d["corners"]:
            s, x = legs_of(p)
            self.assertGreater(x["direct_over_estimator"], s["direct_over_estimator"])
            self.assertLess(x["q_kick_est_fc"], s["q_kick_est_fc"])

    def test_schematic_leg_is_the_instrument_dr0003_measured_with(self):
        v = self.d["schematic_leg_vs_dr0003"]
        self.assertEqual({k: (x["schematic_leg"], x["dr0003"], x["within"]) for k, x in v.items() if isinstance(x, dict)},
                         {"qkick_fc_min": (23.5817, 23.58, True), "qkick_fc_max": (31.4623, 31.46, True),
                          "binding_p_fc": (30.8702, 30.87, True), "binding_n_fc": (31.4623, 31.46, True),
                          "points_over_target": (39, 39, True), "points_over_stretch": (45, 45, True)})
        self.assertEqual(v["binding_point"], "ff / 1.32 V / 125 C")
        w = self.d["schematic_leg_vs_klt_port_record"]
        self.assertEqual((w["sides_compared"], w["outside_tolerance"], w["corners_without_a_comparison"]), (90, [], []))
        worst = w["largest_relative_deviation"]
        self.assertEqual((worst["side"], worst["corner"]), ("qkick_n_fc", "ff/novdd/27C/params:vdd_val=1.2"))
        self.assertAlmostEqual(worst["value"], 0.000491, places=6)
        self.assertEqual(w["source_sha256"], sha256(REPO / mqt.PORT_RECORD))
        self.assertEqual(w["tolerance_relative"], mqt.PORT_TOL)

    def test_corroboration_and_the_disturbed_schematic_corner(self):
        c = self.d["row4bc_corroboration"]
        self.assertEqual(c["schematic"]["residue_4b"]["invalid"],
                         [{"corner": SF, "why": "decision gate dout_float_big_end below 0.9"}])
        self.assertEqual(c["schematic"]["residue_4b"]["points_valid"], 44)
        self.assertTrue(c["schematic"]["residue_4b"]["target_verdict"].startswith(
            "not established: no violation at the 44 valid points of 45"))
        self.assertEqual(c["schematic"]["corners_with_a_diagnostic"], [{"corner": SF, "diagnostics": ["nonconvergence"]}])
        self.assertEqual(c["extracted"]["residue_4b"]["invalid"], [])
        self.assertEqual(c["extracted"]["residue_4b"]["points_valid"], 45)
        self.assertTrue(c["extracted"]["residue_4b"]["stretch_verdict"].startswith("met at every PVT grid point"))
        self.assertEqual(ends(c["schematic"]["residue_4b"]["kick_sigdep_uv"]), (2.03423, 15.6327))
        self.assertEqual(ends(c["extracted"]["residue_4b"]["kick_sigdep_uv"]), (3.35443, 16.5416))
        self.assertEqual(ends(c["schematic"]["peak_excursion_4c"]["kick_1k_peak_mv"]), (87.6633, 143.284))
        self.assertEqual(ends(c["extracted"]["peak_excursion_4c"]["kick_1k_peak_mv"]), (79.3398, 133.787))
        f = c["schematic"]["floating_inputs_at_29ns_v"]
        self.assertEqual([f[k]["min"][0] for k in ("cd0", "bd0", "bc0")], [SF, SF, SF])
        self.assertEqual([f[k]["min"][1] for k in ("cd0", "bd0", "bc0")], [0.0215454, 0.000215458, -0.464497])
        self.assertGreater(c["extracted"]["floating_inputs_at_29ns_v"]["bc0"]["min"][1], 0.0)
        self.assertEqual(c["extracted"]["corners_with_a_diagnostic"], [])
        s = {p["corner"]: p for p in self.d["corners"]}[SF]["schematic"]
        self.assertEqual((s["residue_gates_ok"], s["charge_gate_ok"]), (False, True))
        self.assertEqual(s["klt_status"], {"qkick_fc": "pass", "kick_sigdep_uv": "pass", "dout_1k_end": "pass",
                                           "dout_float_small_end": "pass", "dout_float_big_end": "fail"})
        self.assertEqual(s["diagnostics"], ["nonconvergence"])

    def test_the_record_is_pinned_to_the_stored_bytes_and_the_committed_inputs(self):
        entries = {e["name"]: e for e in json.loads(MANIFEST.read_text())["entries"]}
        self.assertEqual(self.d["source_envelope"], Path(GRID_NAME).name)
        self.assertEqual(self.d["source_envelope_sha256"], "sha256:" + entries[GRID_NAME]["sha256"])
        self.assertEqual(entries[GRID_NAME]["size"], 539606)
        r = self.d["request"]
        self.assertEqual(r["request"], {"path": "sim/comparator-pex/requests/kickback_qkick.pvt.json", "scope": "repo"})
        self.assertEqual(r["request_sha256"], sha256(PEX / "requests/kickback_qkick.pvt.json"))
        self.assertEqual(r["netlist_sha256"], sha256(PEX / "dut/tb_kickback_qkick.sp"))
        self.assertEqual(r["schematic_netlist_sha256"], sha256(PEX / "dut/comparator.schematic.sp"))
        self.assertEqual((self.d["spec_row_prefix"], self.d["envelope_status"]), ("", "fail"))
        self.assertEqual(self.d["envelope_counts"],
                         {"corner_count": 45, "passed": 1174, "failed": 41, "errored": 0, "schematic_failed": 40})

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
        for leg, _, _ in mqt.LEGS:
            lg = self.d["legs"][leg]
            self.assertEqual((lg["runner_klt_version"], lg["runner_compatibility"], lg["request_features"]),
                             ("0.9.0", "match", "supported"))
            self.assertEqual(len(lg["jobs"]), 3)
            for j in lg["jobs"]:
                self.assertEqual((j["state"], j["exit_code"], j["instance_type"], j["lifecycle"]),
                                 ("failed", "3", "m6i.4xlarge", "spot"))

    def test_row5a_coverage_is_complete_on_both_legs(self):
        cov = self.d["coverage_5a"]
        self.assertEqual(cov["points_in_grid"], 45)
        for leg, _, _ in mqt.LEGS:
            self.assertEqual(cov[leg], {"with_a_value": 45, "supply_verified": 45, "temperature_verified": 45})


class Rules(unittest.TestCase):
    def charge(self, rows, **kw):
        return build(envelope(rows, **kw))["row4a_charge"]

    def test_met_only_when_every_point_is_valid_and_within(self):
        for leg in legs_of(self.charge(grid_rows())):
            self.assertEqual((leg["points_valid"], leg["invalid"]), (45, []))
            for v in (leg["target_verdict"], leg["stretch_verdict"]):
                self.assertTrue(v.startswith("met at every PVT grid point"), v)
            self.assertEqual((leg["points_over_target"], leg["klt_own_limit"]["agrees_with_the_bound_at"]), (0, 45))

    def test_a_violation_is_not_met(self):
        for leg in legs_of(self.charge(grid_rows(q=OVER))):
            self.assertTrue(leg["target_verdict"].startswith("NOT MET at 45 of 45 valid points"), leg["target_verdict"])
            self.assertEqual(leg["points_over_target"], 45)

    def test_one_point_over_the_target_is_named(self):
        for leg in legs_of(self.charge(grid_rows(at={FF: {"q": (7.0, 25.5)}}))):
            self.assertEqual(leg["target_verdict"], f"NOT MET at 1 of 45 valid points (worst 25.500 fC/side at {FF}; "
                             "limit 25 fC/side)")
            self.assertTrue(leg["stretch_verdict"].startswith("NOT MET at 1 of 45 valid points"))
            self.assertEqual(leg["klt_own_limit"]["agrees_with_the_bound_at"], 45)

    def test_no_violation_with_an_invalid_point_is_not_established(self):
        for leg in legs_of(self.charge(grid_rows(at={FF: {"gate": 0.5}}))):
            self.assertEqual((leg["points_valid"], [x["corner"] for x in leg["invalid"]]), (44, [FF]))
            self.assertEqual(leg["invalid"][0]["why"], "decision gate dout_1k_end below 0.9")
            self.assertTrue(leg["target_verdict"].startswith("not established: no violation at the 44 valid points of 45"))
            self.assertEqual(leg["klt_own_limit"]["of"], 44)

    def test_a_violation_stays_not_met_beside_an_invalid_point(self):
        for leg in legs_of(self.charge(grid_rows(q=OVER, at={SS: {"gate": 0.5}}))):
            self.assertEqual(leg["points_valid"], 44)
            self.assertTrue(leg["target_verdict"].startswith("NOT MET at 44 of 44 valid points"), leg["target_verdict"])

    def test_a_leg_with_every_point_invalid_has_no_verdict(self):
        for leg in legs_of(self.charge(grid_rows(gate=0.5))):
            self.assertEqual((leg["points_valid"], len(leg["invalid"])), (0, 45))
            self.assertEqual(leg["target_verdict"], "not established: no valid point")
            self.assertEqual(leg["klt_own_limit"]["of"], 0)

    def test_probes_disagreeing_with_the_corner_make_the_point_invalid(self):
        for kw, why in (({"vdd": 1.25}, "supply probe disagrees with the corner"),
                        ({"temp": 27}, "temperature probe disagrees with the corner")):
            for leg in legs_of(self.charge(grid_rows(at={SS: kw}))):
                self.assertEqual([x["corner"] for x in leg["invalid"]], [SS], kw)
                self.assertEqual(leg["invalid"][0]["why"], why)

    def test_a_failed_residue_gate_leaves_the_charge_point_valid(self):
        r = self.charge(grid_rows(at={FF: {"float_gates": (1.0, 0.0)}}))
        bc = build(envelope(grid_rows(at={FF: {"float_gates": (1.0, 0.0)}})))["row4bc_corroboration"]
        for leg, _, _ in mqt.LEGS:
            self.assertEqual(r[leg]["points_valid"], 45)
            self.assertEqual(bc[leg]["residue_4b"]["points_valid"], 44)
            self.assertEqual([x["corner"] for x in bc[leg]["residue_4b"]["invalid"]], [FF])

    def test_an_inconsistent_instrument_is_invalid(self):
        for kw, why in (({"q": OVER, "sides": False}, "qkick_fc disagrees with the maximum of its sides"),
                        ({"nodes": False}, "a side disagrees with its q nodes")):
            for leg in legs_of(self.charge(grid_rows(**kw))):
                self.assertEqual(leg["points_valid"], 0)
                self.assertEqual(leg["invalid"][0]["why"], why)

    def test_a_leg_without_a_value_is_invalid_there_and_graded_on_the_other(self):
        r = self.charge(grid_rows(legs=(True, False)))
        self.assertTrue(r["schematic"]["target_verdict"].startswith("met at every PVT grid point"))
        self.assertEqual(r["schematic"]["klt_own_limit"]["of"], 45)
        self.assertEqual(r["extracted"]["points_valid"], 0)
        self.assertIn("no value for", r["extracted"]["invalid"][0]["why"])
        self.assertEqual((r["paired"]["points"], r["paired"]["extracted_minus_schematic_fc"]), (0, None))

    def test_the_verdicts_follow_each_leg(self):
        r = self.charge(grid_rows(q=(WITHIN, (30.0, 31.0))))
        self.assertTrue(r["schematic"]["target_verdict"].startswith("met at every PVT grid point"))
        self.assertTrue(r["extracted"]["target_verdict"].startswith("NOT MET at 45 of 45 valid points"))
        self.assertEqual(r["paired"]["corners_with_extracted_higher"], 45)
        self.assertEqual(ends(r["paired"]["extracted_minus_schematic_fc"]), (23.5, 23.5))

    def test_klt_own_verdict_disagreeing_with_the_bound_is_counted(self):
        r = self.charge(grid_rows(klt={("extracted", "qkick_fc"): "fail"}))
        own = r["extracted"]["klt_own_limit"]
        self.assertEqual((own["fail"], own["pass"], own["agrees_with_the_bound_at"], own["of"]), (45, 0, 0, 45))
        self.assertEqual(r["schematic"]["klt_own_limit"]["agrees_with_the_bound_at"], 45)

    def test_out_of_grid_corners_are_ungraded_and_repeats_are_refused(self):
        r = self.charge(grid_rows() + corner_rows("tt/novdd/27C/params:vdd_val=1.3", q=(99.0, 99.0)))
        self.assertEqual(r["out_of_grid"], ["tt/novdd/27C/params:vdd_val=1.3"])
        self.assertTrue(r["extracted"]["target_verdict"].startswith("met at every PVT grid point"))
        with self.assertRaisesRegex(ValueError, "repeats the physical point"):
            self.charge(grid_rows() + corner_rows("tt/1.200V/27C", vdd=1.2, temp=27))

    def test_envelopes_that_are_not_one_complete_comparison_are_refused(self):
        for kw, msg in (({"unfinished": ["x"]}, "unfinished leg"), ({"pin_order_mismatch": {"a": 1}}, "netlist mismatch"),
                        ({"model_mismatch": {"kind": "flavour"}}, "instantiate the same models")):
            with self.assertRaisesRegex(ValueError, msg):
                self.charge(grid_rows(), **kw)
        with self.assertRaisesRegex(ValueError, "more than one request prefix"):
            self.charge(grid_rows() + corner_rows("tt/novdd/27C/params:vdd_val=1.3", prefix="other.pvt."))
        env = envelope(grid_rows())
        env["testbenches"][0]["measurement_names"] = sorted(mqt.NEED)[:-1]
        with self.assertRaisesRegex(ValueError, "not named as the request's measurements"):
            build(env)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.charge(grid_rows() + grid_rows()[0:1])
        with self.assertRaisesRegex(ValueError, "no delta"):
            build({"delta": []})

    def test_each_source_is_read_once_and_each_digest_is_of_the_buffer_parsed(self):
        """One read per source, and each digest is of the bytes that were parsed: a file replaced between the parse
        and a later hash used to publish the replacement's digest (issue #651)."""
        port = mqt.ROOT / mqt.PORT_RECORD
        for name, rows in (("full grid", grid_rows()), ("one leg without a value", grid_rows(legs=(True, False))),
                           ("a violation beside an invalid point", grid_rows(q=OVER, at={SS: {"gate": 0.5}}))):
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
                              ('{"x": -Infinity}', "non-finite JSON constant -Infinity")):
                with self.subTest(text=text):
                    path.write_text(text)
                    with self.assertRaisesRegex(ValueError, msg):
                        mqt.build(path)
                    with self.assertRaisesRegex(ValueError, msg):
                        mqt.port_record(path)

    def test_a_prefixed_single_request_is_read(self):
        env = envelope([r for c in grid() for r in corner_rows(c, prefix="kickback_qkick.pvt.")])
        r = build(env)
        self.assertEqual(r["spec_row_prefix"], "kickback_qkick.pvt")
        self.assertEqual(r["row4a_charge"]["extracted"]["points_valid"], 45)

    def test_diagnostics_and_jobs_travel_with_the_record(self):
        env = envelope(grid_rows())
        job = {"job_id": "klt-sim-0", "instance_type": "m6i.4xlarge", "state": "failed", "exit_code": "3",
               "runner_klt_version": "0.9.0", "runner_compatibility": "match"}
        env["testbenches"][0]["sides"] = {
            "schematic": {"corners": [{"corner_id": SS, "diagnostics": [{"severity": "warning", "code": "nonconvergence"}]}],
                          "environment": {"remote": job, "engine_version": "47"}},
            "extracted": {"corners": [], "environment": {"remote": {"fleet": [job, dict(job, job_id="klt-sim-1")]}}}}
        r = build(env)
        by = {p["corner"]: p for p in r["corners"]}
        self.assertEqual(by[SS]["schematic"]["diagnostics"], ["nonconvergence"])
        self.assertEqual(by[SS]["extracted"]["diagnostics"], [])
        self.assertEqual(r["row4bc_corroboration"]["schematic"]["corners_with_a_diagnostic"],
                         [{"corner": SS, "diagnostics": ["nonconvergence"]}])
        self.assertEqual([j["job_id"] for j in r["legs"]["schematic"]["jobs"]], ["klt-sim-0"])
        self.assertEqual([j["job_id"] for j in r["legs"]["extracted"]["jobs"]], ["klt-sim-0", "klt-sim-1"])

    def cli_report(self, env):
        with tempfile.TemporaryDirectory() as tmp:
            source, stem = Path(tmp) / "envelope.json", Path(tmp) / "table"
            source.write_text(json.dumps(env))
            proc = subprocess.run([sys.executable, "-B", str(PEX / "make_row4a_table.py"), str(source), str(stem)],
                                  capture_output=True, text=True, timeout=120)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return json.loads(stem.with_suffix(".json").read_text()), stem.with_suffix(".md").read_text()

    def test_grade_before_rounding_charge_residue_and_deltas(self):
        for tier in ("target", "stretch"):
            charge = mqt.CHARGE[tier + "_fc"]
            residue = mqt.RESIDUE[tier + "_uv"]
            for delta in (-0.00004, 0, 0.00004):
                with self.subTest(tier=tier, delta=delta):
                    rows = grid_rows(at={FF: {"q": ((7.0, charge), (7.0, charge + delta))}})
                    for row in rows:
                        if row["corner_id"] == FF and row["spec_row"] == "kick_sigdep_uv":
                            row["extracted_value"] = residue + delta
                    report = build(envelope(rows))
                    direct = report["row4a_charge"]["extracted"]
                    corroboration = report["row4bc_corroboration"]["extracted"]["residue_4b"]
                    for entry in (direct, corroboration):
                        verdict = entry[tier + "_verdict"]
                        expected = "NOT MET at 1 of 45" if delta > 0 else "met at every PVT grid point"
                        self.assertTrue(verdict.startswith(expected), verdict)
                    self.assertEqual(direct["points_over_" + tier], int(delta > 0))
                    self.assertEqual(direct["klt_own_limit"]["agrees_with_the_bound_at"], 45)
                    self.assertEqual(report["row4a_charge"]["paired"]["corners_with_extracted_higher"], int(delta > 0))

    def test_grade_unrounded_decision_gates(self):
        for value in (0.8999996, 0.9, 0.9000004):
            with self.subTest(value=value):
                rows = grid_rows(at={FF: {"gate": value, "float_gates": (1.0, value)}})
                report = build(envelope(rows))
                valid = 44 if value < 0.9 else 45
                self.assertEqual(report["row4a_charge"]["extracted"]["points_valid"], valid)
                self.assertEqual(report["row4bc_corroboration"]["extracted"]["residue_4b"]["points_valid"], valid)

    def test_missing_corroboration_preserves_the_only_charge_violation(self):
        rows = grid_rows(at={FF: {"q": OVER}})
        for row in rows:
            if row["corner_id"] == FF and row["spec_row"] in ("dout_float_small_end", "cd0", "kick_1k_peak_mv"):
                row["extracted_value"] = None
        report, md = self.cli_report(envelope(rows))
        direct = report["row4a_charge"]["extracted"]
        self.assertEqual((direct["points_valid"], direct["points_over_target"]), (45, 1))
        bc = report["row4bc_corroboration"]["extracted"]
        self.assertEqual(bc["residue_4b"]["invalid"], [{"corner": FF, "why": "no value for dout_float_small_end"}])
        self.assertEqual(bc["peak_excursion_4c"]["invalid"], [{"corner": FF, "why": "no value for kick_1k_peak_mv"}])
        self.assertEqual(report["coverage_5a"]["extracted"]["temperature_verified"], 45)
        self.assertIn("| ff / 1.32 V / 125 C | 24.00 | 26.00 | 26.00 | 24.00 | 26.00 | 26.00 | 100.00 / - |", md)

    def test_each_quantity_uses_its_own_measurements(self):
        rows = corner_rows(FF)
        rows = [r for r in rows if r["spec_row"] not in ("qn29", "bc0", "kick_cm_uv")]
        r = build(envelope(rows))
        x, bc = r["row4a_charge"]["extracted"], r["row4bc_corroboration"]["extracted"]
        self.assertEqual((x["points_valid"], x["estimator_fc"]["max"][0], x["direct_over_estimator"]), (0, FF, None))
        self.assertEqual(bc["residue_4b"]["points_valid"], 1)
        self.assertEqual(bc["peak_excursion_4c"]["kick_1k_peak_mv"]["max"][0], FF)
        self.assertIsNone(bc["peak_excursion_4c"]["kick_cm_uv"])
        floating = bc["floating_inputs_at_29ns_v"]
        self.assertEqual((floating["bc0"], floating["cd0"]["max"][0], floating["bd0"]["max"][0]), (None, FF, FF))
        self.assertEqual(r["coverage_5a"]["extracted"], {"with_a_value": 1, "supply_verified": 1, "temperature_verified": 1})
        for row in rows:
            if row["spec_row"] == "vdd_meas":
                row["extracted_value"] = None
        self.assertEqual(build(envelope(rows))["coverage_5a"]["extracted"],
                         {"with_a_value": 0, "supply_verified": 0, "temperature_verified": 1})

    def test_nonpositive_estimator_preserves_direct_charge(self):
        rows = corner_rows(FF, q=OVER)
        for row in rows:
            if row["spec_row"] == "kick_1k_peak_mv":
                row["extracted_value"] = 0
        direct = self.charge(rows)["extracted"]
        self.assertEqual((direct["points_over_target"], direct["estimator_fc"], direct["direct_over_estimator"]),
                         (1, None, None))

    def test_cli_renders_one_leg_and_alternate_corner_labels(self):
        rows = grid_rows(legs=(False, True), at={FF: {"q": OVER}})
        for row in rows:
            if row["corner_id"] == FF:
                row["corner_id"] = "ff/1.32V/125C"
        report, md = self.cli_report(envelope(rows))
        self.assertEqual(report["row4a_charge"]["extracted"]["points_valid"], 45)
        self.assertIn("No schematic sides could be compared", md)
        self.assertIn("| ff / 1.32 V / 125 C | - | - | - | 24.00 | 26.00 | 26.00 | - / 100.00 |", md)
        # The alternate spelling also identifies the binding point when schematic data exist.
        rows = corner_rows("ff/1.32V/125C", vdd=1.32, temp=125) + corner_rows("unmapped", vdd=1.2, temp=27)
        report, md = self.cli_report(envelope(rows))
        self.assertEqual(report["schematic_leg_vs_dr0003"]["binding_n_fc"]["schematic_leg"], WITHIN[1])
        self.assertIn("| unmapped |", md)

    def test_cli_counts_agreements_and_renders_recorded_provenance(self):
        rows = grid_rows(at={FF: {"klt": {("extracted", "qkick_fc"): "error"}}})
        env = envelope(rows)
        env["testbenches"][0]["sides"]["schematic"] = {"environment": {"engine_host": "local"}}
        r, md = self.cli_report(env)
        self.assertIn("90 sides compared, 90 outside", md)
        self.assertIn("44 of 45 valid points (0 fail, 44 pass, 1 other)", md)
        self.assertIn("**schematic** leg: execution location `local`", md)
        self.assertIn("**extracted** leg: execution location `unknown`", md)
        self.assertEqual(r["legs"]["extracted"]["jobs"], [])
        self.assertNotIn("nothing ran locally", md)
        self.assertNotIn("this agreement", md)

        # Only the measured side can take part in the reference comparison.
        ref = mqt.port_record(REPO / mqt.PORT_RECORD)[0][("ff", 1.32, 125)]
        for row in rows:
            if row["corner_id"] == FF and row["spec_row"] == "qkick_p_fc":
                row["schematic_value"] = None
            if row["corner_id"] == FF and row["spec_row"] == "qkick_n_fc":
                row["schematic_value"] = ref["qkick_n_fc"]
        r, md = self.cli_report(env)
        self.assertIn("89 sides compared, 88 outside", md)
        self.assertEqual(r["schematic_leg_vs_klt_port_record"]["uncompared_sides"],
                         [{"corner": FF, "sides": ["qkick_p_fc"]}])

    def test_cli_writes_new_files_only_and_checks_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            env, stem = Path(tmp) / "envelope.json", Path(tmp) / "row4a"
            env.write_text(json.dumps(envelope(grid_rows())))

            def run(*args):
                return subprocess.run([sys.executable, "-B", str(PEX / "make_row4a_table.py"), *map(str, args)],
                                      capture_output=True, text=True, timeout=120)

            self.assertEqual(run(env, stem).returncode, 0)
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["envelope.json", "row4a.json", "row4a.md"])
            self.assertEqual(run("--check", env, stem).stdout.strip(), "fresh")
            self.assertEqual(run(env, stem).returncode, 2)  # refuses to overwrite
            jp = Path(tmp) / "row4a.json"
            d = json.loads(jp.read_text())
            d["row4a_charge"]["extracted"]["target_verdict"] = "edited"
            jp.write_text(json.dumps(d))
            self.assertEqual(run("--check", env, stem).returncode, 1)
            self.assertEqual(run("--check", env, stem).stdout.strip(), "STALE")
            self.assertEqual(run(env).returncode, 2)


if __name__ == "__main__":
    unittest.main()
