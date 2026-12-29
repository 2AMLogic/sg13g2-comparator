#!/usr/bin/env python3
"""Render the finger-count / junction split report (issue #686). DIAGNOSTIC only.

    make_split_report.py RAW_DIR <out_stem> [--check]

RAW_DIR holds the stored run (see reports/20261229-issue686-split.md):
  devonly-nominal.json        nominal reproduction, batch
  fingers64_schjunc.json      45-corner leg
  fingers24_drawnjunc.json    45-corner leg
  devonly-pvt.json            the existing 45-corner device-only envelope (issue #61)
  decks.json                  slow-corner restore / sharing deck-list report
  combo.json                  same, for the combined sharing variant
  stdout/<unit id>.log        each deck unit's ngspice stdout
Schematic and full-PEX values come from reports/pex.grid.pvt.20261206.json.
Writes <out_stem>.{json,md}, refusing to overwrite; --check compares instead.
"""
import argparse
import json
import re
import statistics
import sys
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from make_delta_table import load_hashed  # noqa: E402
from make_devonly_report import _gather_dev_corners, _gather_pex_regen  # noqa: E402
from make_split import GROUPS, SLOW  # noqa: E402
from report_writer import write_pair  # noqa: E402

PEX_GRID = HERE / "reports" / "pex.grid.pvt.20261206.json"
NOMINAL_REF = HERE / "reports" / "devonly-nominal-sim.20261011.json"
DELAYS = ("td_a", "td_b", "td_c")
OVERDRIVE = {"td_a": "50 mV", "td_b": "1 mV", "td_c": "0.1 mV"}
LIMITS_NS = {"td_a": 1.5, "td_c": 2.0}  # DR-0002 Row 3 references
LEGS = ("schematic", "fingers64_schjunc", "fingers24_drawnjunc", "devonly", "full_pex")
MEAS = re.compile(r"^(td_[abc]|d[abc]_first|d[abc]_end)\s*=\s*([-+0-9.eE]+)", re.M)


def ns(v):
    return None if v is None else round(v * 1e9, 5)


def sub(a, b):
    return None if a is None or b is None else round(a - b, 5)


def envelope_delays(env, expected):
    """canonical corner -> {td_x: ns}. Refuses anything but `expected` passing corners."""
    rows = _gather_dev_corners(env)
    if len(rows) != expected or any(status != "pass" for _, _, status, _, _ in rows):
        raise ValueError(f"expected {expected} passing corners")
    return {ck: {d: ns(meas[d][0]) for d in DELAYS} for ck, _, _, meas, _ in rows}


def deck_delays(report, stdout_dir):
    """(variant, canonical corner) -> {td_x: ns}; a unit that did not run is refused."""
    out = {}
    for unit in report["units"]:
        if unit["id"].startswith("tailcurrent__"):
            continue
        if unit["status"] != "pass":
            raise ValueError(f"deck unit {unit['id']} status {unit['status']}")
        vid, corner = unit["id"].split("__")
        process, temp, vdd = corner.split("_")
        values = dict(MEAS.findall((stdout_dir / f"{unit['id']}.log").read_text()))
        if "td_a" not in values:
            raise ValueError(f"deck unit {unit['id']} has no td_a")
        out[vid, (process, Decimal(vdd), int(temp))] = {
            d: ns(float(values[d])) if d in values else None for d in DELAYS}
    return out


def summarise(rows):
    out = {}
    for leg in LEGS:
        out[leg] = {}
        for d in DELAYS:
            v = [r[leg][d] for r in rows if r[leg][d] is not None]
            s = {"valid": len(v)}
            if v:
                s.update(min=min(v), median=round(statistics.median(v), 5), max=max(v))
                if d in LIMITS_NS:
                    s["over_limit"] = sum(x > LIMITS_NS[d] for x in v)
            out[leg][d] = s
    return out


def effects(rows):
    """Paired per-corner differences (ns), each with the other factor held."""
    pairs = {
        "fingers, schematic junctions": ("fingers64_schjunc", "schematic"),
        "fingers, drawn junctions": ("devonly", "fingers24_drawnjunc"),
        "junctions, 24 fingers": ("fingers24_drawnjunc", "schematic"),
        "junctions, 64 fingers": ("devonly", "fingers64_schjunc"),
        "both together": ("devonly", "schematic"),
    }
    out = {}
    for label, (a, b) in pairs.items():
        out[label] = {}
        for d in DELAYS:
            v = [x for x in (sub(r[a][d], r[b][d]) for r in rows) if x is not None]
            out[label][d] = {"valid": len(v), "min": min(v), "median": round(statistics.median(v), 5),
                             "max": max(v)}
    return out


def gains(decks, corner):
    """Per group: ns removed from the device-only delay by each kind of change."""
    base = decks["base", corner]
    table = {}
    for g in (*GROUPS, "all"):
        table[g] = {kind: {d: sub(base[d], decks[f"{g}.{kind}", corner][d]) for d in DELAYS}
                    for kind in ("both", "fingers", "junctions", "share")}
    return base, table


def tail_currents(report, stdout_dir):
    """|I| (uA) of MT as one 40 um card and as eight 5 um cards, at the first slow corner."""
    uid = "tailcurrent__{}_{}_{}".format(*SLOW[0])
    if not any(u["id"] == uid and u["status"] == "pass" for u in report["units"]):
        raise ValueError("tail-current unit missing or failed")
    got = dict(re.findall(r"^(i[18]_ref\w+)\s*=\s*([-+0-9.eE]+)", (stdout_dir / f"{uid}.log").read_text(), re.M))
    return [{"reference": ref, "vds_V": v / 10,
             "single_40um_uA": round(abs(float(got[f"i1_{ref}_{v}"])) * 1e6, 2),
             "eight_5um_uA": round(abs(float(got[f"i8_{ref}_{v}"])) * 1e6, 2)}
            for ref in ("ref10", "ref2x5") for v in (2, 6)]


def build(raw: Path):
    pex_doc, pex_sha = load_hashed(PEX_GRID, parse_constant=None)
    pex, pex_ids = _gather_pex_regen(pex_doc)
    hashes = {PEX_GRID.name: pex_sha.removeprefix("sha256:")}
    docs = {}
    for name in ("devonly-nominal", "fingers64_schjunc", "fingers24_drawnjunc", "devonly-pvt", "decks",
                 "combo"):
        doc, sha = load_hashed(raw / f"{name}.json", parse_constant=None)
        docs[name], hashes[f"{name}.json"] = doc, sha.removeprefix("sha256:")

    def values(env):
        return [{m["name"]: m["value"] for m in c["measurements"]} for c in env["corners"]]
    reference = json.loads(NOMINAL_REF.read_text())
    identical = values(docs["devonly-nominal"]) == values(reference)
    if not identical:
        raise ValueError("nominal point does not reproduce the existing device-only record")

    legs = {"devonly": envelope_delays(docs["devonly-pvt"], 45),
            "fingers64_schjunc": envelope_delays(docs["fingers64_schjunc"], 45),
            "fingers24_drawnjunc": envelope_delays(docs["fingers24_drawnjunc"], 45)}
    if any(set(v) != set(pex) for v in legs.values()):
        raise ValueError("legs do not cover the same corners")
    rows = []
    for ck, cid in pex_ids.items():
        row = {"corner_id": cid, "key": ck}
        for leg in ("schematic", "full_pex"):
            row[leg] = {d: ns(pex[ck][d][leg]) for d in DELAYS}
        for leg, table in legs.items():
            row[leg] = table[ck]
        rows.append(row)

    decks = {}
    for name in ("decks", "combo"):
        decks.update(deck_delays(docs[name], raw / "stdout"))
    combos = sorted({v for v, _ in decks if "+" in v})
    probes = ("base.mirror2x5", "all.both.mirror2x5")
    # Controls: the deck route must reproduce the corner-request legs at the slow corners.
    controls, slow = [], []
    by_key = {r["key"]: r for r in rows}
    for process, temp, vdd in SLOW:
        ck = (process, Decimal(str(vdd)), temp)
        for vid, leg in (("base", "devonly"), ("all.both", "schematic"),
                         ("all.fingers", "fingers24_drawnjunc"), ("all.junctions", "fingers64_schjunc")):
            diffs = [abs(x) for x in (sub(decks[vid, ck][d], by_key[ck][leg][d]) for d in DELAYS)
                     if x is not None]
            controls.append({"corner": by_key[ck]["corner_id"], "variant": vid, "leg": leg,
                             "max_abs_diff_ns": max(diffs)})
        base, table = gains(decks, ck)
        slow.append({"corner": by_key[ck]["corner_id"], "base_ns": base, "gain_ns": table,
                     "mirror_probe_ns": {v: decks[v, ck] for v in probes},
                     "combo": {v: {d: sub(base[d], decks[v, ck][d]) for d in DELAYS} for v in combos}})
    worst = max(c["max_abs_diff_ns"] for c in controls)
    if worst > 0.005:
        raise ValueError(f"deck controls differ from the corner-request legs by {worst} ns")

    ranking = sorted(GROUPS, key=lambda g: -slow[0]["gain_ns"][g]["both"]["td_a"])
    remote = {}
    for name in ("devonly-nominal", "fingers64_schjunc", "fingers24_drawnjunc", "decks", "combo"):
        r = (docs[name].get("environment") or {}).get("remote") or {}
        fleet = r.get("fleet") or [r]
        remote[name] = [{k: f.get(k) for k in ("job_id", "runner_klt_version", "client_klt_version",
                                               "instance_type")} for f in fleet]
    for r in rows:
        del r["key"]
    return {"issue": 686, "diagnostic_only": True, "inputs_sha256": hashes, "batch": remote,
            "nominal_reproduced": identical, "summary": summarise(rows), "effects": effects(rows),
            "slow_corners": slow, "ranking": ranking,
            "tail_current": tail_currents(docs["combo"], raw / "stdout"), "controls": controls, "corners": rows}


def fmt(v, sign=False):
    return "no value" if v is None else f"{v:+.3f}" if sign else f"{v:.3f}"


def findings(r):
    e, slow = r["effects"], r["slow_corners"][0]
    mt, probe = slow["gain_ns"]["MT"], slow["mirror_probe_ns"]["base.mirror2x5"]
    t = r["tail_current"][0]
    rest = max((g for g in GROUPS if g != "MT"), key=lambda g: slow["gain_ns"][g]["both"]["td_a"])

    def span(label):
        v = e[label]["td_a"]
        return f"{v['min']:+.3f} to {v['max']:+.3f} ns"
    return [
        "## Findings",
        "",
        f"1. **Fingers cause the slowdown; junction size does not.** On `td_a` over 45 corners, splitting into "
        f"fingers costs {span('fingers, schematic junctions')} with schematic junctions. Changing to drawn "
        f"junctions costs {span('junctions, 24 fingers')} at 24 fingers, so it is a slight speed-up.",
        f"2. **One transistor carries almost all of it.** At the slowest corner, restoring `MT` (the tail "
        f"current source) alone recovers {mt['both']['td_a']:.3f} ns of {slow['gain_ns']['all']['both']['td_a']:.3f} "
        f"ns. The next largest group is `{rest}` at {slow['gain_ns'][rest]['both']['td_a']:.3f} ns.",
        f"3. **The likely mechanism is tail current.** With the testbench's 10 um mirror reference, eight 5 um "
        f"cards pass {t['eight_5um_uA']} uA where one 40 um card passes {t['single_40um_uA']} uA (VDS "
        f"{t['vds_V']} V). Splitting the reference into 5 um cards takes device-only `td_a` from "
        f"{slow['base_ns']['td_a']:.3f} to {probe['td_a']:.3f} ns, still above 1.5 ns.",
        f"4. **Diffusion sharing is not a fix.** The upper-bound estimate with every end strip shared gains "
        f"{slow['gain_ns']['all']['share']['td_a']:.3f} ns on `td_a` at that corner.",
        "",
        "What follows for a later change (not decided here): the target is `MT` and its mirror reference, "
        "not diffusion. The schematic result rests on a single 40 um `MT` card that is not what is drawn. "
        "Whether the PDK model is meant to describe that card is not checked here.",
        "",
    ]


def render(r, stem):
    s, e = r["summary"], r["effects"]
    slow = r["slow_corners"][0]
    out = [
        "# Finger count against junction size in the device-only slowdown (issue #686) -- DIAGNOSTIC",
        "",
        "Not compliance evidence and not a statistic: deterministic transients, no Monte Carlo, no seeds, no "
        "sigma. No layout, sizing or spec change; DR-0002 is unchanged. No routing RC is in any new netlist.",
        "",
        f"Data: `{stem}.json`. Raw envelopes: `reports/20261229-issue686-split.md`.",
        "",
        *findings(r),
        "## Netlists and scaling rule",
        "",
        "| Leg | Fingers | Junctions |",
        "|---|---|---|",
        "| `schematic` (existing) | 24 cards | model defaults |",
        "| `fingers64_schjunc` (new) | 64 drawn cards | schematic totals |",
        "| `fingers24_drawnjunc` (new) | 24 schematic cards | drawn totals |",
        "| `devonly` (existing) | 64 drawn cards | drawn |",
        "",
        "Junctions are totalled per transistor and net. Schematic totals are the model defaults, on each of "
        "drain and source: area `W * 0.34 um`, perimeter `2 * (W + 0.34 um)`. For 64 fingers, every drawn "
        "`AS/AD` (and `PS/PD`) on a transistor's net is multiplied by schematic total / drawn total. For 24 "
        "fingers, the card carries the drawn totals of its drain and source nets. \"Fingers\" here means the "
        "per-card width as well as the count: the model sees 64 narrower devices. Generator: "
        "`make_split.py` (`--check`).",
        "",
        "## Nominal reproduction",
        "",
        "The device-only nominal point (tt, 27 C, 1.20 V) was re-run on batch before any new leg. All "
        "measurements are identical to `reports/devonly-nominal-sim.20261011.json`.",
        "",
        "## 45-corner summary (ns)",
        "",
        "| Leg | " + " | ".join(f"`{d}` ({OVERDRIVE[d]}) min / median / max" for d in DELAYS)
        + " | `td_a` > 1.5 ns | `td_c` > 2.0 ns |",
        "|---|---|---|---|---|---|",
    ]
    for leg in LEGS:
        cells = [(f"{s[leg][d]['min']:.3f} / {s[leg][d]['median']:.3f} / {s[leg][d]['max']:.3f}"
                  if s[leg][d]["valid"] else "no value") for d in DELAYS]
        over = [f"{s[leg][d]['over_limit']}/{s[leg][d]['valid']}" if s[leg][d]["valid"] else "no value"
                for d in LIMITS_NS]
        out.append(f"| `{leg}` | " + " | ".join(cells + over) + " |")
    out += ["", "## Separated effects, 45 corners (ns, paired per corner)", "",
            "| Change | " + " | ".join(f"`{d}` min / median / max" for d in DELAYS) + " |",
            "|---|---|---|---|"]
    for label, row in e.items():
        out.append(f"| {label} | " + " | ".join(
            f"{row[d]['min']:+.3f} / {row[d]['median']:+.3f} / {row[d]['max']:+.3f}" for d in DELAYS) + " |")
    out += ["", "## Ranking by restoring one matched pair at a time", "",
            f"Slowest corner by device-only `td_a`: `{slow['corner']}` ({fmt(slow['base_ns']['td_a'])} ns). "
            f"`td_b` and `td_c` peak at `{r['slow_corners'][1]['corner']}`, shown in the second table.",
            "",
            "A gain is the ns removed from the device-only delay. \"Both\" replaces the pair's drawn cards "
            "with its schematic cards. \"Fingers\" replaces them with 24-finger cards that keep drawn "
            "junction totals. \"Junctions\" keeps the drawn fingers with schematic junction totals. `MT` and "
            "`MSW` have no partner and are restored singly. Single-group effects need not add up: compare "
            "their sum with the `all` row."]
    for sc in r["slow_corners"]:
        g = sc["gain_ns"]
        out += ["", f"### `{sc['corner']}`: device-only "
                + ", ".join(f"`{d}` {fmt(sc['base_ns'][d])}" for d in DELAYS) + " ns", "",
                "| Rank | Group | `td_a` both | `td_a` fingers | `td_a` junctions | `td_b` both | `td_c` both |",
                "|---|---|---|---|---|---|---|"]
        cols = (("both", "td_a"), ("fingers", "td_a"), ("junctions", "td_a"), ("both", "td_b"),
                ("both", "td_c"))
        for i, name in enumerate(r["ranking"], 1):
            out.append(f"| {i} | `{name}` | " + " | ".join(fmt(g[name][k][d], True) for k, d in cols) + " |")
        out.append("| | sum of single groups | " + " | ".join(
            fmt(sum(g[n][k][d] for n in GROUPS), True) for k, d in cols) + " |")
        out.append("| | `all` at once | " + " | ".join(fmt(g["all"][k][d], True) for k, d in cols) + " |")
    out += [
        "", "## Mechanism probe: the bias mirror",
        "",
        "`MT` mirrors `XMB`, a single 10 um card in the testbench wrapper that is not part of the layout. The "
        "probe splits `XMB` into two 5 um cards, the width of one drawn `MT` finger. It changes the testbench "
        "only; it is not a sizing proposal.",
        "",
        "| Corner | Netlist | " + " | ".join(f"`{d}` (ns)" for d in DELAYS) + " |",
        "|---|---|---|---|---|",
    ]
    for sc, c in zip(r["slow_corners"], SLOW):
        probe = sc["mirror_probe_ns"]
        sch = next(x for x in r["corners"] if x["corner_id"] == sc["corner"])["schematic"]
        for label, val in (("schematic, 10 um reference", sch),
                           ("device-only, 10 um reference", sc["base_ns"]),
                           ("device-only, 2 x 5 um reference", probe["base.mirror2x5"]),
                           ("schematic, 2 x 5 um reference", probe["all.both.mirror2x5"])):
            out.append(f"| `{sc['corner']}` | {label} | " + " | ".join(fmt(val[d]) for d in DELAYS) + " |")
    out += [
        "", f"Tail current of `MT` alone at 20 uA bias (`{r['slow_corners'][0]['corner']}`, DC):",
        "", "| Mirror reference | VDS (V) | one 40 um card (uA) | eight 5 um cards (uA) |", "|---|---|---|---|",
    ]
    out += [f"| {'10 um' if t['reference'] == 'ref10' else '2 x 5 um'} | {t['vds_V']} | {t['single_40um_uA']} "
            f"| {t['eight_5um_uA']} |" for t in r["tail_current"]]
    out += [
        "", "## Diffusion-sharing estimate (an estimate, not a layout result)", "",
        "Assumption, relative to the **currently drawn** values (fingers already share diffusion inside each "
        "island): every drain and source terminal of the group's fingers takes the shared-half value, "
        "`AS = AD = W_finger * 0.25 um`, `PS = PD = W_finger + 0.5 um`. Shared terminals are unchanged; an "
        "unshared end strip goes from `W_finger * 0.5 um` and `2 * W_finger + 1 um` to half its area. This "
        "removes every end strip, so it is an upper bound. It does not check that a neighbour on the same "
        "net is placeable, keeps finger count and width, and ignores the change in routing RC and in "
        "matching (matched islands are deliberately not merged today).",
        "", "| Group (rank order) | " + " | ".join(
            f"`{d}` gain at `{sc['corner'].split('/')[0]}` {sc['corner'].split('=')[1]} V"
            for sc in r["slow_corners"] for d in DELAYS) + " |",
        "|---|" + "---|" * 6]
    rows = [(f"`{n}`", [sc["gain_ns"][n]["share"] for sc in r["slow_corners"]]) for n in r["ranking"]]
    rows += [(f"`{v.removesuffix('.share')}` together", [sc["combo"][v] for sc in r["slow_corners"]])
             for v in slow["combo"]]
    rows.append(("`all` groups", [sc["gain_ns"]["all"]["share"] for sc in r["slow_corners"]]))
    for label, per_corner in rows:
        out.append(f"| {label} | " + " | ".join(fmt(c[d], True) for c in per_corner for d in DELAYS) + " |")
    out += ["", "## Controls", "",
            "The restore grid runs as hand-composed decks. Its unmodified and fully restored variants were "
            "compared with the `klt sim` corner-request legs at both corners (largest difference over the "
            "three delays):", "", "| Corner | Deck variant | Leg | max difference (ns) |", "|---|---|---|---|"]
    out += [f"| `{c['corner']}` | `{c['variant']}` | `{c['leg']}` | {c['max_abs_diff_ns']:.5f} |"
            for c in r["controls"]]
    out += ["", "## Per corner (ns)", "",
            "| Corner | " + " | ".join(f"`{d}` sch / f64sj / f24dj / dev" for d in DELAYS) + " |",
            "|---|---|---|---|"]
    for c in r["corners"]:
        out.append(f"| `{c['corner_id']}` | " + " | ".join(
            " / ".join(fmt(c[leg][d]) for leg in LEGS[:4]) for d in DELAYS) + " |")
    out += ["", "## Batch jobs", "", "| Run | Job | Runner klt | Client klt | Instance |", "|---|---|---|---|---|"]
    out += [f"| {k} | `{j['job_id']}` | {j['runner_klt_version']} | {j['client_klt_version']} | "
            f"{j['instance_type']} |" for k, jobs in r["batch"].items() for j in jobs]
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("raw", type=Path)
    ap.add_argument("stem", type=Path)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    try:
        result = build(a.raw)
    except (ValueError, OSError, KeyError) as exc:
        print(f"ERROR: {exc!r}", file=sys.stderr)
        return 1
    return write_pair(result, render, a.stem, a.check)


if __name__ == "__main__":
    sys.exit(main())
