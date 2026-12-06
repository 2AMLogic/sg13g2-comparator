#!/usr/bin/env python3
"""Derive the klt-pex testbench bodies in dut/ from the committed whole-latch
benches in sim/comparator-*/testbench/ (stimulus lines verbatim).

What changes, and why (see README.md):
  * exactly one `.include` (the schematic `comparator` core) -- the line klt pex
    re-points at the extraction;
  * the `comparator_dut` wrapper (bias mirror XMB + the core) is defined inline,
    because the layout covers only the core `comparator` cell. It is derived
    from the `.subckt comparator_dut` block of design/comparator.spice: header
    and non-core cards (XMB) verbatim, and the core instance's nets re-ordered
    to the extractor's pin order (make_reference.PINS), since the extracted
    `comparator` is instantiated positionally;
  * per-level `meas tran dlevK` reads of the offset staircase (tb.json analyses) are
    emitted as body `.meas` cards;
  * `.param`s the harness would have supplied (vdd_val, dut_ib, dut_vcm) are
    stated, and the .options of the original tb.json are carried.

A klt sim port bench (sim/kltsim/benches.py; KLT_PORT below) is carried the
same way: its circuit's element lines verbatim behind the same prelude and
wrapper, with each of its supply sources taking `vdd_val`. That port is
where the direct Q_kick instrument of DR-0002 Row 4a lives (`kickback`),
and where the full-cycle average power of Row 5b lives (`regeneration`),
(issue #61).

    python3 sim/comparator-pex/make_testbenches.py [--check]

`--check` writes nothing; it exits non-zero naming every missing or stale
output (issue #123).
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True  # --check must leave the tree untouched
sys.path.insert(0, str(HERE))  # also under `python3 -I`
import make_reference  # noqa: E402
from make_reference import PINS, emit, subckt  # noqa: E402

SIM = HERE.parent
sys.path.insert(0, str(SIM))
from kltsim import benches  # noqa: E402

PRELUDE = """\
* {name}: klt-pex body derived from sim/comparator-{name}/testbench/ by make_testbenches.py
* Stimulus/probe lines are verbatim from the original fragment.
.include comparator.schematic.sp
.param vdd_val=1.2
.param dut_ib={dut_ib}
.param dut_vcm={dut_vcm}
{extra}* comparator_dut wrapper (design/comparator.spice): bias mirror + the core cell.
* The mirror XMB is NOT in the layout; it is the same device on both legs.
"""


def wrapper() -> str:
    """The schematic's `comparator_dut` wrapper, with its core instance
    re-pinned to the extractor's order."""
    src = make_reference.SRC.relative_to(make_reference.ROOT)
    core_pins, _ = subckt("comparator")
    pins, body = subckt("comparator_dut")
    cores = [i for i, l in enumerate(body) if l.split()[-1:] == ["comparator"]]
    if len(cores) != 1:
        sys.exit(f"{src}: expected exactly one `comparator` instance in "
                 f".subckt comparator_dut, found {len(cores)}")
    card = body[cores[0]].split()
    nets = card[1:-1]
    if len(nets) != len(core_pins):
        sys.exit(f"{src}: comparator_dut's core instance has {len(nets)} nets, "
                 f"the core declares {len(core_pins)} pins")
    by_pin = dict(zip(core_pins, nets))
    body[cores[0]] = " ".join([card[0], *(by_pin[p] for p in PINS), "comparator"])
    return "\n".join([".subckt comparator_dut " + " ".join(pins), *body,
                      ".ends comparator_dut", ""])


# bench directory (sim/comparator-<bench>) -> dut/tb_<stem>.sp; the first two are the
# deterministic rows, the last two the Monte-Carlo rows (issue #61 acceptance row 3)
BENCHES = {"regeneration": "regeneration", "kickback": "kickback",
           "offset-transient-mc": "offset_mc", "transient-noise": "noise"}


def build(name: str) -> str:
    tb = json.loads((SIM / f"comparator-{name}/testbench/tb.json").read_text())
    dut = json.loads((SIM / "dut.json").read_text())["params"]
    frag = (SIM / f"comparator-{name}/testbench/{tb['netlist']}").read_text().splitlines()
    body = [l for l in frag if l.strip() and not l.lstrip().startswith("*")]
    # tb.json "params" (e.g. the calibrated trnoise() source) are stated like the
    # harness would; "options" (if any) are carried verbatim
    extra = "".join(f".param {k}={v}\n" for k, v in tb.get("params", {}).items())
    if tb.get("options"):
        extra += ".options " + " ".join(tb["options"]) + "\n"
    # per-level decision reads: in the original bench they sit in the control loop
    # (tb.json analyses), where klt cannot see them; here they are body `.meas`
    # cards so the request's `lowcount` / `vos_mv` can reduce them per sample
    body += ["." + a.strip() for a in tb["analyses"] if a.strip().startswith("meas tran dlev")]
    head = PRELUDE.format(name=name, dut_ib=dut["dut_ib"], dut_vcm=dut["dut_vcm"],
                          extra=extra)
    return head + wrapper() + "\n".join(body) + "\n"


# dut/tb_<stem>.sp -> klt sim port bench name (sim/kltsim/benches.py BENCHES)
KLT_PORT = {"kickback_qkick": "kickback", "regeneration_pavg": "regeneration"}
KLT_PORT_PRELUDE = """\
* {stem}: klt-pex body derived from the klt sim port bench `{bench}` by make_testbenches.py
* ({circuit}; sim/kltsim/benches.py).
* Element lines are verbatim; {supply_note}
.include comparator.schematic.sp
.param vdd_val=1.2
.param dut_ib={dut_ib}
.param dut_vcm={dut_vcm}
* comparator_dut wrapper (design/comparator.spice): bias mirror + the core cell.
* The mirror XMB is NOT in the layout; it is the same device on both legs.
"""


def supply_note(keys):
    """How many of the port's supply sources take `vdd_val`, and how klt sim reaches them."""
    alters = " / ".join(f"alter {k}=<V>" for k in keys)
    what = "the supply source" if len(keys) == 1 else f"the {len(keys)} supply sources"
    them = "it" if len(keys) == 1 else "them"
    return (f"only {what} take{'s' if len(keys) == 1 else ''} vdd_val, the axis the klt-pex\n"
            f"* requests sweep (klt sim reaches {them} with `{alters}` instead).")


def build_klt_port(stem: str) -> str:
    bench = benches.BENCHES[KLT_PORT[stem]]
    circuit = f"sim/klt-corner-verification/benches/{bench.circuit}"
    lines = [l for l in (SIM.parent / circuit).read_text().splitlines()
             if l.strip() and not l.lstrip().startswith("*")]
    dut = json.loads((SIM / "dut.json").read_text())["params"]
    head = KLT_PORT_PRELUDE.format(stem=stem, bench=bench.name, circuit=circuit,
                                   dut_ib=dut["dut_ib"], dut_vcm=dut["dut_vcm"],
                                   supply_note=supply_note(bench.supply_keys))
    for key in bench.supply_keys:
        pat = re.compile(rf"(?P<head>{re.escape(key)}\s+\S+\s+\S+\s+dc\s+)\S+")
        hits = [i for i, l in enumerate(lines) if pat.fullmatch(l)]
        if len(hits) != 1:
            sys.exit(f"{circuit}: expected exactly one `{key} ... dc <value>` line, found {len(hits)}")
        lines[hits[0]] = pat.sub(r"\g<head>{vdd_val}", lines[hits[0]])
    return head + wrapper() + "\n".join(lines) + "\n"


if __name__ == "__main__":
    outputs = {HERE / "dut" / f"tb_{stem}.sp": build(name) for name, stem in BENCHES.items()}
    outputs.update({HERE / "dut" / f"tb_{stem}.sp": build_klt_port(stem) for stem in KLT_PORT})
    emit(outputs, "--check" in sys.argv)
