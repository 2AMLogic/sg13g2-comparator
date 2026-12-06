"""Command line for the issue #62 klt sim corner-verification campaign.

    python3 sim/run_klt_corner_verification.py build  --campaign ID
    python3 sim/run_klt_corner_verification.py smoke  --bench NAME --osdi-dir DIR [--klt KLT]
    python3 sim/run_klt_corner_verification.py run    --campaign ID --bench NAME [--klt KLT]
    python3 sim/run_klt_corner_verification.py grade  --campaign ID

``build`` writes the committed (batch-form) bodies and requests into
``sim/klt-corner-verification/campaigns/ID/``. ``run`` submits one of them
with ``klt sim`` (the request itself says ``backend: batch``, so the corner
grid runs on the batch fleet, never on this host) and stores the envelope
exactly as printed, plus the invocation. ``smoke`` runs ONE corner of a
bench locally (``--backend local``) from a scratch directory, for checking
OSDI loading, model-section switching and the derived measurements before a
campaign; it writes nothing under ``sim/``. ``grade`` reads committed
envelopes and writes ``grading.json`` / ``grading.md``.

Run from the repository root: ``klt sim`` reports the netlist path relative
to the invoking repo, and ``klt signoff``'s re-hash of a cited envelope's
netlist resolves against it.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from . import build as build_mod
from . import declared_n as declared_n_mod
from . import estimate as estimate_mod
from . import fixture as fixture_mod
from . import artifacts as artifacts_mod
from . import grade as grade_mod
from . import ibsweep as ibsweep_mod
from . import sizesweep as sizesweep_mod
from . import loadwidth as loadwidth_mod
from . import noise_full as noise_full_mod
from . import benches as benches_mod
from .benches import ALL_BENCHES, BENCHES, FIXTURE_BENCHES

CAMPAIGNS_DIR = build_mod.EXPERIMENT_DIR / "campaigns"


def _campaign_dir(campaign: str) -> Path:
    return CAMPAIGNS_DIR / campaign


def _klt_version(klt: str) -> str:
    out = subprocess.run([klt, "--version"], capture_output=True, text=True, check=False)
    return (out.stdout or out.stderr).strip()


def _parse_overrides(items) -> dict:
    overrides = {}
    for item in items or []:
        key, _, value = item.partition("=")
        overrides[key] = float(value)
    return overrides


def _rel(path: Path) -> Path:
    """Repo-relative form of ``path`` (as ``klt sim`` records it); a path
    outside the repo (tests use temporary campaign dirs) is kept absolute."""
    try:
        return path.relative_to(build_mod.REPO_ROOT)
    except ValueError:
        return path


def _json_bytes(obj) -> bytes:
    return (json.dumps(obj, indent=2) + "\n").encode("utf-8")


def _commit_planned_paths(planned, force: bool, label: str,
                          evidence: str | None = None) -> set[Path] | None:
    """Write a precomputed input set append-only (issue #105).

    Every destination that exists must already hold exactly the proposed
    bytes, else nothing is written (an identical regeneration leaves bytes and
    timestamps alone). ``force`` keeps the explicit scratch contract and
    overwrites. ``evidence`` names the append-only input class of a
    ``--series`` driver (issue #543): the refusal is then the shared
    artifacts contract's, instead of the bench-campaign builder's wording.
    Returns the paths written, or None (after printing why) on a refusal.
    """
    if force:
        for path, data in planned:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        return {path for path, _ in planned}
    try:
        if evidence is None:
            return set(build_mod.commit_inputs(planned))
        return set(artifacts_mod.commit(
            planned,
            differs=f"exists and differs -- {evidence} is append-only; use a new --series",
            dup="two different contents proposed for one input file"))
    except build_mod.BuildError as exc:
        print(f"{label}: {exc}", file=sys.stderr)
        return None
    except artifacts_mod.ArtifactConflict as exc:
        print(f"{label}: {exc}", file=sys.stderr)
        return None


def _commit_planned(planned, args, label: str) -> bool:
    """Write a helper command's precomputed inputs append-only (issue #105);
    ``--force`` keeps its explicit scratch contract and overwrites. Returns
    False (after printing why) on a refusal."""
    return _commit_planned_paths(planned, getattr(args, "force", False), label) is not None


def commit_build(label: str,
                 planned: list[tuple[Path, bytes]] | Callable[[], list[tuple[Path, bytes]]],
                 *, force: bool = False, evidence: str | None = None) -> int:
    """Commit a ``build`` command's inputs and report every planned path.

    ``planned`` is the (destination, bytes) list, or a zero-argument callable
    returning it when the planning itself can refuse with ``BuildError`` (it
    is then evaluated under the same guard). A refusal prints
    ``<label>: <reason>`` to stderr and returns 1 with nothing written;
    otherwise each path is reported as ``wrote`` (newly created) or
    ``unchanged`` (already held exactly these bytes) and 0 is returned.
    ``evidence`` names the append-only input class of a ``--series`` driver
    (e.g. ``"campaign evidence"``): the commit then goes through the shared
    artifacts contract with that wording instead of the bench-campaign
    builder's (issue #543).
    """
    if callable(planned):
        try:
            planned = planned()
        except build_mod.BuildError as exc:
            print(f"{label}: {exc}", file=sys.stderr)
            return 1
    created = _commit_planned_paths(planned, force, label, evidence=evidence)
    if created is None:
        return 1
    for path, _ in planned:
        print(f"{'wrote' if path in created else 'unchanged'} {_rel(path)}")
    return 0


def cmd_build(args) -> int:
    out_dir = _campaign_dir(args.campaign)
    names = args.bench or list(BENCHES)
    offset_n = getattr(args, "offset_n", None)
    if offset_n is not None:
        # A larger offset campaign is an explicit, offset-only request: it never
        # silently re-sizes (or is combined with) the other benches.
        try:
            benches_mod.validate_offset_n(offset_n)
        except ValueError as exc:
            print(f"build: {exc}", file=sys.stderr)
            return 2
        if names != ["offset_mc"]:
            print("build: --offset-n requires --bench offset_mc and no other bench",
                  file=sys.stderr)
            return 2
    overrides = _parse_overrides(args.dut_param)
    geometry = build_mod.parse_geometry(getattr(args, "geometry", None)) or None
    candidate = None
    if getattr(args, "candidate", None):
        try:
            cand_name, cand_path, _ = build_mod.load_candidate(args.candidate)
        except build_mod.BuildError as exc:
            print(f"build: {exc}", file=sys.stderr)
            return 2
        candidate = (cand_name, cand_path)
    # Compose EVERY selected bench's inputs before writing anything, then
    # commit them append-only: a conflict in any bench changes no file.
    planned: list[tuple[Path, bytes]] = []
    for name in names:
        bench = benches_mod.offset_mc_with_n(offset_n) if name == "offset_mc" else ALL_BENCHES[name]
        if args.bias_probes and name == "regeneration":
            bench = benches_mod.regeneration_with_bias_probes(bench)
        if getattr(args, "screen", False) and bench.split_by_process:
            # issue #497: a process-split bench's screen parts stay split --
            # one six-point part per screening process section, so the parts
            # tile the 18-point grid exactly once (a request-only rewrite of
            # the five full-grid parts duplicated every point five times).
            planned += sizesweep_mod.plan_screen_inputs(
                bench, out_dir, param_overrides=overrides or None,
                geometry_overrides=geometry, candidate=candidate)[2]
            continue
        files = build_mod.plan_bench_inputs(
            bench, out_dir, target="batch", param_overrides=overrides or None,
            geometry_overrides=geometry, candidate=candidate)[2]
        if getattr(args, "screen", False):
            files = [(path, sizesweep_mod.screen_request(data)
                      if path.name.endswith(".request.json") else data)
                     for path, data in files]
        planned += files
    return commit_build("build", planned)


def cmd_smoke(args) -> int:
    bench = ALL_BENCHES[args.bench]
    work = Path(args.work or tempfile.mkdtemp(prefix=f"kltsim-smoke-{bench.name}-"))
    body, (request_path, *rest) = build_mod.write_bench_inputs(
        bench, work, target="local", osdi_dir=args.osdi_dir, split=False
    )
    request = json.loads(request_path.read_text(encoding="utf-8"))
    # ONE corner: a debug probe, which host policy allows locally.
    request["corners"]["process"] = [args.process or bench.process_sections[0]]
    request["corners"]["supply_v"] = {k: [args.supply] for k in bench.supply_keys}
    request["corners"]["temperature_c"] = [args.temperature]
    if "monte_carlo" in request:
        request["monte_carlo"]["n"] = 1
    request_path.write_text(json.dumps(request, indent=2) + "\n", encoding="utf-8")
    cmd = [args.klt, "sim", str(request_path), "--backend", "local",
           "--format", "json", "-o", str(work / "artifacts")]
    print("$ " + " ".join(cmd), file=sys.stderr)
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    (work / "envelope.json").write_text(proc.stdout, encoding="utf-8")
    print(f"klt sim exit {proc.returncode}; work dir {work}", file=sys.stderr)
    if proc.stderr.strip():
        print(proc.stderr.strip()[-2000:], file=sys.stderr)
    try:
        env = json.loads(proc.stdout)
    except json.JSONDecodeError:
        print(proc.stdout[-2000:])
        return 1
    print(json.dumps({"status": env.get("status"), "corners": [
        {"corner_id": c["corner_id"], "status": c["status"],
         "diagnostics": c.get("diagnostics"),
         "measurements": {m["name"]: m["value"] for m in c["measurements"]}}
        for c in env.get("corners", [])]}, indent=1))
    return 0


def cmd_fixture(args) -> int:
    """Run the DUT-free known-charge fixture as ONE local unit (a single
    corner, no grid), keep its request/body/envelope/invocation in
    ``campaigns/ID/fixture/``, and write the measured-vs-analytic table."""
    bench = FIXTURE_BENCHES[args.bench]
    out_dir = _campaign_dir(args.campaign) / "fixture"
    body_name = f"{bench.name}.body.spice"
    request_path = out_dir / f"{bench.name}.request.json"
    planned = [
        (out_dir / body_name, build_mod.compose_fixture_body(bench).encode("utf-8")),
        (request_path, _json_bytes(build_mod.compose_fixture_request(bench, body_name))),
    ]
    if not _commit_planned(planned, args, "fixture"):
        return 1
    # Same append-only submit path as the campaign; the request pins
    # backend=local and a single unit, which host policy allows.
    code = _submit(request_path, out_dir, bench.name, args, backend="local")
    if code:
        return code
    env = json.loads((out_dir / f"{bench.name}.envelope.json").read_text(encoding="utf-8"))
    report = fixture_mod.check_envelope(bench, env)
    (out_dir / f"{bench.name}.check.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (out_dir / f"{bench.name}.check.md").write_text(fixture_mod.render_markdown(report), encoding="utf-8")
    print(fixture_mod.render_markdown(report))
    return 0 if report["ok"] else 2


_AMMETER_LINES = ("vkp ", "vkn ", "Bqp ", "Cqp ", "Rqp ", "Bqn ", "Cqn ", "Rqn ")


def strip_instrument(body: str) -> str:
    """The kickback body with the Q_kick instrument removed and the DUT pins
    wired straight to the source network (apa_pin -> apa, ana_pin -> ana):
    the pre-#62 circuit, for the decisions-unchanged A/B."""
    kept = []
    for line in body.split("\n"):
        if line.startswith(_AMMETER_LINES):
            continue
        if line.startswith("Xa "):
            line = line.replace("apa_pin", "apa").replace("ana_pin", "ana")
        kept.append(line)
    return "\n".join(kept)


_AB_OK_STATUS = ("pass", "fail", "ok")  # a measurement-level gate fail is not an invalid control


def _finite(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _expected_decisions(request: dict) -> set[str]:
    return {m["name"] for m in request.get("measurements") or []
            if str(m.get("name", "")).startswith("dout_")}


def validate_ab_envelope(env, request: dict, expected_names, arm: str) -> list[str]:
    """Why this arm's envelope cannot support a decisions-unchanged verdict
    (issue #106). Every message is prefixed ``<arm>: <field>``; empty means
    valid. Pure: the expectation comes from the arm's own generated request."""
    if not isinstance(env, dict):
        return [f"{arm}: envelope is not an object"]
    diags = []
    status = env.get("status")
    if status not in _AB_OK_STATUS:
        diags.append(f"{arm}: status {status!r} is not one of {list(_AB_OK_STATUS)}")
    corners = env.get("corners")
    if not isinstance(corners, list) or len(corners) != 1:
        n = len(corners) if isinstance(corners, list) else None
        diags.append(f"{arm}: corners must hold exactly one entry, found {n}")
        return diags
    corner = corners[0]
    if not isinstance(corner, dict):
        return diags + [f"{arm}: corners[0] is not an object"]
    if corner.get("status") == "error":
        codes = ",".join(sorted({str(d.get("code", "?")) for d in corner.get("diagnostics") or []
                                 if isinstance(d, dict)}))
        diags.append(f"{arm}: corners[0].status is error ({codes or 'no diagnostic'})")
    req = request.get("corners") or {}
    want_p = (req.get("process") or [None])[0]
    if corner.get("process") != want_p:
        diags.append(f"{arm}: corners[0].process {corner.get('process')!r} != requested {want_p!r}")
    want_t = (req.get("temperature_c") or [None])[0]
    got_t = corner.get("temperature_c")
    if not _finite(got_t) or not _finite(want_t) or abs(got_t - want_t) > 1e-9:
        diags.append(f"{arm}: corners[0].temperature_c {got_t!r} != requested {want_t!r}")
    got_s = corner.get("supply_v")
    got_s = got_s if isinstance(got_s, dict) else {}
    for key, vals in (req.get("supply_v") or {}).items():
        got = got_s.get(key)
        if not _finite(got) or abs(got - vals[0]) > 1e-9:
            diags.append(f"{arm}: corners[0].supply_v.{key} {got!r} != requested {vals[0]!r}")
    count = {}
    for m in corner.get("measurements") or []:
        if isinstance(m, dict):
            count.setdefault(m.get("name"), []).append(m)
    for name in sorted(expected_names):
        ms = count.get(name, [])
        if not ms:
            diags.append(f"{arm}: {name} missing")
        elif len(ms) > 1:
            diags.append(f"{arm}: {name} duplicated ({len(ms)} entries)")
        elif not _finite(ms[0].get("value")):
            diags.append(f"{arm}: {name} value {ms[0].get('value')!r} is not a finite number")
    return diags


def cmd_ab(args) -> int:
    """Decisions-unchanged A/B (issue #78): the kickback bench with and
    without the 0 V ammeters + integrators, ONE corner each, submitted to
    the batch fleet like every DUT run (this host's ngspice 42 cannot load
    the PDK's OSDI v0.4 models, so the DUT cannot run locally at all). Writes request/body/envelope per arm and
    ``ab.json`` comparing every dout_* / probe measurement."""
    bench = BENCHES["kickback"]
    out_dir = _campaign_dir(args.campaign) / "ab"
    base = build_mod.compose_body(bench, build_mod.BATCH_OSDI_DIR)
    arms = {"with_instrument": base, "without_instrument": strip_instrument(base)}
    # Compose BOTH arms before writing or submitting anything, so a conflict
    # in the second arm leaves the first untouched (issue #105).
    planned = []
    requests = {}
    for arm, body in arms.items():
        body_name = f"kickback-{arm}.body.spice"
        request = build_mod.compose_request(bench, body_name, "batch")
        request["_comment"].append(
            f"DECISIONS A/B arm `{arm}` (issue #78): one unit, {args.process} / {args.supply} V / "
            f"{args.temperature} C, batch. Not spec evidence.")
        request["corners"]["process"] = [args.process]
        request["corners"]["supply_v"] = {k: [args.supply] for k in bench.supply_keys}
        request["corners"]["temperature_c"] = [args.temperature]
        if arm == "without_instrument":
            # the q* measurements have no node to read; keep the decision ones
            request["measurements"] = [m for m in request["measurements"]
                                       if not m["name"].startswith(("qp", "qn", "qkick"))]
        requests[arm] = request
        planned += [(out_dir / body_name, body.encode("utf-8")),
                    (out_dir / f"kickback-{arm}.request.json", _json_bytes(request))]
    if not _commit_planned(planned, args, "ab"):
        return 1
    envs = {}
    for arm in arms:
        request_path = out_dir / f"kickback-{arm}.request.json"
        code = _submit(request_path, out_dir, f"kickback-{arm}", args)
        if code:
            return code
        envs[arm] = json.loads((out_dir / f"kickback-{arm}.envelope.json").read_text(encoding="utf-8"))

    expected = {arm: _expected_decisions(requests[arm]) for arm in arms}
    diagnostics = []
    if not expected["with_instrument"]:
        diagnostics.append("with_instrument: request.measurements has no dout_* decision")
    if expected["with_instrument"] != expected["without_instrument"]:
        diagnostics.append(
            "harness: requested dout_* sets differ between arms: with_instrument="
            f"{sorted(expected['with_instrument'])} without_instrument="
            f"{sorted(expected['without_instrument'])}")
    for arm in arms:
        diagnostics += validate_ab_envelope(envs[arm], requests[arm], expected[arm], arm)

    def values(env):
        out = {}
        corners = env.get("corners") if isinstance(env, dict) else None
        for corner in (corners if isinstance(corners, list) else [])[:1]:
            for m in (corner.get("measurements") or []) if isinstance(corner, dict) else []:
                if isinstance(m, dict) and "name" in m:
                    out.setdefault(m["name"], m.get("value"))
        return out

    a, b = values(envs["with_instrument"]), values(envs["without_instrument"])
    rows = []
    for name in sorted(set(a) | set(b)):
        va, vb = a.get(name), b.get(name)
        rows.append({"measurement": name, "with": va, "without": vb,
                     "abs_diff": abs(va - vb) if _finite(va) and _finite(vb) else None})
    wanted = sorted(expected["with_instrument"] | expected["without_instrument"])
    by_name = {r["measurement"]: r for r in rows}
    result = {
        "corner": f"{args.process}/{args.supply:.3f}V/{args.temperature:g}C",
        "decisions_identical": False,
        "decision_measurements": wanted,
        "rows": rows,
    }
    if diagnostics:
        result["control_status"] = "incomplete"
        result["diagnostics"] = diagnostics
    else:
        result["control_status"] = "complete"
        result["decisions_identical"] = all(
            by_name[n]["with"] == by_name[n]["without"] for n in wanted)
    (out_dir / "ab.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, indent=1))
    for r in rows:
        print(f"{r['measurement']:24s} with={r['with']!r:>14} without={r['without']!r:>14} diff={r['abs_diff']}")
    if diagnostics:
        print("A/B control INCOMPLETE (decisions_identical=false):", file=sys.stderr)
        for d in diagnostics:
            print(f"  {d}", file=sys.stderr)
    return 0 if result["decisions_identical"] else 2


def cmd_fleet_smoke(args) -> int:
    """A deliberately tiny batch job: proves the fleet path (image OSDI dir,
    model resolution, section switching, MC seeding) before a campaign.
    Its inputs and envelope are committed under campaigns/ID/smoke/ as the
    verification record; it is never graded as spec evidence. Inputs are
    append-only (issue #105): each tag owns ``<tag>.body.spice`` and
    ``<tag>.request.json``, and a changed repeat of a tag is refused."""
    bench = ALL_BENCHES[args.bench]
    out_dir = _campaign_dir(args.campaign) / "smoke"
    tag = args.tag or bench.name
    overrides = _parse_overrides(args.dut_param)
    if args.bias_probes and bench.name == "regeneration":
        bench = benches_mod.regeneration_with_bias_probes(bench)
    _, _, files = build_mod.plan_bench_inputs(
        bench, out_dir, target="batch", split=False, param_overrides=overrides or None)
    # Each tag owns its body (<tag>.body.spice): tags with different overrides
    # must not share, and so invalidate, one mutable bench-named body.
    body_name = f"{tag}.body.spice"
    body_bytes = files[0][1]
    request = json.loads(files[1][1].decode("utf-8"))
    request["netlist"] = body_name
    request["_comment"].append(
        f"FLEET SMOKE `{tag}`: a reduced grid for verifying the batch path, "
        "not spec evidence (sim/kltsim/cli.py fleet-smoke)."
    )
    request["corners"]["process"] = args.process or [bench.process_sections[0]]
    request["corners"]["supply_v"] = {k: [args.supply] for k in bench.supply_keys}
    request["corners"]["temperature_c"] = [args.temperature]
    request.pop("remote", None)
    if args.analysis_args:
        # e.g. a timestep-convergence probe: same body, tighter max step.
        request["analysis"]["args"] = args.analysis_args
        request["_comment"].append(
            f"analysis args overridden to `{args.analysis_args}` (campaign: "
            f"`{bench.analysis['args']}`) for a convergence check.")
    if "monte_carlo" in request:
        request["monte_carlo"]["n"] = args.n
    final_request = out_dir / f"{tag}.request.json"
    if not _commit_planned([(out_dir / body_name, body_bytes),
                            (final_request, _json_bytes(request))], args, "fleet-smoke"):
        return 1
    return _submit(final_request, out_dir, tag, args)


def _submit(request_path: Path, out_dir: Path, tag: str, args,
            backend: str | None = None, extra: dict | None = None, *, resume: bool = False) -> int:
    """Run ``klt sim`` on one committed request and keep what it printed.

    Every attempt -- including a refused submission (e.g. the shared batch
    fleet at its instance cap) -- is appended to ``attempts.jsonl`` beside
    the request, so a resubmission is visible rather than silent. Only a run
    that produced a graded envelope (klt sim exit 0 / 3 / 4) writes
    ``<tag>.envelope.json`` + ``<tag>.invocation.json``; those are
    append-only (``--force`` exists for scratch use, not for evidence).
    ``extra`` is merged into the invocation record (and the attempt log).
    """
    envelope_path = out_dir / f"{tag}.envelope.json"
    if envelope_path.exists() and not args.force:
        print(f"{envelope_path} exists -- campaign evidence is append-only; "
              "use a new --campaign id", file=sys.stderr)
        return 1
    artifacts = out_dir / "artifacts" / tag
    rel_request = _rel(request_path)
    rel_artifacts = _rel(artifacts)
    # A local-backend run needs an ABSOLUTE -o: with a repo-relative one the
    # pinned klt (0.7.0) ends every unit in an `error` envelope with no
    # ngspice.log and "produced no value" for every measurement (the same
    # request passes with an absolute path; 2AMLogic/klayout-tools#2966). The batch backend is unaffected.
    out_arg = str(artifacts) if backend == "local" else str(rel_artifacts)
    cmd = [args.klt, "sim", str(rel_request), "--format", "json", "-o", out_arg]
    if backend:
        # KLT_SIM_BACKEND=batch is exported on dispatch hosts; a one-unit
        # fixture must say so explicitly to stay local.
        cmd += ["--backend", backend]
    if resume:
        cmd.append("--resume")
    capacity_wait_s = getattr(args, "capacity_wait_s", None)
    if capacity_wait_s and backend != "local" and (
            backend == "batch" or os.environ.get("KLT_SIM_BACKEND") == "batch"):
        # A tight fleet refuses a burst at its vCPU budget (batch_no_capacity);
        # wait with backoff inside klt instead of failing the submission
        # (2am#6872), the same contract the issue #165 probe requests carry
        # in-request as batch.capacity_wait_s.
        cmd += ["--wait-for-capacity", str(int(capacity_wait_s))]
    started = _dt.datetime.now(_dt.timezone.utc)
    print("$ " + " ".join(cmd), file=sys.stderr)
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False,
                          cwd=build_mod.REPO_ROOT)
    finished = _dt.datetime.now(_dt.timezone.utc)
    invocation = {
        "tag": tag,
        "command": ["klt", *cmd[1:]],
        "cwd": ".",
        "klt_version": _klt_version(args.klt),
        "env": {k: os.environ.get(k) for k in ("KLT_SIM_BACKEND",)},
        "request_sha256": build_mod.sha256_file(request_path),
        "started_utc": started.isoformat(timespec="seconds"),
        "finished_utc": finished.isoformat(timespec="seconds"),
        "exit_code": proc.returncode,
        "stderr_tail": proc.stderr[-4000:],
        "envelope_sha256": build_mod.sha256_bytes(proc.stdout.encode("utf-8")),
    }
    if extra:
        # caller-side metadata (e.g. the issue #79 common-mode condition)
        invocation.update(extra)
    with (out_dir / "attempts.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(invocation, sort_keys=True) + "\n")
    if proc.stderr.strip():
        print(proc.stderr.strip()[-2000:], file=sys.stderr)
    if proc.returncode not in (0, 3, 4) or not proc.stdout.strip():
        print(f"klt sim exit {proc.returncode}: no envelope written (attempt logged)",
              file=sys.stderr)
        return 1
    envelope_path.write_text(proc.stdout, encoding="utf-8")
    (out_dir / f"{tag}.invocation.json").write_text(
        json.dumps(invocation, indent=2) + "\n", encoding="utf-8")
    print(f"klt sim exit {proc.returncode} -> {_rel(envelope_path)}",
          file=sys.stderr)
    return 0


def _run_parts(bench, out_dir: Path, requested: list[str] | None) -> list[str]:
    """Preflight the selected requests before the first batch submission."""
    tags = build_mod.part_tags(bench)
    if bench.split_by_process:
        screen_tags = sizesweep_mod.screen_part_tags(bench)
        modes = set()
        for tag in tags:
            path = out_dir / f"{tag}.request.json"
            if not path.is_file():
                continue
            try:
                request = json.loads(path.read_bytes())
            except ValueError as exc:
                raise ValueError(f"{path}: invalid request JSON") from exc
            corners = request.get("corners") if isinstance(request, dict) else None
            if tag in screen_tags and corners == sizesweep_mod.screen_corners_for(bench, tag):
                modes.add("screen")
            elif corners == grade_mod._expected_request(bench, tag)["corners"]:
                modes.add("full")
            else:
                raise ValueError(f"{path}: unexpected grid for {tag}")
        if len(modes) > 1:
            raise ValueError(f"{bench.name}: mixed screen and full-grid requests")
        if modes == {"screen"}:
            tags = screen_tags

    if requested:
        unavailable = set(requested).difference(tags)
        if unavailable:
            raise ValueError("unavailable request part(s): " + ", ".join(sorted(unavailable)))
        tags = [tag for tag in tags if tag in requested]
    for tag in tags:
        path = out_dir / f"{tag}.request.json"
        if not path.is_file():
            raise ValueError(f"no request at {path}; run `build` first")
    return tags


def cmd_run(args) -> int:
    out_dir = _campaign_dir(args.campaign)
    bench = ALL_BENCHES[args.bench]
    try:
        tags = _run_parts(bench, out_dir, args.part)
    except (ValueError, OSError) as exc:
        print(f"run: {exc}", file=sys.stderr)
        return 1
    rc = 0
    for tag in tags:
        request_path = out_dir / f"{tag}.request.json"
        if (out_dir / f"{tag}.envelope.json").exists() and args.skip_existing:
            print(f"{tag}: envelope present, skipped", file=sys.stderr)
            continue
        code = _submit_with_retry(request_path, out_dir, tag, args)
        rc = max(rc, code)
    return rc


def _last_attempt_refused_at_cap(out_dir: Path) -> bool:
    """True when the most recent logged attempt was the shared fleet's
    instance-cap refusal (nothing ran; resubmitting is the remedy)."""
    lines = (out_dir / "attempts.jsonl").read_text(encoding="utf-8").splitlines()
    last = json.loads(lines[-1]) if lines else {}
    return "exceeds BATCH_MAX_CONCURRENT_INSTANCES" in (last.get("stderr_tail") or "")


def _submit_with_retry(request: Path, out_dir: Path, tag: str, args,
                       extra: dict | None = None, backend: str | None = None) -> int:
    """``_submit``, resubmitted while the shared fleet refuses at its instance
    cap: sleep ``args.retry_wait`` between up to ``args.retry_refused`` retries.

    ``backend`` is forwarded to ``_submit`` on every attempt and stays LAST in
    the signature: every caller passes ``extra`` positionally.
    """
    code = 1
    for attempt in range(1, args.retry_refused + 2):
        code = _submit(request, out_dir, tag, args, backend=backend, extra=extra)
        if code == 0 or not _last_attempt_refused_at_cap(out_dir):
            break
        if attempt <= args.retry_refused:
            print(f"{tag}: fleet at its instance cap; retry {attempt}/{args.retry_refused} "
                  f"in {args.retry_wait}s", file=sys.stderr)
            time.sleep(args.retry_wait)
    return code


def add_submit_args(parser, retry_refused: int = 0, *, force_flag: bool = False) -> None:
    """The shared ``--retry-refused`` / ``--retry-wait`` flags of a subcommand
    that submits through ``_submit_with_retry`` (issue #625), plus the
    ``force`` attribute ``_submit`` reads: ``retry_refused`` is the
    ``--retry-refused`` default (the memory campaign runs ``--parallel 3`` and
    retries by default). ``force`` is pinned off unless ``force_flag`` is True,
    which adds the hidden ``--force`` scratch override (``argparse.SUPPRESS``:
    never in ``--help``). A driver whose own preflight already refuses an
    existing envelope leaves it pinned: there ``--force`` could only bypass
    ``_submit``'s append-only guard, which the memory workers rely on for an
    envelope that appears after planning (issue #601)."""
    parser.add_argument("--retry-refused", type=int, default=retry_refused)
    parser.add_argument("--retry-wait", type=int, default=120)
    if force_flag:
        parser.add_argument("--force", action="store_true", help=argparse.SUPPRESS)
    else:
        parser.set_defaults(force=False)


def run_local_smoke(req: dict, work: Path, klt: str) -> int:
    """Write ``req`` under ``work``, run it once with ``klt sim --backend local``,
    keep the envelope, and print one ``corner_id status {measurements}`` line
    per corner.

    Every driver's ``smoke`` subcommand goes through here. ``cmd_smoke`` above
    deliberately does NOT: it builds its request with
    ``build_mod.write_bench_inputs`` rather than ``work / "request.json"`` and
    prints a richer JSON summary (per-corner diagnostics), so it is not a
    drop-in call. One divergence follows from that and is not a decision anyone
    made: on an unparseable envelope ``cmd_smoke`` prints ``proc.stdout[-2000:]``
    before returning 1, while this helper returns 1 silently. Folding the two
    together means choosing whether that diagnostic becomes shared behaviour
    (issue #431 left it alone rather than changing three smoke paths' output as
    a side effect).
    """
    request = work / "request.json"
    request.write_text(json.dumps(req, indent=2) + "\n", encoding="utf-8")
    cmd = [klt, "sim", str(request), "--backend", "local", "--format", "json",
           "-o", str(work / "artifacts")]
    print("$ " + " ".join(cmd), file=sys.stderr)
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    (work / "envelope.json").write_text(proc.stdout, encoding="utf-8")
    print(f"klt sim exit {proc.returncode}; work dir {work}", file=sys.stderr)
    if proc.stderr.strip():
        print(proc.stderr.strip()[-2000:], file=sys.stderr)
    try:
        env = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return 1
    for corner in env.get("corners", []):
        print(corner["corner_id"], corner["status"],
              {m["name"]: m["value"] for m in corner["measurements"]})
    return 0


_NAMESPACE_HINT = ("Reports are append-only evidence. Publish changed analysis under a NEW "
                   "directory with --report-dir (it cites the original campaign); "
                   "inputs are always read from --campaign/--series.")

# Same contract for the series-flavoured producers (issue #423: one derived
# constant instead of three copies of the string surgery).
SERIES_NAMESPACE_HINT = _NAMESPACE_HINT.replace("--campaign/--series", "--series")


def _cite(path: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(build_mod.REPO_ROOT))
    except ValueError:
        return str(path)


def _cite_note(markdown: str, kind: str, source: Path) -> str:
    return (markdown.rstrip("\n") + f"\n\nSource {kind} (original evidence, unmodified): "
            f"`{_cite(source)}`\n")


def resolve_report_dir(args, source: Path, md: str, result: dict, kind: str,
                       cite: bool = True):
    """Report dir for this run, plus analysis/markdown citing `source` when the
    pair is being published to a new namespace rather than in place (the
    citation key is added to ``result`` in place)."""
    report_dir = Path(getattr(args, "report_dir", None) or source)
    if cite and report_dir != source:
        result[f"source_{kind}_dir"] = _cite(source)
        md = _cite_note(md, kind, source)
    return report_dir, md


def publish_report_pair(label: str, args, source: Path, stem: str, result: dict,
                        md: str, kind: str, *, cite: bool = True,
                        json_kw: dict | None = None) -> int:
    """Publish the append-only ``stem.{json,md}`` derived-report pair through
    the shared artifacts contract (issue #546): in place by default, into a
    NEW citing namespace via ``--report-dir``, or read-only via ``--check``
    (read defensively, so a minimal ``argparse.Namespace`` works). The JSON
    member is strict (issue #250): a non-finite float is null, never a
    NaN/Infinity token; ``json_kw`` overrides the ``indent=2`` default
    (``noise-full`` passes its compact ``separators``)."""
    report_dir, md = resolve_report_dir(args, source, md, result, kind, cite=cite)
    hint = SERIES_NAMESPACE_HINT if kind == "series" else _NAMESPACE_HINT
    return artifacts_mod.publish(
        label,
        [(report_dir / f"{stem}.json",
          (grade_mod.dumps_strict(result, **(json_kw or {"indent": 2})) + "\n").encode("utf-8")),
         (report_dir / f"{stem}.md", md.encode("utf-8"))],
        check_only=getattr(args, "check", False), namespace_hint=hint,
        require_dir=report_dir)


def add_report_pair_args(parser, stem: str, kind: str, cite: bool = True) -> None:
    """The shared ``--report-dir`` / ``--check`` flags of a derived-report
    subcommand (issue #546): ``stem`` names the ``stem.{json,md}`` pair and
    ``kind`` the cited source directory (``campaign`` or ``series``); ``cite``
    is False for a writer that publishes without a provenance line (``noise-full``,
    issue #423), so its help does not claim a citation."""
    parser.add_argument(
        "--report-dir",
        help=f"write {stem}.{{json,md}} here instead of the {kind} directory (new "
             f"directory; {f'cites the {kind}; ' if cite else ''}different existing files "
             "are never overwritten)")
    parser.add_argument("--check", action="store_true",
                        help="read-only: exit 1 if the reports are missing, stale or unsafe")


def run_study_report(label: str, args, runner, exit_code) -> int:
    """Run one ``--report-name`` study-report subcommand (``sizesweep``,
    ``capacitance``, ``loadwidth-report``; issue #581) uniformly: ``runner``
    is the study's ``run(campaign, campaigns_dir, report_name, ...)`` which
    commits the append-only pair beside the campaign, the markdown member is
    then printed and ``exit_code(result)`` maps the returned dict to 0/1. A
    missing or non-directory ``--campaign``, a refused (conflicting) report
    and a build refusal all exit 1 with a message on stderr, never a
    traceback. ``CAMPAIGNS_DIR / args.campaign`` keeps an absolute
    ``--campaign`` path resolving to itself (the tests rely on it)."""
    try:
        result = runner(args.campaign, CAMPAIGNS_DIR, args.report_name)
    except (OSError, ValueError, build_mod.BuildError) as exc:
        print(f"{label}: {exc}", file=sys.stderr)
        return 1
    print((CAMPAIGNS_DIR / args.campaign / f"{args.report_name}.md").read_text(encoding="utf-8"))
    return exit_code(result)


def add_study_report_args(parser, default_stem: str) -> None:
    """The shared ``--campaign`` / ``--report-name`` flags of a study-report
    subcommand (issue #581): its ``{stem}.{json,md}`` pair is written
    append-only beside the campaign, ``default_stem`` being the default stem."""
    parser.add_argument("--campaign", required=True)
    parser.add_argument("--report-name", default=default_stem,
                        help="output stem; an existing different report is never overwritten")


def cmd_grade(args) -> int:
    out_dir = _campaign_dir(args.campaign)
    offset_n = getattr(args, "offset_n", None)
    if offset_n is not None:
        try:
            benches_mod.validate_offset_n(offset_n)
        except ValueError as exc:
            print(f"grade: {exc}", file=sys.stderr)
            return 2
    candidate = getattr(args, "candidate", None)
    if candidate is not None:
        if offset_n is not None:
            print("grade: --offset-n cannot be combined with --candidate (the candidate "
                  "study is graded at the committed grid; a declared N would be ignored)",
                  file=sys.stderr)
            return 2
        try:
            build_mod.load_candidate(candidate)
        except build_mod.BuildError as exc:
            print(f"grade: {exc}", file=sys.stderr)
            return 2
        # a named setting's benches must declare exactly that candidate
        # (issue #497); the candidate study is not a declared-N campaign
        result = grade_mod.grade_campaign(out_dir, candidate=candidate)
    else:
        result = declared_n_mod.grade_campaign(out_dir, offset_n)
    rc = publish_report_pair("grade", args, out_dir, "grading", result,
                             grade_mod.render_markdown(result), "campaign")
    if rc == 0 and not getattr(args, "check", False):
        print(grade_mod.render_summary(result))
    return rc


def cmd_estimate(args) -> int:
    try:
        benches_mod.validate_offset_n(args.offset_n)
        est = estimate_mod.estimate_offset_campaign(args.offset_n, args.reference_campaign, args.tree)
    except (ValueError, estimate_mod.EstimateError) as exc:
        print(f"estimate: {exc}", file=sys.stderr)
        return 2
    print(estimate_mod.render(est))
    return 0 if est["within_budget"] else 1


def cmd_noise_full(args) -> int:
    """Issue #81/#236: provenance-validated per-config probit sigmas + quadrature
    split for a campaign. Output is append-only: a report directory that already
    holds ``noise_full.*`` with different bytes is never overwritten (publish under a new namespace); an identical
    rerun is a no-op and a matching partial pair is completed."""
    out_dir = _campaign_dir(args.campaign)
    result = noise_full_mod.analyse(out_dir)
    result["campaign"] = out_dir.name
    text = noise_full_mod.render_markdown(result)
    # Issue #423: noise_full deliberately publishes without the citation branch
    # (`cite=False`) and with its compact separators — the committed redirected
    # noise_full report carries no provenance line, so adding one now would
    # change a regeneration result. That is an evidence question for the
    # sim/README.md decision-record route, not a refactor; keep the output
    # byte-identical.
    rc = publish_report_pair("noise-full", args, out_dir, "noise_full", result, text,
                             "campaign", cite=False, json_kw={"separators": (",", ":")})
    if rc == 0 and not getattr(args, "check", False):
        print(text)
    return rc


def cmd_ibsweep(args) -> int:
    """Issue #80/#302: dut_ib sweep table. Append-only through the shared
    planned-byte writer, like ``grade``: a different existing report is never
    overwritten, an identical rerun is a no-op, ``--check`` is read-only."""
    out_dir = _campaign_dir(args.campaign)
    result = ibsweep_mod.sweep(out_dir)
    md = ibsweep_mod.render_markdown(result)
    rc = publish_report_pair("ibsweep", args, out_dir, "ibsweep", result, md, "campaign")
    if rc == 0 and not getattr(args, "check", False):
        print(md)
    return rc if rc else (0 if result["points"] else 1)


def cmd_sizesweep(args) -> int:
    return run_study_report("sizesweep", args, sizesweep_mod.run,
                            lambda result: 0 if result["screen"] or result["full"] else 1)


def cmd_capacitance(args) -> int:
    """The issue #497 integration-node capacitance study report: archived
    control + candidate screens (+ full finalists), append-only beside the
    campaign like ``sizesweep``."""

    def exit_code(result):
        if (any(row["decision"]["decision"] == "incomplete" for row in result["screen"])
                or any(row["candidate_status"] == "rejected" for row in result["full"])):
            return 1
        return 0 if result["screen"] or result["full"] else 1

    return run_study_report("capacitance", args, sizesweep_mod.cap_run, exit_code)


def cmd_loadwidth_build(args) -> int:
    """Issue #498: append-only write of every declared candidate's scr_
    inputs (kickback + regeneration screens via the standard screening
    rewrite, plus the three derived per-process transient-noise screen
    requests), all carrying the candidate's XM5/XM6 geometry."""
    out_dir = _campaign_dir(args.campaign)
    planned = loadwidth_mod.plan_all_scr_inputs(out_dir)
    return commit_build("loadwidth-build", planned, force=getattr(args, "force", False))


def cmd_loadwidth_report(args) -> int:
    """Issue #498: the Row 2 screen table (derived transient-noise requests,
    18-point grid statistic via the full-grid grader path), the control
    comparison, the fast-bench Target gates and the advance/eliminate
    verdict. Append-only like every derived report."""
    return run_study_report(
        "loadwidth-report", args,
        lambda campaign, campaigns_dir, report_name: loadwidth_mod.run(
            campaign, campaigns_dir, report_name, density_path=args.density),
        lambda result: 1 if result["screen_status"] == grade_mod.INCOMPLETE else 0)


def main(argv: list[str] | None = None) -> int:
    default_klt = shutil.which("klt") or "klt"
    ap = argparse.ArgumentParser(prog="run_klt_corner_verification.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="write batch-form bodies + requests for a campaign")
    b.add_argument("--campaign", required=True)
    b.add_argument("--bench", action="append", choices=sorted(ALL_BENCHES))
    b.add_argument("--dut-param", action="append", metavar="NAME=VALUE",
                   help="override a sim/dut.json param in the emitted body only (issue #80 sweep)")
    b.add_argument("--geometry", action="append", metavar="INST.FIELD=VALUE",
                   help="override a MOS w/l in the inlined DUT body only (issue #92 sizing study)")
    b.add_argument("--candidate", metavar="NAME",
                   help="inline this named structural candidate netlist (issue #497 "
                        "integration-capacitance study) as the DUT instead of the "
                        "schematic; geometry overrides still apply on top")
    b.add_argument("--screen", action="store_true",
                   help="reduced screening grid (tt/ff/ss x 1.08/1.32 V x -40/27/125 C), issue #92; "
                        "a process-split bench keeps its split (one 6-point part per "
                        "process, issue #497)")
    b.add_argument("--bias-probes", action="store_true",
                   help="append the mirror/headroom probes to the regeneration bench")
    b.add_argument("--offset-n", type=int, metavar="N",
                   help="declared offset_mc draws per PVT point (issue #167; requires --bench "
                        "offset_mc; default: the historical N = 60, unchanged)")
    b.set_defaults(func=cmd_build)

    s = sub.add_parser("smoke", help="run ONE corner of a bench locally (scratch dir)")
    s.add_argument("--bench", required=True, choices=sorted(ALL_BENCHES))
    s.add_argument("--osdi-dir", required=True)
    s.add_argument("--process")
    s.add_argument("--supply", type=float, default=1.2)
    s.add_argument("--temperature", type=float, default=27)
    s.add_argument("--work")
    s.add_argument("--klt", default=default_klt)
    s.set_defaults(func=cmd_smoke)

    r = sub.add_parser("run", help="submit one bench of a built campaign via klt sim")
    r.add_argument("--campaign", required=True)
    r.add_argument("--bench", required=True, choices=sorted(ALL_BENCHES))
    r.add_argument("--klt", default=default_klt)
    r.add_argument("--part", action="append", help="only these request parts (tags)")
    r.add_argument("--skip-existing", action="store_true",
                   help="skip parts whose envelope already exists (resubmission)")
    r.add_argument("--retry-refused", type=int, default=0,
                   help="resubmit up to N times when the batch fleet refuses at its instance cap")
    r.add_argument("--retry-wait", type=int, default=120)
    r.add_argument("--capacity-wait-s", type=int, default=None,
                   help="pass --wait-for-capacity N to klt sim on batch submissions so a "
                        "vCPU-budget refusal (batch_no_capacity) waits instead of failing")
    r.add_argument("--force", action="store_true")
    r.set_defaults(func=cmd_run)

    f = sub.add_parser("fleet-smoke", help="submit a tiny reduced-grid batch job (verification)")
    f.add_argument("--campaign", required=True)
    f.add_argument("--bench", required=True, choices=sorted(ALL_BENCHES))
    f.add_argument("--tag")
    f.add_argument("--process", action="append")
    f.add_argument("--supply", type=float, default=1.2)
    f.add_argument("--temperature", type=float, default=27)
    f.add_argument("--n", type=int, default=4)
    f.add_argument("--dut-param", action="append", metavar="NAME=VALUE")
    f.add_argument("--bias-probes", action="store_true")
    f.add_argument("--analysis-args", help="override the bench's tran args (convergence probe)")
    f.add_argument("--klt", default=default_klt)
    f.add_argument("--force", action="store_true")
    f.set_defaults(func=cmd_fleet_smoke)

    x = sub.add_parser("fixture", help="run the DUT-free known-charge Q_kick fixture (one local unit)")
    x.add_argument("--campaign", required=True)
    x.add_argument("--bench", default="kickback_fixture", choices=sorted(FIXTURE_BENCHES))
    x.add_argument("--klt", default=default_klt)
    x.add_argument("--force", action="store_true")
    x.set_defaults(func=cmd_fixture)

    ab = sub.add_parser("ab", help="decisions-unchanged A/B of the kickback instrument (two one-corner batch requests)")
    ab.add_argument("--campaign", required=True)
    ab.add_argument("--process", default="mos_tt")
    ab.add_argument("--supply", type=float, default=1.2)
    ab.add_argument("--temperature", type=float, default=27)
    ab.add_argument("--klt", default=default_klt)
    ab.add_argument("--force", action="store_true")
    ab.set_defaults(func=cmd_ab)

    ib = sub.add_parser("ibsweep", help="tabulate a dut_ib sweep campaign (issue #80)")
    ib.add_argument("--campaign", required=True)
    add_report_pair_args(ib, "ibsweep", "campaign")
    ib.set_defaults(func=cmd_ibsweep)

    sz = sub.add_parser("sizesweep", help="tabulate an input-pair sizing study (issue #92)")
    add_study_report_args(sz, "sizesweep")
    sz.set_defaults(func=cmd_sizesweep)

    cap = sub.add_parser("capacitance",
                         help="tabulate the integration-node capacitance study (issue #497)")
    add_study_report_args(cap, "capacitance")
    cap.set_defaults(func=cmd_capacitance)

    lwb = sub.add_parser("loadwidth-build",
                         help="write the issue #498 PMOS load-width screen inputs (scr_* dirs)")
    lwb.add_argument("--campaign", required=True)
    lwb.add_argument("--force", action="store_true",
                     help="scratch use only: overwrite instead of append-only commit")
    lwb.set_defaults(func=cmd_loadwidth_build)

    lwr = sub.add_parser("loadwidth-report",
                         help="tabulate the issue #498 PMOS load-width screen and verdict")
    add_study_report_args(lwr, "loadwidth")
    lwr.add_argument("--density", type=Path, default=None, metavar="JSON",
                     help="reduced-model density table for projections (defaults to the matching "
                     "comparator-preamp-noise report, when available)")
    lwr.set_defaults(func=cmd_loadwidth_report)

    g = sub.add_parser("grade", help="grade a campaign's committed envelopes")
    g.add_argument("--campaign", required=True)
    g.add_argument("--offset-n", type=int, metavar="N",
                   help="declared offset_mc draws per PVT point of a non-historical campaign "
                        "(issue #167); the saved requests must carry exactly this N")
    g.add_argument("--candidate", metavar="NAME",
                   help="the named issue #497 candidate setting this campaign holds; every "
                        "bench body must declare exactly it (structural DUT binding)")
    add_report_pair_args(g, "grading", "campaign")
    g.set_defaults(func=cmd_grade)

    e = sub.add_parser("estimate", help="issue #167: estimate a larger offset campaign's committed "
                       "evidence bytes against the size budget, before submission")
    e.add_argument("--offset-n", type=int, required=True, metavar="N")
    e.add_argument("--reference-campaign", default="20261009-d73a9ac")
    e.add_argument("--tree", default="HEAD")
    e.set_defaults(func=cmd_estimate)

    nf = sub.add_parser("noise-full", help="issue #81: analyse the tn_full_* configurations of a campaign")
    nf.add_argument("--campaign", required=True)
    add_report_pair_args(nf, "noise_full", "campaign", cite=False)
    nf.set_defaults(func=cmd_noise_full)

    args = ap.parse_args(argv)
    return args.func(args)
