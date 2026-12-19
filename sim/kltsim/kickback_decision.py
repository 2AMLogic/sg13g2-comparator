"""Decision-qualified kickback on both input-pair widths (issue #634).

PRE-ADOPTION EVIDENCE FOR DRAFT DR-0033 ([PR #490]), NOT RATIFICATION. The
archived issue #62 (12 um pair) and issue #92 ``full_w8_l034`` (8 um pair)
kickback grids sample the driven branch's output only at 55 ns and leave the
floating pins to a DC operating-point solve that collapses at several
corners, so neither grid pairs a charge integral with a demonstrated fresh
latch decision, and neither qualifies its Row 4b residue. This module runs
the SAME issue #62 ``kickback`` bench at ``dut_vcm`` for BOTH widths, at the
20 uA bias, over the full 45-point grid, with ONE declared body change: the
bench-only initialization phase of the issue #578 / #552 supplements
(``init_supplement``; element for element the #578 ``init`` block), plus the
#578 observables that record the decision evidence. The 8 um arm applies
exactly the archived candidate override ``XM1.w=8u XM2.w=8u`` to the inlined
DUT (the issue #92 mechanism; ``design/comparator.spice`` is untouched).

Width ratios require matching engine identity, version and model-library
digest in the recorded environments of both grids.

QUALIFICATION (stated here, before grading). The two Row 4 rows are
qualified INDEPENDENTLY at each corner; a row's value is graded only at a
qualified corner, and an unqualified corner is listed with every failed or
missing condition -- never repaired, never dropped silently:

common to both rows
  release     (``init``) |v(clti) - 1 V| <= 1 mV at 1 ns and |v(clti)| <= 1 mV
              at 29, 30 and 55 ns: the temporary drive is proven engaged,
              then gone before the baseline and throughout evaluation.
  validity    the corner is on the grid, its measurement list is
              well-formed, and its supply and temperature probes match the
              corner it claims.
Row 4a (driven-pin charge, branch A, 1 kohm / 100 fF)
  pre_strobe  the driven branch's supply-normalized output is LOW at 29 ns
              (<= 0.1): the opposite polarity.
  transition  that output is at or below half supply at the 30 ns strobe and
              has a rising 0.5 crossing in [30, 55] ns: a fresh decision.
  gate        ``dout_1k_end`` >= 0.9 at 55 ns.
  graded      ``qkick_p_fc`` and ``qkick_n_fc`` (fC per side over 30 ... 45 ns
              relative to 29 ns) against the unchanged Row 4a Target
              (<= 25 fC/side, worst side).
Row 4b (floating-input residue, branches B and C, 1 GOhm / 1 pF)
  stimulus    the realized branch-B and branch-C pin differentials at the
              30 ns strobe are within +/- 2 % of the programmed 1 mV and
              100 mV (the #578 rule and basis).
  pre_strobe  both floating branches' outputs LOW at 29 ns (<= 0.1).
  transition  both at or below half supply at the strobe, each with a rising
              0.5 crossing in [30, 55] ns.
  gates       ``dout_float_small_end`` and ``dout_float_big_end`` >= 0.9.
  graded      ``kick_sigdep_uv`` (the original 29 ns / 55 ns card) against
              the unchanged Row 4 residue Target (<= 100 uV).

Each row reports its qualified coverage out of 45 per width and is MET only
when every one of the 45 corners is qualified and within its Target; a
single unqualified corner makes it INCOMPLETE, never MET. Convergence
diagnostics are reported beside the verdict and never swallowed; they do not
by themselves decide qualification, which rests on the measured release,
stimulus, state, transitions and gates.

The envelopes and per-corner artifacts are stored evidence (``sim/README.md``
"Stored evidence"): staged under a git-ignored ``--root``, submitted through
``kltsim.staged_run`` on the batch fleet with the capacity wait, graded
offline from the staged bytes by :func:`report`, and stored through
``sim/run_store_evidence.py``.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import artifacts as artifacts_mod
from . import build as build_mod
from . import grade as grade_mod
from . import kickback_cmband as kb
from . import kickback_init_probe as kip
from . import staged_run
from .benches import KICKBACK

ISSUE = 634
BENCH_NAME = KICKBACK.name
TAG = f"{BENCH_NAME}-init"
BODY_NAME = f"{TAG}.body.spice"
CAPACITY_WAIT_S = 600

#: arm -> geometry override applied to the inlined DUT (issue #92 mechanism).
#: ``w12`` is the committed pair (no override); ``w8`` is exactly the archived
#: issue #92 ``full_w8_l034`` candidate override.
WIDTHS = {"w12": {}, "w8": {"XM1.w": "8u", "XM2.w": "8u"}}
#: arm -> (label, directory) of the archived, UNINITIALIZED grid of the same
#: width, read at report time as context only (never graded here).
ARCHIVED = {
    "w12": ("20261009-d73a9ac", build_mod.EXPERIMENT_DIR / "campaigns" / "20261009-d73a9ac"),
    "w8": ("20261009-issue92/full_w8_l034",
           build_mod.EXPERIMENT_DIR / "campaigns" / "20261009-issue92" / "full_w8_l034"),
}

#: Unchanged DR-0002 Row 4 bounds (quoted, not edited).
QKICK_TARGET_FC = 25.0
QKICK_STRETCH_FC = 8.0
RESIDUE_TARGET_UV = kb.RESIDUE_TARGET_UV
RESIDUE_STRETCH_UV = kb.RESIDUE_STRETCH_UV
RESIDUE = kb.RESIDUE

STROBE_NS = kip.STROBE_NS
BASELINE_NS = kip.BASELINE_NS
END_NS = kip.END_NS

#: The initialization phase: the #578 control, switches and model, under a
#: #634 model name. The element lines are built from the #578 definitions so
#: the two supplements cannot drift apart (a unit test pins it).
INIT_SW_MODEL = "kb634init_sw"
INIT_CTL_CARD = kip.INIT_CTL_CARD
INIT_SWITCHES = kip.INIT_SWITCHES
INIT_RELEASE_NS = kip.INIT_RELEASE_NS


class KickbackDecisionError(RuntimeError):
    pass


def width(name: str) -> dict:
    if name not in WIDTHS:
        raise KickbackDecisionError(f"unknown width {name!r}; known: {list(WIDTHS)}")
    return dict(WIDTHS[name])


# --------------------------------------------------------------------------- #
# body + request
# --------------------------------------------------------------------------- #


def init_supplement() -> str:
    """The exact text appended to the issue #62 kickback body: the ONLY body
    change, so the diff against the archived body of the same width is this
    block (plus, on the 8 um arm, the declared geometry override)."""
    switches = "".join(f"Sinit_{pin} {pin} {other} clti 0 {INIT_SW_MODEL}\n"
                       for pin, other in INIT_SWITCHES)
    return (
        "\n"
        "* ---- issue #634 supplement: bench-only initialization phase --------\n"
        "* Appended verbatim after the issue #62 kickback body; nothing else changed.\n"
        "* The archived #62 / #92 kickback grids sampled the driven branch's output\n"
        "* only at 55 ns and left the floating pins to a DC solve that collapses at\n"
        "* several corners, so no charge integral there is paired with a demonstrated\n"
        "* fresh latch decision. This block sets the intended state in the bench\n"
        "* itself, then gets out of the way (the #578 `init` device, element for\n"
        "* element):\n"
        "*   [0, 25 ns)  each floating pin is bridged to its OWN ideal source\n"
        "*               (v(bsp)/v(bsn)/v(csp)/v(csn) = v(cm) +/- dv/2, the values the\n"
        "*               1 GOhm / 1 pF network delivers at a converged DC solve), and\n"
        "*               douta/doutb/doutc are switched to the wrong-polarity LOW rail\n"
        "*               (0 V, the one supply-independent rail).\n"
        "*   25 ns       v(clti) falls 25.0 -> 25.1 ns (100 ps edge) and never returns\n"
        "*               (pulse width 1 s): released BEFORE the 29 ns baseline and\n"
        "*               throughout evaluation (30 ns strobe, 55 ns end). The realized\n"
        "*               control is re-read from the run (init_ctl_1n / _29n / _30n /\n"
        "*               _55n), never assumed.\n"
        "* Every drive is a voltage-controlled switch of ngspice's native model (on\n"
        "* above vt + vh = 0.6 V, off below vt - vh = 0.4 V). Off resistance 1 TOhm:\n"
        "* 1.2 pA at 1.2 V, 1e-3 of the bench's own 1 GOhm path. After release the\n"
        "* floating pins hold their values on the network's own 1 ms time constant\n"
        "* (1 GOhm x 1 pF). No .options, .nodeset, .ic or analysis change; the DUT,\n"
        "* the 1 kohm / 100 fF source and the 1 GOhm / 1 pF load are untouched. No\n"
        "* OUTPUT is driven toward the expected answer: a 55 ns gate pass needs a\n"
        "* real post-strobe decision from the stated wrong-polarity start.\n"
        f"{INIT_CTL_CARD}\n"
        f"{switches}"
        f".model {INIT_SW_MODEL} sw ron=200 roff=1e12 vt=0.5 vh=0.1\n"
    )


def expected_body(name: str) -> str:
    return build_mod.compose_body(KICKBACK, build_mod.BATCH_OSDI_DIR,
                                  geometry_overrides=width(name) or None) + init_supplement()


def input_pair(body_text: str) -> dict:
    """The input pair as the body instantiates it (after the override)."""
    _, _, embedded = build_mod.extract_dut_block(body_text)
    pair = {}
    for line in (embedded or "").splitlines():
        parts = line.split()
        if len(parts) > 1 and parts[0] in ("XM1", "XM2") and parts[1] in ("np", "nn"):
            fields = dict(tok.split("=", 1) for tok in parts if "=" in tok)
            pair[parts[0]] = {k: fields[k] for k in ("w", "l") if k in fields}
    return pair


def metadata(name: str) -> dict:
    binding = build_mod.load_dut_binding()
    params = binding.get("params") or {}
    return {
        "issue": ISSUE,
        "width": name,
        "geometry_override": width(name),
        "input_pair": input_pair(expected_body(name)),
        "dut_ib_a": params.get("dut_ib"),
        "dut_vcm_v": params.get("dut_vcm"),
        "body_supplement": "init",
        "release_ns": INIT_RELEASE_NS,
        "scope": "pre-adoption evidence for draft DR-0033 (PR #490); "
                 "characterization, no row is ratified or relaxed",
    }


def request(name: str) -> dict:
    """The issue #62 kickback request at the full 45-point grid, with the #578
    ``init`` observables and the in-request capacity wait (always batch)."""
    req = build_mod.compose_request(KICKBACK, BODY_NAME, "batch")
    req["measurements"] = list(req["measurements"]) + kip.observables("init")
    req["batch"] = {"capacity_wait_s": CAPACITY_WAIT_S}
    req["_comment"] = [
        f"sg13g2-comparator -- klt sim request, decision-qualified kickback, "
        f"input pair `{name}` (issue #{ISSUE}).",
        "GENERATED by `python3 sim/run_kickback_decision.py build`; the stored copy is "
        "byte-for-byte what was submitted.",
        "The issue #62 kickback bench at the full 45-point grid, 20 uA bias, dut_vcm, "
        f"with the geometry override {width(name) or 'none (committed 12 um pair)'} "
        "applied to the inlined DUT and ONE declared body supplement: the #578 "
        "bench-only initialization phase, released before the 29 ns baseline.",
        "Observables (the #578 `init` set): realized input pins before the strobe, each "
        "branch's differential at the strobe, output polarities at 29 ns, rising "
        "crossings after the strobe, and the initialization control.",
        "Pre-adoption evidence for draft DR-0033 (PR #490): both Row 4 rows are "
        "qualified per corner from these measurements; no row is ratified here.",
    ]
    req["_decision"] = metadata(name)
    return req


def input_bytes(name: str) -> dict[str, bytes]:
    return {BODY_NAME: expected_body(name).encode("utf-8"),
            f"{TAG}.request.json": (json.dumps(request(name), indent=2) + "\n").encode("utf-8")}


# --------------------------------------------------------------------------- #
# staging, provenance and submission
# --------------------------------------------------------------------------- #


def staged_campaign(root: Path | str | None, campaign_id: str) -> Path:
    if root is None:
        raise KickbackDecisionError("this campaign is stored evidence: pass --root "
                                    "(git-ignored scratch such as sim/.work/<name>)")
    root = Path(root)
    if not root.is_absolute():
        root = build_mod.REPO_ROOT / root
    return root / campaign_id


def plan_inputs(out_dir: Path, name: str) -> list[tuple[Path, bytes]]:
    return [(out_dir / path, data) for path, data in input_bytes(name).items()]


def extra(name: str) -> dict:
    return {"kind": "decision-qualified-kickback", "width": name, "issue": ISSUE,
            "decision": metadata(name)}


def check_inputs(out_dir: Path, name: str) -> None:
    """Compare the staged SPICE (including its embedded DUT) and request to the
    bytes this builder would submit for the arm."""
    problems = artifacts_mod.check(plan_inputs(out_dir, name))
    if problems:
        raise KickbackDecisionError(f"{name}: staged inputs differ from build: {problems[0]}")


def _read_pair(out_dir: Path, name: str, envelope: Path, invocation: Path) -> dict:
    """Bind the simulated body and the invocation to the verified inputs."""
    for path in (envelope, invocation):
        if path.is_symlink() or not path.is_file():
            raise KickbackDecisionError(f"missing or unsafe evidence file: {path}")
    request_path = out_dir / f"{TAG}.request.json"
    raw = envelope.read_bytes()
    try:
        env = json.loads(raw)
        inv = json.loads(invocation.read_bytes())
        if not isinstance(env, dict) or not isinstance(inv, dict):
            raise ValueError("expected JSON objects")
        recorded_body = env["provenance"]["input"]["content_hash"]
    except (ValueError, KeyError, TypeError) as exc:
        raise KickbackDecisionError(f"{name}: invalid evidence pair: {exc}") from exc
    request_bytes = request_path.read_bytes()
    body = out_dir / json.loads(request_bytes)["netlist"]
    body_sha = build_mod.sha256_file(body)
    environment = env.get("environment", {})
    if (recorded_body != "sha256:" + body_sha or not isinstance(environment, dict)
            or environment.get("netlist_sha256", body_sha) != body_sha):
        raise KickbackDecisionError(f"{envelope.name}: simulated netlist differs from {body.name}")
    if inv.get("tag") != TAG or inv.get("width") != name or inv.get("issue") != ISSUE:
        raise KickbackDecisionError(f"{invocation.name}: invocation does not identify "
                                    f"the issue #{ISSUE} `{name}` grid")
    problems = []
    grade_mod.check_invocation_digests(
        TAG, inv, {"request_sha256": build_mod.sha256_bytes(request_bytes)},
        build_mod.sha256_bytes(raw), problems)
    if problems:
        raise KickbackDecisionError(problems[0])
    return env


def read_pair(out_dir: Path, name: str) -> tuple[Path, Path]:
    envelope, invocation = staged_run.pair(out_dir, TAG)
    _read_pair(out_dir, name, envelope, invocation)
    return envelope, invocation


def load_envelope(out_dir: Path, name: str) -> dict:
    """The arm's verified envelope (its pair is bound to the staged inputs)."""
    envelope, invocation = staged_run.pair(out_dir, TAG)
    return _read_pair(out_dir, name, envelope, invocation)


def run_width(out_dir: Path, name: str, args, *, resume_job: str | None = None) -> int:
    """Submit the arm's one 45-corner request to the batch fleet (append-only)."""
    width(name)
    check_inputs(out_dir, name)
    request_path = out_dir / f"{TAG}.request.json"
    if resume_job is not None:
        return staged_run.resume_part(
            request_path, out_dir, TAG, args, extra(name), resume_job,
            lambda env_path, inv_path: _read_pair(out_dir, name, env_path, inv_path))
    if any(staged_run.pair(out_dir, TAG)[i].exists() for i in (0, 1)):
        read_pair(out_dir, name)
        print(f"{name}: verified existing envelope, skipped", flush=True)
        return 0
    return staged_run.submit_part(request_path, out_dir, TAG, args, extra(name))


# --------------------------------------------------------------------------- #
# qualification
# --------------------------------------------------------------------------- #

#: row -> what qualifies it, the values that must be present for it, and what
#: is graded once it is qualified.
ROWS = {
    "row4a": {"title": "Row 4a driven-pin charge", "branches": ("a",),
              "gates": ("dout_1k_end",), "stimulus": False,
              "required": ("qkick_p_fc", "qkick_n_fc"),
              "value": "qkick_fc", "unit": "fC", "target": QKICK_TARGET_FC,
              "stretch": QKICK_STRETCH_FC},
    "row4b": {"title": "Row 4b floating-input residue", "branches": ("b", "c"),
              "gates": ("dout_float_small_end", "dout_float_big_end"), "stimulus": True,
              "required": (),
              "value": RESIDUE, "unit": "uV", "target": RESIDUE_TARGET_UV,
              "stretch": RESIDUE_STRETCH_UV},
}

RULES = {
    "release": {"ctl_tolerance_v": kip.CTL_TOL_V, "release_ns": INIT_RELEASE_NS,
                "sampled_ns": [1, BASELINE_NS, STROBE_NS, END_NS]},
    "stimulus": {"tolerance_rel": kip.STIMULUS_TOL_REL,
                 "programmed_v": dict(kip.PROGRAMMED_DIFF_V), "at_ns": STROBE_NS},
    "pre_strobe": {"low_max": kip.PRE_STROBE_LOW_MAX, "at_ns": BASELINE_NS},
    "transition": {"window_ns": [STROBE_NS, END_NS], "level": 0.5, "direction": "rising"},
    "gates": {"min": kip.GATE_MIN, "at_ns": END_NS},
}

#: Corner diagnostics reported beside the verdict rather than deciding it.
_REPORTED_CODES = ("nonconvergence", "measurement")
ENVIRONMENT = kip.ENVIRONMENT
REMOTE = kip.REMOTE


def expected_keys() -> list[tuple[str, float, float]]:
    """The 45 grid points, in the request's order."""
    return kb.expected_keys()


def point_label(key) -> str:
    return f"{key[0]}_{key[2]:g}c_{key[1]:.2f}v"


def _finite(value):
    try:
        return grade_mod.finite(value)
    except grade_mod.NonFiniteError:
        return None


def _mV(v: float) -> str:
    return f"{v * 1e3:.4g} mV"


def _rule_release(values: dict) -> tuple[bool, str]:
    bad = []
    ctl = values.get("init_ctl_1n")
    tol = kip.CTL_TOL_V
    if ctl is None or abs(ctl - 1.0) > tol:
        bad.append(f"init_ctl_1n is {ctl!r} V at 1 ns (expected 1 V +/- {tol:g} V): "
                   "the initialization drive is not proven engaged")
    for suffix in ("29n", "30n", "55n"):
        v = values.get(f"init_ctl_{suffix}")
        if v is None or abs(v) > tol:
            bad.append(f"init_ctl_{suffix} is {v!r} V (expected 0 V +/- {tol:g} V): "
                       "the initialization drive is not proven released before the baseline")
    if bad:
        return False, "; ".join(bad)
    return True, (f"v(clti) = {ctl} V at 1 ns, released (|v| <= {tol:g} V) at 29, 30 and 55 ns")


def _rule_stimulus(values: dict) -> tuple[bool, str]:
    bad, ok = [], []
    for br, programmed in kip.PROGRAMMED_DIFF_V.items():
        name = f"{br}_vd_strobe"
        v = values.get(name)
        low, high = kip.stimulus_window(br)
        if v is None:
            bad.append(f"{name} unmeasured: the realized branch-{br} differential at the "
                       f"{STROBE_NS} ns strobe has no value")
        elif not low <= v <= high:
            bad.append(f"the realized branch-{br} differential at the {STROBE_NS} ns strobe is "
                       f"{_mV(v)}, outside the programmed {_mV(programmed)} +/- "
                       f"{kip.STIMULUS_TOL_REL:.0%} ({_mV(low)} .. {_mV(high)})")
        else:
            ok.append(f"{br} {_mV(v)}")
    if bad:
        return False, "; ".join(bad)
    return True, (f"{', '.join(ok)} at {STROBE_NS} ns, inside the programmed "
                  f"{_mV(kip.PROGRAMMED_DIFF_V['b'])} / {_mV(kip.PROGRAMMED_DIFF_V['c'])} +/- "
                  f"{kip.STIMULUS_TOL_REL:.0%}")


def _rule_pre_strobe(values: dict, branches) -> tuple[bool, str]:
    bad, ok = [], []
    for br in branches:
        norm = kip.BRANCHES[br][2]
        name = f"{norm}_{BASELINE_NS}n"
        v = values.get(name)
        if v is None:
            bad.append(f"{name} unmeasured: the branch-{br} output at {BASELINE_NS} ns has no value")
        elif v > kip.PRE_STROBE_LOW_MAX:
            bad.append(f"the branch-{br} output at {BASELINE_NS} ns is {v:.4g} (normalized, "
                       f"{name}), above the LOW ceiling {kip.PRE_STROBE_LOW_MAX:g}: not the "
                       "opposite polarity")
        else:
            ok.append(f"{br} {v:.3g}")
    if bad:
        return False, "; ".join(bad)
    return True, (f"output(s) LOW at {BASELINE_NS} ns ({', '.join(ok)}, ceiling "
                  f"{kip.PRE_STROBE_LOW_MAX:g})")


def _rule_transition(values: dict, branches) -> tuple[bool, str]:
    bad, ok = [], []
    vdd = values.get("vdd_meas")
    if vdd is None or vdd <= 0:
        bad.append("vdd_meas unmeasured: no supply to judge the 30 ns output samples against")
    for br in branches:
        at_strobe = values.get(f"{br}_dp_{STROBE_NS}n")
        if at_strobe is None:
            bad.append(f"{br}_dp_{STROBE_NS}n unmeasured: the branch-{br} output at the "
                       "strobe has no value")
        elif vdd is not None and at_strobe > vdd / 2:
            bad.append(f"{br}_dp_{STROBE_NS}n: the branch-{br} output is already above half "
                       "supply at the strobe")
        t = values.get(f"{br}_t_half")
        if t is None:
            bad.append(f"{br}_t_half missing: no rising crossing of {kip.BRANCHES[br][2]} "
                       f"through 0.5 after the {STROBE_NS} ns strobe")
        elif not kip.WINDOW_S[0] <= t <= kip.WINDOW_S[1]:
            bad.append(f"{br}_t_half = {t * 1e9:.4g} ns is outside the "
                       f"{STROBE_NS}-{END_NS} ns window")
        else:
            ok.append(f"{br} {t * 1e9:.4g} ns")
    if bad:
        return False, "; ".join(bad)
    return True, (f"rising 0.5 crossings of the normalized outputs at {', '.join(ok)}, each "
                  "from at or below half supply at the strobe")


def _rule_gates(values: dict, gates) -> tuple[bool, str]:
    bad, ok = [], []
    for name in gates:
        v = values.get(name)
        if v is None:
            bad.append(f"{name} unmeasured: the {END_NS} ns gate has no value")
        elif v < kip.GATE_MIN:
            bad.append(f"{name} = {v:.4g} at {END_NS} ns is below {kip.GATE_MIN:g}")
        else:
            ok.append(f"{name} {v:.4g}")
    if bad:
        return False, "; ".join(bad)
    return True, f"{'; '.join(ok)} at {END_NS} ns, all >= {kip.GATE_MIN:g}"


_DECLARED_UNITS: dict[str, str | None] = {}


def declared_units() -> dict[str, str | None]:
    """Measurement name -> the unit the bench request declares for it. Every
    rule and target in this module is expressed in these units."""
    if not _DECLARED_UNITS:
        _DECLARED_UNITS.update({m["name"]: m.get("unit") for m in request("w12")["measurements"]})
    return _DECLARED_UNITS


def normalise_measurement(m: dict, declared: str | None):
    """The measurement's value in the bench-declared unit, or ``(None, why)``
    when its recorded unit is missing, unknown or of another dimension, or its
    value is not finite. Never a raw pass-through of a differently-scaled number."""
    try:
        value = grade_mod.convert(grade_mod.finite(m.get("value")), m.get("unit"), declared)
        return grade_mod.finite(value), None
    except grade_mod.NonFiniteError:
        return None, None  # unmeasured: reported by the rules as before
    except grade_mod.UnitError as exc:
        return None, (f"{m.get('name')}: recorded unit {m.get('unit')!r} cannot be "
                      f"normalised to the declared {declared!r} ({exc})")


def corner_values(corner: dict) -> tuple[dict | None, str | None, dict, list[str]]:
    """``(index, bad, values, unit_problems)``: ``values`` are in the bench-declared
    units; a measurement whose unit is missing or incompatible is None and named
    in ``unit_problems``."""
    index, bad = grade_mod.measurement_index(corner)
    values, problems = {}, []
    if index is not None:
        declared = declared_units()
        for n, m in index.items():
            if n not in declared:
                values[n] = _finite(m.get("value"))
                continue
            values[n], why = normalise_measurement(m, declared[n])
            if why:
                problems.append(why)
    return index, bad, values, problems


def validity_failures(corner: dict, bad: str | None, diagnostics: list[dict]) -> list[str]:
    """Why this corner cannot be trusted at all (either row). The envelope's
    own corner status is reported verbatim and never decides this alone: under
    klt 0.9 an unrecovered gmin-stepping warning leaves a corner `error` while
    every observation the rules consume is present and finite."""
    failed = []
    if bad:
        failed.append(f"measurement list: {bad}")
    for d in diagnostics:
        if d.get("code") not in _REPORTED_CODES:
            failed.append(f"diagnostic {d.get('code')}: {d.get('message')}")
    if grade_mod._corner_key(corner) not in set(expected_keys()):
        failed.append(f"corner {corner.get('corner_id')!r} is not on the 45-point grid")
    problem = grade_mod._corner_problems({**corner, "status": "pass"}, BENCH_NAME, [])
    if problem:
        failed.append(problem)  # the errored status is already named above
    return failed


def evaluate_corner(corner: dict) -> dict:
    """Apply the qualification rules (module docstring) to one corner's
    measurements; grade each row only where that row is qualified."""
    _, bad, values, unit_problems = corner_values(corner)
    diagnostics = [d for d in corner.get("diagnostics") or [] if isinstance(d, dict)]
    validity = validity_failures(corner, bad, diagnostics)
    release_ok, release_detail = _rule_release(values)
    rows = {}
    for row, spec in ROWS.items():
        branches, gates = spec["branches"], spec["gates"]
        rules = [{"name": "release", "ok": release_ok, "detail": release_detail}]
        checks = ([("stimulus", _rule_stimulus(values))] if spec["stimulus"] else [])
        checks += [("pre_strobe", _rule_pre_strobe(values, branches)),
                   ("transition", _rule_transition(values, branches)),
                   ("gates", _rule_gates(values, gates))]
        for name, (ok, detail) in checks:
            rules.append({"name": name, "ok": ok, "detail": detail})
        failed = list(validity)
        if not release_ok:
            failed.append(f"release: {release_detail}")
        failed += [f"{r['name']}: {r['detail']}" for r in rules[1:] if not r["ok"]]
        for name in (*spec["required"], spec["value"]):
            if values.get(name) is None:
                failed.append(f"{name} missing or not finite")
        # a unit problem disqualifies exactly the rows that consume the measurement
        failed += [p for p in unit_problems if any(p.split(":", 1)[0] in f for f in failed)]
        value = values.get(spec["value"])
        qualified = not failed
        verdict = None if not qualified else ("MET" if value <= spec["target"] else "NOT MET")
        stretch = None if not qualified else ("MET" if value <= spec["stretch"] else "NOT MET")
        rows[row] = {"rules": rules, "failed": failed, "qualified": qualified, "value": value,
                     "unit": spec["unit"], "target": spec["target"], "verdict": verdict,
                     "stretch": spec["stretch"], "stretch_verdict": stretch}
    return {
        "corner_id": corner.get("corner_id"), "corner_status": corner.get("status"),
        "runtime_s": corner.get("runtime_s"),
        "validity_failures": validity,
        "row4a_evidence": {n: values.get(n) for n in
                           ("dan_29n", "a_dp_30n", "a_t_half", "dout_1k_end",
                            "qkick_p_fc", "qkick_n_fc", "kick_1k_peak_mv")},
        "row4b_evidence": {n: values.get(n) for n in
                           ("b_vd_strobe", "c_vd_strobe", "dbn_29n", "dcn_29n", "b_dp_30n",
                            "c_dp_30n", "b_t_half", "c_t_half", "bd0", "bd1", "cd0", "cd1",
                            "kick_cm_uv")},
        "init_ctl": {s: values.get(f"init_ctl_{s}") for s in ("1n", "29n", "30n", "55n")},
        "rows": rows,
        "convergence_warnings": [f"{d.get('code')}: {d.get('message')}" for d in diagnostics
                                 if d.get("code") == "nonconvergence"],
        "measurement_errors": [str(d.get("message")) for d in diagnostics
                               if d.get("code") == "measurement"],
    }


# --------------------------------------------------------------------------- #
# the report (offline, deterministic)
# --------------------------------------------------------------------------- #


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _environment(env: dict) -> dict:
    return {k: (env.get("environment") or {}).get(k) for k in ENVIRONMENT}


def _remote(env: dict) -> dict:
    r = (env.get("environment") or {}).get("remote") or {}
    out = {k: r.get(k) for k in REMOTE}
    out["klt_version"] = (env.get("provenance") or {}).get("klt_version")
    return out


def _source_rel(path: Path) -> str:
    try:
        return Path(path).resolve().relative_to(build_mod.REPO_ROOT).as_posix()
    except ValueError:
        return str(Path(path).resolve())


def summarise(corners: list[dict], row: str) -> dict:
    spec = ROWS[row]
    qualified = [c for c in corners if c["rows"][row]["qualified"]]
    graded = [(c["rows"][row]["value"], c["point"]) for c in qualified]
    invalid = [{"point": c["point"], "failed": c["rows"][row]["failed"]}
               for c in corners if not c["rows"][row]["qualified"]]
    n, total = len(qualified), len(corners)
    if n != total:
        verdict = f"INCOMPLETE ({n}/{total} qualified)"
    elif not graded:
        verdict = "INCOMPLETE (no graded value)"
    else:
        verdict = "MET" if max(graded)[0] <= spec["target"] else "NOT MET"
    out = {
        "title": spec["title"], "unit": spec["unit"], "target": spec["target"],
        "stretch": spec["stretch"], "points_expected": total, "points_qualified": n,
        "coverage": f"{n}/{total}", "invalid": invalid, "verdict": verdict,
        "min": min(graded)[0] if graded else None, "min_at": min(graded)[1] if graded else None,
        "max": max(graded)[0] if graded else None, "max_at": max(graded)[1] if graded else None,
        "stretch_verdict": (None if n != total or not graded else
                            ("MET" if max(graded)[0] <= spec["stretch"] else "NOT MET")),
        "qualified_with_convergence_warning": sum(
            1 for c in qualified if c["convergence_warnings"]),
    }
    if row == "row4a":
        for side in ("qkick_p_fc", "qkick_n_fc"):
            vals = [(c["row4a_evidence"][side], c["point"]) for c in qualified]
            out[side] = {"min": min(vals)[0] if vals else None, "min_at": min(vals)[1] if vals else None,
                         "max": max(vals)[0] if vals else None, "max_at": max(vals)[1] if vals else None}
        out["archived_limit_note"] = ("Target <= 25 fC/side on the worst side (qkick_fc = "
                                      "max of the two driven-pin integrals)")
    return out


def archived_context(name: str) -> dict:
    """The archived, UNINITIALIZED grid of the same width: its per-corner
    Q_kick and residue, read as context (its geometry is verified to be this
    arm's). Missing evidence is reported, never substituted."""
    label, directory = ARCHIVED[name]
    out = {"campaign": label, "source": _source_rel(directory), "points": {}, "problems": []}
    env_path = directory / "kickback.envelope.json"
    body_path = directory / "kickback.body.spice"
    if not env_path.is_file() or not body_path.is_file():
        out["problems"].append(f"missing archived evidence under {directory}")
        return out
    geometry = build_mod.extract_geometry(body_path.read_text(encoding="utf-8"))
    if geometry != width(name):
        out["problems"].append(f"archived body geometry {geometry} is not this arm's {width(name)}")
    env = _load(env_path)
    out["environment"] = {**_environment(env), **_remote(env)}
    corners, notes = kb.load_points(env)
    out["problems"] += notes
    for key, corner in corners.items():
        _, _, values, _ = corner_values(corner)
        out["points"][point_label(key)] = {
            "corner_status": corner.get("status"),
            "qkick_p_fc": values.get("qkick_p_fc"), "qkick_n_fc": values.get("qkick_n_fc"),
            "qkick_fc": values.get("qkick_fc"), RESIDUE: values.get(RESIDUE),
        }
    return out


def report(campaign_dir: Path, names: tuple[str, ...] = tuple(WIDTHS)) -> dict:
    """Offline grading of every arm's staged envelope (module docstring). A
    listed arm without an envelope is a problem; the committed summary is
    this function's Markdown rendering."""
    out: dict = {"schema": "sg13g2-comparator/kickback-decision-report/1", "issue": ISSUE,
                 "campaign": campaign_dir.name, "source_campaign": _source_rel(campaign_dir),
                 "rules": RULES, "widths": {}, "problems": []}
    grid = expected_keys()
    for name in sorted(set(names)):
        out_dir = campaign_dir / name
        env_path, inv_path = staged_run.pair(out_dir, TAG)
        if not env_path.is_file() or not inv_path.is_file():
            out["problems"].append(f"{name}: missing envelope {out_dir / env_path.name}")
            continue
        check_inputs(out_dir, name)
        env = _read_pair(out_dir, name, env_path, inv_path)
        invocation = _load(inv_path)
        corners, notes = kb.load_points(env)
        out["problems"] += [f"{name}: {n}" for n in notes]
        records = []
        for key in grid:
            label = point_label(key)
            corner = corners.get(key)
            if corner is None:
                out["problems"].append(f"{name}: grid point {label} not in the envelope")
                rec = {"point": label, "corner_id": None, "corner_status": None, "runtime_s": None,
                       "validity_failures": ["grid point not in the envelope"],
                       "row4a_evidence": {}, "row4b_evidence": {}, "init_ctl": {},
                       "rows": {}, "convergence_warnings": [], "measurement_errors": []}
                for row, spec in ROWS.items():
                    rec["rows"][row] = {"rules": [], "failed": ["grid point not in the envelope"],
                                        "qualified": False, "value": None, "unit": spec["unit"],
                                        "target": spec["target"], "verdict": None,
                                        "stretch": spec["stretch"], "stretch_verdict": None}
            else:
                rec = evaluate_corner(corner)
                rec["point"] = label
            records.append(rec)
        out["widths"][name] = {
            "geometry_override": width(name), "decision": invocation.get("decision"),
            "input_sha256": {"body": _sha(out_dir / BODY_NAME),
                             "request": _sha(out_dir / f"{TAG}.request.json"),
                             "envelope": _sha(env_path)},
            "remote": _remote(env), "environment": _environment(env),
            "klt_version": invocation.get("klt_version") or _remote(env)["klt_version"],
            "invocation": {k: invocation.get(k) for k in
                           ("klt_version", "exit_code", "started_utc", "finished_utc")},
            "envelope_status": env.get("status"),
            "corners": records,
            "summary": {row: summarise(records, row) for row in ROWS},
            "archived_uninitialized": archived_context(name),
        }
    widths = out["widths"]
    comparison, problems = compare_widths(widths)
    out["comparison"] = comparison
    out["problems"].extend(problems)
    return out


def compare_widths(widths: dict) -> tuple[dict | None, list[str]]:
    """Return qualified 8 um over 12 um ratios and any environment problems."""
    if not WIDTHS.keys() <= widths.keys():
        return None, []
    env12 = widths["w12"].get("environment") or {}
    env8 = widths["w8"].get("environment") or {}
    problems = []
    for field in ("engine", "engine_version", "models_lib_sha256"):
        val12, val8 = env12.get(field), env8.get(field)
        missing = [name for name, value in (("w12", val12), ("w8", val8))
                   if not isinstance(value, str) or not value.strip()]
        if missing:
            problems.append(f"kickback environment.{field} missing for {', '.join(missing)}")
            continue
        if field == "models_lib_sha256":
            invalid = [name for name, value in (("w12", val12), ("w8", val8))
                       if not re.fullmatch(r"[0-9a-fA-F]{64}", value)]
            if invalid:
                problems.append(f"kickback environment.{field} invalid for {', '.join(invalid)}")
                continue
            val12, val8 = val12.lower(), val8.lower()
        if val12 != val8:
            problems.append(f"kickback environment.{field} mismatch (w12={val12!r}, w8={val8!r})")
    if problems:
        return None, problems

    per_point = []
    for c12, c8 in zip(widths["w12"]["corners"], widths["w8"]["corners"]):
        point = {"point": c12["point"]}
        for row_id in ROWS:
            r12, r8 = c12["rows"][row_id], c8["rows"][row_id]
            v12 = r12["value"] if r12["qualified"] else None
            v8 = r8["value"] if r8["qualified"] else None
            point[row_id] = {"both_qualified": r12["qualified"] and r8["qualified"],
                             "w12": v12, "w8": v8,
                             "ratio": v8 / v12 if v8 is not None and v12 else None}
        per_point.append(point)
    maxima = {row: {name: widths[name]["summary"][row]["max"] for name in ("w12", "w8")}
              for row in ROWS}
    return {
        "widths": ["w12", "w8"],
        "per_point": per_point,
        "corners_both_qualified": {
            row: sum(p[row]["both_qualified"] for p in per_point) for row in ROWS},
        "qualified_max": maxima,
        "qualified_max_ratio": {
            row: m["w8"] / m["w12"] if m["w8"] is not None and m["w12"] else None
            for row, m in maxima.items()},
    }, []


# --------------------------------------------------------------------------- #
# markdown
# --------------------------------------------------------------------------- #


def _f(x, nd=4):
    return "-" if x is None else f"{x:.{nd}g}"


def _mv(x):
    return "-" if x is None else f"{x * 1e3:.4g}"


def _ns(x):
    return "-" if x is None else f"{x * 1e9:.4g}"


def _mark(ok) -> str:
    return {True: "ok", False: "FAIL", None: "n/a"}.get(ok, "-")


def render_markdown(res: dict) -> str:
    widths = res["widths"]
    comparison = res.get("comparison")
    full_grid = set(widths) == set(WIDTHS) and all(
        not summary["invalid"] for w in widths.values() for summary in w["summary"].values())
    o = [f"# Decision-qualified kickback on both input-pair widths (issue #{res['issue']})",
         "",
         "**Pre-adoption evidence for draft DR-0033 ([PR #490]"
         "(https://github.com/2AMLogic/sg13g2-comparator/pull/490)); no spec change, no "
         "ratification.** The Row 4a Target (<= 25 fC/side) and the Row 4b Target "
         "(<= 100 uV) are applied unchanged, and only at corners that qualify under the "
         "rules stated below. The 12 um pair is the committed `design/comparator.spice`; "
         "the 8 um arm applies exactly the archived issue #92 `XM1.w=8u XM2.w=8u` override "
         "to the inlined DUT of the same bench (the schematic file is untouched). "
         + ("Both grids ran in one campaign at the 20 uA bias and `dut_vcm`, with the same cards "
            "and engine." if comparison else "The bench uses the 20 uA bias and `dut_vcm`."),
         "",
         f"Campaign `{res['campaign']}`. Generated by `python3 sim/run_kickback_decision.py "
         "report`; do not edit.", "",
         "## What ran", "",
         "| arm | input pair (as simulated) | fleet job | state | klt | ngspice | models-lib sha256 | envelope status |",
         "|---|---|---|---|---|---|---|---|"]
    for name, w in widths.items():
        pair = (w.get("decision") or {}).get("input_pair") or {}
        o.append(f"| `{name}` | `{json.dumps(pair, sort_keys=True)}` | {w['remote'].get('job_id')} | "
                 f"{w['remote'].get('state')} | {w['klt_version']} | "
                 f"{w['environment'].get('engine_version')} | "
                 f"`{w['environment'].get('models_lib_sha256')}` | {w['envelope_status']} |")
    r = res["rules"]
    o += ["", ("The fleet job `state` and the envelope `status` reflect the envelope's own "
          "Target verdict (a corner over a limit is `fail`), not a runner failure: every "
          "corner of both arms reported a measurement." if full_grid else
           "Qualification and coverage below use the available measurements from each envelope."), "",
          "## Qualification rules (stated before grading)", "",
          "The two rows are qualified **independently** at each corner; a row's value is "
          "graded only where that row qualifies.", "",
          f"1. **Release** (both rows): |v(clti) - 1 V| <= {r['release']['ctl_tolerance_v']:g} V "
          f"at 1 ns and |v(clti)| <= {r['release']['ctl_tolerance_v']:g} V at 29, 30 and 55 ns "
          f"(the initialization drive falls at {r['release']['release_ns']:g} ns).",
          "2. **Validity** (both rows): the corner is on the 45-point grid, its measurement "
          "list is well-formed, and its supply and temperature probes match the corner.",
          f"3. **Row 4a** (driven branch A): its supply-normalized output is LOW at 29 ns "
          f"(<= {r['pre_strobe']['low_max']:g}), at or below half supply at the strobe, with a "
          f"rising 0.5 crossing in [{r['transition']['window_ns'][0]}, "
          f"{r['transition']['window_ns'][1]}] ns, and `dout_1k_end` >= {r['gates']['min']:g}. "
          "Graded: `qkick_p_fc`, `qkick_n_fc` (fC/side, 30 ... 45 ns relative to 29 ns), "
          f"worst side against <= {QKICK_TARGET_FC:g} fC.",
          f"4. **Row 4b** (floating branches B and C): the realized pin differentials at the "
          f"{r['stimulus']['at_ns']} ns strobe within +/- {r['stimulus']['tolerance_rel']:.0%} of "
          "the programmed 1 mV / 100 mV; both outputs LOW at 29 ns, at or below half supply "
          f"at the strobe, each with a rising 0.5 crossing in the window; "
          f"`dout_float_small_end` and `dout_float_big_end` >= {r['gates']['min']:g}. Graded: "
          f"`kick_sigdep_uv` (29 ns / 55 ns) against <= {RESIDUE_TARGET_UV:g} uV.", "",
          "A row is MET only when all 45 corners qualify and the worst graded value is within "
          "its Target; any unqualified corner makes it INCOMPLETE. Unqualified corners are "
          "listed with every failed condition and never graded. Convergence diagnostics are "
          "reported beside the verdict, never swallowed.", ""]
    if res["problems"]:
        o += ["## Problems", ""] + [f"- {p}" for p in res["problems"]] + [""]
    o += ["## Result", "",
          "| arm | row | qualified coverage | min | max (at) | Target | Stretch | verdict |",
          "|---|---|---|---|---|---|---|---|"]
    for name, w in widths.items():
        for row_id, s in w["summary"].items():
            o.append(f"| `{name}` | {s['title']} | {s['coverage']} | {_f(s['min'], 5)} | "
                     f"{_f(s['max'], 5)} ({s['max_at']}) | <= {s['target']:g} {s['unit']} | "
                     f"<= {s['stretch']:g} {s['unit']} | **{s['verdict']}** |")
    if comparison:
        o += ["", "Width comparison of the qualified maxima (8 um over 12 um):", "",
              "| row | 12 um max | 8 um max | ratio | corners with both qualified |", "|---|---|---|---|---|"]
        for row_id, s in widths["w12"]["summary"].items():
            mx = comparison["qualified_max"][row_id]
            o.append(f"| {s['title']} | {_f(mx['w12'], 5)} | {_f(mx['w8'], 5)} | "
                     f"{_f(comparison['qualified_max_ratio'][row_id], 4)} | "
                     f"{comparison['corners_both_qualified'][row_id]}/45 |")
    for name, w in widths.items():
        o += ["", f"## Arm `{name}`", ""]
        warned = [c for c in w["corners"] if c["convergence_warnings"]]
        if warned:
            all_qualified = all(row["qualified"] for c in warned for row in c["rows"].values())
            o += ["Convergence diagnostics (the DC homotopy fell back to a transient "
                  "operating point; reported beside the verdict, never swallowed) at "
                  f"{len(warned)} corner(s): " + ", ".join(f"`{c['point']}`" for c in warned)
                  + ". Qualification rests on the measured release, state, transitions and "
                  "gates" + (", which these corners all met." if all_qualified else "."), ""]
        unmeasured = [c["point"] for c in w["corners"] if c["measurement_errors"]]
        if unmeasured:
            o += ["Unmeasured cards at " + ", ".join(f"`{p}`" for p in unmeasured) + ".", ""]
        for row_id, s in w["summary"].items():
            if s["invalid"]:
                o += [f"### Unqualified corners, `{name}`, {s['title']}", "",
                      "| point | failed or missing condition |", "|---|---|"]
                for x in s["invalid"]:
                    o.append(f"| `{x['point']}` | {'; '.join(x['failed'])} |")
                o.append("")
    if WIDTHS.keys() <= widths.keys():
        o += ["", "## Per-corner Row 4a: driven-pin charge and decision evidence", "",
              "Charge in fC/side (30 ... 45 ns relative to 29 ns). `archived` is the "
              "uninitialized issue #62 / #92 grid of the same width (context only, never "
              "graded here). An unqualified corner shows its evidence but no graded charge.",
              "",
              "| point | 12 um p / n (fC) | 12 um out@29ns / t_half | 12 um archived Q | "
              "8 um p / n (fC) | 8 um out@29ns / t_half | 8 um archived Q |"
              + (" ratio 8/12 |" if comparison else ""),
              "|---|---|---|---|---|---|---|" + ("---|" if comparison else "")]
        for i, point in enumerate(widths["w12"]["corners"]):
            cells = [f"`{point['point']}`"]
            for name in ("w12", "w8"):
                c = widths[name]["corners"][i]
                e, q = c["row4a_evidence"], c["rows"]["row4a"]
                arch = ((widths[name]["archived_uninitialized"]["points"].get(c["point"]) or {})
                        .get("qkick_fc"))
                if q["qualified"]:
                    cells.append(f"{_f(e['qkick_p_fc'], 5)} / {_f(e['qkick_n_fc'], 5)}")
                else:
                    cells.append("UNQUALIFIED")
                cells.append(f"{_f(e.get('dan_29n'), 3)} / {_ns(e.get('a_t_half'))} ns")
                cells.append(_f(arch, 5))
            if comparison:
                cells.append(_f(comparison["per_point"][i]["row4a"]["ratio"], 4))
            o.append("| " + " | ".join(cells) + " |")
        o += ["", "## Per-corner Row 4b: floating-input stimulus, decision evidence and residue", "",
              "Stimulus is the realized pin differential at the 30 ns strobe. Residue in uV "
              "(29 ns / 55 ns) is shown only for qualified corners.",
              "",
              "| point | 12 um b / c stimulus (mV) | 12 um out@29ns b / c | 12 um t_half b / c | "
              "12 um residue (uV) | 8 um b / c stimulus (mV) | 8 um out@29ns b / c | "
              "8 um t_half b / c | 8 um residue (uV) |",
              "|---|---|---|---|---|---|---|---|---|"]
        for i, point in enumerate(widths["w12"]["corners"]):
            cells = [f"`{point['point']}`"]
            for name in ("w12", "w8"):
                c = widths[name]["corners"][i]
                e, q = c["row4b_evidence"], c["rows"]["row4b"]
                cells.append(f"{_mv(e.get('b_vd_strobe'))} / {_mv(e.get('c_vd_strobe'))}")
                cells.append(f"{_f(e.get('dbn_29n'), 3)} / {_f(e.get('dcn_29n'), 3)}")
                cells.append(f"{_ns(e.get('b_t_half'))} / {_ns(e.get('c_t_half'))}")
                cells.append(_f(q["value"], 5) if q["qualified"] else "UNQUALIFIED")
            o.append("| " + " | ".join(cells) + " |")
    o += ["", "## Model identity", ""]
    for name, w in widths.items():
        o.append(f"- `{name}`: engine {w['environment'].get('engine')} "
                 f"{w['environment'].get('engine_version')}, body sha256 "
                 f"`{w['input_sha256']['body']}`, request sha256 `{w['input_sha256']['request']}`, "
                 f"envelope sha256 `{w['input_sha256']['envelope']}`; fleet job "
                 f"`{w['remote'].get('job_id')}` ({w['remote'].get('instance_type')}, "
                 f"{w['remote'].get('lifecycle')}), submitted {w['invocation'].get('started_utc')}, "
                 f"collected {w['invocation'].get('finished_utc')}.")
    return "\n".join(o) + "\n"
