#!/usr/bin/env python3
"""Collect one generated threshold request and bind the raw klt envelope to it."""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
import make_threshold as mt  # noqa: E402
from kltsim.staged_run import StagedRunError, claim_part  # noqa: E402


# klt's job states that are only "not collected yet", never a measurement.
UNFINISHED = ("batch_poll_timeout", "batch_job_interrupted")
RECEIPT = "batch-receipt.json"  # klt writes it under -o before the launch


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


def collect(leg: str, kind: str, directory: Path) -> int:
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
            stage(request, raw, process, kind, pending, envelope, invocation)
        return publish(pending, envelope, invocation, raw, process)


def stage(request, raw, process, kind, pending, envelope, invocation):
    command = ["klt", "sim", str(request), "--backend", "batch" if kind == "pvt" else "local", "--format", "json"]
    # Survives this process, so a retry can collect the job already submitted.
    work = pending.parent / f".{envelope.name}.klt"
    bound = work / "models.json"
    receipt = work / RECEIPT
    if receipt.exists():
        saved = json.loads(bound.read_bytes())
        if saved["request_sha256"] != hashlib.sha256(raw).hexdigest():
            raise ValueError(f"{request.name}: request changed since the job was submitted")
        models = saved["model_inputs"]
        command += ["--attach", json.loads(receipt.read_bytes())["job_id"]]
        if model_inputs(request) != models:
            raise ValueError(f"{request.name}: model files changed since submission; restore them to collect the job")
    else:
        models = model_inputs(request)
        work.mkdir(exist_ok=True)
        bound.write_text(json.dumps({"request_sha256": hashlib.sha256(raw).hexdigest(), "model_inputs": models}))
    if kind == "pvt":
        command += ["-o", str(work)]
    result = subprocess.run(command, stdout=subprocess.PIPE, check=False)
    corners = json.loads(result.stdout).get("corners") if result.returncode in (0, 3, 4) else None
    if not corners:
        raise ValueError(f"klt sim exit {result.returncode}: no corner envelope")
    if any(d.get("code") in UNFINISHED for c in corners for d in c.get("diagnostics") or []):
        raise ValueError(f"{envelope.name}: batch job not finished; rerun this command with the same directory "
                         "to attach to it")
    if request.read_bytes() != raw:
        raise ValueError(f"{request.name}: request changed during the run")
    if model_inputs(request) != models:
        raise ValueError(f"{request.name}: model files changed during the run")
    record = {"request_sha256": hashlib.sha256(raw).hexdigest(), "process": process, "model_inputs": models,
              "envelope_sha256": hashlib.sha256(result.stdout).hexdigest(), "exit_code": result.returncode}
    # Only a complete pair can become a recovery point.
    with tempfile.TemporaryDirectory(dir=pending.parent) as tmp:
        staging = Path(tmp)
        (staging / envelope.name).write_bytes(result.stdout)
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
    args = parser.parse_args()
    try:
        sys.exit(collect(args.leg, args.kind, args.directory))
    except (OSError, ValueError, KeyError, StagedRunError) as exc:
        sys.exit(f"refused: {exc}")
