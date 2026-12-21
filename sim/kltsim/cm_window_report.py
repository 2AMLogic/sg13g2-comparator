"""Replay #609 point measurements. Physical span enclosures are separate evidence."""

from __future__ import annotations

import hashlib
import json
import math
import re
from functools import lru_cache
from itertools import product
from pathlib import Path
from statistics import NormalDist

from . import (
    artifacts,
    build,
    cmband,
    cmdecision,
    cm_window as window,
    edge_offset,
    grade,
)
from . import kickback_init_probe as init
from .benches import PROCESSES, SUPPLIES_V, TEMPERATURES_C

# Bonferroni includes all predeclared adaptive voltage and temperature vertices.
FAMILY_SIZE = len(window.LATTICE_UV) * len(PROCESSES) * len(SUPPLIES_V) * 5
OFFSET_STEP_MV = 3.0
OFFSET_QUANTIZATION_MV2 = OFFSET_STEP_MV**2 / 12.0


@lru_cache(maxsize=1024)
def offset_upper_mv(successes: int, alpha: float) -> float | None:
    """Invert P[Bin(256,p) >= successes] = alpha, then bound latent normal 3σ."""
    n = window.ATTEMPTS
    if not 0 <= successes <= n or not 0 < alpha < 1:
        raise ValueError("invalid central-bin count or tail probability")
    if successes == 0:
        return None  # unbounded
    low, high = 0.0, 1.0
    coefficients = [math.comb(n, i) for i in range(successes, n + 1)]
    for _ in range(54):
        p = (low + high) / 2
        tail = math.fsum(
            c * p**i * (1 - p) ** (n - i)
            for i, c in enumerate(coefficients, start=successes)
        )
        if tail < alpha:
            low = p
        else:
            high = p
    return 18 / NormalDist().inv_cdf((1 + low) / 2)


def bin_midpoint(levels):
    if len(levels) != 33 or any(not (v <= 0.1 or v >= 0.9) for v in levels):
        raise ValueError("missing or ambiguous staircase decision")
    low = [v <= 0.1 for v in levels]
    n_low = sum(low)
    if not 0 < n_low < 33 or low != [True] * n_low + [False] * (33 - n_low):
        raise ValueError("clipped or nonmonotone staircase")
    return -48 + (n_low - 0.5) * 3  # mV


def _value(index, name, unit):
    m = index.get(name) or {}
    if not isinstance(m.get("value"), (int, float)) or not isinstance(
        m.get("unit"), str
    ):
        raise ValueError(f"invalid or missing {name}")
    return grade.finite(
        grade.convert(grade.finite(m["value"], name), m["unit"], unit), name
    )


def _measurements(corner, bench, uv):
    if corner.get("status") not in ("pass", "fail"):
        raise ValueError(
            f"corner status {corner.get('status')}: {corner.get('diagnostics')}"
        )
    problem = grade._corner_problems(corner, bench, [])
    if problem:
        raise ValueError(problem)
    index, _ = grade.measurement_index(corner)
    if abs(_value(index, "vcm_meas", "V") - uv / 1e6) > cmband.VCM_TOL_V:
        raise ValueError("applied common mode differs from request")
    return index


def _draw(corner, uv):
    idx = _measurements(corner, "offset_mc", uv)
    if (
        idx["lowcount"]["status"] != "pass"
        or not 0.5 <= _value(idx, "lowcount", "levels") <= 32.5
    ):
        raise ValueError("clipped lowcount")
    levels = [_value(idx, f"rung{i}", "V/V") for i in range(33)]
    # vos_mv uses the analog sum of the rung reads, before classifying them.
    analog = -48 + (32.5 - sum(levels)) * 3
    if abs(_value(idx, "vos_mv", "mV") - analog) > 0.001:
        raise ValueError("offset card disagrees with staircase")
    return bin_midpoint(levels)


def _planned_seeds(corner_index, sample_index):
    """klt 0.9.2's per-corner, mismatch-only seed expansion for this campaign."""

    def derive(axis, first, second):
        payload = f"{window.SEED}:{axis}:{first}:{second}".encode("ascii")
        return (
            int.from_bytes(hashlib.sha256(payload).digest()[:4], "big") % 2_147_483_647
        )

    process = derive("process", corner_index, "fixed")
    mismatch = derive("mismatch", corner_index, sample_index)
    return {
        "process_seed": process,
        "mismatch_seed": mismatch,
        "seed": derive("rndseed", process, mismatch),
    }


def _identities(corners, count, corner_index):
    identities = [c.get("monte_carlo") for c in corners]
    if any(
        not isinstance(m, dict)
        or not cmband.valid_identity(m.get("seed"))
        or not cmband.valid_identity(m.get("sample_index"))
        for m in identities
    ):
        raise ValueError("missing or invalid mismatch identity")
    if (
        len(corners) != count
        or {m["sample_index"] for m in identities} != set(range(count))
        or len({m["seed"] for m in identities}) != count
    ):
        raise ValueError(f"expected {count} distinct draw indices and seeds")

    for identity in identities:
        index = identity["sample_index"]
        for field, seed in _planned_seeds(corner_index, index).items():
            if (
                not cmband.valid_identity(identity.get(field))
                or identity[field] != seed
            ):
                raise ValueError(
                    f"draw {index} {field} differs from the planned seed {seed}"
                )


def _offset(corners, uv, corner_index):
    _identities(corners, window.ATTEMPTS, corner_index)
    good, excluded = [], []
    for corner in corners:
        try:
            good.append(_draw(corner, uv))
        except (KeyError, ValueError) as exc:
            excluded.append({**corner["monte_carlo"], "reason": str(exc)})
    result = {"attempted": len(corners), "usable": len(good), "excluded": excluded}
    if len(good) < 2 or len(set(good)) == 1:
        return {**result, "problem": "insufficient usable spread"}
    per_cell = edge_offset.corrected_3sigma_bounds(good, OFFSET_STEP_MV, 0.05)
    old_family = edge_offset.corrected_3sigma_bounds(good, OFFSET_STEP_MV, 0.05 / 45)
    certain = sum(abs(m) + 1.5 <= 6 for m in good)
    # Compare the grouped CDF at each actual staircase boundary. Missing
    # observations can fall on either side. DKW supplies a simultaneous band
    # over thresholds, used here as a model diagnostic, not the scale UCB.
    sigma = per_cell["corrected_3sigma_mv"] / 3
    if sigma <= 0:
        return {**result, "problem": "zero quantization-corrected spread"}
    normal = NormalDist(per_cell["mean_mv"], sigma)
    deviations = []
    for threshold in range(-48, 49, 3):
        observed = sum(m < threshold for m in good)
        expected = normal.cdf(threshold)
        deviations.append(
            max(
                observed / len(corners) - expected,
                expected - (observed + len(excluded)) / len(corners),
                0,
            )
        )
    max_deviation = max(deviations)
    dkw_limit = math.sqrt(math.log(2 / 0.05) / (2 * len(corners)))
    model_ok = max_deviation <= dkw_limit
    upper = offset_upper_mv(certain, 0.05 / FAMILY_SIZE) if model_ok else None
    return {
        **result,
        "central_bins": certain,
        "corrected_3sigma_mv": per_cell["corrected_3sigma_mv"],
        "chi_upper95_mv": per_cell["corrected_3sigma_upper_mv"],
        "chi_upper95_over45_mv": old_family["corrected_3sigma_upper_mv"],
        "upper95_mv": offset_upper_mv(certain, 0.05) if model_ok else None,
        "grouped_cdf_max_deviation": max_deviation,
        "grouped_cdf_limit": dkw_limit,
        "grouped_normal_compatible": model_ok,
        "upper95_family_mv": upper,
        "margin_mv": None if upper is None else 15 - upper,
        "bin_counts": {v: good.count(v) for v in sorted(set(good))},
        "numeric_gate": len(good) >= 200 and upper is not None and upper < 15,
    }


def _decision(corner, uv):
    idx = _measurements(corner, cmdecision.BENCH_NAME, uv)
    for gate in cmdecision.GATES:
        value = _value(idx, gate, "V/V")
        if (gate.endswith("_first") and value > 0.1) or (
            gate.endswith("_end") and value < 0.9
        ):
            raise ValueError(f"polarity gate {gate}={value:g} V/V")
    (point,) = cmdecision.load_points({"corners": [corner]}, uv / 1e6).values()
    if point["problem"]:
        raise ValueError(point["problem"])
    value = point["values"]["td_od50_ns"]
    return {"td_od50_ns": value, "margin_ns": 1.5 - value, "numeric_gate": value <= 1.5}


def _rounding_error(value, digits=6):
    # ngspice prints six significant figures. A zero may be exact.
    return (
        0
        if value == 0
        else 0.5 * 10 ** (math.floor(math.log10(abs(value))) + 1 - digits)
    )


def _residue(corner, uv):
    idx = _measurements(corner, "kickback", uv)
    for diagnostic in corner.get("diagnostics") or []:
        if (
            not isinstance(diagnostic, dict)
            or diagnostic.get("code") not in init._REPORTED_CODES
        ):
            raise ValueError(f"untrusted kickback diagnostic: {diagnostic}")
    units = {card["name"]: card["unit"] for card in init.observables("init")}
    units.update({name: "V/V" for name in init.GATES})
    units.update({name: "V" for name in (*init.SAMPLES, "vdd_meas")})
    units[init.RESIDUE] = "uV"
    values = {name: _value(idx, name, unit) for name, unit in units.items()}
    failed = []
    for name, rule in (("release", init._rule_release), *init._RULES):
        passed, detail = rule(values)
        if not passed:
            failed.append(f"{name}: {detail}")
    if failed:
        raise ValueError(" / ".join(failed))
    b0, b1, c0, c1 = (values[n] for n in init.SAMPLES)
    reconstructed = abs((c1 - c0) - (b1 - b0)) * 1e6
    card = values[init.RESIDUE]
    tolerance = sum(
        _rounding_error(v) for v in (b0, b1, c0, c1)
    ) * 1e6 + _rounding_error(card)
    if (
        card < 0
        or abs(reconstructed - card) > tolerance
        or (card <= 100) != (reconstructed <= 100)
    ):
        raise ValueError(f"residue disagreement: {card:g} vs {reconstructed:g} µV")
    return {
        "card_uv": card,
        "from_samples_uv": reconstructed,
        "margin_uv": 100 - max(card, reconstructed),
        "numeric_gate": max(card, reconstructed) <= 100,
        "diagnostics": corner.get("diagnostics", []),
    }


def _check_worker_models(remote):
    """Check the executed library and release on every worker used by this part."""
    if not isinstance(remote, dict):
        raise ValueError("missing fleet worker records")
    jobs = remote.get("fleet", [remote])
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("missing fleet worker records")
    job_ids = [job["job_id"] for job in jobs]
    if any(not isinstance(j, str) or not j.strip() for j in job_ids):
        raise ValueError("missing fleet job ID")
    if "fleet" in remote and (
        job_ids != remote.get("job_ids") or len(set(job_ids)) != len(jobs)
    ):
        raise ValueError("inconsistent fleet job inventory")
    for job in jobs:
        worker = job.get("worker_environment")
        if not isinstance(worker, dict) or worker.get("capture") != "ok":
            raise ValueError("missing fleet worker environment capture")
        # The aggregate engine_version is the last shard's; klt keeps each
        # worker's own banner, so every worker must identify ngspice 47.
        simulator = worker.get("simulator")
        banner = (
            simulator.get("version_banner") if isinstance(simulator, dict) else None
        )
        found = (
            re.search(r"ngspice-(\d+)(?!\d)", banner)
            if isinstance(banner, str)
            else None
        )
        if (
            not isinstance(simulator, dict)
            or simulator.get("version_probe") != "ok"
            or not found
            or found.group(1) != "47"
        ):
            raise ValueError("worker ngspice version missing or not the planned 47")
        pdk = worker["pdk"]
        if (
            pdk["variant"] != "ihp-sg13g2"
            or pdk["models_staged"] is not False
            or pdk["stamp_scope"] != "executed"
            or worker.get("model_inputs")
            or job.get("runner_model_inputs")
        ):
            raise ValueError(
                "missing or conflicting worker PDK evidence for the installed models"
            )
        if (
            job["runner_models_lib_sha256"] != window.MODEL_SHA
            or job["models_lib_comparison"]["status"] != "match"
        ):
            raise ValueError("worker cornerMOSlv.lib digest missing or mismatched")

        # klt hashes the store's version string or the normalized SOURCES text.
        # A fetched-only client may have no comparable stamp. In that case the
        # worker must still independently identify the executed release.
        stamp, scheme = pdk["stamp_text"], pdk["stamp_scheme"]
        comparison = worker["pdk_stamp_comparison"]
        if stamp is None and scheme is None:
            # A klt 0.10 runner on a flat-layout install finds neither a
            # SOURCES file nor a parent store stamp to hash. The executed
            # tree's own .pdk-store.json is then its release record.
            if (
                pdk["stamp_sha256"] is not None
                or pdk.get("store_layout") != "flat"
                or comparison["status"] != "not_comparable"
                or comparison.get("reason") != "worker_stamp_unavailable"
            ):
                raise ValueError("conflicting worker PDK evidence for the flat install")
            install = pdk.get("install")
            version = install.get("version") if isinstance(install, dict) else None
            if version not in ("0.3.0", "v0.3.0") or not (
                isinstance(install.get("sha256"), str)
                and re.fullmatch(r"[0-9a-fA-F]{64}", install["sha256"])
            ):
                raise ValueError("worker PDK install record does not identify SG13G2 0.3.0")
            continue

        if not isinstance(stamp, str):
            raise ValueError("missing executed worker PDK release stamp")
        if scheme == "store-version-sha256" and stamp.startswith("store:"):
            version = stamp.removeprefix("store:")
        elif scheme == "sources-sha256":
            version = stamp
        else:
            raise ValueError("unknown executed worker PDK release stamp")
        digest = build.sha256_bytes(version.encode())
        if version not in ("0.3.0", "v0.3.0") or pdk["stamp_sha256"] != digest:
            raise ValueError("worker PDK release stamp does not identify SG13G2 0.3.0")
        if comparison["status"] != "match" and not (
            comparison["status"] == "not_comparable"
            and comparison.get("reason") in ("scheme_differs", "client_stamp_unavailable")
        ):
            raise ValueError("conflicting worker PDK stamp comparison")


def _load_part(out, tag, files, uv, stratum):
    """Rebuild the planned inputs and bind the invocation and fleet result to them."""
    req_path = out / (tag + ".request.json")
    request = json.loads(files[req_path])
    body_path = out / request["netlist"]
    paths = [(p, files[p]) for p in (req_path, body_path)]
    problems = artifacts.check(paths)
    if problems:
        raise ValueError(problems[0].replace(str(out) + "/", ""))
    envelope = out / (tag + ".envelope.json")
    invocation = out / (tag + ".invocation.json")
    if not all(p.is_file() and not p.is_symlink() for p in (envelope, invocation)):
        raise ValueError(f"missing or unsafe {tag} envelope/invocation")
    raw = envelope.read_bytes()
    data, inv = json.loads(raw), json.loads(invocation.read_bytes())
    if not isinstance(data, dict) or not isinstance(inv, dict):
        raise ValueError("invalid envelope/invocation")
    grade.check_invocation_digests(
        tag,
        inv,
        {"request_sha256": build.sha256_bytes(files[req_path])},
        build.sha256_bytes(raw),
        problems,
    )
    if problems:
        raise ValueError(problems[0])
    if any(
        inv.get(k) != v
        for k, v in {"tag": tag, "issue": 609, "vcm_uv": uv, "stratum": stratum}.items()
    ):
        raise ValueError("invocation identifies a different campaign part")
    env = data["environment"]
    sha = build.sha256_bytes(files[body_path])
    if (
        data["provenance"]["input"]["content_hash"] != "sha256:" + sha
        or env["netlist_sha256"] != sha
        or env["engine"] != "ngspice"
        or env["engine_version"] != "47"
        or env["models_lib_sha256_scope"] != "client"
        or env["models_lib_sha256"] != window.MODEL_SHA
    ):
        raise ValueError("body, simulator or client model identity mismatch")
    _check_worker_models(env["remote"])
    if "monte_carlo" in request:
        measured = env.get("monte_carlo") or {}
        if any(
            measured.get(k) != request["monte_carlo"][k] for k in ("n", "seed", "vary")
        ):
            raise ValueError(
                "Monte Carlo count, seed, or mismatch mode differs from request"
            )
    if inv.get("exit_code") not in (0, 3, 4):
        raise ValueError("invocation did not produce graded results")
    expected = request["corners"]
    # klt 0.9.2 expands process, zipped supply rails, then temperature.
    # Indices restart for each process-split request and each stratum.
    planned = product(
        expected["process"], expected["supply_v"]["vsup"], expected["temperature_c"]
    )
    by_key = {key: (index, []) for index, key in enumerate(planned)}
    for c in data["corners"]:
        if not isinstance(c, dict) or not isinstance(c.get("supply_v"), dict):
            raise ValueError(f"malformed corner in {tag}")
        proc, supplies, temp = c["process"], c["supply_v"], c["temperature_c"]
        v = supplies["vsup"]
        if (
            proc not in expected["process"]
            or temp not in expected["temperature_c"]
            or set(supplies) != set(expected["supply_v"])
            or any(
                s != v or s not in expected["supply_v"][k] for k, s in supplies.items()
            )
            or (c.get("monte_carlo") is not None) != ("monte_carlo" in request)
        ):
            raise ValueError(f"unexpected corner in {tag}: {c.get('corner_id')}")
        by_key[proc, v, temp][1].append(c)
    return by_key


def _control(points, uv):
    for section in ("mos_tt_mismatch", "mos_tt"):
        corner_index, corners = points[section, 1.2, 27]
        _identities(corners, 4, corner_index)
        values = [_draw(c, uv) for c in corners]
        if (len(set(values)) > 1) != section.endswith("_mismatch"):
            raise ValueError(f"four-draw control has unexpected spread in {section}")


def point_table(root: Path, uv: int, intermediate=False):
    """Numeric point gates only. An unavailable part gets an entry at every affected corner."""
    stratum = "intermediate" if intermediate else "graded"
    out = root / window.condition(uv).name / stratum
    files = dict(window.inputs(out, uv, intermediate=intermediate))
    parts, errors = {}, {}
    for req in files:
        if not req.name.endswith(".request.json"):
            continue
        tag = req.name.removesuffix(".request.json")
        try:
            parts[tag] = _load_part(out, tag, files, uv, stratum)
            if tag == "offset-control":
                _control(parts[tag], uv)
        except (OSError, KeyError, TypeError, ValueError) as exc:
            errors[tag] = str(exc)
    rows = []
    temperatures = [-6.5, 76] if intermediate else TEMPERATURES_C
    for proc, v, t in product(PROCESSES, SUPPLIES_V, temperatures):
        row = {"vcm_uv": uv, "process": proc, "supply_v": v, "temperature_c": t}
        for name, tag, section, calc in (
            (
                "offset",
                f"offset_mc.mos_{proc}_mismatch",
                f"mos_{proc}_mismatch",
                _offset,
            ),
            ("decision", "regeneration", f"mos_{proc}", _decision),
            ("residue", "kickback", f"mos_{proc}", _residue),
        ):
            try:
                if tag in errors:
                    raise ValueError(errors[tag])
                corner_index, corners = parts[tag][section, v, t]
                if not corners:
                    raise ValueError(f"missing cell in {tag}")
                if name == "offset":
                    row[name] = calc(corners, uv, corner_index)
                    if "offset-control" in errors:
                        row[name]["problem"] = errors["offset-control"]
                        row[name]["numeric_gate"] = False
                else:
                    if len(corners) != 1:
                        raise ValueError(f"multiple results for cell in {tag}")
                    row[name] = calc(corners[0], uv)
            except (KeyError, ValueError) as exc:
                row[name] = {"problem": str(exc), "numeric_gate": False}
        rows.append(row)
    return rows


MARGINS = {"offset": "margin_mv", "decision": "margin_ns", "residue": "margin_uv"}


def intersect(points, voltages, enclosures):
    """Apply reviewed excursion bounds to adjacent rectangles. Never infer a bound from samples."""
    by_key = {}
    for point in points:
        key = tuple(
            point[k] for k in ("vcm_uv", "process", "supply_v", "temperature_c")
        )
        if key in by_key:
            raise ValueError(f"duplicate point {key}")
        by_key[key] = point
    certs = {}
    for entry in enclosures:
        a, b = entry["vcm_uv"]
        c, d = entry["temperature_c"]
        key = (a, b, entry["process"], entry["supply_v"], c, d, entry["row"])
        if key in certs:
            raise ValueError(f"duplicate excursion bound for {key}")
        if not isinstance(entry["source"], str) or not entry["source"].strip():
            raise ValueError(
                f"missing source of excursion and validity bounds for {key}"
            )
        for name in ("per_volt", "per_degree", "error"):
            v = entry[name]
            if type(v) not in (int, float) or not math.isfinite(v) or v < 0:
                raise ValueError(f"invalid {name} bound for {key}")
        certs[key] = entry

    spans, components = [], []
    for a, b in zip(voltages, voltages[1:]):
        temps = sorted(set(TEMPERATURES_C) | {k[3] for k in by_key if k[0] in (a, b)})
        limits = []
        binding = None
        for p, v, (c, d), (row, margin) in product(
            PROCESSES, SUPPLIES_V, zip(temps, temps[1:]), MARGINS.items()
        ):
            vertices = [
                by_key.get((uv, p, v, t), {}).get(row, {})
                for uv, t in product((a, b), (c, d))
            ]
            key = (a, b, p, v, c, d, row)
            cell = {"process": p, "supply_v": v, "temperature_c": [c, d], "row": row}
            if any(not x.get("numeric_gate") or x.get("problem") for x in vertices):
                limits.append(
                    {**cell, "reason": "vertex missing, rejected or outside limit"}
                )
            elif key not in certs:
                limits.append({**cell, "reason": "missing within-span enclosure"})
            else:
                proof = certs[key]
                excursion = (
                    proof["per_volt"] * (b - a) / 2e6
                    + proof["per_degree"] * (d - c) / 2
                    + proof["error"]
                )
                h = min(x[margin] for x in vertices)
                # Normalize to the row limit before comparing margins across rows.
                fraction = (h - excursion) / {
                    "offset": 15,
                    "decision": 1.5,
                    "residue": 100,
                }[row]
                evaluated = {
                    **cell,
                    **proof,
                    "min_headroom": h,
                    "excursion": excursion,
                    "remaining_fraction": fraction,
                }
                if fraction <= 0:
                    limits.append({**evaluated, "reason": "insufficient headroom"})
                if binding is None or fraction < binding["remaining_fraction"]:
                    binding = evaluated
        spans.append(
            {
                "vcm_uv": [a, b],
                "limiting_rectangles": limits,
                "binding_evaluated": binding,
            }
        )
        if not limits:
            if components and components[-1][1] == a:
                components[-1][1] = b
            else:
                components.append([a, b])
    return {
        "components_uv": components,
        "spans": spans,
        "useful_component_uv": next(
            (s for s in components if s[0] <= 570000 and s[1] >= 630000), None
        ),
    }


def report(root, enclosures):
    # A bound must travel with the specific derivation that a reviewer can
    # inspect. Validate its identity once even if many rectangles cite it.
    for source, digest in {(e["source"], e["source_sha256"]) for e in enclosures}:
        path = (root / source).resolve()
        if (
            Path(source).is_absolute()
            or root.resolve() not in path.parents
            or not path.is_file()
            or build.sha256_file(path) != digest
        ):
            raise ValueError(f"missing or mismatched enclosure derivation: {source}")
    # Include the whole initial grid, and every measured refinement. Excluding
    # a staged interior failure could make two disjoint components appear joined.
    voltages = sorted(
        set(window.INITIAL_UV)
        | {
            uv
            for uv in window.LATTICE_UV
            if (root / window.condition(uv).name).exists()
        }
    )
    points = []
    for uv in voltages:
        points.extend(point_table(root, uv))
        if (root / window.condition(uv).name / "intermediate").exists():
            points.extend(point_table(root, uv, intermediate=True))
    return {
        "points": points,
        "enclosures": enclosures,
        "interpretation": "Components are conditional on the independently reviewed excursion "
        "and validity bounds cited in enclosures and the latent-offset model.",
        **intersect(points, voltages, enclosures),
    }


HYPOTHETICAL_SOURCE = "hypothetical vertex secants; the plan forbids these as enclosures"


def _response(row, cell):
    """The quantity a span enclosure bounds, in the row's units."""
    if "problem" in cell:
        return None
    if row == "residue":
        return max(cell["card_uv"], cell["from_samples_uv"])
    return cell["corrected_3sigma_mv" if row == "offset" else "td_od50_ns"]


def offset_scale_bound(cell, alpha):
    """A one-sided chi-square bound on a graded offset cell's population 3sigma,
    rebuilt from its stored summary: upper below alpha 0.5, lower above."""
    n = cell["usable"]
    s2 = ((cell["corrected_3sigma_mv"] / 3) ** 2 + OFFSET_QUANTIZATION_MV2) * n / (n - 1)
    sigma2 = (n - 1) * s2 / edge_offset.chi2_quantile(alpha, n - 1)
    return 3 * math.sqrt(max(sigma2 - OFFSET_QUANTIZATION_MV2, 0.0))


def _chords(values):
    """Largest absolute vertex-to-vertex change across voltage, then across
    temperature, for vertices ordered (a,c), (a,d), (b,c), (b,d)."""
    ac, ad, bc, bd = values
    return max(abs(bc - ac), abs(bd - ad)), max(abs(ad - ac), abs(bd - bc))


def _chord_floor(upper, lower, i, j):
    """Least value of |y_j - y_i| consistent with the two vertices' bounds."""
    return max(0.0, lower[j] - upper[i], lower[i] - upper[j])


def _passing_rectangles(points, voltages):
    by_key = {}
    for point in points:
        key = tuple(point[k] for k in ("vcm_uv", "process", "supply_v", "temperature_c"))
        if key in by_key:
            raise ValueError(f"duplicate point {key}")
        by_key[key] = point
    for a, b in zip(voltages, voltages[1:]):
        temps = sorted(set(TEMPERATURES_C) | {k[3] for k in by_key if k[0] in (a, b)})
        for p, v, (c, d), row in product(
            PROCESSES, SUPPLIES_V, zip(temps, temps[1:]), MARGINS
        ):
            cells = [
                by_key.get((uv, p, v, t), {}).get(row, {})
                for uv, t in product((a, b), (c, d))
            ]
            cell = {
                "vcm_uv": [a, b],
                "process": p,
                "supply_v": v,
                "temperature_c": [c, d],
                "row": row,
            }
            if any(not x.get("numeric_gate") or x.get("problem") for x in cells):
                yield cell, None
            else:
                yield cell, cells


def feasibility(points, voltages, alpha=0.05 / 8):
    """Per rectangle, the four-vertex headroom and the least excursion any
    valid enclosure could claim.

    The plan accepts a rectangle when H > Lv*dV/2 + Lt*dT/2 + E. A valid Lv is
    at least the response's true voltage chord over dV, and that chord is at
    least the observed chord less twice the error allowance; likewise Lt. Over
    every E >= 0 no valid enclosure claims less than half the larger axis
    chord, whatever its derivation. The offset response is a population scale
    known only through its draws, so that row also bounds each chord by
    one-sided chi-square limits at ``alpha`` per vertex: ``floor_lower_bound_mv``
    holds with confidence at least ``1 - 8*alpha``. A floor at or above H is
    infeasible for every valid enclosure, and no finer voltage grid changes
    that; only the plan's single temperature split can.
    """
    rectangles = []
    for cell, cells in _passing_rectangles(points, voltages):
        if cells is None:
            rectangles.append(
                {**cell, "status": "vertex missing, rejected or outside limit"}
            )
            continue
        headroom = min(x[MARGINS[cell["row"]]] for x in cells)
        change_v, change_t = _chords([_response(cell["row"], x) for x in cells])
        floor = max(change_v, change_t) / 2
        entry = {
            **cell,
            "min_headroom": headroom,
            "change_across_voltage": change_v,
            "change_across_temperature": change_t,
            "floor": floor,
            "headroom_over_floor": None if floor == 0 else headroom / floor,
            "status": (
                "infeasible for any valid enclosure"
                if headroom <= floor
                else "enclosure unavailable"
            ),
        }
        if cell["row"] == "offset":
            upper = [offset_scale_bound(x, alpha) for x in cells]
            lower = [offset_scale_bound(x, 1 - alpha) for x in cells]
            floor_lb = max(
                _chord_floor(upper, lower, 0, 2),
                _chord_floor(upper, lower, 1, 3),
                _chord_floor(upper, lower, 0, 1),
                _chord_floor(upper, lower, 2, 3),
            ) / 2
            entry.update(
                floor_lower_bound_mv=floor_lb,
                floor_confidence=1 - 8 * alpha,
                infeasible_at_confidence=headroom <= floor_lb,
            )
        rectangles.append(entry)
    return rectangles


def hypothetical_enclosures(points, voltages, scale=1.0, error=0.0):
    """Enclosure entries equal to each rectangle's observed vertex secants
    times ``scale``. The plan rejects a largest observed secant as a bound;
    these only measure the slack a revised rule would have."""
    if not math.isfinite(scale) or scale < 1:
        raise ValueError("a secant-derived bound needs a finite scale of at least 1")
    entries = []
    for cell, cells in _passing_rectangles(points, voltages):
        if cells is None:
            continue
        change_v, change_t = _chords([_response(cell["row"], x) for x in cells])
        (a, b), (c, d) = cell["vcm_uv"], cell["temperature_c"]
        entries.append(
            {
                "vcm_uv": [a, b],
                "temperature_c": [c, d],
                "process": cell["process"],
                "supply_v": cell["supply_v"],
                "row": cell["row"],
                "per_volt": change_v * scale * 1e6 / (b - a),
                "per_degree": change_t * scale / (d - c),
                "error": error,
                "source": HYPOTHETICAL_SOURCE,
                "source_sha256": "0" * 64,
            }
        )
    return entries
