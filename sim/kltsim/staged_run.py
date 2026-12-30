"""Submit staged ``klt sim`` requests to the batch fleet (issue #634).

The issue #634 pre-adoption campaigns are stored evidence (``sim/README.md``
"Stored evidence"): their bodies, requests, envelopes and per-unit artifacts
are staged in git-ignored scratch (``--root``, e.g. ``sim/.work/<name>``) and
never committed, so they cannot go through the committed-campaign ``run``
verbs. The issue #577 edge driver (``sim/kltsim/edge_offset.py``) already
runs that way, with the contract every batch submit on this repository
follows; this module states it once for callers that carry their own
invocation metadata:

* the capacity wait (``--wait-for-capacity``) goes to ``klt sim`` on every
  attempt (host rule, 2am#6872);
* a refusal for fleet CAPACITY alone is retried after a pause, up to
  ``retries`` times; any other failure is reported, never run locally and
  never retried;
* an envelope and invocation that already exist are append-only evidence: a
  part is never resubmitted over them;
* a part whose fleet job was Spot-reclaimed (every unit
  ``batch_job_interrupted``, no measurement in it) is recovered by keeping
  that envelope beside the attempt log and re-running the SAME request into
  the same ``-o`` with ``--resume`` (klt's own recovery);
* one part is submitted or resumed under an advisory lock, so two sessions
  cannot race the same request.

:func:`read_pair` is the shared check that binds a saved envelope and
invocation to the staged request and body; each caller states which
invocation fields identify its own part.

Nothing here runs a grid locally and nothing here decides what a result
means.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path

from . import build as build_mod
from . import grade as grade_mod

CAPACITY_RETRY_WAIT_S = 300
CAPACITY_RETRIES = 6
_REFUSALS = ("batch_no_capacity", "batch_concurrency_cap",
             "exceeds BATCH_MAX_CONCURRENT_INSTANCES")
INTERRUPTED = "batch_job_interrupted"


class StagedRunError(RuntimeError):
    pass


def pair(out_dir: Path, tag: str, suffix: str = "") -> tuple[Path, Path]:
    """The ``(envelope, invocation)`` paths of one part."""
    return (out_dir / f"{tag}.envelope{suffix}.json",
            out_dir / f"{tag}.invocation{suffix}.json")


def read_pair(out_dir: Path, tag: str, envelope: Path, invocation: Path,
              expected_fields: Callable[[], dict], *, label: str, identity_error: str) -> dict:
    """Bind a saved pair to the staged ``<tag>.request.json`` and its body,
    and return the parsed envelope.

    ``envelope`` and ``invocation`` may be live or archived paths. The
    envelope's input hash (and ``environment.netlist_sha256``, when present)
    must match the staged body, every field returned by ``expected_fields()``
    must equal the invocation's, and the invocation's digests must match the
    request and envelope bytes. The callback is evaluated after the body
    provenance check so that earlier evidence errors take precedence over
    errors loading invocation metadata. ``label`` names the part in an
    unparsable-pair refusal. ``identity_error`` follows the invocation's file
    name when an expected field differs.
    """
    for path in (envelope, invocation):
        if path.is_symlink() or not path.is_file():
            raise StagedRunError(f"missing or unsafe evidence file: {path}")
    request = out_dir / f"{tag}.request.json"
    raw = envelope.read_bytes()
    try:
        env = json.loads(raw)
        inv = json.loads(invocation.read_bytes())
        if not isinstance(env, dict) or not isinstance(inv, dict):
            raise ValueError("expected JSON objects")
        recorded_body = env["provenance"]["input"]["content_hash"]
    except (ValueError, KeyError, TypeError) as exc:
        raise StagedRunError(f"{label}: invalid evidence pair: {exc}") from exc
    request_bytes = request.read_bytes()
    body = out_dir / json.loads(request_bytes)["netlist"]
    body_sha = build_mod.sha256_file(body)
    environment = env.get("environment", {})
    if (recorded_body != "sha256:" + body_sha or not isinstance(environment, dict)
            or environment.get("netlist_sha256", body_sha) != body_sha):
        raise StagedRunError(f"{envelope.name}: simulated netlist differs from {body.name}")
    expected = expected_fields()
    if any(inv.get(k) != value for k, value in expected.items()):
        raise StagedRunError(f"{invocation.name}: {identity_error}")
    problems = []
    grade_mod.check_invocation_digests(
        tag, inv, {"request_sha256": build_mod.sha256_bytes(request_bytes)},
        build_mod.sha256_bytes(raw), problems)
    if problems:
        raise StagedRunError(problems[0])
    return env


@contextmanager
def claim_part(request: Path):
    """Serialize submission and resume of this part without changing staged files."""
    import fcntl  # advisory lock on the fleet submission host

    with request.open("rb") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise StagedRunError(f"{request.name}: another submission is in progress") from exc
        yield


def refused_for_capacity(out_dir: Path, tag: str) -> bool:
    """True when the most recent logged attempt of ``tag`` was refused for
    fleet capacity (nothing ran; resubmitting is the remedy)."""
    path = out_dir / "attempts.jsonl"
    if not path.is_file():
        return False
    mine = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if record.get("tag") == tag:
            mine.append(record)
    if not mine:
        return False
    tail = mine[-1].get("stderr_tail") or ""
    return any(token in tail for token in _REFUSALS)


def wholly_interrupted(envelope: dict) -> bool:
    """True when every unit of ``envelope`` is a batch-job interruption (Spot
    reclaimed, never re-launched) -- a fleet event with no measurement in it."""
    corners = envelope.get("corners") or []
    return bool(corners) and all(
        c.get("status") == "error"
        and any(d.get("code") == INTERRUPTED for d in c.get("diagnostics") or [])
        for c in corners)


def _archive_pair(live: tuple[Path, Path], archive: tuple[Path, Path]) -> None:
    """Reserve both archive names exclusively before removing either original."""
    linked = []
    removed = []
    try:
        for src, dst in zip(live, archive):
            os.link(src, dst)
            linked.append(dst)
        for src, dst in zip(live, archive):
            src.unlink()
            removed.append((src, dst))
    except OSError:
        for src, dst in removed:
            os.link(dst, src)
        for dst in linked:
            dst.unlink()
        raise


def submit(request: Path, out_dir: Path, tag: str, args, extra: dict) -> int:
    """One ``klt sim`` attempt on the batch fleet (the caller's ``extra`` is
    merged into the invocation record and the attempt log). Refuses a part
    whose evidence already exists: append-only."""
    from . import cli as kcli

    if any(os.path.lexists(p) for p in pair(out_dir, tag)):
        raise StagedRunError(f"{tag}: evidence already exists")
    if any(out_dir.glob(f"{tag}.*.interrupted-*.json")):
        raise StagedRunError(f"{tag}: interrupted evidence exists; use --resume-job")
    return kcli._submit(request, out_dir, tag, args, extra=extra, backend="batch")


def submit_part(request: Path, out_dir: Path, tag: str, args, extra: dict, *,
                retries: int = CAPACITY_RETRIES, wait_s: int = CAPACITY_RETRY_WAIT_S,
                read_existing=None) -> int:
    """Submit one part, retrying only fleet capacity refusals.

    With a ``read_existing(envelope, invocation)`` validator, an existing
    pair is checked and reused under the same lock that protects submission.
    The validator must raise for a missing or invalid member.
    """
    live = pair(out_dir, tag)
    for attempt in range(retries + 1):
        with claim_part(request):
            if read_existing is not None and any(os.path.lexists(p) for p in live):
                read_existing(*live)
                print(f"{tag}: verified existing evidence, skipped", flush=True)
                return 0
            code = submit(request, out_dir, tag, args, extra)
            if code == 0:
                if read_existing is not None:
                    read_existing(*live)
                return 0
            if attempt == retries or not refused_for_capacity(out_dir, tag):
                return code
        print(f"{tag}: fleet at capacity; retry {attempt + 1}/{retries} in {wait_s}s",
              flush=True)
        time.sleep(wait_s)
    return 1


def resume_part(request: Path, out_dir: Path, tag: str, args, extra: dict, job_id: str,
                read_pair, *, check_result=None) -> int:
    """Recover a part whose fleet job was Spot-reclaimed.

    ``read_pair(envelope, invocation)`` is the caller's binding of a staged
    envelope and invocation to the staged inputs (it raises on any problem);
    it must return the parsed envelope. The existing pair must belong to job
    ``job_id`` and be wholly interrupted; it is kept beside the attempt log
    under ``.interrupted-<job>``, then the SAME request is re-run into the
    same ``-o`` with ``--resume`` and its envelope recorded with the resumed
    job id (``resumed_from_job`` in the invocation). Nothing is re-run for
    any other failure. If provided, ``check_result(envelope, invocation)``
    validates the new pair under the same lock and leaves it intact on failure."""
    from . import cli as kcli

    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", job_id):
        raise StagedRunError("invalid interrupted job ID")
    live = pair(out_dir, tag)
    archive = pair(out_dir, tag, f".interrupted-{job_id}")
    with claim_part(request):
        have_live = any(os.path.lexists(p) for p in live)
        if have_live and any(os.path.lexists(p) for p in archive):
            raise StagedRunError(f"refusing to resume {tag}: archive destination already exists")
        env = read_pair(*(live if have_live else archive))
        remote = env.get("environment", {}).get("remote")
        if (not isinstance(remote, dict) or remote.get("job_id") != job_id
                or not wholly_interrupted(env)):
            raise StagedRunError(f"{tag}: expected a wholly interrupted envelope for job {job_id}")
        if have_live:
            _archive_pair(live, archive)
        try:
            code = kcli._submit(request, out_dir, tag, args, backend="batch",
                                extra={**extra, "resumed_from_job": job_id}, resume=True)
        except BaseException:
            # Only this submit could have created either live file under the lock.
            # Keep the verified archive as the retry source if a write failed.
            for path in live:
                path.unlink(missing_ok=True)
            raise
        if code == 0 and check_result is not None:
            check_result(*live)
        return code
