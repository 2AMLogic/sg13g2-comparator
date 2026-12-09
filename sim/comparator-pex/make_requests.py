#!/usr/bin/env python3
"""Emit the `klt sim` request JSONs for the klt-pex run from tb.json.

requests/<row>.nominal.json  one corner (mos_tt / 27 C / 1.20 V) -- single unit, local
requests/<row>.pvt.json      the 45-point PVT grid of the schematic benches
                             (5 process x 3 supply x 3 temp) -- batch only
Measurement cards are the original `meas tran` analyses, verbatim; the derived
`measure` expressions (tau, kick_*_mv, ...) are recomputed from the reported raw
values in the delta table, because klt pex diffs reported measurement names.
The supply is a `corners.params` axis (`vdd_val` is a `.param`, not a source, so
current klt rejects it under `supply_v`); `timeout_s` (600, ~3x the measured 173 s/unit) lets the client split the grid under the fleet's 3600 s whole-job ceiling.

Monte-Carlo rows (issue #61 acceptance row 3), whole latch, mismatch models:
requests/offset_mc.mc.json   N=60 per PVT point, seed 20260916 (the schematic bench's)
requests/noise.mc.json       N=80 per PVT point, seed 20260916 (the schematic bench's)
requests/<row>.mc.probe.json same bench, one point (mismatch tt / 27 C / 1.20 V), N=3 -- the
                             bounded live probe that precedes any grid submit
The per-sample reductions are the original bench's own (`lowcount`, `vos_mv`); the
dlevK reads live in the body as `.meas` cards, as in the schematic klt port.

The klt sim port benches `kickback` and `regeneration` (sim/kltsim/benches.py) are
requests of their own, because those ports carry instruments the harness benches
lack: the direct Q_kick of DR-0002 Row 4a, and the full-cycle average power `p_avg`
of Row 5b. requests/<stem>.{nominal,pvt}.json carry the bench's own analysis,
measurement cards, units and Target limits verbatim, on the klt-pex body
make_testbenches.py derives.

    python3 sim/comparator-pex/make_requests.py [--check]

`--check` writes nothing; it exits non-zero naming every missing or stale
request, nominal and PVT alike (issue #123).
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True  # --check must leave the tree untouched
sys.path.insert(0, str(HERE))  # also under `python3 -I`
from make_reference import emit  # noqa: E402

SIM = HERE.parent
sys.path.insert(0, str(SIM))
from kltsim import benches  # noqa: E402
from make_testbenches import KLT_PORT  # noqa: E402

OSDI = [f"$PDK_ROOT/ihp-sg13g2/libs.tech/ngspice/osdi/{n}"
        for n in ("psp103.osdi", "psp103_nqs.osdi", "r3_cmc.osdi", "mosvar.osdi")]
SECTIONS = ["tt", "ff", "ss", "fs", "sf"]


def corners(grid: bool, suffix: str = "") -> dict:
    """The 45-point PVT grid (5 process x 3 supply x 3 temperature), or one corner
    (mos_tt, 27 C, 1.20 V); `suffix` selects a bench's mismatch sections."""
    if grid:
        return {
            "process": [{"name": s, "sections": [f"mos_{s}{suffix}"]} for s in SECTIONS],
            "params": {"vdd_val": [round(1.2 * (1 + k), 6) for k in (-0.1, 0.0, 0.1)]},
            "temperature_c": [-40, 27, 125],
        }
    return {"process": [{"name": "tt", "sections": [f"mos_tt{suffix}"]}],
            "params": {"vdd_val": [1.2]}, "temperature_c": [27]}


def request(name: str, grid: bool) -> dict:
    tb = json.loads((SIM / f"comparator-{name}/testbench/tb.json").read_text())
    tran = next(a for a in tb["analyses"] if a.startswith("tran "))[5:]
    meas = []
    for a in tb["analyses"]:
        if a.startswith("meas tran "):
            meas.append({"name": a.split()[2], "spice": "." + a})
    return {
        "engine": "ngspice",
        "netlist": f"../dut/tb_{name}.sp",
        "netlist_source": "schematic",
        "models": {"pdk": "ihp-sg13g2", "lib": "libs.tech/ngspice/models/cornerMOSlv.lib"},
        "corners": corners(grid),
        "analysis": {"kind": "tran", "args": tran},
        "measurements": meas,
        "options": {"osdi_preload": OSDI, "timeout_s": 600, "keep_artifacts": False,
                    "stage_model_inputs": True},
    }


SEED = 20260916  # the schematic benches' setseed (tb.json evidence.mc_seed)
MC = {  # stem -> (bench dir, process section suffix, n per point)
    "offset_mc": ("offset-transient-mc", "_mismatch", 60),
    "noise": ("transient-noise", "", 80),
}


def let_rhs(tb_path: Path, analyses: list, name: str) -> str:
    """The right-hand side of the bench's one `let <name> =` card. A second assignment
    could rewrite the value the bench measures, so duplicates are refused, not resolved."""
    rhs_all = []
    for a in analyses:
        head, sep, rhs = a.strip().partition("=")
        if sep and head.split() == ["let", name]:
            rhs_all.append("".join(rhs.split()))
    where = tb_path.relative_to(SIM.parent)
    if not rhs_all:
        sys.exit(f"{where}: no `let {name} =` card in analyses")
    if len(rhs_all) > 1:
        sys.exit(f"{where}: {len(rhs_all)} `let {name} =` cards in analyses; "
                 f"the reduction must be one unique assignment")
    return rhs_all[0]


def mc_request(stem: str, probe: bool) -> dict:
    bench, suffix, n = MC[stem]
    tb_path = SIM / f"comparator-{bench}/testbench/tb.json"
    tb = json.loads(tb_path.read_text())
    tran = next(a.strip() for a in tb["analyses"] if a.strip().startswith("tran "))[5:]
    if stem == "offset_mc":
        lowcount = let_rhs(tb_path, tb["analyses"], "lowcount")
        vos = let_rhs(tb_path, tb["analyses"], "vos")
        meas = [
            {"name": "lowcount", "spice": f".meas tran lowcount param='{lowcount}'",
             "unit": "levels"},
            {"name": "vos_mv",
             "spice": f".meas tran vos_mv param='({vos})*1e3'",
             "unit": "mV"},
            {"name": "vbias_mv", "spice": ".meas tran vbias_mv find par('v(ibn)*1e3') at=5n",
             "unit": "mV"},
        ]
    else:
        meas = [{"name": nm, "spice": f".meas tran {nm} find par('v({node})/v(vdd)') at=5n",
                 "unit": "V/V"}
                for nm, node in (("d_zero", "dout0"), ("d_plus", "dout1"), ("d_minus", "dout2"))]
    if probe:
        corners_ = corners(False, suffix)
        n = 3
    else:
        corners_ = corners(True, suffix)
    return {
        "engine": "ngspice",
        "netlist": f"../dut/tb_{stem}.sp",
        "netlist_source": "schematic",
        "models": {"pdk": "ihp-sg13g2", "lib": "libs.tech/ngspice/models/cornerMOSlv.lib"},
        "corners": corners_,
        "analysis": {"kind": "tran", "args": tran},
        "measurements": meas,
        "options": {"osdi_preload": OSDI, "timeout_s": 900, "keep_artifacts": False,
                    "stage_model_inputs": True},
        "monte_carlo": {"n": n, "seed": SEED, "vary": "mismatch"},
    }


def klt_port_request(stem: str, grid: bool) -> dict:
    """A klt sim port bench as a klt-pex request: everything is the bench's own
    (sim/kltsim/benches.py) -- models, analysis, measurement cards with their units and
    Target limits, and the per-unit timeout."""
    bench = benches.BENCHES[KLT_PORT[stem]]
    return {
        "engine": "ngspice",
        "netlist": f"../dut/tb_{stem}.sp",
        "netlist_source": "schematic",
        "models": dict(benches.MODELS),
        "corners": corners(grid),
        "analysis": dict(bench.analysis),
        "measurements": [m.request_entry() for m in bench.measurements],
        "options": {"osdi_preload": OSDI, "timeout_s": bench.timeout_s, "keep_artifacts": False,
                    "stage_model_inputs": True},
    }


if __name__ == "__main__":
    outputs = {HERE / "requests" / f"{name}.{'pvt' if grid else 'nominal'}.json":
               json.dumps(request(name, grid), indent=2) + "\n"
               for name in ("regeneration", "kickback") for grid in (False, True)}
    outputs.update({HERE / "requests" / f"{stem}.mc{'.probe' if probe else ''}.json":
                    json.dumps(mc_request(stem, probe), indent=2) + "\n"
                    for stem in MC for probe in (False, True)})
    outputs.update({HERE / "requests" / f"{stem}.{'pvt' if grid else 'nominal'}.json":
                    json.dumps(klt_port_request(stem, grid), indent=2) + "\n"
                    for stem in KLT_PORT for grid in (False, True)})
    emit(outputs, "--check" in sys.argv)
