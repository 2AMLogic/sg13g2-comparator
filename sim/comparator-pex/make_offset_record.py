#!/usr/bin/env python3
"""Derive a per-point whole-latch offset Monte Carlo record from a `klt pex` envelope (issue #61).

usage: make_offset_record.py <envelope.json> --proc <tt|ff|ss|fs|sf> --temp <C> --vdd <V>
                             --request <request.json> --out <record.json> [--note TEXT]
       make_offset_record.py --check <record.json> <envelope.json>    regenerate in memory and compare
       make_offset_record.py --compare <record.json> <other.json>      two records of one point, sample by sample

`<envelope.json>` is a collected `klt pex --format json --envelope-out` report of the whole-latch offset bench
`dut/tb_offset_mc.sp`. Submit a copy of `requests/offset_mc.mc.json` restricted to one process and supply that
exact file as `--request`. Its bytes must match the request SHA-256 in the envelope. The envelope reports
`lowcount`, `vos_mv` and `vbias_mv` on the schematic and extracted sides for each Monte Carlo sample.

The record has the layout every `batch-mc-offset-*-n60.<date>.json` record of this directory has used since
2026-10-31, which `make_mc_rollup.py` and `make_mc_grid.py` read: the envelope's own delta rows of the named
point, `status` / `passed` / `failed` / `errored` counted over them, and an additive `provenance` block naming
the client, the fleet jobs, the request hash and the point's corner index in the submitted request. The envelope's
own file hash is in it too, so a record ties to the stored bytes (`manifests/artifacts/`).

The roll-up reads, per point, the record with the most compared samples and then the later file name, so a new
record must sort after the one it supersedes: give it that record's stem and its own date. A record whose name
the roll-up would pass over is refused, not written.

`--check` regenerates the record from the envelope and compares the text. What the envelope alone cannot know is
carried from the committed record: `seed`, `vary` and the process section (the envelope pins the request by hash
instead), the request axes, the note, and `matches_repo_pin`, a statement about `manifests/klt-pin.json` that was
true when the record was written. `n` is checked against the envelope: it must hold every sample.

`--compare` states whether two records of one point hold the same samples: the values both carry and the largest
absolute difference, per spec row and side. It reads all three committed layouts. klt's default `per_corner`
seed scope keys a sample's mismatch draw on the seed, the point's corner index in the submitted request and the
sample index, so two records compare sample for sample only when both were submitted at one corner index; a
record states its index under `provenance.monte_carlo_seeding` (the records before 2026-12-05 state none and were
single-point runs).

A single point is a Monte Carlo result at that PVT point: not a corner-matrix result, not a DR-0002 verdict, and
no bound is read or changed here.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True  # --check must leave the tree untouched
sys.path.insert(0, str(HERE))  # also under `python3 -I`
from make_mc_rollup import CORNER, _offset_point, offset_entry, offset_rank, point_key  # noqa: E402

SIDES = ("schematic", "extracted")
ROW_KEYS = ("spec_row", "corner_id", "status", "schematic_value", "extracted_value", "delta_pct")
SEED_SCOPE_DEFAULT = "per_corner"
SEED_SCOPE_NOTE = (
    "klt's default; the request does not declare monte_carlo.seed_scope. Each sample's mismatch draw is keyed on "
    "`seed`, this point's position in the submitted request's expanded corner list and the sample index, so `seed` "
    "alone does not reproduce these samples"
)
PROVENANCE_NOTE = (
    "additive block (2026-12-06): `status`/`passed`/`failed`/`errored` count this point's own rows; "
    "`shared_envelope` restates the whole envelope the rows were taken from"
)


def corner_id(proc, temp, vdd):
    return f"{proc}/novdd/{int(temp)}C/params:vdd_val={float(vdd):g}"


def corner_key(cid):
    """`ff/novdd/125C/params:vdd_val=1.32` as the roll-up's point key, `ff/125C/1.32V`."""
    m = CORNER.match(cid)
    if not m:
        raise SystemExit(f"not a corner id of this grid: {cid!r}")
    return point_key(m.group(1), m.group(2), m.group(3))


def parse_point(record):
    """(proc, temperature, vdd, section) of a record's `point`, "ff/125C/1.32V (mos_ff_mismatch)"."""
    key, _, section = record["point"].partition(" (")
    proc, temp, vdd = key.split("/")
    return proc, int(temp[:-1]), float(vdd[:-1]), section.rstrip(")")


def read_hashed_json(path):
    data = path.read_bytes()
    return json.loads(data), "sha256:" + hashlib.sha256(data).hexdigest()


def released_client(prov):
    """klt reports its own build: a release has no `+g<sha>` local part, and its reinstall spec names the exact
    version (`klayout-tools==0.9.2`); a development build fails both."""
    version = prov.get("klt_version") or ""
    return bool(version) and "+" not in version and prov.get("klt_reinstall_spec") == f"klayout-tools=={version}"


def repo_pin_match(prov, pin_path=None):
    """The client against `manifests/klt-pin.json`, or None when the pin is not at hand."""
    path = pin_path or HERE.parents[1] / "manifests" / "klt-pin.json"
    if not path.exists():
        return None
    pin = json.loads(path.read_text())
    return {"klt_version": prov.get("klt_version") == pin["klt_version"],
            "klt_commit": prov.get("klt_git_commit") == pin["klt_commit"],
            "pin": f"manifests/klt-pin.json {pin['klt_version']} @ {pin['klt_commit'][:12]}"}


def fleet(env, side):
    """One side's shard jobs in shard order: a split leg reports `fleet[]`, an unsharded leg the job block itself."""
    env_side = env["testbenches"][0]["sides"][side]["environment"]
    remote = env_side["remote"]
    blocks = remote.get("fleet") or [remote]

    def column(key):
        return [b.get(key) for b in blocks]

    compatibility = sorted({c for c in column("runner_compatibility") if c is not None})
    out = {
        "job_ids": column("job_id"),
        "states": column("state"),
        "exit_codes": [None if x is None else str(x) for x in column("exit_code")],
        "elapsed_seconds": column("elapsed_seconds"),
        "instance_types": column("instance_type"),
        "ami_ids": column("ami_id"),
        "runner_klt_versions": column("runner_klt_version"),
        "compatibility": compatibility[0] if len(compatibility) == 1 else compatibility,
        "runner_request_features": sorted({(b.get("runner_request_features") or {}).get("status") for b in blocks}
                                          - {None}),
        "max_concurrent_jobs": remote.get("max_concurrent_jobs"),
        "engine_version": env_side.get("engine_version"),
        "engine_host": env_side.get("engine_host"),
    }
    if any("resumed" in b for b in blocks):
        out["resumed"] = [bool(b.get("resumed")) for b in blocks]
    return out


def envelope_corners(env):
    """The envelope's corners without their `/mc<i>` sample suffix, in the order the request expanded them."""
    return list(dict.fromkeys(r["corner_id"].rsplit("/", 1)[0] for r in env["delta"]))


def point_status(own):
    statuses = {r["status"] for r in own}
    for s in ("error", "fail"):
        if s in statuses:
            return s
    return "pass"


def single_testbench(env):
    if len(env["testbenches"]) != 1:
        raise SystemExit(f"expected one testbench in the envelope, found {len(env['testbenches'])}")
    return env["testbenches"][0]


def build_record(env, proc, temp, vdd, monte_carlo, section, envelope_sha256, pin_match, request_axes=None, note=None):
    """The per-point record of one collected envelope. `monte_carlo` is the request's own block, `section` the
    process section the point's corner uses, `request_axes` the three axes as submitted, and `pin_match` the
    statement about `manifests/klt-pin.json` that was true when the record was written."""
    tb = single_testbench(env)
    want = corner_id(proc, temp, vdd)
    corners = envelope_corners(env)
    if want not in corners:
        raise SystemExit(f"corner {want!r} not in the envelope: {corners}")
    own = [r for r in env["delta"] if r["corner_id"].rsplit("/", 1)[0] == want]
    n = monte_carlo["n"]
    names = tb["measurement_names"]
    held = {(int(r["corner_id"].rsplit("/mc", 1)[1]), r["spec_row"]) for r in own}
    if len(held) != len(own):
        raise SystemExit(f"{want}: duplicate sample and measurement in the envelope")
    if held != {(i, name) for i in range(n) for name in names}:
        raise SystemExit(f"{want}: the envelope does not hold every one of N = {n} samples for {names}")
    prov = env["provenance"]
    seeding = {
        "seed_scope": monte_carlo.get("seed_scope", SEED_SCOPE_DEFAULT),
        "seed_scope_note": (f"declared by the request: monte_carlo.seed_scope {monte_carlo['seed_scope']!r}"
                            if "seed_scope" in monte_carlo else SEED_SCOPE_NOTE),
        "corner_index_in_request": corners.index(want),
        "request_corner_order": [corner_key(c) for c in corners],
        "request_axes": request_axes,
        "submitted_request_sha256": tb["request_sha256"],
    }
    provenance = {
        "_note": PROVENANCE_NOTE,
        "client": {**{k: prov.get(k) for k in ("klt_version", "klt_git_commit", "klt_reinstall_spec",
                                                "klayout_version")},
                   "released_client": released_client(prov),
                   "matches_repo_pin": pin_match},
        "fleet": {side: fleet(env, side) for side in SIDES},
        "pdk": prov.get("pdk"),
        "deck": prov.get("deck"),
        "request_sha256": tb["request_sha256"],
        "testbench_netlist_sha256": tb["netlist_sha256"],
        "schematic_netlist_sha256": tb["schematic_netlist_sha256"],
        "layout_sha256": (prov.get("input") or {}).get("content_hash"),
        "model_mismatch_kind": (env.get("model_mismatch") or {}).get("kind"),
        "shared_envelope": {"schema_version": env["schema_version"], "points": len(corners),
                            "status": env["status"], "passed": env["passed"], "failed": env["failed"],
                            "errored": env["errored"], "delta_rows": len(env["delta"])},
        "monte_carlo_seeding": seeding,
        "envelope_file_sha256": envelope_sha256,
    }
    if note:
        provenance["note"] = note
    return {
        "issue": "61",
        "n": n,
        "seed": monte_carlo["seed"],
        "vary": monte_carlo["vary"],
        "point": f"{point_key(proc, temp, vdd)} ({section})",
        "klt_version": prov.get("klt_version"),
        "extracted_netlist_sha256": env["extraction"]["netlist_sha256"],
        "body_bias": {k: env["body_bias"].get(k) for k in
                      ("status", "unbiased_device_count", "unbiased_nets", "unbiased_pmos_body_nets")},
        "status": point_status(own),
        "passed": sum(r["status"] == "pass" for r in own),
        "failed": sum(r["status"] == "fail" for r in own),
        "errored": sum(r["status"] == "error" for r in own),
        "rows": [{k: r.get(k) for k in ROW_KEYS} for r in own],
        "provenance": provenance,
    }


def record_values(record):
    """`{spec_row: {sample: (schematic, extracted)}}` from any committed per-point offset record: the
    `spec_row` / `corner_id` layout, the `measurement` / `corner` / `sample` layout, or the nominal record's
    `samples` list. The record must hold one corner."""
    out = {}

    def add(row, sample, schematic, extracted):
        values = out.setdefault(row, {})
        if sample in values:
            raise SystemExit(f"duplicate {row} for sample {sample} in the record")
        values[sample] = (schematic, extracted)

    if "samples" in record:
        for s in record["samples"]:
            for row, v in s.items():
                if row != "sample":
                    add(row, s["sample"], v.get("schematic"), v.get("extracted"))
        return out
    corners = set()
    for r in record["rows"]:
        row = r.get("spec_row", r.get("measurement"))
        cid = r.get("corner_id", r.get("corner"))
        if "sample" in r:
            sample = r["sample"]
        else:
            cid, mc = cid.rsplit("/mc", 1)
            sample = int(mc)
        corners.add(cid)
        if len(corners) > 1:
            raise SystemExit("the record holds multiple corners; a per-point record holds one")
        add(row, sample, r.get("schematic_value", r.get("schematic")), r.get("extracted_value", r.get("extracted")))
    return out


def compare_points(record, other):
    """Two records, sample by sample: what both carry and how far apart it is, per spec row and side.
    `same_point` is false when they are not records of one PVT point, and nothing is compared then."""
    a, b = record_values(record), record_values(other)
    pa, pb = _offset_point(record), _offset_point(other)
    out = {"point": pa, "other_point": pb, "same_point": pa == pb,
           "corner_index": [(d.get("provenance") or {}).get("monte_carlo_seeding", {}).get("corner_index_in_request")
                            for d in (record, other)],
           "clients": [d.get("klt_version") or d.get("klt") or "not recorded" for d in (record, other)],
           "values_compared": 0, "largest_absolute_difference": 0.0, "rows": {}}
    if not out["same_point"]:
        return out
    for row in sorted(set(a) | set(b)):
        both = sorted(set(a.get(row, {})) & set(b.get(row, {})))
        per = {"samples_both": len(both), "samples_only_here": sorted(set(a.get(row, {})) - set(b.get(row, {}))),
               "samples_only_other": sorted(set(b.get(row, {})) - set(a.get(row, {}))), "values_compared": 0}
        for side, i in zip(SIDES, (0, 1)):
            have = [(a[row][s][i], b[row][s][i]) for s in both if a[row][s][i] is not None and b[row][s][i] is not None]
            per[f"{side}_values_compared"] = len(have)
            per[f"{side}_largest_absolute_difference"] = max((abs(x - y) for x, y in have), default=0.0)
            per["values_compared"] += len(have)
        per["largest_absolute_difference"] = max(per[f"{s}_largest_absolute_difference"] for s in SIDES)
        out["rows"][row] = per
        out["values_compared"] += per["values_compared"]
        out["largest_absolute_difference"] = max(out["largest_absolute_difference"],
                                                 per["largest_absolute_difference"])
    return out


def request_axes(request):
    c = request["corners"]
    return {"process": [p["name"] for p in c["process"]], "temperature_c": c["temperature_c"], "params": c["params"]}


def render(record):
    """The committed text: insertion-ordered keys, one-space indent, no trailing newline (the layout of every
    earlier per-point record)."""
    return json.dumps(record, indent=1)


def compared(record):
    """Samples of `vos_mv` with a value on both sides, the count the roll-up ranks records by."""
    return sum(1 for s, e in record_values(record)["vos_mv"].values() if s is not None and e is not None)


def shadowed_by(record, out):
    """Committed per-point records beside `out` that `make_mc_rollup.py` would read in place of `record`. The
    roll-up keeps, per point, the record with the most compared samples and then the later file name, so a record
    with as many samples under a name that sorts earlier is never read. Name a record after the one it supersedes,
    with its own date."""
    mine = offset_rank({"n_compared": compared(record), "file": Path(out).name})
    point = _offset_point(record)
    shadows = []
    for path in sorted(Path(out).parent.glob("batch-mc-offset-*-n60.*.json")):
        entry = offset_entry(path)
        if entry["point"] == point and offset_rank(entry) > mine:
            shadows.append(path.name)
    return shadows


def write(record, path):
    path = Path(path)
    if path.exists():
        print(f"refusing to overwrite {path}", file=sys.stderr)
        return 2
    shadows = shadowed_by(record, path)
    if shadows:
        print(f"refusing to write {path.name}: make_mc_rollup.py would keep {', '.join(shadows)} for this point "
              "(most compared samples, then the later file name); name the record after the one it supersedes, "
              "with its own date", file=sys.stderr)
        return 2
    path.write_text(render(record))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("envelope", nargs="?", type=Path, help="collected `klt pex` JSON envelope")
    ap.add_argument("--proc", choices=("tt", "ff", "ss", "fs", "sf"))
    ap.add_argument("--temp", type=int)
    ap.add_argument("--vdd", type=float)
    ap.add_argument("--request", type=Path, help="the exact submitted single-process request file")
    ap.add_argument("--out", type=Path, help="record to write (new file only)")
    ap.add_argument("--note", help="text kept under provenance.note")
    ap.add_argument("--check", nargs=2, type=Path, metavar=("RECORD", "ENVELOPE"),
                    help="regenerate the record from the envelope in memory and compare; 0 fresh, 1 stale")
    ap.add_argument("--compare", nargs=2, type=Path, metavar=("RECORD", "OTHER"),
                    help="two records of one point, sample by sample")
    a = ap.parse_args(argv)
    if a.check:
        path, envelope_path = a.check
        record = json.loads(path.read_text())
        env, envelope_sha256 = read_hashed_json(envelope_path)
        proc, temp, vdd, section = parse_point(record)
        prov = record["provenance"]
        seeding = prov["monte_carlo_seeding"]
        mc = {key: record[key] for key in ("n", "seed", "vary")}
        # Only the record carries whether the submitted request declared its scope.
        if seeding.get("seed_scope_note") != SEED_SCOPE_NOTE:
            mc["seed_scope"] = seeding["seed_scope"]
        again = build_record(env, proc, temp, vdd, mc, section, envelope_sha256, prov["client"]["matches_repo_pin"],
                             seeding.get("request_axes"), prov.get("note"))
        ok = render(again) == render(record)
        print("fresh" if ok else "STALE")
        return 0 if ok else 1
    if a.compare:
        one, other = (json.loads(p.read_text()) for p in a.compare)
        print(json.dumps(compare_points(one, other), indent=1))
        return 0
    if not (a.envelope and a.proc is not None and a.temp is not None and a.vdd is not None and a.request and a.out):
        ap.error("writing a record needs <envelope>, --proc, --temp, --vdd, --request and --out")
    request, request_sha256 = read_hashed_json(a.request)
    env, envelope_sha256 = read_hashed_json(a.envelope)
    expected_sha256 = single_testbench(env).get("request_sha256")
    if request_sha256 != expected_sha256:
        ap.error(f"--request has digest {request_sha256}, envelope request_sha256 is {expected_sha256!r}")
    mc = request.get("monte_carlo") or {}
    if [p["name"] for p in request["corners"]["process"]] != [a.proc]:
        ap.error(f"--proc {a.proc} is not the request's one process axis")
    record = build_record(env, a.proc, a.temp, a.vdd, mc, request["corners"]["process"][0]["sections"][0],
                          envelope_sha256, repo_pin_match(env["provenance"]), request_axes(request), a.note)
    return write(record, a.out)


if __name__ == "__main__":
    sys.exit(main())
