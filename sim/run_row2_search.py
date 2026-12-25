#!/usr/bin/env python3
"""Sizing / bias search around ``w10`` for Row 2 and Row 4a together (issue #665).

Bench overrides only: ``design/``, ``sim/dut.json`` and the ratified table are
not touched, and nothing here ratifies anything. The campaign is stored
evidence: everything is staged under the git-ignored ``--root`` and stored with
``sim/run_store_evidence.py``.

    python3 sim/run_row2_search.py fast  --root DIR [--candidate NAME ...]
    python3 sim/run_row2_search.py noise --root DIR --candidate NAME ...
    python3 sim/run_row2_search.py full  --root DIR --candidate NAME
    python3 sim/run_row2_search.py report --root DIR [--out FILE]

``fast``  kickback + regeneration on the 18-point screen grid.
``noise`` the Row 2 screen (18 points, N = 80 per rung).
``full``  Rows 1-5 on the 45-point grid, plus the issue #634
          decision-qualified kickback (initialization phase) on the same grid.
``report`` re-reads the staged envelopes offline.

``fast``, ``noise`` and ``full`` build (append-only) and submit; a part whose
envelope exists is skipped. Run from the repository root.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kltsim import artifacts as artifacts_mod  # noqa: E402
from kltsim import build as build_mod  # noqa: E402
from kltsim import cli as kcli  # noqa: E402
from kltsim import grade as grade_mod  # noqa: E402
from kltsim import kickback_decision as kd  # noqa: E402
from kltsim import loadwidth as lw  # noqa: E402
from kltsim import sizesweep as sw  # noqa: E402
from kltsim.benches import KICKBACK, OFFSET_MC, REGENERATION, TRANSIENT_NOISE  # noqa: E402

CAPACITY_WAIT_S = 600
FULL_BENCHES = (KICKBACK, REGENERATION, OFFSET_MC, TRANSIENT_NOISE)
#: the decision-qualified kickback part of a finalist (not a grader input).
INIT_TAG = "kickback-init"

W10 = {**lw.candidate_geometry("10u")}


def _candidate(pair: str = "8u", ib: float = 1e-05, **widths: str) -> dict:
    """``w10`` with the input pair at ``pair`` and named instance widths."""
    geometry = {**W10, "XM1.w": pair, "XM2.w": pair}
    for inst, value in widths.items():
        geometry[f"{inst}.w"] = value
    return {"geometry": geometry, "params": {"dut_ib": ib}}


#: the declared set (posted on issue #665 before the first submission).
CANDIDATES = {
    "p9": _candidate("9u"),
    "p10": _candidate("10u"),
    "p10_sw16": _candidate("10u", XMSW="16u"),
    "p10_ib9": _candidate("10u", ib=9e-06),
    "p10_sw16_l8": _candidate("10u", XMSW="16u", XM5="8u", XM6="8u"),
    "p10_sw16_n8": _candidate("10u", XMSW="16u", XM3="8u", XM4="8u"),
    "p10_sw16_r4": _candidate("10u", XMSW="16u", XM7="4u", XM8="4u"),
}


def plan_bench(sub: Path, name: str, bench) -> list[tuple[Path, bytes]]:
    c = CANDIDATES[name]
    _body, _requests, files = build_mod.plan_bench_inputs(
        bench, sub, target="batch", param_overrides=c["params"],
        geometry_overrides=c["geometry"])
    return files


def plan_fast(root: Path, name: str) -> list[tuple[Path, bytes]]:
    sub = root / f"scr_{name}"
    out = []
    for bench in (KICKBACK, REGENERATION):
        out += [(p, sw.screen_request(d) if p.name.endswith(".request.json") else d)
                for p, d in plan_bench(sub, name, bench)]
    return out


def plan_noise(root: Path, name: str) -> list[tuple[Path, bytes]]:
    """The #498 Row 2 screen: tt/ff/ss parts derived from the full requests."""
    sub = root / f"scr_{name}"
    files = plan_bench(sub, name, TRANSIENT_NOISE)
    out = [files[0]]
    for section in sw.SCREEN_PROCESSES:
        tag = f"{TRANSIENT_NOISE.name}.{section}"
        full = next(json.loads(d) for p, d in files[1:] if p.name == f"{tag}.request.json")
        request = lw.tn_screen_request(full, section)
        out.append((sub / f"{tag}.request.json",
                    (json.dumps(request, indent=2) + "\n").encode("utf-8")))
    return out


def plan_full(root: Path, name: str) -> list[tuple[Path, bytes]]:
    sub = root / f"full_{name}"
    out = []
    for bench in FULL_BENCHES:
        out += plan_bench(sub, name, bench)
    # decision-qualified kickback: the #634 supplement and observables
    c = CANDIDATES[name]
    body = build_mod.compose_body(KICKBACK, build_mod.BATCH_OSDI_DIR,
                                  param_overrides=c["params"],
                                  geometry_overrides=c["geometry"]) + kd.init_supplement()
    request = build_mod.compose_request(KICKBACK, f"{INIT_TAG}.body.spice", "batch")
    request["measurements"] = list(request["measurements"]) + kd.kip.observables("init")
    out.append((sub / f"{INIT_TAG}.body.spice", body.encode("utf-8")))
    out.append((sub / f"{INIT_TAG}.request.json",
                (json.dumps(request, indent=2) + "\n").encode("utf-8")))
    return out


def commit(planned: list[tuple[Path, bytes]]) -> None:
    for directory in {p.parent for p, _ in planned}:
        directory.mkdir(parents=True, exist_ok=True)
    build_mod.commit_inputs(planned)


def submit(requests: list[Path], jobs: int) -> int:
    args = argparse.Namespace(klt="klt", force=False, capacity_wait_s=CAPACITY_WAIT_S,
                              retry_refused=3, retry_wait=120)

    def one(path: Path) -> int:
        tag = path.name.removesuffix(".request.json")
        if (path.parent / f"{tag}.envelope.json").exists():
            print(f"{tag}: envelope present, skipped", file=sys.stderr)
            return 0
        return kcli._submit_with_retry(path, path.parent, tag, args)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return max(pool.map(one, requests), default=0)


# --------------------------------------------------------------------------- #
# report
# --------------------------------------------------------------------------- #


def screen_rows(root: Path, name: str) -> dict:
    sub = root / f"scr_{name}"
    out: dict = {"name": name, **CANDIDATES[name]}
    fast, = sw.screen(root, subdirs=[sub])
    out["metrics"] = {k: (v["value"] if v["available"] else None)
                      for k, v in fast["metrics"].items()}
    out["row2_screen"] = None
    if (sub / f"{TRANSIENT_NOISE.name}.mos_tt.envelope.json").is_file():
        noise = lw.screen_row2(sub)
        out["row2_screen"] = noise["statistic"]
        out["row2_problems"] = noise["evidence_problems"] + noise["dut_problems"]
    return out


def qualified_kickback(sub: Path) -> dict | None:
    path = sub / f"{INIT_TAG}.envelope.json"
    if not path.is_file():
        return None
    corners, notes = kd.kb.load_points(json.loads(path.read_text(encoding="utf-8")))
    records = []
    for key in kd.expected_keys():
        label = kd.point_label(key)
        if key not in corners:
            notes.append(f"{label}: not in the envelope")
            continue
        records.append({**kd.evaluate_corner(corners[key]), "point": label})
    summary = {row: kd.summarise(records, row) for row in kd.ROWS}
    return {"points": len(records), "notes": notes, "summary": summary}


def full_rows(root: Path, name: str) -> dict:
    sub = root / f"full_{name}"
    result = grade_mod.grade_campaign(sub)
    md = grade_mod.render_markdown(result)
    artifacts_mod.publish("grade", [
        (sub / "grading.json", (grade_mod.dumps_strict(result, indent=2) + "\n").encode("utf-8")),
        (sub / "grading.md", md.encode("utf-8"))],
        check_only=False, namespace_hint="use a new --root", require_dir=sub)
    return {"name": name, "grading": result, "qualified_kickback": qualified_kickback(sub)}


def report(root: Path) -> dict:
    out: dict = {"screen": [], "full": []}
    for name in CANDIDATES:
        if (root / f"scr_{name}" / "regeneration.envelope.json").is_file():
            out["screen"].append(screen_rows(root, name))
        if (root / f"full_{name}" / "regeneration.envelope.json").is_file():
            out["full"].append(full_rows(root, name))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("fast", "noise", "full", "report"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--candidate", action="append", choices=list(CANDIDATES))
    parser.add_argument("--jobs", type=int, default=4, help="concurrent fleet submissions")
    parser.add_argument("--out", type=Path, help="report: write the JSON here")
    args = parser.parse_args(argv)
    root = args.root if args.root.is_absolute() else build_mod.REPO_ROOT / args.root

    if args.command == "report":
        text = grade_mod.dumps_strict(report(root), indent=2) + "\n"
        if args.out:
            args.out.write_text(text, encoding="utf-8")
        else:
            print(text)
        return 0

    names = args.candidate or (list(CANDIDATES) if args.command == "fast" else [])
    if not names:
        parser.error(f"{args.command} needs --candidate")
    plan = {"fast": plan_fast, "noise": plan_noise, "full": plan_full}[args.command]
    planned = [item for name in names for item in plan(root, name)]
    commit(planned)
    requests = [p for p, _ in planned if p.name.endswith(".request.json")]
    return submit(requests, args.jobs)


if __name__ == "__main__":
    sys.exit(main())
