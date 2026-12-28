#!/usr/bin/env python3
"""Render the three-leg DIAGNOSTIC attribution report (issue #191, issue #61).

Single-corner historical mode (issue #191):
  make_devonly_report.py <devonly_sim.json> <pex_nominal.json> <devonly_pvt_sim.json> <out_stem>

45-corner PVT attribution mode (issue #61, option a):
  make_devonly_report.py --pvt [--check] <devonly_pvt.json> <pex_grid.json> <out_stem> [--probe <probe.json>]

Writes <out_stem>.json and <out_stem>.md (new files only; refuses to overwrite).
--check regenerates in memory and compares with the committed pair without writing.

Legs (same regeneration stimulus and wrapper):
  schematic, extracted-device-only, full PEX. The device-representation and
  routing increments are conditional differences in a nonlinear circuit, not a
  unique additive physical decomposition. Deterministic transients: no MC,
  no seeds, no sigma, no compliance claim, no separation of finger count from
  drawn junction geometry.
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from make_delta_table import canonical, in_grid, load_hashed, state
from report_writer import write_pair

DELAYS = {"td_a": "50 mV overdrive", "td_b": "1 mV overdrive", "td_c": "0.1 mV overdrive"}
STATES = ("da_first", "db_first", "dc_first", "da_end", "db_end", "dc_end")
EXTRACTION_SCOPE = (
    "lumped model: one series R per net terminal, one ground C per net, vertical-overlap "
    "coupling only; no lateral coupling, no distributed RC, quasi-static. The device-only leg "
    "keeps all 64 fingers (model, W, L, AS, AD, PS, PD verbatim) and removes 252 terminal R "
    "(collapsed to parent nets), 16 ground C and 52 coupling C. The bias mirror XMB is "
    "outside the layout and identical on all legs. All SPICE elements of "
    "layout/comparator/comparator.pex.spice (sha256 9bd443be...980a, the source of "
    "dut/comparator.devonly.sp) are identical to the netlist extracted from the current GDS "
    "in pex.grid.pvt.20261206.json (sha256 b313a02d...b51d47; differing by one header comment line)."
)
DR0002_LIMITS_NS = {"td_a": 1.5, "td_c": 2.0}


def fmt(v, unit=1e-9):
    return "no value" if v is None else f"{v / unit:.3f} ns"


def fmt_signed(v, unit=1e-9):
    return "no value" if v is None else f"{v / unit:+.3f} ns"


def fmt_pct(v):
    return "n/a" if v is None else f"{v:.1f} %"


def fmt_state(v, st):
    if v is None:
        return "missing"
    if st == "high":
        return f"{v:.6f} ({st})" if v < 1.0 else f"1 ({st})"
    return f"{v:.2e} ({st})"


def _rel(path: Path) -> str:
    p = path.resolve()
    try:
        return p.relative_to(REPO.resolve()).as_posix()
    except ValueError:
        return p.name


STORE_RUN = "20261213-issue61-devonly"
STORE_PREFIX = f"sim/comparator-pex/reports/{STORE_RUN}"
STORE_MANIFEST = f"manifests/artifacts/comparator-pex-{STORE_RUN}.manifest.json"
RESTORE_DIR = "sim/.work/restore"


def _store_entries():
    """The committed artifact manifest's entries by name -> sha256 ({} if the manifest is absent)."""
    try:
        doc = json.loads((REPO / STORE_MANIFEST).read_text())
    except (OSError, ValueError):
        return {}
    return {e["name"]: e["sha256"] for e in doc.get("entries", [])}


def _stored(path: Path, sha256: str) -> str:
    """Name an input by its stored name only when the manifest holds the exact bytes just parsed (`sha256`: bare hex).

    A basename match is not enough: a different run's envelope may share a basename. Any other
    input (a local or historical file) keeps its own path, so its provenance is never
    attributed to this run's manifest.
    """
    name = f"{STORE_PREFIX}/{Path(path).name}"
    if _is_stored(name, sha256):
        return name
    return _rel(path)


def _read_envelope(path: Path):
    """`(document, bare sha256 hex)` from ONE read of an input envelope (issue #672): the document, the digest the
    record reports and the manifest check that names it all describe the same bytes, even when the file is replaced
    on disk right after the read. The digest carries no prefix because the record and the manifest's entries carry
    none, and json's own decoding of non-finite constants is kept as `json.loads(read_text())` had it."""
    document, digest = load_hashed(path, parse_constant=None)
    return document, digest.removeprefix("sha256:")


def _is_stored(name: str, sha256: str) -> bool:
    """The manifest holds `name` with exactly these bytes. The name alone proves nothing: a local file sitting at a
    manifest-listed path is recorded under that same name whatever it contains."""
    return _store_entries().get(name) == sha256


def _restore_cmds(names):
    """One `klt artifact get MANIFEST#NAME -o FILE` per stored name (the pinned klt has no --all)."""
    return [
        f'mkdir -p "{RESTORE_DIR}/{Path(n).parent.as_posix()}" && '
        f'klt artifact get "{STORE_MANIFEST}#{n}" -o "{RESTORE_DIR}/{n}"'
        for n in names
    ]


def _ranged(items):
    if not items:
        return None
    lo = min(items, key=lambda x: x[1])
    hi = max(items, key=lambda x: x[1])
    med = statistics.median(v for _, v in items)
    return {
        "min": [lo[0], round(lo[1], 6)],
        "median": round(med, 6),
        "max": [hi[0], round(hi[1], 6)],
    }


def _classify_larger(inc_dev, inc_rt):
    if inc_dev is None or inc_rt is None:
        return None
    if (inc_dev < 0) != (inc_rt < 0) and inc_dev != 0 and inc_rt != 0:
        return "opposite_signs"
    if abs(inc_dev) > abs(inc_rt):
        return "device_only"
    if abs(inc_rt) > abs(inc_dev):
        return "routing_rc"
    return "tie"


def _extract_shards(env):
    remote = (env.get("environment") or {}).get("remote") or {}
    fleet = remote.get("fleet")
    entries = fleet if isinstance(fleet, list) and fleet else ([remote] if remote.get("job_id") else [])
    shards = []
    for f in entries:
        wenv = f.get("worker_environment") or {}
        shards.append({
            "job_id": f.get("job_id"),
            "state": f.get("state"),
            "exit_code": f.get("exit_code"),
            "elapsed_seconds": f.get("elapsed_seconds"),
            "instance_type": f.get("instance_type"),
            "ami_id": f.get("ami_id"),
            "runner_klt_version": f.get("runner_klt_version"),
            "client_klt_version": f.get("client_klt_version"),
            "runner_compatibility": f.get("runner_compatibility"),
            "runner_request_features_status": (f.get("runner_request_features") or {}).get("status"),
            "pdk_stamp_comparison": (wenv.get("pdk_stamp_comparison") or {}).get("status"),
            "engine_build_comparison": (wenv.get("engine_build_comparison") or {}).get("status"),
        })
    return shards


def _gather_pex_regen(pex):
    delta = pex.get("delta")
    if not isinstance(delta, list):
        raise ValueError("pex envelope missing delta[] list")
    by_canon = {}
    cid_by_canon = {}
    for i, r in enumerate(delta):
        if not isinstance(r, dict) or "spec_row" not in r or "corner_id" not in r:
            raise ValueError(f"pex delta[{i}] missing spec_row or corner_id")
        parts = r["spec_row"].split(".")
        if parts[0] != "regeneration":
            continue
        meas = parts[-1]
        cid = r["corner_id"]
        ck = canonical(cid)
        prev_cid = cid_by_canon.setdefault(ck, cid)
        if prev_cid != cid:
            raise ValueError(f"pex duplicate physical corner: {prev_cid} vs {cid}")
        cmap = by_canon.setdefault(ck, {})
        if meas in cmap:
            raise ValueError(f"pex duplicate measurement {meas} at {cid}")
        err = r.get("error") or {}
        cmap[meas] = {
            "schematic": r.get("schematic_value"),
            "full_pex": r.get("extracted_value"),
            "status": r.get("status"),
            "schematic_status": r.get("schematic_status"),
            "extracted_status": r.get("extracted_status"),
            "error_message": err.get("message") if isinstance(err, dict) else None,
        }
    return by_canon, cid_by_canon


def _gather_dev_corners(dev):
    corners = dev.get("corners")
    if not isinstance(corners, list) or not corners:
        raise ValueError("device-only envelope missing non-empty corners[] list")
    ordered = []
    seen = {}
    for i, c in enumerate(corners):
        if not isinstance(c, dict) or "corner_id" not in c:
            raise ValueError(f"dev corners[{i}] missing corner_id")
        cid = c["corner_id"]
        ck = canonical(cid)
        if ck in seen:
            raise ValueError(f"dev duplicate physical corner: {seen[ck]} vs {cid}")
        seen[ck] = cid
        meas = {}
        for m in c.get("measurements") or []:
            meas[m["name"]] = (m.get("value"), m.get("status"))
        ordered.append((ck, cid, c.get("status"), meas, c.get("diagnostics") or []))
    return ordered


def _check_non_negative(name, leg, cid, val):
    if val is not None and val < 0:
        raise ValueError(f"negative delay {name} on {leg} at {cid}: {val}")


def _slice_summary(rows, key_fn):
    groups = {}
    for r in rows:
        k = key_fn(r)
        if k is not None:
            groups.setdefault(k, []).append(r)
    out = {}
    for k, grp in groups.items():
        inc_d = [(r["corner_id"], r["delays"]["td_a"]["schematic_to_device_only"] * 1e9)
                 for r in grp if r["delays"]["td_a"]["schematic_to_device_only"] is not None]
        inc_r = [(r["corner_id"], r["delays"]["td_a"]["device_only_to_full_pex"] * 1e9)
                 for r in grp if r["delays"]["td_a"]["device_only_to_full_pex"] is not None]
        shares = [(r["corner_id"], r["delays"]["td_a"]["device_only_share_pct"])
                  for r in grp if r["delays"]["td_a"]["device_only_share_pct"] is not None]
        out[str(k)] = {
            "corners": len(grp),
            "device_only_larger_count": sum(1 for r in grp if r["delays"]["td_a"]["larger_increment"] == "device_only"),
            "routing_rc_larger_count": sum(1 for r in grp if r["delays"]["td_a"]["larger_increment"] == "routing_rc"),
            "schematic_to_device_only_ns": _ranged(inc_d),
            "device_only_to_full_pex_ns": _ranged(inc_r),
            "device_only_share_pct": _ranged(shares),
        }
    return out


def render_pvt(dev_path, pex_path, probe_path=None):
    """Build the structured 45-corner three-leg diagnostic attribution report."""
    dev_path = Path(dev_path)
    pex_path = Path(pex_path)
    dev, dev_sha = _read_envelope(dev_path)
    pex, pex_sha = _read_envelope(pex_path)
    dev_name = _stored(dev_path, dev_sha)

    pex_by_canon, pex_cid_by_canon = _gather_pex_regen(pex)
    dev_ordered = _gather_dev_corners(dev)
    dev_by_canon = {ck: (cid, st, meas, diags) for ck, cid, st, meas, diags in dev_ordered}

    all_keys = [ck for ck, _, _, _, _ in dev_ordered]
    for ck in pex_by_canon:
        if ck not in dev_by_canon:
            all_keys.append(ck)

    corner_rows = []
    for ck in all_keys:
        dev_entry = dev_by_canon.get(ck)
        pex_entry = pex_by_canon.get(ck, {})
        cid = dev_entry[0] if dev_entry is not None else pex_cid_by_canon[ck]
        dev_status = dev_entry[1] if dev_entry is not None else "missing"
        dev_meas = dev_entry[2] if dev_entry is not None else {}
        dev_diags = dev_entry[3] if dev_entry is not None else []
        proc = ck[0] if len(ck) == 3 and ck[0] != "raw" else None
        vdd_v = float(ck[1]) if len(ck) == 3 and ck[0] != "raw" else None
        temp_c = ck[2] if len(ck) == 3 and ck[0] != "raw" else None

        delays = {}
        for m in DELAYS:
            pm = pex_entry.get(m, {})
            s = pm.get("schematic")
            x = pm.get("full_pex")
            d = dev_meas[m][0] if m in dev_meas else None
            _check_non_negative(m, "schematic", cid, s)
            _check_non_negative(m, "device_only", cid, d)
            _check_non_negative(m, "full_pex", cid, x)
            inc_dev = None if (s is None or d is None) else (d - s)
            inc_rt = None if (d is None or x is None) else (x - d)
            tot = None if (s is None or x is None) else (x - s)
            share = None if (inc_dev is None or tot is None or tot == 0) else round(100.0 * inc_dev / tot, 2)
            missing = {}
            if s is None:
                missing["schematic"] = "no value in pex envelope"
            if d is None:
                diag_msg = "; ".join(
                    str(dg.get("message") or dg.get("code") or dg) for dg in dev_diags
                )
                missing["device_only"] = diag_msg or f"no value in device-only envelope (corner status: {dev_status})"
            if x is None:
                msg = pm.get("error_message")
                if m == "td_c" and state((pex_entry.get("dc_first") or {}).get("full_pex")) == "high":
                    extra = "dc_first already high before the input flip"
                    missing["full_pex"] = f"{msg} ({extra})" if msg else extra
                else:
                    missing["full_pex"] = msg or "no value in pex envelope"
            delays[m] = {
                "schematic": s,
                "device_only": d,
                "full_pex": x,
                "schematic_to_device_only": inc_dev,
                "device_only_to_full_pex": inc_rt,
                "schematic_to_full_pex": tot,
                "device_only_share_pct": share,
                "larger_increment": _classify_larger(inc_dev, inc_rt),
                "missing_reasons": missing,
            }

        states = {}
        for m in STATES:
            pm = pex_entry.get(m, {})
            s = pm.get("schematic")
            x = pm.get("full_pex")
            d = dev_meas[m][0] if m in dev_meas else None
            states[m] = {
                "schematic": s,
                "schematic_state": state(s),
                "device_only": d,
                "device_only_state": state(d),
                "full_pex": x,
                "full_pex_state": state(x),
            }

        corner_rows.append({
            "corner_id": cid,
            "in_grid": in_grid(cid),
            "process": proc,
            "vdd_v": vdd_v,
            "temperature_c": temp_c,
            "dev_corner_status": dev_status,
            "dev_diagnostics": [
                {"code": dg.get("code"), "message": dg.get("message")}
                for dg in dev_diags if isinstance(dg, dict)
            ],
            "delays": delays,
            "states": states,
        })

    summary = {}
    for m in DELAYS:
        s_ns = [(r["corner_id"], r["delays"][m]["schematic"] * 1e9)
                for r in corner_rows if r["delays"][m]["schematic"] is not None]
        d_ns = [(r["corner_id"], r["delays"][m]["device_only"] * 1e9)
                for r in corner_rows if r["delays"][m]["device_only"] is not None]
        x_ns = [(r["corner_id"], r["delays"][m]["full_pex"] * 1e9)
                for r in corner_rows if r["delays"][m]["full_pex"] is not None]
        inc_d_ns = [(r["corner_id"], r["delays"][m]["schematic_to_device_only"] * 1e9)
                    for r in corner_rows if r["delays"][m]["schematic_to_device_only"] is not None]
        inc_r_ns = [(r["corner_id"], r["delays"][m]["device_only_to_full_pex"] * 1e9)
                    for r in corner_rows if r["delays"][m]["device_only_to_full_pex"] is not None]
        tot_ns = [(r["corner_id"], r["delays"][m]["schematic_to_full_pex"] * 1e9)
                  for r in corner_rows if r["delays"][m]["schematic_to_full_pex"] is not None]
        shares = [(r["corner_id"], r["delays"][m]["device_only_share_pct"])
                  for r in corner_rows if r["delays"][m]["device_only_share_pct"] is not None]
        all3 = [r for r in corner_rows
                if r["delays"][m]["schematic"] is not None
                and r["delays"][m]["device_only"] is not None
                and r["delays"][m]["full_pex"] is not None]
        entry = {
            "total_corners": len(corner_rows),
            "schematic_valid": len(s_ns),
            "device_only_valid": len(d_ns),
            "full_pex_valid": len(x_ns),
            "all_three_valid": len(all3),
            "device_only_missing": len(corner_rows) - len(d_ns),
            "full_pex_missing": len(corner_rows) - len(x_ns),
            "device_only_to_full_pex_valid": len(inc_r_ns),
            "schematic_ns": _ranged(s_ns),
            "device_only_ns": _ranged(d_ns),
            "full_pex_ns": _ranged(x_ns),
            "schematic_to_device_only_ns": _ranged(inc_d_ns),
            "device_only_to_full_pex_ns": _ranged(inc_r_ns),
            "schematic_to_full_pex_ns": _ranged(tot_ns),
            "device_only_share_pct": _ranged(shares),
            "device_only_larger_count": sum(1 for r in corner_rows if r["delays"][m]["larger_increment"] == "device_only"),
            "routing_rc_larger_count": sum(1 for r in corner_rows if r["delays"][m]["larger_increment"] == "routing_rc"),
            "tie_count": sum(1 for r in corner_rows if r["delays"][m]["larger_increment"] == "tie"),
            "opposite_signs_count": sum(1 for r in corner_rows if r["delays"][m]["larger_increment"] == "opposite_signs"),
        }
        if m in DR0002_LIMITS_NS:
            lim = DR0002_LIMITS_NS[m]
            entry["dr0002_reference"] = {
                "limit_ns": lim,
                "note": "diagnostic comparison against ratified DR-0002 Row 3 bound only; bounds unchanged, not compliance evidence",
                "schematic_exceeds_count": sum(1 for _, v in s_ns if v > lim),
                "device_only_exceeds_count": sum(1 for _, v in d_ns if v > lim),
                "full_pex_exceeds_count": sum(1 for _, v in x_ns if v > lim),
                "full_pex_valid_count": len(x_ns),
                "crosses_only_with_routing_count": sum(
                    1 for r in all3
                    if r["delays"][m]["device_only"] * 1e9 <= lim < r["delays"][m]["full_pex"] * 1e9
                ),
            }
        summary[m] = entry

    summary["td_a_by_temperature_c"] = _slice_summary(corner_rows, lambda r: r["temperature_c"])
    summary["td_a_by_process"] = _slice_summary(corner_rows, lambda r: r["process"])

    state_summary = {}
    for m in STATES:
        smap = {}
        for leg in ("schematic", "device_only", "full_pex"):
            counts = {"low": 0, "high": 0, "indeterminate": 0, "missing": 0}
            for r in corner_rows:
                counts[r["states"][m][f"{leg}_state"]] += 1
            smap[leg] = counts
        state_summary[m] = smap

    dev_shards = _extract_shards(dev)
    dev_remote = (dev.get("environment") or {}).get("remote") or {}
    dev_prov = dev.get("provenance") or {}
    devonly_batch = {
        "envelope": dev_name,
        "status": dev.get("status"),
        "corner_count": dev.get("corner_count"),
        "passed": dev.get("passed"),
        "failed": dev.get("failed"),
        "errored": dev.get("errored"),
        "client_klt_version": dev_prov.get("klt_version"),
        "client_klt_git_commit": dev_prov.get("klt_git_commit"),
        "client_reinstall_spec": dev_prov.get("klt_reinstall_spec"),
        "runner_compatibility": dev_remote.get("runner_compatibility"),
        "engine": (dev.get("environment") or {}).get("engine"),
        "engine_version": (dev.get("environment") or {}).get("engine_version"),
        "local_fallback": "none launched (host rule)",
        "shards": dev_shards,
    }

    probe_info = None
    if probe_path is not None:
        probe_path = Path(probe_path)
        probe, probe_sha = _read_envelope(probe_path)
        probe_name = _stored(probe_path, probe_sha)
        p_shards = _extract_shards(probe)
        p_shard = p_shards[0] if p_shards else {}
        p_corners = probe.get("corners") or []
        matches = None
        if len(p_corners) == 1:
            pc = p_corners[0]
            p_ck = canonical(pc["corner_id"])
            p_vals = {m["name"]: m.get("value") for m in pc.get("measurements") or []}
            if p_ck in dev_by_canon:
                g_vals = {k: v[0] for k, v in dev_by_canon[p_ck][2].items()}
                matches = (p_vals == g_vals)
        probe_info = {
            "envelope": probe_name,
            "status": probe.get("status"),
            "corner_id": p_corners[0]["corner_id"] if len(p_corners) == 1 else None,
            "job_id": p_shard.get("job_id"),
            "elapsed_seconds": p_shard.get("elapsed_seconds"),
            "client_klt_version": (probe.get("provenance") or {}).get("klt_version"),
            "runner_klt_version": p_shard.get("runner_klt_version"),
            "runner_compatibility": p_shard.get("runner_compatibility"),
            "matches_grid_nominal": matches,
        }

    dcf = state_summary["dc_first"]
    dbf = state_summary["db_first"]
    n_corners = len(corner_rows)
    usable = ("low", "high")
    matched = [r for r in corner_rows
               if r["states"]["dc_first"]["device_only_state"] in usable
               and r["states"]["dc_first"]["full_pex_state"] in usable]
    flipped = [r for r in matched
               if r["states"]["dc_first"]["device_only_state"] == "low"
               and r["states"]["dc_first"]["full_pex_state"] == "high"]
    if not matched:
        polarity_reading = (
            "No corner has a usable device-only and a usable full-PEX dc_first reading, so no "
            "device-only -> full-PEX comparison of the sampled polarity is made."
        )
    else:
        polarity_reading = (
            f"dc_first (-0.1 mV input) and db_first (-1.0 mV input) are each one output sample at 18 ns, "
            f"8 ns after the first clock edge at 10 ns. Of {len(matched)} corners with a usable device-only and "
            f"a usable full-PEX dc_first reading, {len(flipped)} read LOW on device-only and HIGH on full PEX. "
            f"Over all {n_corners} corners, dc_first reads LOW at {dcf['schematic']['low']} on schematic and "
            f"{dcf['device_only']['low']} on device-only and HIGH at {dcf['full_pex']['high']} on full PEX, and "
            f"db_first reads LOW at {dbf['full_pex']['low']} on full PEX. These are sampled readings under this "
            f"stimulus, not an equilibrium switching threshold, and they set no strict bounds on a static offset."
        )

    shift_attr = {
        "existing_paired_shift_source": {
            "bench": "sim/comparator-offset-transient-mc (sim/comparator-pex/dut/tb_offset_mc.sp, requests/offset_mc.mc.json)",
            "kind": "Monte Carlo (mos_*_mismatch, N = 60 draws per PVT point, seed 20260916, seed_scope per_corner, 33-level 3 mV staircase -48 .. +48 mV) -- not a deterministic single-corner bench",
            "record": "sim/comparator-pex/reports/mc-grid.20261206-b.{md,json} (make_mc_grid.py)",
            "value_summary": "paired shift (extracted minus schematic over the same 60 samples): -1.30 to -0.45 mV (mean -0.91 mV), negative at 45 of 45 corners, beyond 2 s.e. at 3 of 45",
            "corroborating_mc_record": "sim/comparator-transient-noise (dut/tb_noise.sp, requests/noise.mc.json, N = 80 trials/rung, mc-grid.20261206-b.{md,json}): three-rung probit fit static threshold -0.70 to -0.10 mV extracted vs -0.14 to +0.20 mV schematic across 42 resolved points",
        },
        "quantitative_device_only_shift_attributed": False,
        "why_unattributed": (
            "No existing deterministic bench in the repository can resolve a sub-millivolt static input-referred "
            "shift on whole-latch comparator_dut. comparator-offset-transient-mc (dut/tb_offset_mc.sp) is a "
            "Monte Carlo mismatch bench with a 3 mV staircase step (..., -3, 0, +3, ... mV), which cannot "
            "resolve ~0.9 mV deterministically without mismatch dithering; running a new 45-corner Monte Carlo "
            "is out of scope for this study. comparator-offset-mc uses the loop-broken comparator_dut_analog "
            "sub-model with no layout or extracted-device counterpart. comparator-memory is a schematic-only "
            "pre-history hysteresis bracket bench, not a zero-history static-offset bench and not ported to "
            "comparator-pex."
        ),
        "missing_capability": (
            "A deterministic fine-step static-offset / switching-threshold bench for whole-latch comparator_dut "
            "(mismatch off, differential step <= 0.05 mV or bisection/bracket sweep around 0 mV, ported to "
            "schematic, extracted-device-only and full-PEX legs)."
        ),
        "sampled_polarity_at_18ns": {
            "stimulus": "dc_first: -0.1 mV input; db_first: -1.0 mV input; one sample at 18 ns, first clock edge at 10 ns",
            "total_corners": n_corners,
            "schematic_dc_first_low": dcf["schematic"]["low"],
            "device_only_dc_first_low": dcf["device_only"]["low"],
            "full_pex_dc_first_high": dcf["full_pex"]["high"],
            "full_pex_db_first_low": dbf["full_pex"]["low"],
            "dc_first_matched_corners": len(matched),
            "dc_first_device_only_low_full_pex_high": len(flipped),
            "reading": polarity_reading,
        },
        "structural_netlist_note": (
            "Netlist context for the sampled polarity readings: dut/comparator.devonly.sp (64 fingers) is mirror-symmetric "
            "between the + and - halves up to MOSFET D/S swap with matched AS/AD and PS/PD, whereas "
            "layout/comparator/comparator.pex.spice adds asymmetric lumped ground capacitances "
            "(C_nn - C_np = +0.437 fF, C_vinn - C_vinp = +0.197 fF, C_doutb - C_dout = +0.170 fF, "
            "C_ln - C_lp = +0.164 fF). Recorded as netlist context, not as a measured offset or sigma."
        ),
    }

    inputs = {
        "devonly_pvt": dev_name,
        "devonly_pvt_sha256": dev_sha,
        "pex_grid": _rel(pex_path),
        "pex_grid_sha256": pex_sha,
        "pex_extracted_netlist_sha256": (pex.get("extraction") or {}).get("netlist_sha256"),
        "pex_client_klt_version": (pex.get("provenance") or {}).get("klt_version"),
        "devonly_netlist_closure": (dev.get("environment") or {}).get("netlist_closure"),
    }
    if probe_path is not None:
        inputs["probe"] = probe_name
        inputs["probe_sha256"] = probe_sha

    return {
        "kind": "diagnostic-attribution-pvt",
        "issue": 61,
        "historical_single_corner_issue": 191,
        "compliance": (
            "NOT compliance evidence; T1 item 7 remains unmet / check_failed citing pex.grid.pvt.20261206.json, "
            "and DR-0002 bounds are unchanged"
        ),
        "statistical_basis": "none: deterministic 45-corner PVT transient; no Monte Carlo, no seeds, no sigma",
        "methodology_note": (
            "The schematic -> device-only and device-only -> full-PEX increments are conditional differences "
            "in a nonlinear circuit, not an additive physical decomposition. The device-only leg changes "
            "finger count (24 -> 64) and drawn AS/AD/PS/PD junction geometry together; they are not separated "
            "from each other. Schematic and full-PEX values come unmodified from pex.grid.pvt.20261206.json "
            "(not re-simulated)."
        ),
        "extraction_scope": EXTRACTION_SCOPE,
        "inputs": inputs,
        "probe": probe_info,
        "devonly_batch": devonly_batch,
        "summary": summary,
        "state_summary": state_summary,
        "input_referred_shift_attribution": shift_attr,
        "corners": corner_rows,
    }


def _span_ns(r):
    if r is None:
        return "no value"
    return f"{r['min'][1]:.3f} .. {r['max'][1]:.3f} ns (median {r['median']:.3f} ns)"


def _span_signed_ns(r):
    if r is None:
        return "no value"
    return f"{r['min'][1]:+.3f} .. {r['max'][1]:+.3f} ns (median {r['median']:+.3f} ns)"


def _paren(fn, r):
    return "" if r is None else f"({fn(r)}) "


def _span_pct(r):
    if r is None:
        return "n/a"
    return f"{r['min'][1]:.1f} .. {r['max'][1]:.1f} % (median {r['median']:.1f} %)"


def render_pvt_md(r, stem_name):
    inp = r["inputs"]
    devb = r["devonly_batch"]
    sa, sb, sc = r["summary"]["td_a"], r["summary"]["td_b"], r["summary"]["td_c"]
    # Stored means name AND digest match the manifest, for the label, the input argument and the fetch alike.
    stored = [
        inp[key] for key in ("devonly_pvt", "probe")
        if key in inp and _is_stored(inp[key], inp[f"{key}_sha256"])
    ]

    def _arg(name):
        return f"{RESTORE_DIR}/{name}" if name in stored else name

    def _where(name):
        return "artifact store" if name in stored else "local file"

    probe_arg = f" --probe {_arg(inp['probe'])}" if "probe" in inp else ""
    repro = " && ".join(
        _restore_cmds(stored)
        + [
            f"python3 sim/comparator-pex/make_devonly_report.py --pvt --check "
            f"{_arg(inp['devonly_pvt'])} {inp['pex_grid']} "
            f"sim/comparator-pex/reports/{stem_name}{probe_arg}"
        ]
    )

    L = [
        "# 45-corner extracted-device-only attribution (issue #61, option a) -- DIAGNOSTIC",
        "",
        "Not compliance evidence and not a statistic: deterministic 45-corner PVT transient "
        "(5 process x 3 supply x 3 temperature), no Monte Carlo, no seeds, no sigma. "
        "T1 item 7 remains `unmet` / `check_failed` (citing `pex.grid.pvt.20261206.json`), "
        "and DR-0002 bounds are unchanged. Schematic and full-PEX values are read directly "
        "from `pex.grid.pvt.20261206.json` without re-simulation.",
        "",
        "The two increments (`schematic -> device-only` and `device-only -> full PEX`) are "
        "**conditional differences in a nonlinear circuit, not an additive decomposition**. "
        "The device-only leg changes finger count (24 -> 64) and drawn `AS/AD/PS/PD` junction "
        "geometry together; those two effects are not separated here. `dc_first` and missing "
        "`td_c` values are reported explicitly as such.",
        "",
        f"Verify freshness (read-only; {'stored envelopes are fetched hash-verified from the artifact store' if stored else 'all inputs are local files'}): `{repro}`",
        "",
        "## Extraction scope",
        "",
        r["extraction_scope"],
        "",
        "## Batch execution and bounded probe provenance",
        "",
        f"- **Device-only 45-corner PVT run**: `{inp['devonly_pvt']}` ({_where(inp['devonly_pvt'])}, sha256 `{inp['devonly_pvt_sha256']}`), "
        f"status `{devb['status']}`, {devb['passed']} pass / {devb['failed']} fail / {devb['errored']} error "
        f"of {devb['corner_count']} corners retained; client `klt {devb['client_klt_version']}`, "
        f"runner compatibility `{devb['runner_compatibility']}`, engine `{devb['engine']} {devb['engine_version']}`. "
        f"Local fallback: {devb['local_fallback']}.",
    ]
    if r["probe"] is not None:
        pr = r["probe"]
        L.append(
            f"- **Bounded 1-corner probe**: `{pr['envelope']}` ({_where(pr['envelope'])}, sha256 `{inp['probe_sha256']}`, job `{pr['job_id']}`, status `{pr['status']}`, "
            f"corner `{pr['corner_id']}`, client `klt {pr['client_klt_version']}`, "
            f"runner `klt {pr['runner_klt_version']}`, compatibility `{pr['runner_compatibility']}`, "
            f"{pr['elapsed_seconds']} s); matches grid nominal corner value-for-value: `{pr['matches_grid_nominal']}`."
        )
    L.append(
        f"- **Schematic and full-PEX source**: `{inp['pex_grid']}` (sha256 `{inp['pex_grid_sha256'][:12]}...`, "
        f"client `klt {inp['pex_client_klt_version']}`, extracted netlist sha256 "
        f"`{(inp['pex_extracted_netlist_sha256'] or '')[:12]}...`), not re-simulated."
    )
    if devb["shards"]:
        L += [
            "",
            "| shard job | state | exit | elapsed | runner klt | client klt | compat | instance | AMI |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for s in devb["shards"]:
            L.append(
                f"| `{s['job_id']}` | {s['state']} | {s['exit_code']} | {s['elapsed_seconds']} s | "
                f"{s['runner_klt_version']} | {s['client_klt_version']} | {s['runner_compatibility']} | "
                f"{s['instance_type']} | `{s['ami_id']}` |"
            )

    L += [
        "",
        "## Decision-time attribution summary across 45 PVT corners",
        "",
        "| Measure | Valid (sch / dev / pex) | Schematic | Device-only | Full PEX | sch -> dev | dev -> pex | dev share of (pex - sch) | Larger increment (dev / rt) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for m, label in DELAYS.items():
        sm = r["summary"][m]
        L.append(
            f"| `{m}` ({label}) | {sm['schematic_valid']} / {sm['device_only_valid']} / {sm['full_pex_valid']} | "
            f"{_span_ns(sm['schematic_ns'])} | {_span_ns(sm['device_only_ns'])} | {_span_ns(sm['full_pex_ns'])} | "
            f"{_span_signed_ns(sm['schematic_to_device_only_ns'])} | {_span_signed_ns(sm['device_only_to_full_pex_ns'])} | "
            f"{_span_pct(sm['device_only_share_pct'])} | "
            f"{sm['device_only_larger_count']} / {sm['routing_rc_larger_count']} |"
        )

    ref_a = sa["dr0002_reference"]
    ref_c = sc["dr0002_reference"]
    L += [
        "",
        "Key findings (diagnostic; DR-0002 bounds unchanged):",
        "",
        f"- **`td_a` (50 mV overdrive, DR-0002 Row 3 reference <= 1.5 ns)**: `schematic -> device-only` is the "
        f"larger conditional increment at **{sa['device_only_larger_count']} of {sa['all_three_valid']}** corners "
        f"(routing RC larger at {sa['routing_rc_larger_count']}). Device representation/junction geometry alone "
        f"pushes `td_a` above 1.5 ns at **{ref_a['device_only_exceeds_count']} of {sa['device_only_valid']}** "
        f"corners (schematic: {ref_a['schematic_exceeds_count']}, full PEX: {ref_a['full_pex_exceeds_count']}); "
        f"the remaining {ref_a['crosses_only_with_routing_count']} full-PEX misses cross 1.5 ns when routing RC "
        f"is added on top of the extracted devices.",
        f"- **`td_b` (1 mV overdrive, ungraded)**: `schematic -> device-only` is the larger conditional increment "
        f"at **{sb['device_only_larger_count']} of {sb['all_three_valid']}** corners "
        f"(routing RC larger at {sb['routing_rc_larger_count']}).",
        f"- **`td_c` (0.1 mV overdrive, DR-0002 Row 3 reference <= 2.0 ns)**: valid at "
        f"**{sc['device_only_valid']} of {sc['total_corners']}** corners on device-only "
        f"({_span_ns(sc['device_only_ns'])}; already above 2.0 ns at {ref_c['device_only_exceeds_count']} corners "
        f"without routing RC); on full PEX it is valid at **{sc['full_pex_valid']} of {sc['total_corners']}** corners "
        f"{_paren(_span_ns, sc['full_pex_ns'])}and has **no value at {sc['full_pex_missing']} of {sc['total_corners']}**. "
        f"`device-only -> full PEX` is available at **{sc['device_only_to_full_pex_valid']} of "
        f"{sc['total_corners']}** corners {_paren(_span_signed_ns, sc['device_only_to_full_pex_ns'])}and has no value "
        f"at the other {sc['total_corners'] - sc['device_only_to_full_pex_valid']}.",
        "",
        "### `td_a` conditional increments by temperature and process",
        "",
        "| Slice | Corners | dev > rt | sch -> dev (ns) | dev -> pex (ns) | dev share |",
        "|---|---|---|---|---|---|",
    ]
    for label, group in (("T", r["summary"]["td_a_by_temperature_c"]), ("proc", r["summary"]["td_a_by_process"])):
        for k, v in group.items():
            name = f"{k} C" if label == "T" else k
            L.append(
                f"| {name} | {v['corners']} | {v['device_only_larger_count']}/{v['corners']} | "
                f"{_span_signed_ns(v['schematic_to_device_only_ns'])} | "
                f"{_span_signed_ns(v['device_only_to_full_pex_ns'])} | "
                f"{_span_pct(v['device_only_share_pct'])} |"
            )

    L += [
        "",
        "## Decision states (`*_first` at 18 ns before input flip; `*_end` at 55 ns)",
        "",
        "| State row | Expected | Schematic (low / high / indet / miss) | Device-only (low / high / indet / miss) | Full PEX (low / high / indet / miss) |",
        "|---|---|---|---|---|",
    ]
    for m in STATES:
        exp = "low (<= 0.1)" if m.endswith("_first") else "high (>= 0.9)"
        st = r["state_summary"][m]
        cols = []
        for leg in ("schematic", "device_only", "full_pex"):
            c = st[leg]
            cols.append(f"{c['low']} / {c['high']} / {c['indeterminate']} / {c['missing']}")
        L.append(f"| `{m}` | {exp} | {cols[0]} | {cols[1]} | {cols[2]} |")

    sh = r["input_referred_shift_attribution"]
    src = sh["existing_paired_shift_source"]
    br = sh["sampled_polarity_at_18ns"]
    L += [
        "",
        "## Input-referred shift attribution",
        "",
        f"- **Source of the existing paired -0.9 mV shift**: `{src['bench']}` ({src['kind']}), "
        f"recorded in `{src['record']}` — {src['value_summary']}.",
        f"- **Corroborating MC record**: {src['corroborating_mc_record']}.",
        f"- **Quantitative attribution on device-only**: **not attributed** (`quantitative_device_only_shift_attributed: false`). "
        f"{sh['why_unattributed']}",
        f"- **Missing capability**: {sh['missing_capability']}",
        f"- **Sampled polarity at 18 ns (not a threshold)**: {br['reading']}",
        f"- **Netlist symmetry context**: {sh['structural_netlist_note']}",
        "",
        "## Per-corner attribution: `td_a` (50 mV) and `td_b` (1 mV)",
        "",
        "| Corner | `td_a` sch | `td_a` dev | `td_a` pex | `td_a` sch->dev | `td_a` dev->pex | `td_a` dev% | `td_b` sch | `td_b` dev | `td_b` pex | `td_b` sch->dev | `td_b` dev->pex |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in r["corners"]:
        a, b = row["delays"]["td_a"], row["delays"]["td_b"]
        L.append(
            f"| `{row['corner_id']}` | {fmt(a['schematic'])} | {fmt(a['device_only'])} | {fmt(a['full_pex'])} | "
            f"{fmt_signed(a['schematic_to_device_only'])} | {fmt_signed(a['device_only_to_full_pex'])} | "
            f"{fmt_pct(a['device_only_share_pct'])} | "
            f"{fmt(b['schematic'])} | {fmt(b['device_only'])} | {fmt(b['full_pex'])} | "
            f"{fmt_signed(b['schematic_to_device_only'])} | {fmt_signed(b['device_only_to_full_pex'])} |"
        )

    L += [
        "",
        "## Per-corner attribution: `td_c` (0.1 mV) and `dc_first`",
        "",
        "| Corner | `td_c` sch | `td_c` dev | `td_c` pex | `td_c` sch->dev | `td_c` dev->pex | `dc_first` sch | `dc_first` dev | `dc_first` pex |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for row in r["corners"]:
        c = row["delays"]["td_c"]
        dcf = row["states"]["dc_first"]
        L.append(
            f"| `{row['corner_id']}` | {fmt(c['schematic'])} | {fmt(c['device_only'])} | {fmt(c['full_pex'])} | "
            f"{fmt_signed(c['schematic_to_device_only'])} | {fmt_signed(c['device_only_to_full_pex'])} | "
            f"{fmt_state(dcf['schematic'], dcf['schematic_state'])} | "
            f"{fmt_state(dcf['device_only'], dcf['device_only_state'])} | "
            f"{fmt_state(dcf['full_pex'], dcf['full_pex_state'])} |"
        )

    L.append("")
    return "\n".join(L)


def main_pvt(argv):
    ap = argparse.ArgumentParser(description="Render 45-corner three-leg diagnostic attribution report.")
    ap.add_argument("--pvt", action="store_true", required=True)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--probe", default=None)
    ap.add_argument("devonly_pvt")
    ap.add_argument("pex_grid")
    ap.add_argument("out_stem")
    args = ap.parse_args(argv)
    try:
        rep = render_pvt(args.devonly_pvt, args.pex_grid, args.probe)
    except (OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return write_pair(rep, render_pvt_md, Path(args.out_stem), args.check)


def main(dev, pex, pvt, stem):
    dev = json.loads(Path(dev).read_text())
    pex = json.loads(Path(pex).read_text())
    pvt = json.loads(Path(pvt).read_text())
    dm = {m["name"]: m["value"] for m in dev["corners"][0]["measurements"]}
    pm = {r["spec_row"]: r for r in pex["delta"]}
    rows, reasons = {}, {}
    for k in dm:
        s, x = pm[k]["schematic_value"], pm[k]["extracted_value"]
        rows[k] = {"schematic": s, "device_only": dm[k], "full_pex": x}
        if x is None:
            reasons[k] = ("full_pex: measurement produced no value (td_c waits for a rising "
                          "transition of dcn that never occurs; dc_first already high)")
    out = {
        "kind": "diagnostic-attribution",
        "issue": 191,
        "compliance": "NOT compliance evidence; original full PEX (layout/comparator/pex_report.json) remains the item-7 artifact",
        "statistical_basis": "none: deterministic single-corner transient; no MC, no seeds, no sigma",
        "corner": "tt/1.200V/27C",
        "inputs": {
            "extracted_netlist": pex["netlist"] if isinstance(pex["netlist"], str) else pex["netlist"],
            "device_only_envelope_netlist_closure": dev["environment"]["netlist_closure"],
            "klt_sim_version_note": "device-only leg via klt sim; schematic and full PEX legs re-run via klt pex with the committed request on the same klt, and reproduce the 20261009 values exactly",
        },
        "extraction_scope": "lumped model: one series R per net terminal, one ground C per net, vertical-overlap coupling only; no lateral coupling, no distributed RC, quasi-static. The device-only leg keeps all 64 fingers (model, W, L, AS, AD, PS, PD verbatim) and removes 252 terminal R (collapsed to parent nets), 16 ground C and 52 coupling C. The bias mirror XMB is outside the layout and identical on all legs.",
        "rows": rows,
        "missing_measurement_reasons": reasons,
        "pvt": {
            "request": "requests/regeneration.devonly.pvt.json (+ stage_model_inputs, throwaway copy)",
            "backend": "batch", "status": pvt["status"], "corners": pvt["corner_count"],
            "passed": pvt["passed"], "failed": pvt["failed"], "errored": pvt["errored"],
            "job_id": pvt["environment"]["remote"]["job_id"],
            "runner_klt_version": pvt["environment"]["remote"]["runner_klt_version"],
            "cause": "batch_job_failed on every corner: batch_runner_version_mismatch (runner klt 0.5.0, client "
                     + pvt["environment"]["remote"]["client_klt_version"] + ")",
            "local_fallback": "none launched (host rule)",
            "envelope": "devonly-pvt-batch.20261011.json (all 45 points retained, all errored)",
        },
    }
    tda = rows["td_a"]
    inc_dev = tda["device_only"] - tda["schematic"]
    inc_rt = tda["full_pex"] - tda["device_only"]
    out["conditional_increments_td_a_s"] = {"schematic_to_device_only": inc_dev, "device_only_to_full_pex": inc_rt}
    for suf in (".json", ".md"):
        if Path(stem + suf).exists():
            sys.exit(f"refusing to overwrite {stem + suf}")
    Path(stem + ".json").write_text(json.dumps(out, indent=2) + "\n")
    L = ["# Extracted-device-only attribution (issue #191) -- DIAGNOSTIC, single corner", "",
         "Not compliance evidence and not a statistic: tt / 1.20 V / 27 C, deterministic transient, "
         "no Monte Carlo, no seeds, no sigma. The original full PEX stays the compliance artifact; "
         "DR-0002 bounds are unchanged.", "",
         "## Extraction scope", "", out["extraction_scope"], "",
         "## Decision delay (absolute)", "",
         "| Measure | Schematic | Extracted-device-only | Full PEX | DR-0002 Row 3 |", "|---|---|---|---|---|"]
    bound = {"td_a": "<= 1.5 ns", "td_c": "<= 2.0 ns", "td_b": "ungraded"}
    for k, why in DELAYS.items():
        r = rows[k]
        L.append(f"| {k} ({why}) | {fmt(r['schematic'])} | {fmt(r['device_only'])} | {fmt(r['full_pex'])} | {bound[k]} |")
    L += ["", "## Decision states (v at 18 ns, before the input flip, and at end)", "",
          "| Row | Schematic | Extracted-device-only | Full PEX |", "|---|---|---|---|"]
    for k in ("da_first", "db_first", "dc_first", "da_end", "db_end", "dc_end"):
        r = rows[k]
        L.append(f"| {k} | {r['schematic']:.3g} | {r['device_only']:.3g} | {r['full_pex']:.3g} |")
    L += ["", "## Conditional increments at 50 mV overdrive (td_a)", "",
          f"- schematic -> device-only: {inc_dev * 1e9:+.3f} ns (device representation and junction geometry, routing absent)",
          f"- device-only -> full PEX: {inc_rt * 1e9:+.3f} ns (routing RC, conditional on the extracted devices)", "",
          "These are conditional differences in a nonlinear circuit, not a unique additive decomposition. "
          "The device-only leg changes finger count and AS/AD/PS/PD together; they are not separated from each other. "
          "One corner cannot size a cause across PVT.", "",
          "## Missing measurements", ""]
    L += [f"- `{k}`: {v}" for k, v in reasons.items()] or ["- none"]
    L += ["", "## PVT staging (batch)", "",
          f"`klt sim --backend batch` on the 45-point device-only request: status `{pvt['status']}`, "
          f"{pvt['passed']} pass / {pvt['failed']} fail / {pvt['errored']} error, job `{out['pvt']['job_id']}`, "
          f"{out['pvt']['cause']}. No local grid fallback. All 45 points are retained in "
          "`devonly-pvt-batch.20261011.json`. No PVT claim is made.", ""]
    Path(stem + ".md").write_text("\n".join(L))


if __name__ == "__main__":
    if "--pvt" in sys.argv[1:]:
        sys.exit(main_pvt(sys.argv[1:]))
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    main(*sys.argv[1:])
