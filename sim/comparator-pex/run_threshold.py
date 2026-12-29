#!/usr/bin/env python3
"""Collect one generated threshold request and bind the raw klt envelope to it."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
import make_threshold as mt  # noqa: E402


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
    if envelope.exists() or invocation.exists():
        raise FileExistsError(f"{envelope.name}: use a new directory for a rerun")
    backend = "batch" if kind == "pvt" else "local"
    result = subprocess.run(["klt", "sim", str(request), "--backend", backend, "--format", "json"],
                            stdout=subprocess.PIPE, check=False)
    if result.returncode not in (0, 3, 4) or not json.loads(result.stdout).get("corners"):
        raise ValueError(f"klt sim exit {result.returncode}: no corner envelope")
    if request.read_bytes() != raw:
        raise ValueError(f"{request.name}: request changed during the run")
    record = {"request_sha256": hashlib.sha256(raw).hexdigest(), "process": process,
              "envelope_sha256": hashlib.sha256(result.stdout).hexdigest()}
    with envelope.open("xb") as out:
        out.write(result.stdout)
    with invocation.open("x") as out:
        json.dump(record, out, indent=2)
        out.write("\n")
    return result.returncode


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("leg", choices=mt.LEGS)
    parser.add_argument("kind", choices=mt.KINDS)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        sys.exit(collect(args.leg, args.kind, args.directory))
    except (OSError, ValueError, KeyError) as exc:
        sys.exit(f"refused: {exc}")
