#!/usr/bin/env python3
"""Separate finger count from junction geometry in the device-only leg (issue #686).

DIAGNOSTIC only: no layout change, no sizing change, never compliance evidence.

Inputs: dut/comparator.schematic.sp (24 cards) and dut/comparator.devonly.sp
(64 drawn finger cards). Each finger card maps to exactly one transistor by
model, L, gate net and unordered source/drain net pair.

SCALING RULE. Junctions are totalled per transistor AND net (drawn fingers swap
drain and source): a card's AD/PD belong to its first node, AS/PS to its third.

* Schematic junctions are the model defaults for the 24 cards (ng=1, no
  AS/AD/PS/PD): on each of the drain and source net, area = W * 0.34 um and
  perimeter = 2 * (W + 0.34 um), with W the transistor's total width.
* fingers64_schjunc: the 64 drawn cards (finger W and connectivity unchanged).
  For each transistor, net and quantity (area, perimeter), every terminal on
  that net is multiplied by one factor, schematic total / drawn total. The
  drawn split between fingers is kept; the total becomes the schematic's.
* fingers24_drawnjunc: the 24 schematic cards (w, l, ng=1 unchanged), with
  AS/AD/PS/PD written as the drawn totals on the card's source and drain nets.

In both, no card's perimeter is below its width, so the PSP model's gate-edge /
STI-edge split (SWJUNCAP = 3) is never clamped; the generator refuses otherwise.

    python3 sim/comparator-pex/make_split.py [--check]
        writes the two netlists, their testbenches and 45-corner requests
    python3 sim/comparator-pex/make_split.py --decks DIR
        writes the slow-corner restore / diffusion-sharing deck-list request
    python3 sim/comparator-pex/make_split.py --followup DIR --combo G1,G2,G3
        writes the second deck list: those groups shared together, plus the
        bias-mirror probe (XMB, the testbench's mirror reference, split into
        two 5 um cards like MT's fingers; and the tail current alone)
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from make_reference import emit  # noqa: E402

SCHEMATIC = HERE / "dut" / "comparator.schematic.sp"
DEVONLY = HERE / "dut" / "comparator.devonly.sp"
# The extractor's names for the two series-stack nodes.
ALIASES = {"\\$25": "na", "\\$26": "nb"}
Z1_UM = 0.34  # sg13_lv_* default junction extension
# One group per matched pair, plus the two devices that have no partner.
GROUPS = {
    "M1_M2": ("XM1", "XM2"), "M3_M4": ("XM3", "XM4"), "M5_M6": ("XM5", "XM6"),
    "M7_M8": ("XM7", "XM8"), "M9_M10": ("XM9", "XM10"),
    "MIAP_MIBP": ("XMIAP", "XMIBP"), "MIAN_MIBN": ("XMIAN", "XMIBN"),
    "MNAP1_MNBP1": ("XMNAP1", "XMNBP1"), "MNAP2_MNBP2": ("XMNAP2", "XMNBP2"),
    "MNAN1_MNBN1": ("XMNAN1", "XMNBN1"), "MNAN2_MNBN2": ("XMNAN2", "XMNBN2"),
    "MT": ("XMT",), "MSW": ("XMSW",),
}
LEGS = {"f64sj": "fingers64_schjunc", "f24dj": "fingers24_drawnjunc"}
# Slow corners: td_a peaks at ss/-40C/1.32 V, td_b and td_c at ss/-40C/1.08 V.
SLOW = (("ss", -40, 1.32), ("ss", -40, 1.08))


def um(text):
    """'5U' / '40u' -> micrometres; '2.5P' -> um^2."""
    m = re.fullmatch(r"([0-9.eE+-]+)([uUpP])", text)
    if not m:
        raise ValueError(f"unsupported value: {text}")
    return float(m.group(1))


def cards(path):
    return cards_from(path.read_text().splitlines())


def cards_from(lines):
    out = []
    for line in lines:
        if line[:1] in "Xx":
            tok = line.split()
            out.append({"name": tok[0], "nodes": [ALIASES.get(n, n) for n in tok[1:5]],
                        "model": tok[5],
                        "p": {k.lower(): v for k, v in (t.split("=") for t in tok[6:])}})
    return out


def schematic_cards():
    out = cards(SCHEMATIC)
    for c in out:
        if (c["p"].get("ng"), c["p"].get("m")) != ("1", "1") or set(c["p"]) & {"as", "ad", "ps", "pd"}:
            raise ValueError(f"schematic card is not a default-junction ng=1 m=1 card: {c['name']}")
    return {c["name"]: c for c in out}


def finger_map(sch, fingers):
    """transistor name -> its finger cards. Refuses any ambiguous or leftover card."""
    def key(c):
        d, g, s, b = c["nodes"]
        return (c["model"], round(um(c["p"]["l"]), 6), g, b, frozenset((d, s)))
    index = {}
    for name, c in sch.items():
        if key(c) in index:
            raise ValueError(f"{name} and {index[key(c)]} are indistinguishable")
        index[key(c)] = name
    out = {name: [] for name in sch}
    for f in fingers:
        if key(f) not in index:
            raise ValueError(f"finger {f['name']} matches no schematic transistor")
        out[index[key(f)]].append(f)
    for name, fs in out.items():
        if abs(sum(um(f["p"]["w"]) for f in fs) - um(sch[name]["p"]["w"])) > 1e-9:
            raise ValueError(f"{name}: finger widths do not sum to the schematic width")
    return out


def totals(fs):
    """net -> [area um^2, perimeter um] summed over one transistor's finger cards."""
    t = {}
    for f in fs:
        d, _, s, _ = f["nodes"]
        for net, a, p in ((d, "ad", "pd"), (s, "as", "ps")):
            v = t.setdefault(net, [0.0, 0.0])
            v[0] += um(f["p"][a])
            v[1] += um(f["p"][p])
    return t


def schematic_junction(card):
    w = um(card["p"]["w"])
    return w * Z1_UM, 2 * (w + Z1_UM)


def _junction_card(name, nodes, model, geom, a_s, a_d, p_s, p_d):
    w = um(geom.get("w", geom.get("W")))
    if min(p_s, p_d) < w:
        raise ValueError(f"{name}: perimeter below width, the model would clamp it")
    return (f"{name} {' '.join(nodes)} {model} " + " ".join(f"{k}={v}" for k, v in geom.items())
            + f" AS={a_s:.10g}P AD={a_d:.10g}P PS={p_s:.10g}U PD={p_d:.10g}U")


def drawn_card(f, junction):
    """One finger card with `junction(net, area, perimeter) -> (area, perimeter)` applied."""
    d, _, s, _ = f["nodes"]
    a_d, p_d = junction(d, um(f["p"]["ad"]), um(f["p"]["pd"]))
    a_s, p_s = junction(s, um(f["p"]["as"]), um(f["p"]["ps"]))
    geom = {"L": f["p"]["l"], "W": f["p"]["w"]}
    return _junction_card(f["name"], f["nodes"], f["model"], geom, a_s, a_d, p_s, p_d)


def variant_cards(sch, fmap, name, how):
    """Netlist cards of one transistor:
    drawn (device-only) | schematic | f64sj (junctions restored) |
    f24dj (fingers restored) | share (every drawn terminal at the shared-half value)."""
    s, fs = sch[name], fmap[name]
    if how == "schematic":
        return [f"{name} {' '.join(s['nodes'])} {s['model']} "
                + " ".join(f"{k}={v}" for k, v in s["p"].items())]
    drawn = totals(fs)
    if how == "f24dj":
        d, _, src, _ = s["nodes"]
        geom = {k: s["p"][k] for k in ("w", "l", "ng", "m")}
        return [_junction_card(name, s["nodes"], s["model"], geom,
                               drawn[src][0], drawn[d][0], drawn[src][1], drawn[d][1])]
    if how == "f64sj":
        a, p = schematic_junction(s)
        return [drawn_card(f, lambda net, fa, fp: (fa * a / drawn[net][0], fp * p / drawn[net][1]))
                for f in fs]
    if how == "share":
        # Interior (shared) half of a contact strip, as the drawn cards have it:
        # area = W_finger * 0.25 um, perimeter = W_finger + 0.5 um.
        return [drawn_card(f, lambda net, fa, fp, w=um(f["p"]["w"]): (w * 0.25, w + 0.5))
                for f in fs]
    if how == "drawn":
        return [drawn_card(f, lambda net, fa, fp: (fa, fp)) for f in fs]
    raise ValueError(f"unknown variant: {how}")


def netlist(title, how_by_name):
    sch = schematic_cards()
    fmap = finger_map(sch, cards(DEVONLY))
    head = [l for l in SCHEMATIC.read_text().splitlines() if l.startswith(".subckt")]
    body = [line for name in sch
            for line in variant_cards(sch, fmap, name, how_by_name.get(name, "drawn"))]
    return "\n".join(["* GENERATED by sim/comparator-pex/make_split.py (issue #686) -- DIAGNOSTIC,",
                      f"* not compliance evidence. {title}", *head, *body, ".ends comparator", ""])


def testbench(include, title):
    text = (HERE / "dut" / "tb_regeneration.sp").read_text()
    inc = ".include comparator.schematic.sp"
    if text.count(inc) != 1:
        raise ValueError("tb_regeneration.sp: expected exactly one schematic .include")
    return text.replace(inc, f".include {include}").replace(
        "* regeneration:", f"* regeneration ({title}, issue #686):", 1)


def build():
    names = schematic_cards()
    outs = {}
    for leg, label in LEGS.items():
        dut = f"comparator.{label}.sp"
        outs[HERE / "dut" / dut] = netlist(f"Leg {label}; scaling rule in make_split.py.",
                                           {n: leg for n in names})
        outs[HERE / "dut" / f"tb_regeneration.{label}.sp"] = testbench(dut, f"DIAGNOSTIC {label}")
        req = json.loads((HERE / "requests" / "regeneration.pvt.json").read_text())
        req["netlist"] = f"../dut/tb_regeneration.{label}.sp"
        outs[HERE / "requests" / f"regeneration.{label}.pvt.json"] = json.dumps(req, indent=2) + "\n"
    return outs


def variants():
    """variant id -> {transistor: how}. `restore_*` replace one group of the device-only
    netlist by the schematic card (both), by the 24-finger card with drawn junctions
    (fingers), or by the finger cards with schematic junctions (junctions)."""
    every = [n for g in GROUPS.values() for n in g]
    out = {"base": {}}
    for label, how in (("both", "schematic"), ("fingers", "f24dj"), ("junctions", "f64sj")):
        out[f"all.{label}"] = {n: how for n in every}
        for g, members in GROUPS.items():
            out[f"{g}.{label}"] = {n: how for n in members}
    out["all.share"] = {n: "share" for n in every}
    for g, members in GROUPS.items():
        out[f"{g}.share"] = {n: "share" for n in members}
    return out


MIRROR = "XMB ibias ibias vss vss sg13_lv_nmos w=10u l=0.5u ng=1 m=1\n"
MIRROR_2X5 = "".join(f"XMB{i} ibias ibias vss vss sg13_lv_nmos w=5u l=0.5u ng=1 m=1\n" for i in (1, 2))


def deck_header(process, temp):
    req = json.loads((HERE / "requests" / "regeneration.pvt.json").read_text())
    lib = "$PDK_ROOT/" + req["models"]["pdk"] + "/" + req["models"]["lib"]
    return req, [f'.lib "{lib}" mos_{process}', f".temp {temp}", ".control",
                 *(f"pre_osdi {p}" for p in req["options"]["osdi_preload"]), ".endc"]


def tail_current_deck(process, temp, vdd):
    """MT alone at 20 uA bias: one 40 um card against eight 5 um cards, each mirrored from
    the 10 um single card (ref10) or from two 5 um cards (ref2x5)."""
    _, head = deck_header(process, temp)
    lines = ["* tail current of MT (issue #686) -- DIAGNOSTIC", *head, f"vdd vdd 0 {vdd}"]
    for ref, mirror in (("ref10", MIRROR), ("ref2x5", MIRROR_2X5)):
        lines += [f"i{ref} vdd {ref} dc 20u",
                  mirror.rstrip().replace("XMB", f"XMB{ref}").replace("ibias ibias vss vss", f"{ref} {ref} 0 0")]
        for vds in (0.2, 0.6):
            tag = f"{ref}_{int(vds * 10)}"
            lines += [f"v1{tag} a{tag} 0 {vds}", f"v8{tag} b{tag} 0 {vds}",
                      f"X1{tag} a{tag} {ref} 0 0 sg13_lv_nmos w=40u l=0.5u ng=1 m=1",
                      *(f"X8{tag}_{i} b{tag} {ref} 0 0 sg13_lv_nmos w=5u l=0.5u ng=1 m=1" for i in range(8))]
    lines.append(".tran 1n 10n")
    for ref in ("ref10", "ref2x5"):
        for v in (2, 6):
            lines += [f".meas tran i1_{ref}_{v} find i(v1{ref}_{v}) at=5n",
                      f".meas tran i8_{ref}_{v} find i(v8{ref}_{v}) at=5n"]
    return "\n".join([*lines, ".end", ""])


def compose_deck(dut, process, temp, vdd, mirror=MIRROR):
    """The 45-corner request's testbench, analysis and measurements as one deck."""
    req, head = deck_header(process, temp)
    body = testbench(dut, "DIAGNOSTIC restore deck").replace(".param vdd_val=1.2\n",
                                                             f".param vdd_val={vdd}\n")
    if body.count(MIRROR) != 1:
        raise ValueError("testbench: expected exactly one XMB mirror card")
    return "\n".join([
        body.replace(MIRROR, mirror).rstrip("\n"),
        *head,
        f".tran {req['analysis']['args']}",
        *(m["spice"] for m in req["measurements"]),
        ".end",
        "",
    ])


def write_decks(outdir, combo=()):
    """Without `combo`, the restore grid; with it, the follow-up (combined sharing, mirror probe)."""
    outdir.mkdir(parents=True, exist_ok=False)
    if combo:
        shared = {n: "share" for g in combo for n in GROUPS[g]}
        runs = [("+".join(combo) + ".share", shared, MIRROR),
                ("base.mirror2x5", {}, MIRROR_2X5),
                ("all.both.mirror2x5", variants()["all.both"], MIRROR_2X5)]
    else:
        runs = [(vid, how, MIRROR) for vid, how in variants().items()]
    decks = []
    for vid, how, mirror in runs:
        dut = f"{vid}.dut.sp"
        (outdir / dut).write_text(netlist(f"Variant {vid}.", how))
        for process, temp, vdd in SLOW:
            uid = f"{vid}__{process}_{temp}_{vdd}"
            (outdir / f"{uid}.sp").write_text(compose_deck(dut, process, temp, vdd, mirror))
            decks.append({"id": uid, "deck": f"{uid}.sp", "inputs": [dut]})
    if combo:
        for process, temp, vdd in SLOW:
            uid = f"tailcurrent__{process}_{temp}_{vdd}"
            (outdir / f"{uid}.sp").write_text(tail_current_deck(process, temp, vdd))
            decks.append({"id": uid, "deck": f"{uid}.sp"})
    req = {"engine": "ngspice", "models": {"pdk": "ihp-sg13g2"}, "decks": decks,
           "options": {"timeout_s": 600, "max_workers": 8}, "batch": {"job_timeout_s": 3600}}
    (outdir / "request.json").write_text(json.dumps(req, indent=2) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--decks", type=Path)
    ap.add_argument("--followup", type=Path)
    ap.add_argument("--combo", default="", help="comma-separated group names, with --followup")
    a = ap.parse_args(argv)
    if a.decks:
        write_decks(a.decks)
    elif a.followup:
        combo = tuple(a.combo.split(","))
        if not set(combo) <= set(GROUPS):
            raise ValueError(f"--followup needs --combo from {sorted(GROUPS)}")
        write_decks(a.followup, combo)
    else:
        emit(build(), a.check)


if __name__ == "__main__":
    try:
        main()
    except ValueError as e:
        sys.exit(f"refused: {e}")
