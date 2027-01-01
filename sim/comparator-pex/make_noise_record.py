#!/usr/bin/env python3
"""Derive a per-point transient-noise Monte Carlo record from a `klt pex` envelope (issue #61).

usage: make_noise_record.py <envelope.json> --proc <tt|ff|ss|fs|sf> --temp <C> --vdd <V>
                             --out <record.json> --request <request.json> --units-per-job N
                             [--note TEXT] [--source TEXT]
       make_noise_record.py --check-fits <record.json>...   recompute the fit of committed records
       make_noise_record.py --recount <record.json>...      distinct trials of committed records
       make_noise_record.py --shared <record_a.json> <record_b.json>   outcomes two jobs of one corner share

`<envelope.json>` is a collected `klt pex --format json --envelope-out` report of the whole-latch
transient-noise bench (`dut/tb_noise.sp`, `requests/noise.mc.json` or a restricted copy of it):
per Monte Carlo trial it holds three supply-normalised decisions, `d_zero`, `d_plus` and
`d_minus` (differential overdrive 0, +1.0 and -1.0 mV), on the schematic and the extracted side.
Nothing is simulated here and nothing ran locally.

For the named PVT point the record holds, over the trials with a value on both sides:

- `counts`: HIGH trials per rung (`v(dout)/vdd > 0.5`) with a 95 % Wilson interval;
- `fit`: the probit slope `p(od) = Phi((od - theta) / sigma)` by unweighted least squares on the
  three rungs, a rung at 0 or n HIGH clamped to `p = (k + 0.5) / (n + 1)` -- the fit every earlier
  per-point noise record states, which `--check-fits` reproduces from their committed counts;
- `two_rung`: the schematic bench's own estimator on the two outer rungs (`None` when one is
  saturated), so a side can be read against the ratified schematic record the same way;
- `trials`: how many of those trials are distinct. ngspice draws each `trnoise()` stream from the
  process id, not from `monte_carlo.seed`, so trials that ran in different batch jobs can share a
  stream and then repeat an outcome exactly. Trials with the same three values on a side are
  counted once in `counts_distinct` and `fit_distinct`. A fully settled outcome can coincide by
  chance, so `trials.distinct` is a lower bound on the distinct noise streams of a side.

`fit` and `counts` keep the all-trials convention so the roll-up can read every record alike;
where `trials.distinct` is below `n_compared`, `fit_distinct` is the one whose n is honest.
A single point is a Monte Carlo result at that PVT point: not a corner-matrix result, not a
DR-0002 verdict, and no bound is read or changed here.
"""
import argparse
import collections
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))  # also under `python3 -I`
from make_delta_table import load_hashed  # noqa: E402

RUNGS = ("d_zero", "d_plus", "d_minus")
OD_MV = (0.0, 1.0, -1.0)
OD_X_MV = 1.0
SIDES = ("schematic", "extracted")
HIGH_ABOVE = 0.5
FIT_TOL_MV = 2e-3
CLAMP_RULE = "p=(k+0.5)/(n+1) on rungs at 0 or n"
NOISE_STREAM_NOTE = (
    "ngspice draws each trnoise() stream from the process id, not from monte_carlo.seed (klt's "
    "own disclosure), so the request's seed does not govern this noise and a re-run redraws it. "
    "Measured on this run shape: the trials of one batch job all differ, and two jobs of the same "
    "corner repeat each other's outcomes at a fixed trial offset (make_noise_record.py --shared), "
    "so jobs appear to draw from one common sequence of streams, each from its own offset. Points "
    "and sides of this grid therefore share noise streams; their per-point sigmas stand, their "
    "differences are not independent."
)


def phi(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


SIGMA_RANGE_MV = (0.02, 10.0)
THETA_RANGE_MV = (-5.0, 5.0)
COARSE_STEPS = (120, 160)
REFINED_SEEDS = 12
REFINE_LEVELS = 7


def clamp_p(k, n):
    return (k + 0.5) / (n + 1.0) if k in (0, n) else k / n


def fit_sse(high, n, sigma, theta):
    """Sum of squared residuals, on the probability scale, of a probit slope at the three rungs."""
    return sum((clamp_p(k, m) - phi((od - theta) / sigma)) ** 2
               for k, m, od in zip(high, n, OD_MV))


def _grid_best(sse, s, t, hs, ht, div):
    best = None
    for i in range(-div, div + 1):
        sigma = s + hs * i / div
        if sigma <= 0.0:
            continue
        for j in range(-div, div + 1):
            v = sse(sigma, t + ht * j / div)
            if best is None or v < best[0]:
                best = (v, sigma, t + ht * j / div)
    return best


def probit_fit(high, n):
    """Least-squares probit slope over the three rungs, on the probability scale.

    A coarse grid over the whole search range, then a refinement of its best cells: with two
    rungs clamped to the same value the surface has a long shallow valley and more than one
    local minimum, so a single start is not enough. The result depends on the counts alone
    (no start point, no iteration count to tune). `slope_resolved` is false when the rungs do
    not order as a rising characteristic (`rungs_monotone`) or the optimum sits on the edge of
    the sigma range (`sigma_at_search_bound`): such a sigma is a least-squares compromise, not
    a measured slope.
    """
    ps = [clamp_p(k, m) for k, m in zip(high, n)]

    def sse(sigma, theta):
        return sum((p - phi((od - theta) / sigma)) ** 2 for p, od in zip(ps, OD_MV))

    (s_lo, s_hi), (t_lo, t_hi) = SIGMA_RANGE_MV, THETA_RANGE_MV
    ns, nt = COARSE_STEPS
    cells = sorted((sse(s_lo + (s_hi - s_lo) * i / ns, t_lo + (t_hi - t_lo) * j / nt), i, j)
                   for i in range(ns + 1) for j in range(nt + 1))
    hs, ht = (s_hi - s_lo) / ns, (t_hi - t_lo) / nt
    best = None
    for _, i, j in cells[:REFINED_SEEDS]:
        ws, wt = hs, ht
        v = _grid_best(sse, s_lo + (s_hi - s_lo) * i / ns, t_lo + (t_hi - t_lo) * j / nt, ws, wt, 5)
        for _ in range(REFINE_LEVELS - 1):
            ws, wt = ws / 5, wt / 5
            v = _grid_best(sse, v[1], v[2], ws, wt, 5)
        if best is None or v[0] < best[0]:
            best = v
    _, sigma, theta = best
    at_bound = sigma <= s_lo + 1e-6 or sigma >= s_hi - 1e-6
    monotone = ps[1] > ps[0] > ps[2]
    return {"sigma_mv": sigma, "theta_mv": theta,
            "clamped_rungs": [r for r, k, m in zip(RUNGS, high, n) if k in (0, m)],
            "clamp_rule": CLAMP_RULE,
            "rungs_monotone": monotone,
            "sigma_at_search_bound": at_bound,
            "slope_resolved": monotone and not at_bound}


def compare_fit(record, side):
    """The committed fit of one side of a record against what `probit_fit` derives from the
    record's own counts: the parameter deviation and both sums of squares. `state` is
    `reproduced` within `FIT_TOL_MV`, `lower_sse` when the routine finds a smaller sum of
    squares than the committed parameters (that fit had not converged), else `worse`."""
    got = record["fit"][side]
    counts = record["counts"][side]
    high, n = [counts[r]["high"] for r in RUNGS], [counts[r]["n"] for r in RUNGS]
    f = probit_fit(high, n)
    dev = max(abs(f["sigma_mv"] - got["sigma_mv"]), abs(f["theta_mv"] - got["theta_mv"]))
    sse_fit = fit_sse(high, n, f["sigma_mv"], f["theta_mv"])
    sse_got = fit_sse(high, n, got["sigma_mv"], got["theta_mv"])
    if f["clamped_rungs"] != got["clamped_rungs"]:
        state = "worse"
    elif dev <= FIT_TOL_MV:
        state = "reproduced"
    elif sse_fit < sse_got:
        state = "lower_sse"
    else:
        state = "worse"
    return {"state": state, "max_deviation_mv": dev, "sse_routine": sse_fit, "sse_committed": sse_got,
            "routine": f}


def wilson(k, n, z=1.959964):
    if n == 0:
        return [0.0, 1.0]
    p = k / n
    d = 1.0 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round((c - h) / d, 3), round((c + h) / d, 3)]


def rung_counts(trials):
    """`{rung: {high, n, frac_high, wilson95}}` and the HIGH counts, over an {outcome: sample} map."""
    counts, high = {}, []
    for i, rung in enumerate(RUNGS):
        k = sum(1 for t in trials if t[i] > HIGH_ABOVE)
        n = len(trials)
        counts[rung] = {"high": k, "n": n, "frac_high": round(k / n, 4) if n else None, "wilson95": wilson(k, n)}
        high.append(k)
    return counts, high


def fit_of(counts):
    return probit_fit([counts[r]["high"] for r in RUNGS], [counts[r]["n"] for r in RUNGS])


def probit(p):
    """Standard-normal inverse CDF by bisection on `phi`, the way the schematic bench's own
    `sim/comparator-transient-noise/probit.py` computes it."""
    lo, hi = -40.0, 40.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if phi(mid) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def two_rung_slope(counts):
    """The schematic bench's ratified estimator, for comparison with its record: the +1.0 and
    -1.0 mV rungs alone, `sigma = 2 od_x / (probit(p_plus) - probit(p_minus))` and
    `theta = -sigma (probit(p_plus) + probit(p_minus)) / 2`. `None` when either rung is saturated
    (0 or n HIGH), which that estimator does not clamp."""
    n = counts["d_plus"]["n"]
    if n == 0:
        return None
    p_plus, p_minus = counts["d_plus"]["high"] / n, counts["d_minus"]["high"] / n
    if not (0.0 < p_plus < 1.0 and 0.0 < p_minus < 1.0):
        return None
    z_plus, z_minus = probit(p_plus), probit(p_minus)
    sigma = 2.0 * OD_X_MV / (z_plus - z_minus)
    return {"sigma_mv": sigma, "theta_mv": -0.5 * sigma * (z_plus + z_minus), "rungs": ["d_plus", "d_minus"]}


def outcome_groups(samples, side):
    """`{outcome: [sample, ...]}` in first-seen order; an outcome is the side's three values."""
    groups = collections.OrderedDict()
    for s in samples:
        groups.setdefault(tuple(s[rung][side] for rung in RUNGS), []).append(s["sample"])
    return groups


def side_statistics(samples, side):
    """counts, fit and distinct-trial accounting for one side over the compared samples."""
    trials = [tuple(s[rung][side] for rung in RUNGS) for s in samples]
    groups = outcome_groups(samples, side)
    counts, _ = rung_counts(trials)
    d_counts, _ = rung_counts(list(groups))
    return {
        "n": len(samples),
        "distinct": len(groups),
        "repeated": len(samples) - len(groups),
        "repeated_groups": [g for g in groups.values() if len(g) > 1],
        "counts": counts,
        "fit": fit_of(counts),
        "two_rung": two_rung_slope(counts),
        "counts_distinct": d_counts,
        "fit_distinct": fit_of(d_counts),
    }


def distinct_trials(record, side):
    """Distinct trials of any committed noise record: its `trials` block when it has one, else
    counted from its `samples`."""
    t = record.get("trials")
    if t and side in t:
        return t[side]["distinct"]
    return len(outcome_groups(record.get("samples", []), side))


def shared_outcomes(a, b, side):
    """Trials of record `a` whose outcome on `side` also occurs in record `b` (the two must be
    the same corner and netlist leg): how many such trials, and a histogram of the offset
    `b` trial - `a` trial over every matching pair. A cluster of pairs at one offset is a run
    of noise streams two batch jobs both drew; a settled outcome that recurs by chance adds
    scattered single pairs."""
    index = {}
    for s in b["samples"]:
        index.setdefault(tuple(s[rung][side] for rung in RUNGS), []).append(s["sample"])
    offsets = collections.Counter()
    shared = 0
    for s in a["samples"]:
        hits = index.get(tuple(s[rung][side] for rung in RUNGS), [])
        shared += bool(hits)
        for j in hits:
            offsets[j - s["sample"]] += 1
    return {"side": side, "trials": len(a["samples"]), "shared_trials": shared,
            "matching_pairs": sum(offsets.values()), "offsets": dict(sorted(offsets.items()))}


def envelope_corners(env):
    """`{corner_id: {sample: {rung: delta row}}}` in request order."""
    corners = collections.OrderedDict()
    for r in env["delta"]:
        if r["spec_row"] not in RUNGS:
            raise SystemExit(f"unexpected spec row {r['spec_row']!r}")
        corner, mc = r["corner_id"].rsplit("/", 1)
        corners.setdefault(corner, collections.defaultdict(dict))[int(mc[2:])][r["spec_row"]] = r
    return corners


def job_block(env, side, index):
    """The per-job block of one side's `index`-th shard (a split leg reports `fleet[]`, one block
    per shard in shard order; an unsharded leg reports the job block itself)."""
    env_side = env["testbenches"][0]["sides"][side]["environment"]
    remote = env_side["remote"]
    fleet = remote.get("fleet")
    blocks = fleet if fleet is not None else [remote]
    if index >= len(blocks):
        raise SystemExit(f"{side}: shard {index} of {len(blocks)} does not exist")
    b = blocks[index]
    return {
        "job_ids": [b.get("job_id")],
        "states": [b.get("state")],
        "exit_codes": [b.get("exit_code")],
        "elapsed_seconds": [b.get("elapsed_seconds")],
        "instance_types": [b.get("instance_type")],
        "ami_ids": [b.get("ami_id")],
        "runner_klt_versions": [b.get("runner_klt_version")],
        "compatibility": [b.get("runner_compatibility")],
        "runner_request_features": (b.get("runner_request_features") or {}).get("status"),
        "jobs_in_leg": len(blocks),
        "max_concurrent_jobs": remote.get("max_concurrent_jobs"),
        "engine_version": env_side.get("engine_version"),
        "engine_host": env_side.get("engine_host"),
    }


def repo_pin_match(prov, pin_path=None):
    """The client against `manifests/klt-pin.json`, or None when the pin is not at hand."""
    path = pin_path or HERE.parents[1] / "manifests" / "klt-pin.json"
    if not path.exists():
        return None
    pin = json.loads(path.read_text())
    return {"klt_version": prov.get("klt_version") == pin["klt_version"],
            "klt_commit": prov.get("klt_git_commit") == pin["klt_commit"],
            "pin": f"manifests/klt-pin.json {pin['klt_version']} @ {pin['klt_commit'][:12]}"}


def point_status(own):
    statuses = {r["status"] for r in own}
    for s in ("error", "fail"):
        if s in statuses:
            return s
    return "pass"


def point_counts(own):
    return {"status": point_status(own),
            "passed": sum(r["status"] == "pass" for r in own),
            "failed": sum(r["status"] == "fail" for r in own),
            "errored": sum(r["status"] == "error" for r in own)}


def build_record(env, proc, temp, vdd, request_path, units_per_job, note, source):
    request, request_sha = load_hashed(request_path, parse_constant=None) if request_path else (None, None)
    corners = envelope_corners(env)
    order = list(corners)
    want = f"{proc}/novdd/{temp:g}C/params:vdd_val={vdd:g}"
    if order.count(want) != 1:
        raise SystemExit(f"corner {want!r} not found once in the envelope: {order}")
    index = order.index(want)
    rows = corners[want]
    n = len(rows)
    samples, errored = [], []
    for i in sorted(rows):
        s = {"sample": i}
        for rung in RUNGS:
            r = rows[i].get(rung, {})
            s[rung] = {"schematic": r.get("schematic_value"), "extracted": r.get("extracted_value"),
                       "schematic_status": r.get("schematic_status"),
                       "extracted_status": r.get("extracted_status")}
            for side in SIDES:
                if r.get(side + "_value") is None:
                    errored.append({"sample": i, "spec_row": rung, "side": side,
                                    "code": (r.get("error") or {}).get("code")})
        if all(s[rung][side] is not None for rung in RUNGS for side in SIDES):
            samples.append(s)
    if not samples:
        raise SystemExit(f"{want}: no trial has a value on both sides")
    tb = env["testbenches"][0]
    stats = {side: side_statistics(samples, side) for side in SIDES}
    own = [r for r in env["delta"] if r["corner_id"].rsplit("/", 1)[0] == want]
    prov = env["provenance"]
    mc = (request or {}).get("monte_carlo") or {}
    return {
        "issue": 61,
        "request": note or "sim/comparator-pex/requests/noise.mc.json restricted to this point "
                            "(untracked throwaway copy; the committed request is unchanged)",
        "point": {"process": f"{proc} (plain mos, no mismatch models)", "temperature_c": temp, "vdd_v": vdd},
        "n": n,
        "n_compared": len(samples),
        "errored_extracted_samples": sorted({e["sample"] for e in errored if e["side"] == "extracted"}),
        "errored_schematic_samples": sorted({e["sample"] for e in errored if e["side"] == "schematic"}),
        "seed_recorded": mc.get("seed"),
        "seed_governs_noise": False,
        "od_x_mv": 1.0,
        "klt_version": prov.get("klt_version"),
        "extracted_netlist_sha256": env["extraction"]["netlist_sha256"],
        "reference_netlist_sha256": env["reference_netlist_sha256"],
        "envelope": {**point_counts(own), "corner_count": n},
        "body_bias": env.get("body_bias"),
        "model_mismatch_kind": (env.get("model_mismatch") or {}).get("kind"),
        "counts": {side: stats[side]["counts"] for side in SIDES},
        "fit": {side: stats[side]["fit"] for side in SIDES},
        "two_rung": {side: stats[side]["two_rung"] for side in SIDES},
        "trials": {side: {k: stats[side][k] for k in ("n", "distinct", "repeated", "repeated_groups")}
                   for side in SIDES},
        "counts_distinct": {side: stats[side]["counts_distinct"] for side in SIDES},
        "fit_distinct": {side: stats[side]["fit_distinct"] for side in SIDES},
        "samples": samples,
        "errored_rows": errored,
        "provenance": {
            "_note": "additive block (2026-12-06): this point may be one of several in one shared "
                     "`klt pex` envelope, so `status`/`passed`/`failed`/`errored` count this point's own rows",
            "client": {k: prov.get(k) for k in ("klt_version", "klt_git_commit", "klt_reinstall_spec",
                                                  "klayout_version")},
            "matches_repo_pin": repo_pin_match(prov),
            "fleet": {side: job_block(env, side, index) for side in SIDES},
            "pdk": env["extraction"].get("pdk"),
            "deck": prov.get("deck"),
            "request_sha256": tb.get("request_sha256"),
            "submitted_request_sha256": request_sha,
            "testbench_netlist_sha256": tb.get("netlist_sha256"),
            "schematic_netlist_sha256": tb.get("schematic_netlist_sha256"),
            "model_mismatch_kind": (env.get("model_mismatch") or {}).get("kind"),
            "shared_envelope": {"schema_version": env.get("schema_version"), "points": len(order),
                                "status": env.get("status"), "passed": env.get("passed"),
                                "failed": env.get("failed"), "errored": env.get("errored"),
                                "delta_rows": len(env["delta"])},
            "monte_carlo_seeding": {
                "seed_scope": "inert for this bench",
                "seed_scope_note": "monte_carlo.seed keys the mismatch draw only; this bench uses plain "
                                   "corner sections (no mismatch models), so the seed changes nothing "
                                   "here and does not govern the trnoise() streams",
                "monte_carlo": mc,
                "corner_index_in_request": index,
                "request_corner_order": order,
                "request_axes": (request or {}).get("corners"),
            },
            "noise_streams": {"note": NOISE_STREAM_NOTE, "units_per_job": units_per_job,
                              "trials_of_a_side_in_one_job": units_per_job is not None and units_per_job >= n},
            "envelope_source": source,
        },
    }


def check_fits(paths):
    bad, states = [], collections.Counter()
    for p in paths:
        d = json.loads(Path(p).read_text())
        if not d.get("fit") or not d.get("counts"):
            continue
        for side in SIDES:
            c = compare_fit(d, side)
            states[c["state"]] += 1
            line = (f"{Path(p).name} {side}: {c['state']} (max parameter deviation "
                    f"{c['max_deviation_mv']:.2e} mV, sum of squares routine {c['sse_routine']:.3g} "
                    f"vs committed {c['sse_committed']:.3g})")
            if c["state"] == "worse":
                bad.append(line)
            else:
                print(line)
    for b in bad:
        print("ROUTINE WORSE THAN COMMITTED FIT:", b, file=sys.stderr)
    print(", ".join(f"{k} {v}" for k, v in sorted(states.items())) or "no fitted record")
    return 1 if bad else 0


def recount(paths):
    for p in paths:
        d = json.loads(Path(p).read_text())
        if "samples" not in d:
            continue
        parts = [f"{side[:4]} {distinct_trials(d, side)}/{d.get('n_compared')}" for side in SIDES]
        print(f"{Path(p).name}: distinct trials " + ", ".join(parts))
    return 0


def shared(path_a, path_b):
    a, b = json.loads(Path(path_a).read_text()), json.loads(Path(path_b).read_text())
    for key in ("point", "klt_version", "extracted_netlist_sha256", "reference_netlist_sha256"):
        if a.get(key) != b.get(key):
            raise SystemExit(f"--shared needs two records of the same corner and client; {key} differs")
    for side in SIDES:
        s = shared_outcomes(a, b, side)
        print(f"{side}: {s['shared_trials']} of {s['trials']} trials of the first record also occur in the second "
              f"({s['matching_pairs']} matching pairs), at trial offsets (second - first: pairs) {s['offsets']}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("envelope", nargs="?")
    ap.add_argument("--proc", choices=["tt", "ff", "ss", "fs", "sf"])
    ap.add_argument("--temp", type=float)
    ap.add_argument("--vdd", type=float)
    ap.add_argument("--out")
    ap.add_argument("--request")
    ap.add_argument("--units-per-job", type=int)
    ap.add_argument("--note")
    ap.add_argument("--source")
    ap.add_argument("--check-fits", nargs="+", metavar="RECORD")
    ap.add_argument("--recount", nargs="+", metavar="RECORD")
    ap.add_argument("--shared", nargs=2, metavar=("RECORD_A", "RECORD_B"))
    a = ap.parse_args(argv)
    if a.check_fits:
        return check_fits(a.check_fits)
    if a.recount:
        return recount(a.recount)
    if a.shared:
        return shared(*a.shared)
    if not (a.envelope and a.proc and a.temp is not None and a.vdd is not None and a.out):
        ap.error("an envelope, --proc, --temp, --vdd and --out are required")
    out = Path(a.out)
    if out.exists():
        print("refusing to overwrite", out, file=sys.stderr)
        return 2
    env = json.loads(Path(a.envelope).read_text())
    temp = int(a.temp) if a.temp.is_integer() else a.temp
    vdd = int(a.vdd) if a.vdd.is_integer() else a.vdd
    rec = build_record(env, a.proc, temp, vdd, a.request, a.units_per_job, a.note, a.source)
    out.write_text(json.dumps(rec, indent=1) + "\n")
    t = rec["trials"]
    print(f"{out.name}: compared {rec['n_compared']}/{rec['n']}, distinct schematic "
          f"{t['schematic']['distinct']}, extracted {t['extracted']['distinct']}; sigma sch "
          f"{rec['fit']['schematic']['sigma_mv']:.3f} mV, ext {rec['fit']['extracted']['sigma_mv']:.3f} mV")
    return 0


if __name__ == "__main__":
    sys.exit(main())
