"""SF cold-corner kickback stimulus recheck (issue #578).

CHARACTERIZATION, NOT A VERDICT CHANGE. The #165 nominal-common-mode
envelope (``campaigns/20261011-165/vcm-nom``) passes its decision gates at
``mos_sf`` / 1.20 V / -40 C, yet its floating-input differentials read
0.552 mV and 55.2 mV at 29 ns against the programmed 1 mV and 100 mV, with a
``Dynamic gmin stepping failed`` diagnostic: the stimulus is not what the
bench programmed, so the recorded residue (6.6 uV) is not a valid Row 4b
number. This module re-measures exactly that point in a NEW series, never
merged into the #165 populations, in two single-corner ``klt sim`` arms:

``obs``   the #165 body byte-identical, plus observables: realized inputs
          before the strobe, output polarities at 29 ns, outputs over time
          and rising crossings after the strobe. Records what the unmodified
          deck does at this corner (the failure shape, with the engine log).
``init``  the #165 body plus ONE declared block: a bench-only initialization
          phase. During [0, 25 ns) voltage-controlled switches bridge the
          four floating input pins to their own ideal sources (the analytic
          DC values of the 1 GOhm / 1 pF network) and hold the three
          non-inverting latch outputs at the wrong-polarity LOW rail. The
          control falls at 25 ns and never returns, so the temporary drive is
          gone before the 29 ns baseline and throughout evaluation; the
          realized control voltage is re-read from the run, never assumed.
          No .options, .nodeset, .ic or analysis change; the DUT, the
          1 GOhm / 1 pF load and the analysis are the #165 ones.

QUALIFICATION (stated here, before grading). The same rules apply to both
arms; a point is QUALIFIED only when every one holds, and only a qualified
point's ``kick_sigdep_uv`` (the original #165 29 ns / 55 ns card) is graded
against the unchanged Row 4 Target (<= 100 uV):

1. RELEASE (``init`` only): |v(clti) - 1 V| <= 1 mV at 1 ns and |v(clti)| <=
   1 mV at 29, 30 and 55 ns -- the drive is proven engaged, then gone.
2. APPLIED STIMULUS: the realized branch-B and branch-C pin differentials at
   the 30 ns strobe are within +/- 2 % of the programmed 1 mV and 100 mV.
   Basis: the #415 clean controls delivered 99.93-99.96 % of the programmed
   differential through the same network; the #165 SF point delivered 55.2 %.
   The tolerance is 20x the clean-control deficit and far below the collapse.
3. PRE-STROBE STATE: all three supply-normalized outputs are LOW at 29 ns
   (<= 0.1, the complement of the 0.9 decision gate) -- the opposite state.
4. TRANSITIONS: each branch's normalized output has a rising 0.5 crossing in
   [30 ns, 55 ns], and its non-inverting output is at or below half supply
   at the strobe.
5. GATES: ``dout_1k_end``, ``dout_float_small_end``, ``dout_float_big_end``
   >= 0.9 at 55 ns.

A corner that errored, reports a measurement twice, sits at another PVT
point or common mode, or lacks a probe is unqualified and names that fact.
Convergence diagnostics (gmin stepping) are reported beside the verdict,
never swallowed; they do not by themselves decide qualification, which
rests on the measured stimulus, state, transitions and gates. An
unqualified point is never graded.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import build as build_mod
from . import grade as grade_mod
from . import kickback_cmband as kb

ISSUE = 578
CONDITION = kb.condition(kb.NOMINAL)
REFERENCE_SERIES = "20261011-165"
#: The one PVT point, as the request names it and as grade.py keys corners.
POINT = {"process": "mos_sf", "supply_v": 1.2, "temperature_c": -40}
KEY = ("sf", 1.2, -40.0)
POINT_LABEL = "mos_sf/1.200V/-40C"
ARMS = ("obs", "init")
CAPACITY_WAIT_S = 600

STROBE_NS = 30
BASELINE_NS = 29
END_NS = 55
WINDOW_S = (STROBE_NS / 1e9, END_NS / 1e9)
SAMPLE_NS = kb.PROBE_SAMPLE_NS
#: When the realized input pins are sampled: engaged (1 ns), just after the
#: release (26 ns) and at the 29 ns baseline.
PIN_NS = (1, 26, 29)
VD_TIMES = (("1n", 1), ("26n", 26), ("strobe", STROBE_NS))
#: branch -> (rising output, falling output, supply-normalized rising output)
BRANCHES = {"a": ("douta", "doutba", "dan"),
            "b": ("doutb", "doutbb", "dbn"),
            "c": ("doutc", "doutbc", "dcn")}
#: branch -> the bench's own differential expression (a difference of two
#: vectors needs ngspice's ``par()`` form inside a ``find``; the bare
#: ``v(x)-v(y)`` is read as one vector name and fails with ``no such vector``)
VD_EXPR = {"a": "par('v(apa)-v(ana)')", "b": "v(bd)", "c": "v(cd)"}
FLOAT_PINS = ("bpp", "bpn", "cpp", "cpn")
ONEK_PINS = ("apa", "ana")

#: The initialization phase (``init`` arm): the whole body diff against #165.
INIT_RELEASE_NS = 25.0
INIT_RAMP_PS = 100
#: ngspice's native switch model turns on above vt + vh and off below vt - vh
#: (0.6 V / 0.4 V). The off resistance loads a pin by 1.2 pA at 1.2 V, a
#: 1e-3 companion to the bench's own 1 GOhm.
INIT_SW_MODEL = "kb578init_sw"
INIT_SW_CARD = f".model {INIT_SW_MODEL} sw ron=200 roff=1e12 vt=0.5 vh=0.1"
INIT_CTL_CARD = f"vclti clti 0 pulse(1 0 {INIT_RELEASE_NS:g}n {INIT_RAMP_PS:g}p {INIT_RAMP_PS:g}p 1 2)"
INIT_SWITCHES = (("bpp", "bsp"), ("bpn", "bsn"), ("cpp", "csp"), ("cpn", "csn"),
                 ("douta", "0"), ("doutb", "0"), ("doutc", "0"))
INIT_CTL_TIMES = (("1n", 1), ("29n", BASELINE_NS), ("30n", STROBE_NS), ("55n", END_NS))

#: Qualification rules, stated before grading (module docstring).
STIMULUS_TOL_REL = 0.02
PROGRAMMED_DIFF_V = {"b": 1e-3, "c": 100e-3}
PRE_STROBE_LOW_MAX = 0.1
GATE_MIN = 0.9
GATES = kb.GATES
CTL_TOL_V = 1e-3
RESIDUE = kb.RESIDUE
RESIDUE_TARGET_UV = kb.RESIDUE_TARGET_UV
#: #165's own 29 ns / 55 ns differential samples and the cards compared with it.
SAMPLES = ("bd0", "bd1", "cd0", "cd1")
ORIGINAL_CARDS = (*SAMPLES, RESIDUE, "kick_cm_uv", "qkick_fc", "kick_1k_peak_mv", *GATES)
ENVIRONMENT = ("engine", "engine_version", "models_lib_sha256", "netlist_source", "netlist_sha256")
REMOTE = ("provider", "job_id", "instance_type", "lifecycle", "state")


def arm_tag(arm: str) -> str:
    return kb.probe_arm_tag(arm)


def body_name(arm: str) -> str:
    """The body file this arm's request references: the shared #165 body for
    ``obs`` (byte-identical), a per-arm body for the one arm that appends a
    declared block."""
    _check_arm(arm)
    return f"{arm_tag(arm)}.body.spice" if arm == "init" else kb.BODY_NAME


def _check_arm(arm: str) -> None:
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm!r}; known: {list(ARMS)}")


# --------------------------------------------------------------------------- #
# body + request
# --------------------------------------------------------------------------- #


def _find(name: str, expr: str, at_ns: int, unit: str) -> dict:
    return {"name": name, "spice": f".meas tran {name} find {expr} at={at_ns}n", "unit": unit}


def observables(arm: str) -> list[dict]:
    """Extra measurement cards: the realized input pins before the strobe,
    every branch's differential at 1 ns / 26 ns / 30 ns, outputs over time and
    at 29 ns, rising crossings after the strobe, and (``init``) the control."""
    _check_arm(arm)
    cards = []
    for pin in (*FLOAT_PINS, *ONEK_PINS):
        for t in PIN_NS:
            cards.append(_find(f"{pin}_{t}n", f"v({pin})", t, "V"))
    for br, (dp, dn, norm) in BRANCHES.items():
        for suffix, t in VD_TIMES:
            cards.append(_find(f"{br}_vd_{suffix}", VD_EXPR[br], t, "V"))
        for t in SAMPLE_NS:
            cards.append(_find(f"{br}_dp_{t}n", f"v({dp})", t, "V"))
            cards.append(_find(f"{br}_dn_{t}n", f"v({dn})", t, "V"))
        cards.append(_find(f"{br}_dp_{BASELINE_NS}n", f"v({dp})", BASELINE_NS, "V"))
        cards.append(_find(f"{br}_dn_{BASELINE_NS}n", f"v({dn})", BASELINE_NS, "V"))
        cards.append(_find(f"{norm}_{BASELINE_NS}n", f"v({norm})", BASELINE_NS, "V/V"))
        cards.append({"name": f"{br}_t_half", "unit": "s", "spice":
                      f".meas tran {br}_t_half when v({norm})=0.5 td={STROBE_NS}n rise=1"})
        cards.append({"name": f"{br}_t_pair", "unit": "s", "spice":
                      f".meas tran {br}_t_pair when v({dp})=v({dn}) td={STROBE_NS}n rise=1"})
    if arm == "init":
        for suffix, t in INIT_CTL_TIMES:
            cards.append(_find(f"init_ctl_{suffix}", "v(clti)", t, "V"))
    return cards


def init_supplement() -> str:
    """The exact text appended to the #165 body for the ``init`` arm. The
    block is the ONLY body change, so the diff against #165 is exactly this."""
    switches = "".join(f"Sinit_{pin} {pin} {other} clti 0 {INIT_SW_MODEL}\n"
                       for pin, other in INIT_SWITCHES)
    return (
        "\n"
        "* ---- issue #578 supplement (arm init): bench-only initialization phase ----\n"
        "* Appended verbatim after the issue #165 body; nothing else changed. At\n"
        "* SF / 1.20 V / -40 C the #165 body passes its gates on a collapsed stimulus\n"
        "* (55 % of the programmed differential at 29 ns, with `Dynamic gmin stepping\n"
        "* failed` logged), and the 1 GOhm / 1 pF network's ~1 us time constant keeps\n"
        "* whatever the DC solve left on the pins for the whole 60 ns run. This block\n"
        "* sets the intended state in the bench itself, then gets out of the way:\n"
        "*   [0, 25 ns)  each floating pin is bridged to its OWN ideal source\n"
        "*               (v(bsp)/v(bsn)/v(csp)/v(csn) = v(cm) +/- dv/2, the values the\n"
        "*               network would deliver at a converged DC solve), and\n"
        "*               douta/doutb/doutc are switched to the wrong-polarity LOW rail\n"
        "*               (0 V, the one supply-independent rail).\n"
        "*   25 ns       v(clti) falls 25.0 -> 25.1 ns (100 ps edge) and never returns\n"
        "*               (pulse width 1 s): released BEFORE the 29 ns baseline and\n"
        "*               throughout evaluation (30 ns strobe, 55 ns end). The realized\n"
        "*               control is re-read from the run (init_ctl_1n / _29n / _30n /\n"
        "*               _55n), never assumed.\n"
        "* Every drive is a voltage-controlled switch of ngspice's native model (on\n"
        "* above 0.6 V, off below 0.4 V). Off resistance 1 TOhm: 1.2 pA at 1.2 V,\n"
        "* 1e-3 of the bench's own 1 GOhm path. No .options, .nodeset, .ic or analysis\n"
        "* change; the DUT and the 1 GOhm / 1 pF load are untouched. No OUTPUT is\n"
        "* driven toward the expected answer: a 55 ns gate pass needs a real\n"
        "* post-strobe decision from the stated wrong-polarity start.\n"
        f"{INIT_CTL_CARD}\n"
        f"{switches}"
        f"{INIT_SW_CARD}\n"
    )


def expected_body(arm: str) -> str:
    _check_arm(arm)
    body = kb.compose_body(CONDITION)
    return body + init_supplement() if arm == "init" else body


def request(arm: str) -> dict:
    """The #165 request of the nominal condition restricted to the one SF
    point, with the arm's cards. Always batch, with an in-request capacity
    wait so a burst waits instead of failing."""
    _check_arm(arm)
    req = kb.compose_request(CONDITION, body_name(arm))
    req["corners"] = {
        "process": [POINT["process"]],
        "supply_v": {key: [POINT["supply_v"]] for key in req["corners"]["supply_v"]},
        "temperature_c": [POINT["temperature_c"]],
    }
    req["measurements"] = list(req["measurements"]) + observables(arm)
    req["batch"] = {"capacity_wait_s": CAPACITY_WAIT_S}
    if arm == "init":
        body_note = (f"Body file `{body_name(arm)}` is the issue #165 body plus exactly the "
                     "declared `init` block (a bench-only initialization phase released before "
                     "the 29 ns baseline; see sim/kltsim/kickback_init_probe.py).")
    else:
        body_note = "Same body as the issue #165 campaign of this condition (byte-identical)."
    req["_comment"] = [
        f"sg13g2-comparator -- SUPPLEMENTARY probe request (issue #{ISSUE}), condition "
        f"`{CONDITION.name}`, arm `{arm}`: the nominal kickback stimulus rechecked at "
        f"{POINT_LABEL}.",
        "GENERATED by `python3 sim/run_kickback_cm_band.py sf-build`; the committed copy is "
        "byte-for-byte what was submitted.",
        body_note,
        "Restricted to the one PVT point; separately labelled, never merged into the #165 "
        "populations. Observables: realized inputs before the strobe, output polarities at "
        "29 ns, rising crossings after the strobe.",
    ]
    req["_condition"] = {**kb.condition_metadata(CONDITION), "issue": ISSUE, "probe_arm": arm,
                         "reference_series": REFERENCE_SERIES, "point": dict(POINT)}
    if arm == "init":
        req["_condition"].update(body_supplement="init", release_ns=INIT_RELEASE_NS)
    return req


def input_bytes(arm: str) -> dict[str, bytes]:
    """File name -> exact bytes of the body and the request for an arm."""
    return {
        body_name(arm): expected_body(arm).encode("utf-8"),
        f"{arm_tag(arm)}.request.json":
            (json.dumps(request(arm), indent=2) + "\n").encode("utf-8"),
    }


def reference_body_path() -> Path:
    return kb.SERIES_DIR / REFERENCE_SERIES / CONDITION.name / kb.BODY_NAME


def check_reference_body(files: dict[str, bytes], arm: str) -> None:
    """The ``obs`` arm must carry the #165 body byte for byte."""
    if arm == "obs" and files[kb.BODY_NAME] != reference_body_path().read_bytes():
        raise kb.KickbackCmBandError(
            f"the obs body differs from the #165 body {reference_body_path()}; refusing")


# --------------------------------------------------------------------------- #
# qualification
# --------------------------------------------------------------------------- #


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
    if ctl is None or abs(ctl - 1.0) > CTL_TOL_V:
        bad.append(f"init_ctl_1n is {ctl!r} V at 1 ns (expected 1 V +/- {CTL_TOL_V:g}): "
                   "the initialization drive is not proven engaged")
    for suffix in ("29n", "30n", "55n"):
        v = values.get(f"init_ctl_{suffix}")
        if v is None or abs(v) > CTL_TOL_V:
            bad.append(f"init_ctl_{suffix} is {v!r} V (expected 0 V +/- {CTL_TOL_V:g}): "
                       "the initialization drive is not proven released before the baseline")
    if bad:
        return False, "; ".join(bad)
    return True, (f"v(clti) = {ctl} V at 1 ns, released (|v| <= {CTL_TOL_V:g} V) at 29, 30 "
                  "and 55 ns")


def stimulus_window(branch: str) -> tuple[float, float]:
    p = PROGRAMMED_DIFF_V[branch]
    return p * (1 - STIMULUS_TOL_REL), p * (1 + STIMULUS_TOL_REL)


def _rule_stimulus(values: dict) -> tuple[bool, str]:
    bad, ok = [], []
    for br, programmed in PROGRAMMED_DIFF_V.items():
        name = f"{br}_vd_strobe"
        v = values.get(name)
        low, high = stimulus_window(br)
        if v is None:
            bad.append(f"{name} unmeasured: the realized branch-{br} differential at the "
                       f"{STROBE_NS} ns strobe has no value")
        elif not low <= v <= high:
            bad.append(f"the realized branch-{br} differential at the {STROBE_NS} ns strobe is "
                       f"{_mV(v)}, outside the programmed {_mV(programmed)} +/- "
                       f"{STIMULUS_TOL_REL:.0%} ({_mV(low)} .. {_mV(high)})")
        else:
            ok.append(f"{br} {_mV(v)}")
    if bad:
        return False, "; ".join(bad)
    return True, (f"{', '.join(ok)} at {STROBE_NS} ns, inside the programmed "
                  f"{_mV(PROGRAMMED_DIFF_V['b'])} / {_mV(PROGRAMMED_DIFF_V['c'])} +/- "
                  f"{STIMULUS_TOL_REL:.0%}")


def _rule_pre_strobe(values: dict) -> tuple[bool, str]:
    bad, ok = [], []
    for br, (_, _, norm) in BRANCHES.items():
        name = f"{norm}_{BASELINE_NS}n"
        v = values.get(name)
        if v is None:
            bad.append(f"{name} unmeasured: the branch-{br} output at {BASELINE_NS} ns has no value")
        elif v > PRE_STROBE_LOW_MAX:
            bad.append(f"the branch-{br} output at {BASELINE_NS} ns is {v:.4g} (normalized, "
                       f"{name}), above the LOW ceiling {PRE_STROBE_LOW_MAX:g}: not the "
                       "opposite polarity")
        else:
            ok.append(f"{br} {v:.3g}")
    if bad:
        return False, "; ".join(bad)
    return True, (f"all three outputs LOW at {BASELINE_NS} ns (a/b/c = {', '.join(ok)}, "
                  f"ceiling {PRE_STROBE_LOW_MAX:g})")


def _rule_transitions(values: dict) -> tuple[bool, str]:
    bad, ok = [], []
    vdd = values.get("vdd_meas")
    if vdd is None or vdd <= 0:
        bad.append("vdd_meas unmeasured: no supply to judge the 30 ns output samples against")
    for br, (dp, _, norm) in BRANCHES.items():
        at_strobe = values.get(f"{br}_dp_{STROBE_NS}n")
        if at_strobe is None:
            bad.append(f"{br}_dp_{STROBE_NS}n unmeasured: the branch-{br} output at the "
                       "strobe has no value")
        elif vdd is not None and at_strobe > vdd / 2:
            bad.append(f"{br}_dp_{STROBE_NS}n: the branch-{br} output is already above half "
                       "supply at the strobe")
        t = values.get(f"{br}_t_half")
        if t is None:
            bad.append(f"{br}_t_half missing: no rising crossing of {norm} through 0.5 after "
                       f"the {STROBE_NS} ns strobe")
        elif not WINDOW_S[0] <= t <= WINDOW_S[1]:
            bad.append(f"{br}_t_half = {t * 1e9:.4g} ns is outside the {STROBE_NS}-{END_NS} ns "
                       "window")
        else:
            ok.append(f"{br} {t * 1e9:.4g} ns")
    if bad:
        return False, "; ".join(bad)
    return True, (f"rising 0.5 crossings of the normalized outputs at {', '.join(ok)}, each "
                  f"from at or below half supply at the strobe")


def _rule_gates(values: dict) -> tuple[bool, str]:
    bad, ok = [], []
    for name in GATES:
        v = values.get(name)
        if v is None:
            bad.append(f"{name} unmeasured: the {END_NS} ns gate has no value")
        elif v < GATE_MIN:
            bad.append(f"{name} = {v:.4g} at {END_NS} ns is below {GATE_MIN:g}")
        else:
            ok.append(f"{name} {v:.4g}")
    if bad:
        return False, "; ".join(bad)
    return True, f"{'; '.join(ok)} at {END_NS} ns, all >= {GATE_MIN:g}"


_RULES = (("stimulus", _rule_stimulus), ("pre_strobe", _rule_pre_strobe),
          ("transitions", _rule_transitions), ("gates", _rule_gates))


#: klt 0.10's post-grading record of the DC operating point being recovered
#: through a stepping method. It narrates the same ngspice log lines as
#: ``nonconvergence`` and is likewise reported, never a verdict.
HOMOTOPY_RECOVERY_CODE = "dc_homotopy_recovery"
_HOMOTOPY_CODES = ("nonconvergence", HOMOTOPY_RECOVERY_CODE)

#: Corner diagnostics that are reported beside the verdict rather than
#: deciding it: the DC-homotopy narration and a card that produced no value
#: (``measurement``; the rule that consumes the card names the missing
#: observation). Anything else is a validity failure.
_REPORTED_CODES = ("nonconvergence", "measurement", HOMOTOPY_RECOVERY_CODE)


def _validity_failures(corner: dict, index: dict | None, bad: str | None,
                       diagnostics: list[dict]) -> list[str]:
    """Why this corner cannot be trusted as the #578 point at all. The
    envelope's own corner status is reported verbatim and never decides this
    alone: under klt 0.9 a gmin-stepping warning that is not "recovered"
    (because some other card produced no value) leaves the corner `error`
    while every observation the rules consume is present and finite."""
    failed = []
    if bad:
        failed.append(f"measurement list: {bad}")
    for d in diagnostics:
        if d.get("code") not in _REPORTED_CODES:
            failed.append(f"diagnostic {d.get('code')}: {d.get('message')}")
    if grade_mod._corner_key(corner) != KEY:
        failed.append(f"corner {corner.get('corner_id')!r} is not the issue #{ISSUE} point "
                      f"{POINT_LABEL}")
    problem = grade_mod._corner_problems({**corner, "status": "pass"}, kb.BENCH_NAME, [])
    if problem:
        failed.append(problem)  # the errored status is already named above
    vcm = (index or {}).get(kb.VCM_PROBE.name)
    if index is not None:
        if vcm is None or vcm.get("value") is None or _finite(vcm["value"]) is None:
            failed.append("common-mode probe vcm_meas missing")
        elif abs(_finite(vcm["value"]) - CONDITION.vcm_v()) > kb.VCM_TOL_V:
            failed.append(f"vcm_meas={vcm['value']} V is not the condition's "
                          f"{CONDITION.vcm_v()} V")
        for name in kb.required_measurements():
            if _finite((index.get(name) or {}).get("value")) is None:
                failed.append(f"{name} missing or not finite")
    return failed


def evaluate_corner(corner: dict, arm: str) -> dict:
    """Apply the issue #578 qualification rules to one corner's measurements
    (module docstring); grade the residue only for a qualified point."""
    _check_arm(arm)
    index, bad = grade_mod.measurement_index(corner)
    values = {} if index is None else {n: _finite(m.get("value")) for n, m in index.items()}
    diagnostics = [d for d in corner.get("diagnostics") or [] if isinstance(d, dict)]
    failed = _validity_failures(corner, index, bad, diagnostics)
    rules = []
    if arm == "init":
        ok, detail = _rule_release(values)
        rules.append({"name": "release", "ok": ok, "detail": detail})
        if not ok:
            failed.append(f"release: {detail}")
    else:
        rules.append({"name": "release", "ok": None,
                      "detail": "not applicable: the unmodified #165 deck has no "
                                "initialization phase"})
    for name, rule in _RULES:
        ok, detail = rule(values)
        rules.append({"name": name, "ok": ok, "detail": detail})
        if not ok:
            failed.append(f"{name}: {detail}")
    convergence = [f"{d.get('code')}: {d.get('message')}" for d in diagnostics
                   if d.get("code") in _HOMOTOPY_CODES]
    meas_errors = [str(d.get("message")) for d in diagnostics if d.get("code") == "measurement"]
    residue = values.get(RESIDUE)
    qualified = not failed
    verdict = (None if not qualified else
               "MET" if residue <= RESIDUE_TARGET_UV else "NOT MET")
    return {
        "arm": arm, "corner_id": corner.get("corner_id"), "corner_status": corner.get("status"),
        "runtime_s": corner.get("runtime_s"),
        "values": {n: values.get(n) for n in [m["name"] for m in request(arm)["measurements"]]},
        "rules": rules, "failed": failed, "qualified": qualified,
        "qualified_with_warnings": qualified and bool(convergence),
        "residue_uv": residue, "residue_target_uv": RESIDUE_TARGET_UV,
        "residue_verdict": verdict,
        "diagnostics": diagnostics, "convergence_warnings": convergence,
        "measurement_errors": meas_errors,
    }


def stimulus_29ns(values: dict) -> dict:
    """The 29 ns differential samples against the same tolerance (context for
    a corner without the 30 ns cards, e.g. #165's own)."""
    out = {"tolerance_rel": STIMULUS_TOL_REL}
    within = []
    for br, name in (("b", "bd0"), ("c", "cd0")):
        v = _finite(values.get(name))
        low, high = stimulus_window(br)
        out[name] = v
        out[f"{name}_over_programmed"] = None if v is None else v / PROGRAMMED_DIFF_V[br]
        within.append(v is not None and low <= v <= high)
    out["within_tolerance"] = all(within)
    return out


# --------------------------------------------------------------------------- #
# comparison (offline, deterministic)
# --------------------------------------------------------------------------- #


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rel(path: Path) -> str:
    """Repo-relative form of a path (absolute when outside the repo)."""
    try:
        return str(Path(path).resolve().relative_to(build_mod.REPO_ROOT))
    except ValueError:
        return str(path)


def _environment(env: dict) -> dict:
    return {k: (env.get("environment") or {}).get(k) for k in ENVIRONMENT}


def _remote(env: dict) -> dict:
    r = (env.get("environment") or {}).get("remote") or {}
    out = {k: r.get(k) for k in REMOTE}
    out["klt_version"] = (env.get("provenance") or {}).get("klt_version")
    return out


def reference_summary(corner: dict, env: dict, envelope_path: Path) -> dict:
    index, _ = grade_mod.measurement_index(corner)
    index = index or {}
    values = {n: (index.get(n) or {}).get("value") for n in ORIGINAL_CARDS}
    return {
        "envelope": _rel(envelope_path), "corner_id": corner.get("corner_id"),
        "corner_status": corner.get("status"), "values": values,
        "stimulus_29ns": stimulus_29ns(values),
        "diagnostics": [d for d in corner.get("diagnostics") or [] if isinstance(d, dict)],
        "environment": {**_environment(env), **_remote(env)},
    }


def compare(series: Path, reference_dir: Path | None = None) -> dict:
    """Offline comparison of every committed arm envelope against the #165
    nominal envelope at the same PVT key. A listed arm without an envelope is
    a problem; the committed ``comparison.json`` is this function's output."""
    reference_dir = Path(reference_dir) if reference_dir else (
        kb.SERIES_DIR / REFERENCE_SERIES / CONDITION.name)
    out: dict = {"issue": ISSUE, "series": series.name, "condition": CONDITION.name,
                 "point": POINT_LABEL, "arms": {}, "problems": [],
                 "rules": {
                     "stimulus_tolerance_rel": STIMULUS_TOL_REL,
                     "stimulus_windows_v": {br: list(stimulus_window(br))
                                            for br in PROGRAMMED_DIFF_V},
                     "pre_strobe_low_max": PRE_STROBE_LOW_MAX,
                     "transition_window_ns": [STROBE_NS, END_NS],
                     "gate_min": GATE_MIN, "release_tolerance_v": CTL_TOL_V,
                     "residue_target_uv": RESIDUE_TARGET_UV,
                     "release_ns": INIT_RELEASE_NS,
                 }}
    ref_env_path = reference_dir / f"{kb.TAG}.envelope.json"
    ref_env = _load(ref_env_path)
    ref_corners, ref_notes = kb.load_points(ref_env)
    out["problems"] += [f"#165 reference: {n}" for n in ref_notes]
    refc = ref_corners.get(KEY)
    if refc is None:
        out["problems"].append(f"{POINT_LABEL} not in the #165 reference envelope")
        ref_m = {}
    else:
        out["reference_165"] = reference_summary(refc, ref_env, ref_env_path)
        ref_m = {m["name"]: m for m in refc.get("measurements") or []}
    for arm in ARMS:
        tag = arm_tag(arm)
        cdir = series / CONDITION.name
        env_path = cdir / f"{tag}.envelope.json"
        if not env_path.is_file():
            out["problems"].append(f"missing envelope {CONDITION.name}/{tag}")
            continue
        env = _load(env_path)
        corners, notes = kb.load_points(env)
        out["problems"] += [f"{CONDITION.name}/{tag}: {n}" for n in notes]
        c = corners.get(KEY)
        if c is None:
            out["problems"].append(f"{POINT_LABEL} not in the envelope {CONDITION.name}/{tag}")
            continue
        ev = evaluate_corner(c, arm)
        index, _ = grade_mod.measurement_index(c)
        index = index or {}
        differs = [n for n in ref_m if (index.get(n) or {}).get("value") != ref_m[n].get("value")
                   and (index.get(n) or {}).get("value") is not None]
        unmeasured = [n for n in ref_m if (index.get(n) or {}).get("value") is None]
        request_path = cdir / f"{tag}.request.json"
        inv_path = cdir / f"{tag}.invocation.json"
        invocation = _load(inv_path) if inv_path.is_file() else {}
        body_path = cdir / body_name(arm)
        out["arms"][arm] = {
            "body": body_name(arm), "envelope_status": env.get("status"),
            "corner_status": c.get("status"),
            "body_sha256": _sha(body_path) if body_path.is_file() else None,
            "request_sha256": _sha(request_path) if request_path.is_file() else None,
            "envelope_sha256": _sha(env_path),
            "remote": _remote(env), "environment": _environment(env),
            "klt_version": invocation.get("klt_version") or (env.get("provenance") or {}).get("klt_version"),
            "invocation": {k: invocation.get(k) for k in
                           ("klt_version", "env", "exit_code", "started_utc", "finished_utc")},
            "request_sha256_matches": (invocation.get("request_sha256") == _sha(request_path)
                                       if request_path.is_file() and invocation else None),
            "equals_165_on_original_cards": bool(ref_m) and not differs and not unmeasured,
            "differs_from_165": differs, "unmeasured_on_original_cards": unmeasured,
            # observations, then the judgement under them
            "values": ev["values"], "diagnostics": ev["diagnostics"],
            "convergence_warnings": ev["convergence_warnings"],
            "measurement_errors": ev["measurement_errors"],
            "qualification": {k: v for k, v in ev.items()
                              if k not in ("values", "diagnostics", "convergence_warnings",
                                           "measurement_errors")},
        }
    qualified = [arm for arm in ARMS
                 if arm in out["arms"] and out["arms"][arm]["qualification"]["qualified"]]
    out["summary"] = {
        "qualified_arms": qualified,
        "graded": {arm: out["arms"][arm]["qualification"]["residue_verdict"] for arm in qualified},
        "unqualified_arms": {arm: out["arms"][arm]["qualification"]["failed"] for arm in out["arms"]
                             if arm not in qualified},
        "residue_target_uv": RESIDUE_TARGET_UV,
    }
    return out


# --------------------------------------------------------------------------- #
# markdown
# --------------------------------------------------------------------------- #


def _f(x, nd=4):
    return "-" if x is None else f"{x:.{nd}g}"


def _mv(x):
    return "-" if x is None else f"{x * 1e3:.4g}"


def _ns(x):
    return "-" if x is None else f"{x * 1e9:.4g}"


def render_markdown(res: dict) -> str:
    o = [f"# Nominal kickback stimulus rechecked at SF / -40 C / 1.20 V (issue #{res['issue']})",
         "",
         "Supplementary characterization of one #165 point; reported beside, never merged "
         "into, the `20261011-165` populations. No spec verdict, no sigma and no DR-0004 "
         "row pass is claimed here: the 100 uV residue Target is applied unchanged, and "
         "only to a point that qualifies under the rules stated below.", "",
         f"Series `{res['series']}`, condition `{res['condition']}`, point `{res['point']}`, "
         "input common mode 0.60 V. Generated by `python3 sim/run_kickback_cm_band.py "
         "sf-compare`; do not edit.", ""]
    r = res["rules"]
    o += ["## Qualification rules (stated before grading)", "",
          "1. **Release** (`init` only): |v(clti) - 1 V| <= "
          f"{r['release_tolerance_v']:g} V at 1 ns and |v(clti)| <= {r['release_tolerance_v']:g} V "
          "at 29, 30 and 55 ns.",
          f"2. **Applied stimulus**: the branch-B / branch-C pin differentials at the 30 ns "
          f"strobe within +/- {r['stimulus_tolerance_rel']:.0%} of the programmed 1 mV / 100 mV "
          f"({_mv(r['stimulus_windows_v']['b'][0])} .. {_mv(r['stimulus_windows_v']['b'][1])} / "
          f"{_mv(r['stimulus_windows_v']['c'][0])} .. {_mv(r['stimulus_windows_v']['c'][1])}). "
          "Basis: the #415 clean controls delivered 99.93-99.96 % of the programmed "
          "differential through the same 1 GOhm / 1 pF network; the #165 SF point delivered "
          "55.2 %.",
          f"3. **Pre-strobe state**: all three supply-normalized outputs LOW at 29 ns "
          f"(<= {r['pre_strobe_low_max']:g}).",
          f"4. **Transitions**: a rising 0.5 crossing of each normalized output in "
          f"[{r['transition_window_ns'][0]}, {r['transition_window_ns'][1]}] ns from at or "
          "below half supply at the strobe.",
          f"5. **Gates**: `dout_1k_end`, `dout_float_small_end`, `dout_float_big_end` >= "
          f"{r['gate_min']:g} at 55 ns.", "",
          "Only a qualified point's `kick_sigdep_uv` (the original #165 29 ns / 55 ns card) "
          "is graded against the Target; an unqualified point is never graded and names "
          "every failed or missing condition. Convergence diagnostics are reported beside "
          "the verdict and never swallowed.", ""]
    if res["problems"]:
        o += ["## Problems", ""] + [f"- {p}" for p in res["problems"]] + [""]
    o += ["## Arms", "", "| arm | body vs #165 | fleet job | state | envelope status | klt | "
          "ngspice | equals #165 on original cards |", "|---|---|---|---|---|---|---|---|"]
    notes = {"obs": "byte-identical", "init": "+ the `init` block (below)"}
    for arm, a in res["arms"].items():
        o.append(f"| `{arm}` | {notes[arm]} | {a['remote'].get('job_id')} | "
                 f"{a['remote'].get('state')} | {a['envelope_status']} | {a['klt_version']} | "
                 f"{a['environment'].get('engine_version')} | "
                 f"{a['equals_165_on_original_cards']} |")
    o += ["", "## Result", "",
          "| arm | release | stimulus | pre-strobe | transitions | gates | qualified | "
          "`kick_sigdep_uv` | Target <= 100 uV |", "|---|---|---|---|---|---|---|---|---|"]
    marks = {True: "ok", False: "FAIL", None: "n/a"}
    for arm, a in res["arms"].items():
        q = a["qualification"]
        rules = {x["name"]: x for x in q["rules"]}
        verdict = q["residue_verdict"] if q["qualified"] else "not graded"
        o.append(f"| `{arm}` | " + " | ".join(marks[rules[n]["ok"]] for n in
                                             ("release", "stimulus", "pre_strobe", "transitions",
                                              "gates"))
                 + f" | {'yes' if q['qualified'] else 'UNQUALIFIED'} | {_f(q['residue_uv'], 6)} | "
                 f"{verdict} |")
    if "obs" in res["arms"]:
        o += ["", "`n/a`: arm `obs` runs the unmodified #165 deck, so the release rule is "
              "not applicable to it.", ""]
    for arm, a in res["arms"].items():
        q = a["qualification"]
        if not q["qualified"]:
            o += ["", f"Failed or missing conditions, arm `{arm}`:", ""] + \
                 [f"- {x}" for x in q["failed"]]
        if a["convergence_warnings"]:
            note = ("present on a qualified point; the measured stimulus, state, transitions "
                    "and gates decide qualification" if q["qualified"]
                    else "reported beside the verdict")
            o += ["", f"Convergence diagnostics, arm `{arm}` ({note}):", ""] + \
                 [f"- {w}" for w in a["convergence_warnings"]]
        if a["measurement_errors"]:
            o += ["", f"Unmeasured cards, arm `{arm}`:", ""] + \
                 [f"- {w}" for w in a["measurement_errors"]]
    for arm, a in res["arms"].items():
        v = a["values"]
        o += ["", f"## Observations, arm `{arm}`", "",
              "Realized input pins before the strobe (V) and the branch differentials:", "",
              "| t | bpp | bpn | cpp | cpn | apa | ana | b vd | c vd | a vd |", "|---|---|---|---|---|---|---|---|---|---|"]
        for label, t in (("1 ns", "1n"), ("26 ns", "26n")):
            o.append(f"| {label} | " + " | ".join(_f(v.get(f"{pin}_{t}")) for pin in
                                                 (*FLOAT_PINS, *ONEK_PINS))
                     + f" | {_mv(v.get(f'b_vd_{t}'))} | {_mv(v.get(f'c_vd_{t}'))} | "
                       f"{_mv(v.get(f'a_vd_{t}'))} |")
        o.append("| 29 ns | " + " | ".join(_f(v.get(f"{pin}_29n")) for pin in (*FLOAT_PINS, *ONEK_PINS))
                 + f" | {_mv(v.get('bd0'))} | {_mv(v.get('cd0'))} | - |")
        o.append("| 30 ns (strobe) | - | - | - | - | - | - | "
                 f"{_mv(v.get('b_vd_strobe'))} | {_mv(v.get('c_vd_strobe'))} | "
                 f"{_mv(v.get('a_vd_strobe'))} |")
        # the network's own time constant: a pin relaxing toward its source at
        # tau = 1 GOhm x 1 pF = 1 ms moves (v_source - v_pin) x 28 ns / 1 ms here
        drift = []
        for pin in FLOAT_PINS:
            a, b = v.get(f"{pin}_1n"), v.get(f"{pin}_29n")
            drift.append("-" if a is None or b is None else f"{(b - a) * 1e6:+.1f}")
        o.append("| drift 1 -> 29 ns (uV) | " + " | ".join(drift) + " | - | - | - |")
        if arm == "init":
            o += ["", "Initialization control v(clti) (V): "
                  + ", ".join(f"{suffix} {_f(v.get(f'init_ctl_{suffix}'))}" for suffix, _ in INIT_CTL_TIMES)
                  + f"; released at {r['release_ns']:g} ns (the drive falls 25.0 -> 25.1 ns).", ""]
        o += ["Output polarity at 29 ns, before the strobe:", "",
              "| branch | rising output (V) | falling output (V) | normalized rising output |",
              "|---|---|---|---|"]
        for br, (_, _, norm) in BRANCHES.items():
            o.append(f"| {br} | {_f(v.get(f'{br}_dp_29n'))} | {_f(v.get(f'{br}_dn_29n'))} | "
                     f"{_f(v.get(f'{norm}_29n'))} |")
        o += ["", "Rising transitions after the strobe:", "",
              "| branch | t_half (normalized output through 0.5) | t_pair (outputs cross) | "
              "rising output at 30 ns (V) |", "|---|---|---|---|"]
        for br in BRANCHES:
            o.append(f"| {br} | {_ns(v.get(f'{br}_t_half'))} ns | {_ns(v.get(f'{br}_t_pair'))} ns | "
                     f"{_f(v.get(f'{br}_dp_30n'))} |")
        o += ["", "Rising outputs over time (V):", "",
              "| t (ns) | a | b | c |", "|---|---|---|---|"]
        o.append("| 29 | " + " | ".join(_f(v.get(f"{br}_dp_29n")) for br in BRANCHES) + " |")
        for t in SAMPLE_NS:
            o.append(f"| {t} | " + " | ".join(_f(v.get(f"{br}_dp_{t}n")) for br in BRANCHES) + " |")
    o += ["", "## 29 ns / 55 ns differential samples and residue", "",
          "| source | bd0 (29 ns) | bd1 (55 ns) | cd0 (29 ns) | cd1 (55 ns) | kick_sigdep_uv | "
          "dout_1k_end | dout_float_small_end | dout_float_big_end |", "|---|---|---|---|---|---|---|---|---|"]
    ref = res.get("reference_165")
    if ref:
        rv = ref["values"]
        o.append("| #165 `20261011-165` | " + " | ".join(_mv(rv.get(n)) for n in SAMPLES)
                 + f" | {_f(rv.get(RESIDUE), 6)} | " + " | ".join(_f(rv.get(g)) for g in GATES) + " |")
    for arm, a in res["arms"].items():
        v = a["values"]
        o.append(f"| arm `{arm}` | " + " | ".join(_mv(v.get(n)) for n in SAMPLES)
                 + f" | {_f(v.get(RESIDUE), 6)} | " + " | ".join(_f(v.get(g)) for g in GATES) + " |")
    if ref:
        s = ref["stimulus_29ns"]
        o += ["", "## Comparison with the historical #165 nominal result", "",
              f"#165 corner `{ref['corner_id']}` (envelope status `{ref['corner_status']}`, "
              f"job `{ref['environment'].get('job_id')}`, klt {ref['environment'].get('klt_version')}, "
              f"ngspice {ref['environment'].get('engine_version')}, models-lib sha256 "
              f"`{ref['environment'].get('models_lib_sha256')}`): its 29 ns differentials read "
              f"{_mv(s['bd0'])} mV / {_mv(s['cd0'])} mV = "
              f"{_f(s['bd0_over_programmed'], 3)} / {_f(s['cd0_over_programmed'], 3)} of the "
              "programmed 1 mV / 100 mV, "
              f"{'inside' if s['within_tolerance'] else 'outside'} the +/- "
              f"{r['stimulus_tolerance_rel']:.0%} stimulus tolerance; its "
              f"`kick_sigdep_uv` = {_f(ref['values'].get(RESIDUE), 6)} passed the 100 uV Target "
              "because the #165 validity rules check the gates, not the stimulus.", "",
              "#165 diagnostics at this corner: "
              + ("; ".join(f"{d.get('code')} ({d.get('severity')}): {d.get('message')}"
                           for d in ref["diagnostics"]) or "none"), ""]
        for arm, a in res["arms"].items():
            if a["equals_165_on_original_cards"]:
                o.append(f"- arm `{arm}` equals #165 on every original card at this point "
                         "(in-series reproduction).")
            else:
                o.append(f"- arm `{arm}` differs from #165 on: "
                         f"{', '.join(a['differs_from_165']) or '-'}.")
        o.append("")
    o += ["## Model identity", ""]
    if ref:
        o.append(f"- #165: `{ref['envelope']}`")
    for arm, a in res["arms"].items():
        o.append(f"- arm `{arm}`: engine {a['environment'].get('engine')} "
                 f"{a['environment'].get('engine_version')}, models-lib sha256 "
                 f"`{a['environment'].get('models_lib_sha256')}`, body sha256 "
                 f"`{a['body_sha256']}`, request sha256 `{a['request_sha256']}`, envelope "
                 f"sha256 `{a['envelope_sha256']}`.")
    return "\n".join(o) + "\n"
