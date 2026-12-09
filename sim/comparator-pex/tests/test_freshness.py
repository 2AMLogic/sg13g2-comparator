"""Issue #123: the post-layout (klt pex) adapter inputs stay derived from their
sources, and `--check` never writes (stdlib only, no PDK / ngspice / klt).

Each case copies the three generators plus exactly the sources they read into a
temporary tree, mutates one thing, and runs the generators as subprocesses, the
way CI and a contributor do:

    python3 sim/comparator-pex/make_reference.py --check
    python3 sim/comparator-pex/make_testbenches.py --check
    python3 sim/comparator-pex/make_requests.py --check

Run locally:

    python3 -m unittest discover -s sim/comparator-pex/tests -p 'test_*.py'
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PEX = "sim/comparator-pex"
sys.dont_write_bytecode = True
sys.path.insert(0, str(REPO / "sim"))
from kltsim import benches  # noqa: E402

GENERATORS = ("make_reference.py", "make_testbenches.py", "make_requests.py")
BENCHES = ("regeneration", "kickback")
# Monte-Carlo rows (issue #61): bench directory -> (netlist fragment, dut/ stem)
MC_BENCHES = {"offset-transient-mc": ("tb_offset_transient_mc.spice", "offset_mc"),
              "transient-noise": ("tb_transient_noise.spice", "noise")}
# The klt sim port benches carried for the instruments the harness benches lack (issue #61):
# Row 4a's direct Q_kick, and Row 5b's full-cycle average power p_avg.
QKICK = "kickback_qkick"
QKICK_BODY = f"{PEX}/dut/tb_{QKICK}.sp"
QKICK_CIRCUIT = "sim/klt-corner-verification/benches/kickback.circuit.spice"
PAVG = "regeneration_pavg"
PAVG_BODY = f"{PEX}/dut/tb_{PAVG}.sp"
PAVG_CIRCUIT = "sim/klt-corner-verification/benches/regeneration.circuit.spice"
PORTS = {QKICK: (QKICK_CIRCUIT, benches.KICKBACK), PAVG: (PAVG_CIRCUIT, benches.REGENERATION)}

# Everything the generators read or check, relative to the repository root.
SOURCES = [
    "design/comparator.spice",
    "sim/dut.json",
    "sim/kltsim/__init__.py",
    "sim/kltsim/benches.py",
    QKICK_CIRCUIT,
    PAVG_CIRCUIT,
    *(f"sim/comparator-{b}/testbench/tb.json" for b in BENCHES),
    *(f"sim/comparator-{b}/testbench/tb_{b}.spice" for b in BENCHES),
    *(f"sim/comparator-{b}/testbench/{n}" for b, (n, _) in MC_BENCHES.items()),
    *(f"sim/comparator-{b}/testbench/tb.json" for b in MC_BENCHES),
]
OUTPUTS = [
    f"{PEX}/dut/comparator.schematic.sp",
    *(f"{PEX}/dut/tb_{b}.sp" for b in BENCHES),
    *(f"{PEX}/requests/{b}.{v}.json" for b in BENCHES for v in ("nominal", "pvt")),
    *(f"{PEX}/dut/tb_{st}.sp" for _, st in MC_BENCHES.values()),
    *(f"{PEX}/requests/{st}.mc{v}.json" for _, st in MC_BENCHES.values() for v in ("", ".probe")),
    QKICK_BODY,
    *(f"{PEX}/requests/{QKICK}.{v}.json" for v in ("nominal", "pvt")),
    PAVG_BODY,
    *(f"{PEX}/requests/{PAVG}.{v}.json" for v in ("nominal", "pvt")),
]


def snapshot(root: Path) -> dict:
    """Every file under root: bytes and mtime (a rewrite of equal bytes still shows)."""
    return {
        str(p.relative_to(root)): (p.read_bytes(), p.stat().st_mtime_ns)
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


class FreshnessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for rel in [*SOURCES, *OUTPUTS, *(f"{PEX}/{g}" for g in GENERATORS)]:
            dst = self.root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / rel, dst)

    # -- helpers -------------------------------------------------------------

    def run_gen(self, gen: str, *args: str) -> subprocess.CompletedProcess:
        # Bytecode writing stays enabled: the snapshot would catch a generator
        # whose import leaves a __pycache__ behind in check mode.
        env = {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}
        return subprocess.run(
            [sys.executable, str(self.root / PEX / gen), *args],
            cwd=self.root, env=env, capture_output=True, text=True, timeout=60,
        )

    def check_all(self) -> dict:
        return {g: self.run_gen(g, "--check") for g in GENERATORS}

    def edit(self, rel: str, old: str, new: str) -> None:
        path = self.root / rel
        text = path.read_text()
        self.assertIn(old, text, f"fixture drift: {old!r} not in {rel}")
        path.write_text(text.replace(old, new, 1))

    def assert_stale(self, gen: str, *rels: str) -> None:
        """`gen --check` fails, names each rel, and writes nothing anywhere."""
        before = snapshot(self.root)
        res = self.run_gen(gen, "--check")
        self.assertNotEqual(res.returncode, 0, f"{gen} --check passed on a stale tree")
        self.assertNotIn("Traceback", res.stderr)
        for rel in rels:
            self.assertIn(rel, res.stderr, f"{gen} did not name {rel}")
        self.assertEqual(snapshot(self.root), before, f"{gen} --check wrote on failure")

    def assert_fresh(self, *gens: str) -> None:
        before = snapshot(self.root)
        for gen in gens or GENERATORS:
            res = self.run_gen(gen, "--check")
            self.assertEqual(res.returncode, 0, f"{gen}: {res.stderr}")
        self.assertEqual(snapshot(self.root), before, "--check wrote on success")

    # -- clean tree ----------------------------------------------------------

    def test_committed_inputs_are_fresh_and_check_writes_nothing(self):
        self.assert_fresh()

    # -- make_requests.py ----------------------------------------------------

    def test_changed_measurement_makes_both_request_variants_stale(self):
        self.edit("sim/comparator-kickback/testbench/tb.json",
                  "meas tran ad_pos max v(ad) from=30n to=45n",
                  "meas tran ad_pos max v(ad) from=31n to=45n")
        self.assert_stale("make_requests.py",
                          f"{PEX}/requests/kickback.nominal.json",
                          f"{PEX}/requests/kickback.pvt.json")
        res = self.run_gen("make_requests.py", "--check")
        self.assertNotIn("regeneration", res.stderr)

    def test_changed_analysis_makes_requests_stale(self):
        tb = self.root / "sim/comparator-regeneration/testbench/tb.json"
        data = json.loads(tb.read_text())
        i = next(i for i, a in enumerate(data["analyses"]) if a.startswith("tran "))
        data["analyses"][i] += "0"
        tb.write_text(json.dumps(data, indent=2) + "\n")
        self.assert_stale("make_requests.py",
                          f"{PEX}/requests/regeneration.nominal.json",
                          f"{PEX}/requests/regeneration.pvt.json")

    def test_mc_requests_follow_the_schematic_bench(self):
        tb = self.root / "sim/comparator-offset-transient-mc/testbench/tb.json"
        data = json.loads(tb.read_text())
        i = next(i for i, a in enumerate(data["analyses"]) if a.strip().startswith("tran "))
        data["analyses"][i] += "0"
        tb.write_text(json.dumps(data, indent=2) + "\n")
        self.assert_stale("make_requests.py",
                          f"{PEX}/requests/offset_mc.mc.json",
                          f"{PEX}/requests/offset_mc.mc.probe.json")
        res = self.run_gen("make_requests.py", "--check")
        self.assertNotIn("noise.mc", res.stderr)

    OFFSET_TB = "sim/comparator-offset-transient-mc/testbench/tb.json"
    OFFSET_REQUESTS = (f"{PEX}/requests/offset_mc.mc.json", f"{PEX}/requests/offset_mc.mc.probe.json")

    def offset_cards(self, root: Path) -> dict:
        return {rel: {m["name"]: m["spice"] for m in json.loads((root / rel).read_text())["measurements"]}
                for rel in self.OFFSET_REQUESTS}

    def edit_let(self, name: str, fn) -> None:
        """Rewrite the right-hand side of the bench's `let <name> =` card by name."""
        tb = self.root / self.OFFSET_TB
        data = json.loads(tb.read_text())
        i = next(i for i, a in enumerate(data["analyses"]) if a.split("=")[0].split() == ["let", name])
        head, _, rhs = data["analyses"][i].partition("=")
        data["analyses"][i] = f"{head}= {fn(rhs.strip())}"
        tb.write_text(json.dumps(data, indent=2) + "\n")

    def insert_let(self, name: str, text: str, after: bool) -> None:
        """Add a `let` card immediately before/after the bench's `let <name> =` card."""
        tb = self.root / self.OFFSET_TB
        data = json.loads(tb.read_text())
        i = next(i for i, a in enumerate(data["analyses"]) if a.split("=")[0].split() == ["let", name])
        data["analyses"].insert(i + 1 if after else i, f"  {text}")
        tb.write_text(json.dumps(data, indent=2) + "\n")

    def test_offset_vos_card_follows_the_bench_expression(self):
        self.edit_let("vos", lambda rhs: f"({rhs}) + 0.001")
        self.assert_stale("make_requests.py", *self.OFFSET_REQUESTS)
        res = self.run_gen("make_requests.py", "--check")
        self.assertNotIn("noise.mc", res.stderr)

    def test_offset_lowcount_card_follows_the_bench_expression(self):
        self.edit_let("lowcount", lambda rhs: f"({rhs}) + 1")
        self.assert_stale("make_requests.py", *self.OFFSET_REQUESTS)

    def test_offset_requests_regenerate_from_the_bench_expression(self):
        self.edit_let("vos", lambda rhs: f"({rhs}) + 0.001")
        new_rhs = next(a.partition("=")[2] for a in json.loads((self.root / self.OFFSET_TB).read_text())["analyses"]
                       if a.split("=")[0].split() == ["let", "vos"])
        self.assertEqual(self.run_gen("make_requests.py").returncode, 0)
        for cards in self.offset_cards(self.root).values():
            self.assertEqual(cards["vos_mv"], f".meas tran vos_mv param='({''.join(new_rhs.split())})*1e3'")
        self.assert_fresh()

    def test_offset_cards_are_the_bench_expressions(self):
        tb = json.loads((REPO / self.OFFSET_TB).read_text())
        lets = {a.split()[1]: a.partition("=")[2] for a in tb["analyses"] if a.strip().startswith("let ")}
        rhs = {name: "".join(text.split()) for name, text in lets.items()}
        for cards in self.offset_cards(REPO).values():
            self.assertEqual(cards["lowcount"], f".meas tran lowcount param='{rhs['lowcount']}'")
            self.assertEqual(cards["vos_mv"], f".meas tran vos_mv param='({rhs['vos']})*1e3'")

    def test_offset_request_needs_the_bench_expressions(self):
        tb = self.root / self.OFFSET_TB
        data = json.loads(tb.read_text())
        data["analyses"] = [a for a in data["analyses"] if not a.strip().startswith("let vos ")]
        tb.write_text(json.dumps(data, indent=2) + "\n")
        res = self.run_gen("make_requests.py", "--check")
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("no `let vos =` card", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_offset_reductions_must_be_unique_assignments(self):
        # A second `let` of the same name can change what the bench measures; the
        # generator must refuse it (naming bench and variable) before writing anything.
        for name, text, after in (("lowcount", "let lowcount = 0", False),
                                  ("vos", "let vos = vos + 0.001", True)):
            with self.subTest(name=name):
                self.insert_let(name, text, after)
                before = snapshot(self.root)
                for args in (("--check",), ()):
                    res = self.run_gen("make_requests.py", *args)
                    self.assertNotEqual(res.returncode, 0, f"{args}: duplicate `let {name}` accepted")
                    self.assertNotIn("Traceback", res.stderr)
                    self.assertIn("comparator-offset-transient-mc/testbench/tb.json", res.stderr)
                    self.assertIn(f"`let {name} =`", res.stderr)
                    self.assertEqual(snapshot(self.root), before, f"{args}: wrote on a duplicate `let {name}`")
                # restore the pristine bench for the next name
                shutil.copy2(REPO / self.OFFSET_TB, self.root / self.OFFSET_TB)

    def test_offset_body_carries_every_level_read(self):
        # The 33 `dlevK` reads feed the request's `lowcount`; without them it
        # errors on both legs (the first 2026-10-31 probe).
        body = (REPO / PEX / "dut/tb_offset_mc.sp").read_text()
        req = json.loads((REPO / PEX / "requests/offset_mc.mc.json").read_text())
        low = next(m for m in req["measurements"] if m["name"] == "lowcount")["spice"]
        for k in range(33):
            self.assertIn(f".meas tran dlev{k} ", body)
            self.assertIn(f"dlev{k}", low)

    def test_mc_request_declares_n_seed_and_mismatch(self):
        for stem, n in (("offset_mc", 60), ("noise", 80)):
            req = json.loads((REPO / PEX / f"requests/{stem}.mc.json").read_text())
            self.assertEqual(req["monte_carlo"], {"n": n, "seed": 20260916, "vary": "mismatch"})

    # -- the klt sim port bench (DR-0002 Row 4a, issue #61) ---------------------

    def test_qkick_request_is_the_klt_port_bench(self):
        for variant, grid in (("nominal", False), ("pvt", True)):
            req = json.loads((REPO / PEX / f"requests/{QKICK}.{variant}.json").read_text())
            bench = benches.KICKBACK
            self.assertEqual(req["measurements"], [m.request_entry() for m in bench.measurements])
            self.assertEqual((req["analysis"], req["models"], req["options"]["timeout_s"]),
                             (bench.analysis, benches.MODELS, bench.timeout_s))
            self.assertEqual(req["netlist"], f"../dut/tb_{QKICK}.sp")
            self.assertEqual(req["corners"]["params"], {"vdd_val": [1.2] if not grid else [1.08, 1.2, 1.32]})
        limits = {m["name"]: m["limits"] for m in req["measurements"] if "limits" in m}
        self.assertEqual(limits["qkick_fc"], {"max": 25.0})  # the DR-0002 Target, as the port encodes it

    def test_qkick_body_is_the_port_circuit_behind_one_include(self):
        lines = (REPO / QKICK_BODY).read_text().splitlines()
        circuit = [l for l in (REPO / QKICK_CIRCUIT).read_text().splitlines()
                   if l.strip() and not l.lstrip().startswith("*")]
        self.assertEqual([l for l in lines if l.lower().startswith(".include")],
                         [".include comparator.schematic.sp"])
        self.assertIn("x1 clk dout doutb ibias vdd vinn vinp vss comparator", lines)
        # every element line of the port, verbatim except the supply source
        swapped = [l for l in circuit if l != "vsup vdd 0 dc 1.2"]
        self.assertEqual([l for l in lines if l in swapped], swapped)
        self.assertIn("vsup vdd 0 dc {vdd_val}", lines)
        self.assertNotIn("vsup vdd 0 dc 1.2", lines)
        for card in ("vkp  apa apa_pin dc 0", "vkn  ana ana_pin dc 0", "Bqp  0 qp i = 'i(vkp)'",
                     "Cqp  qp 0 1p", "Bqn  0 qn i = 'i(vkn)'", "Btchk tcheck 0 v = 'temper'"):
            self.assertIn(card, lines)

    def test_qkick_request_follows_the_port_bench_definition(self):
        self.edit("sim/kltsim/benches.py", 'Meas("qkick_fc", ".meas tran qkick_fc param=\'max(qkick_p_fc,qkick_n_fc)\'", "fC", {"max": 25.0}, "spec")',
                  'Meas("qkick_fc", ".meas tran qkick_fc param=\'max(qkick_p_fc,qkick_n_fc)\'", "fC", {"max": 30.0}, "spec")')
        self.assert_stale("make_requests.py", f"{PEX}/requests/{QKICK}.nominal.json",
                          f"{PEX}/requests/{QKICK}.pvt.json")
        self.assert_fresh("make_testbenches.py")  # a measurement is not the circuit

    def test_qkick_body_follows_the_port_circuit(self):
        self.edit(QKICK_CIRCUIT, "Rqp  qp 0 1e9", "Rqp  qp 0 1e10")
        self.assert_stale("make_testbenches.py", QKICK_BODY)
        self.assert_fresh("make_requests.py")  # the circuit is not the request

    def test_qkick_circuit_supply_must_be_the_one_swept_source(self):
        # klt sim alters `vsup`; the klt-pex requests sweep a vdd_val param instead, so the
        # generator refuses a circuit whose supply source it cannot re-point.
        self.edit(QKICK_CIRCUIT, "vsup vdd 0 dc 1.2", "vsupx vdd 0 dc 1.2")
        res = self.run_gen("make_testbenches.py", "--check")
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("expected exactly one `vsup ... dc <value>` line, found 0", res.stderr)

    # -- the klt sim port regeneration bench (DR-0002 Row 5b, issue #61) ---------

    def test_pavg_request_is_the_klt_port_bench(self):
        bench = benches.REGENERATION
        for variant, grid in (("nominal", False), ("pvt", True)):
            req = json.loads((REPO / PEX / f"requests/{PAVG}.{variant}.json").read_text())
            self.assertEqual(req["measurements"], [m.request_entry() for m in bench.measurements])
            self.assertEqual((req["analysis"], req["models"], req["options"]["timeout_s"]),
                             (bench.analysis, benches.MODELS, bench.timeout_s))
            self.assertEqual(req["netlist"], f"../dut/tb_{PAVG}.sp")
            self.assertEqual(req["corners"]["params"], {"vdd_val": [1.2] if not grid else [1.08, 1.2, 1.32]})
            self.assertNotIn("supply_v", req["corners"])  # the port's two `alter` keys are one param here
            limits = {m["name"] for m in req["measurements"] if "limits" in m}
            # Target bounds and validity gates only: Row 5b has no Target, so klt never grades the power
            self.assertEqual(limits, {"dout_od50_first", "dout_od1_first", "dout_od01_first", "dout_od50_end",
                                      "dout_od1_end", "dout_od01_end", "td_od50_ns", "td_od01_ns", "tau_ps"})
            self.assertEqual(bench.supply_keys, ("vsup", "vsupa"))

    def test_pavg_body_is_the_port_circuit_with_both_supplies_on_vdd_val(self):
        lines = (REPO / PAVG_BODY).read_text().splitlines()
        circuit = [l for l in (REPO / PAVG_CIRCUIT).read_text().splitlines()
                   if l.strip() and not l.lstrip().startswith("*")]
        self.assertEqual([l for l in lines if l.lower().startswith(".include")],
                          [".include comparator.schematic.sp"])
        self.assertIn("x1 clk dout doutb ibias vdd vinn vinp vss comparator", lines)
        # klt sim sweeps both sources together by index; here each takes the swept param
        self.assertEqual([l for l in lines if l.startswith(("vsup ", "vsupa "))],
                         ["vsup  vdd  0 dc {vdd_val}", "vsupa vdda 0 dc {vdd_val}"])
        # instance A alone is on the integrated supply, which is p_avg's own condition
        self.assertIn("iba  vdda ibna dc {dut_ib}", lines)
        self.assertIn("Xa   apa ana clk ibna douta doutba vdda 0 comparator_dut", lines)
        # every other element line of the port, verbatim
        kept = [l for l in circuit if not l.startswith(("vsup ", "vsupa "))]
        self.assertEqual([l for l in lines if l in kept], kept)

    def test_pavg_request_follows_the_port_bench_definition(self):
        self.edit("sim/kltsim/benches.py",
                  ".meas tran p_avg avg par('-v(vdda)*i(vsupa)') from=30n to=60n",
                  ".meas tran p_avg avg par('-v(vdda)*i(vsupa)') from=31n to=60n")
        self.assert_stale("make_requests.py", f"{PEX}/requests/{PAVG}.nominal.json",
                          f"{PEX}/requests/{PAVG}.pvt.json")
        self.assert_fresh("make_testbenches.py")  # a measurement is not the circuit

    def test_pavg_body_follows_the_port_circuit(self):
        # The placeholder DC value is not carried (it becomes vdd_val); the source's net is.
        self.edit(PAVG_CIRCUIT, "vsupa vdda 0 dc 1.2", "vsupa vdd 0 dc 1.2")
        self.assert_stale("make_testbenches.py", PAVG_BODY)
        self.assert_fresh("make_requests.py")  # the circuit is not the request

    def test_pavg_circuit_must_carry_every_supply_the_bench_sweeps(self):
        # A renamed integrated supply would leave instance A on a source the corner never
        # reaches, and p_avg would read another corner's power: refused, not carried.
        self.edit(PAVG_CIRCUIT, "vsupa vdda 0 dc 1.2", "vsupx vdda 0 dc 1.2")
        res = self.run_gen("make_testbenches.py", "--check")
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("expected exactly one `vsupa ... dc <value>` line, found 0", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

    def test_hand_edited_pvt_request_is_stale(self):
        self.edit(f"{PEX}/requests/regeneration.pvt.json", "125", "85")
        self.assert_stale("make_requests.py", f"{PEX}/requests/regeneration.pvt.json")

    def test_missing_request_is_named_and_not_recreated(self):
        (self.root / PEX / "requests/kickback.pvt.json").unlink()
        self.assert_stale("make_requests.py", f"{PEX}/requests/kickback.pvt.json")
        self.assertFalse((self.root / PEX / "requests/kickback.pvt.json").exists())

    # -- make_testbenches.py -------------------------------------------------

    def test_wrapper_bias_mirror_drift_is_stale(self):
        # The XMB card lives in the schematic's comparator_dut wrapper, which
        # the layout does not cover, so make_reference.py cannot see it.
        self.edit("design/comparator.spice",
                  "XMB ibias ibias vss vss sg13_lv_nmos w=10u l=0.5u",
                  "XMB ibias ibias vss vss sg13_lv_nmos w=12u l=0.5u")
        self.assert_fresh("make_reference.py")
        self.assert_stale("make_testbenches.py",
                          f"{PEX}/dut/tb_regeneration.sp", f"{PEX}/dut/tb_kickback.sp")

    def test_wrapper_core_connection_drift_is_stale(self):
        self.edit("design/comparator.spice",
                  "x1 vinp vinn clk ibias dout doutb vdd vss comparator",
                  "x1 vinn vinp clk ibias dout doutb vdd vss comparator")
        self.assert_stale("make_testbenches.py", f"{PEX}/dut/tb_regeneration.sp")

    def test_extra_wrapper_card_is_stale(self):
        self.edit("design/comparator.spice",
                  "x1 vinp vinn clk ibias dout doutb vdd vss comparator",
                  "x1 vinp vinn clk ibias dout doutb vdd vss comparator\n"
                  "Cib ibias vss 1p")
        self.assert_stale("make_testbenches.py", f"{PEX}/dut/tb_kickback.sp")

    def test_wrapper_core_instance_is_emitted_in_extractor_pin_order(self):
        text = (self.root / PEX / "dut/tb_regeneration.sp").read_text()
        self.assertIn("x1 clk dout doutb ibias vdd vinn vinp vss comparator\n", text)

    def test_consumed_dut_parameter_change_is_stale(self):
        self.edit("sim/dut.json", '"dut_ib": 2e-05', '"dut_ib": 3e-05')
        self.assert_stale("make_testbenches.py", f"{PEX}/dut/tb_regeneration.sp")

    def test_source_stimulus_change_is_stale(self):
        self.edit("sim/comparator-kickback/testbench/tb_kickback.spice",
                  ".param rsrc=1k", ".param rsrc=2k")
        self.assert_stale("make_testbenches.py", f"{PEX}/dut/tb_kickback.sp")

    def test_missing_testbench_is_named(self):
        (self.root / PEX / "dut/tb_kickback.sp").unlink()
        self.assert_stale("make_testbenches.py", f"{PEX}/dut/tb_kickback.sp")

    # -- make_reference.py ---------------------------------------------------

    def test_schematic_core_change_is_stale(self):
        self.edit("design/comparator.spice",
                  "XM1 np vinp tail vss sg13_lv_nmos w=12u",
                  "XM1 np vinp tail vss sg13_lv_nmos w=13u")
        self.assert_stale("make_reference.py", f"{PEX}/dut/comparator.schematic.sp")

    def test_missing_reference_is_named(self):
        (self.root / PEX / "dut/comparator.schematic.sp").unlink()
        self.assert_stale("make_reference.py", f"{PEX}/dut/comparator.schematic.sp")

    # -- intentional regeneration -------------------------------------------

    def test_regeneration_restores_freshness(self):
        self.edit("design/comparator.spice",
                  "XMB ibias ibias vss vss sg13_lv_nmos w=10u",
                  "XMB ibias ibias vss vss sg13_lv_nmos w=12u")
        self.edit("sim/comparator-kickback/testbench/tb.json", "from=30n", "from=31n")
        for gen in GENERATORS:
            self.assertEqual(self.run_gen(gen).returncode, 0)
        self.assert_fresh()
        self.assertIn("w=12u l=0.5u",
                      (self.root / PEX / "dut/tb_kickback.sp").read_text())


if __name__ == "__main__":
    unittest.main()
