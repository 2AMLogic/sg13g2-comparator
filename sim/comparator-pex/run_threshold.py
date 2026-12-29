#!/usr/bin/env python3
"""Collect one generated threshold request and bind the raw klt envelope to it."""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
import make_threshold as mt  # noqa: E402
from make_threshold_report import run_ids  # noqa: E402
from kltsim.staged_run import StagedRunError, claim_part, wholly_interrupted  # noqa: E402


# klt's job states that are only "not collected yet", never a measurement.
UNFINISHED = ("batch_poll_timeout", "batch_job_interrupted")
RECEIPT = "batch-receipt.json"  # klt writes it best-effort after launch


def model_inputs(request: Path) -> list:
    """Every model file the request resolves (source and staged bytes), from klt's offline dry run."""
    result = subprocess.run(["klt", "sim", str(request), "--backend", "batch", "--dry-run", "--format", "json"],
                            stdout=subprocess.PIPE, check=False)
    if result.returncode != 0:
        raise ValueError(f"{request.name}: klt dry run exit {result.returncode}: cannot resolve model files")
    files = [{key: item.get(key) for key in ("name", "kind", "source_sha256", "sha256")}
             for item in json.loads(result.stdout).get("staged_files") or [] if item.get("field") == "models.lib"]
    if not files:
        raise ValueError(f"{request.name}: klt dry run listed no model files")
    return sorted(files, key=lambda item: item["name"])


def collect(leg: str, kind: str, directory: Path, *, attach=None, resume=False) -> int:
    if (attach is not None or resume) and kind != "pvt":
        raise ValueError("only batch grids support --attach or --resume")
    if attach is not None and resume:
        raise ValueError("choose either --attach or --resume")
    if attach is not None:
        job_id(attach)
    # klt echoes the process name, not the library section. Capture the
    # exact request at invocation, before a same-name section can be lost.
    request = mt.HERE / "requests" / f"threshold.{leg}.{kind}.json"
    raw = request.read_bytes()
    process = json.loads(raw)["corners"]["process"]
    if any(p["sections"] != [f"mos_{p['name']}"] for p in process):
        raise ValueError(f"{request.name}: expected plain MOS sections")
    if raw != mt.request_text(leg, kind).encode():
        raise ValueError(f"{request.name}: request differs from the generator")

    directory.mkdir(parents=True, exist_ok=True)
    envelope = directory / f"{leg}.{kind}.json"
    invocation = envelope.with_suffix(".invocation.json")
    lock = directory / f".{envelope.name}.lock"
    lock.touch()
    with claim_part(lock):
        pending = directory / f".{envelope.name}.pending"
        if not pending.exists():
            if envelope.exists() or invocation.exists():
                raise FileExistsError(f"{envelope.name}: use a new directory for a rerun")
            stage(request, raw, process, kind, pending, envelope, invocation, attach, resume)
        return publish(pending, envelope, invocation, raw, process)


def save_state(work, state):
    """Replace the launch record atomically, including before a possible submission."""
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        path = Path(tmp) / "models.json"
        path.write_text(json.dumps(state))
        path.replace(work / path.name)


def job_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", value):
        raise ValueError("invalid batch job ID")
    return value


def interrupted_grid(env):
    """Only a complete set of unmeasured Spot interruptions can authorize a resume."""
    if not wholly_interrupted(env):
        return False
    corners = env["corners"]
    expected = run_ids("pvt")
    if len(corners) != len(expected) or {c.get("corner_id") for c in corners} != expected.keys():
        return False
    return all(m.get("value") is None for c in corners for m in c.get("measurements") or [])


def batch_command(work, record, envelope, invocation, attach, resume):
    """A pre-launch record without a job ID is ambiguous, even without a receipt."""
    if not work.exists():
        if attach or resume:
            raise ValueError("no previous batch submission in this directory")
        work.mkdir()
        save_state(work, record)
        return []

    saved = json.loads((work / "models.json").read_bytes())
    if saved["request_sha256"] != record["request_sha256"]:
        raise ValueError("request changed since the job was submitted")
    if saved["model_inputs"] != record["model_inputs"]:
        raise ValueError("model files changed since submission; restore them to collect the job")
    receipt = work / RECEIPT
    received = job_id(json.loads(receipt.read_bytes())["job_id"]) if receipt.exists() else None
    # A crash during --resume can leave the previous job's receipt behind.
    if received == saved.get("resumed_from_job") and received != saved.get("job_id"):
        received = None
    current = saved.get("job_id") or received or attach
    if not current:
        raise ValueError("prior launch possible but job ID unknown; reconcile with the fleet before retrying "
                         "and use --attach JOB_ID for the verified job")
    current = job_id(current)
    if received not in (None, current) or attach not in (None, current):
        raise ValueError("conflicting batch job IDs")
    if "resumed_from_job" in saved:
        record["resumed_from_job"] = saved["resumed_from_job"]
    record["job_id"] = current
    if not resume:
        return ["--attach", current]

    archive = work / f"interrupted-{current}"
    if not archive.exists():
        raise ValueError(f"{current}: no wholly interrupted grid to resume")
    raw = (archive / envelope.name).read_bytes()
    attempt = json.loads((archive / invocation.name).read_bytes())
    env = json.loads(raw)
    if (any(attempt.get(key) != value for key, value in record.items()) or
            attempt.get("exit_code") not in (0, 3, 4) or
            attempt.get("envelope_sha256") != hashlib.sha256(raw).hexdigest() or
            env["environment"]["remote"]["job_id"] != current or not interrupted_grid(env)):
        raise ValueError(f"{current}: inconsistent interrupted grid")
    if receipt.exists() and not received:
        raise ValueError(f"{current}: stale klt receipt; reconcile the job before resuming")
    return ["--resume"]


def run_klt(command, work, record):
    result = subprocess.run(command, stdout=subprocess.PIPE, check=False)
    env = json.loads(result.stdout) if result.returncode in (0, 3, 4) else {}
    if work is not None and env:
        returned = job_id(env["environment"]["remote"]["job_id"])
        if record.get("job_id", returned) != returned:
            raise ValueError("klt returned a different job ID from the attached job")
        record["job_id"] = returned
        save_state(work, record)
    if not env.get("corners"):
        raise ValueError(f"klt sim exit {result.returncode}: no corner envelope")
    return result, env


def run_batch(command, work, record, envelope, invocation, attach, resume):
    command += ["-o", str(work)]
    flags = batch_command(work, record, envelope, invocation, attach, resume)
    if resume:
        # Without a receipt klt --resume submits immediately. Check for a
        # late completion or a running job before authorizing a replacement.
        if not (work / RECEIPT).exists():
            result, env = run_klt(command + ["--attach", record["job_id"]], work, record)
            if not interrupted_grid(env):
                return result, env
        # The prior receipt alone cannot identify a replacement after a crash.
        record["resumed_from_job"] = record.pop("job_id")
        save_state(work, record)
    return run_klt(command + flags, work, record)


def stage(request, raw, process, kind, pending, envelope, invocation, attach, resume):
    command = ["klt", "sim", str(request), "--backend", "batch" if kind == "pvt" else "local", "--format", "json"]
    work = pending.parent / f".{envelope.name}.klt"
    models = model_inputs(request)
    record = {"request_sha256": hashlib.sha256(raw).hexdigest(), "process": process, "model_inputs": models}
    if kind == "pvt":
        result, env = run_batch(command, work, record, envelope, invocation, attach, resume)
    else:
        result, env = run_klt(command, None, record)
    if request.read_bytes() != raw:
        raise ValueError(f"{request.name}: request changed during the run")
    if model_inputs(request) != models:
        raise ValueError(f"{request.name}: model files changed during the run")
    record.update(envelope_sha256=hashlib.sha256(result.stdout).hexdigest(), exit_code=result.returncode)
    if kind == "pvt" and interrupted_grid(env):
        archive = work / f"interrupted-{record['job_id']}"
        if not archive.exists():
            stage_pair(archive, envelope, invocation, result.stdout, record)
        raise ValueError(f"{record['job_id']}: wholly interrupted grid archived; rerun with --resume")
    if any(d.get("code") in UNFINISHED for c in env["corners"] for d in c.get("diagnostics") or []):
        raise ValueError(f"{envelope.name}: batch job not finished; rerun this command with the same directory "
                         "to attach to it")
    stage_pair(pending, envelope, invocation, result.stdout, record)


def stage_pair(pending, envelope, invocation, raw, record):
    # Only a complete pair can become a recovery point.
    with tempfile.TemporaryDirectory(dir=pending.parent) as tmp:
        staging = Path(tmp)
        (staging / envelope.name).write_bytes(raw)
        (staging / invocation.name).write_text(json.dumps(record, indent=2) + "\n")
        staging.rename(pending)


def publish(pending, envelope, invocation, raw, process):
    """Finish an interrupted publication without rerunning klt or replacing evidence."""
    source = pending / envelope.name
    record = json.loads((pending / invocation.name).read_bytes())
    if (record.get("request_sha256") != hashlib.sha256(raw).hexdigest() or
            record.get("process") != process or
            record.get("envelope_sha256") != hashlib.sha256(source.read_bytes()).hexdigest() or
            record.get("exit_code") not in (0, 3, 4)):
        raise ValueError(f"{pending.name}: inconsistent staged result")
    for path in (envelope, invocation):
        staged = pending / path.name
        if not path.exists() or not path.samefile(staged):
            path.hardlink_to(staged)
    for path in (envelope, invocation):
        (pending / path.name).unlink()
    pending.rmdir()
    return record["exit_code"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("leg", choices=mt.LEGS)
    parser.add_argument("kind", choices=mt.KINDS)
    parser.add_argument("directory", type=Path)
    recovery = parser.add_mutually_exclusive_group()
    recovery.add_argument("--attach", metavar="JOB_ID", help="collect a reconciled job after a lost receipt")
    recovery.add_argument("--resume", action="store_true", help="recover a verified wholly interrupted grid")
    args = parser.parse_args()
    try:
        sys.exit(collect(args.leg, args.kind, args.directory, attach=args.attach, resume=args.resume))
    except (OSError, ValueError, KeyError, StagedRunError) as exc:
        sys.exit(f"refused: {exc}")
