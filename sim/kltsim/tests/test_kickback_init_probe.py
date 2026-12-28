"""SF cold-corner kickback stimulus recheck (issue #578). Stdlib only; no PDK,
no ngspice, writes nothing outside a temporary directory.

Uses the committed issue #165 nominal envelope/body as a read-only fixture
and perturbs deep copies of it.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kltsim import cli as kcli, kickback_cmband as kb, kickback_init_probe as kip

SIM = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SIM))
import run_kickback_cm_band as rkb  # noqa: E402

REF_DIR = kb.SERIES_DIR / "20261011-165" / "vcm-nom"
REF_ENV = json.loads((REF_DIR / "kickback.envelope.json").read_text(encoding="utf-8"))
REF_BODY = (REF_DIR / kb.BODY_NAME).read_text(encoding="utf-8")
NOM = kb.condition("vcm-nom")
POINT = ("mos_sf", 1.2, -40.0)
VDD = 1.2
T_HALF = 30.9e-9
PINS = {"bpp": 0.6005, "bpn": 0.5995, "cpp": 0.65, "cpn": 0.55, "apa": 0.6005, "ana": 0.5995}
VD = {"a": 1e-3, "b": 1e-3, "c": 100e-3}


def ref_corner():
    """The committed #165 corner at the #578 point, deep-copied."""
    return copy.deepcopy(next(c for c in REF_ENV["corners"] if c["corner_id"] == "mos_sf/1.200V/-40C"))


def qualified_values(arm):
    """Every measurement of ``arm``'s request at the values of a clean,
    qualified point: full programmed stimulus, LOW before the strobe, rising
    at the strobe, gates 1, a passing residue."""
    values = {}
    for m in kip.request(arm)["measurements"]:
        n = m["name"]
        if n == "vdd_meas":
            values[n] = VDD
        elif n == "temp_meas":
            values[n] = -40.0
        elif n == "vcm_meas":
            values[n] = 0.6
        elif n.endswith("_t_half") or n.endswith("_t_pair"):
            values[n] = T_HALF
        elif n.startswith("init_ctl_"):
            values[n] = 1.0 if n == "init_ctl_1n" else 0.0
        elif re.fullmatch(r"[abc]_(dp|dn)_\d+n", n):
            # dp (the non-inverting output) rises at the strobe; 29 ns is before it
            # dp (the non-inverting output) is still LOW at the 30 ns strobe and HIGH after
            values[n] = VDD if (n.split("_")[1] == "dp" and int(n.split("_")[2][:-1]) > 30) else 0.0
        elif n in ("dan_29n", "dbn_29n", "dcn_29n"):
            values[n] = 0.0
        elif re.fullmatch(r"[abc]_vd_(1n|26n|strobe)", n) or n in ("bd0", "bd1", "cd0", "cd1"):
            values[n] = VD[n[0]]
        elif n == "kick_sigdep_uv":
            values[n] = 9.5
        elif re.fullmatch(r"(bpp|bpn|cpp|cpn|apa|ana)_\d+n", n):
            values[n] = PINS[n.split("_")[0]]
        elif n in ("dout_1k_end", "dout_float_small_end", "dout_float_big_end"):
            values[n] = 1.0
        else:
            values[n] = 0.0
    return values


def corner(arm, overrides=None, **corner_kw):
    """A synthetic corner of ``arm`` at the #578 point with every measurement
    of the request present once; ``overrides`` replace values (None makes a
    card unmeasured). ``warn`` adds the #165 gmin-stepping diagnostic."""
    warn = corner_kw.pop("warn", False)
    base = qualified_values(arm)
    ms = []
    for m in kip.request(arm)["measurements"]:
        v = base[m["name"]]
        status = "pass"
        if overrides and m["name"] in overrides:
            v = overrides[m["name"]]
            status = "error" if v is None else "pass"
        ms.append({"name": m["name"], "value": v, "unit": m["unit"], "status": status,
                   "margin": None})
    c = {"corner_id": "mos_sf/1.200V/-40C", "process": "mos_sf", "supply_v": {"vsup": 1.2},
         "temperature_c": -40, "status": "pass", "runtime_s": 6.4, "measurements": ms,
         "diagnostics": [], "artifacts": {"log": None, "raw": None, "waveform": None,
                                          "deck": None}, "monte_carlo": None}
    if warn:
        c["diagnostics"].append({"severity": "warning", "code": "nonconvergence",
                                 "message": "Warning: Dynamic gmin stepping failed"})
    c.update(corner_kw)
    return c


def envelope(arm, c, status="pass"):
    return {"schema_version": 1, "netlist": kip.body_name(arm), "status": status,
            "corner_count": 1, "passed": 1 if status == "pass" else 0,
            "failed": 0, "errored": 0,
            "environment": {"engine": "ngspice", "engine_version": "47",
                            "models_lib_sha256": "ab" * 32, "netlist_source": "schematic",
                            "remote": {"provider": "aws-batch-fleet", "job_id": "klt-sim-test",
                                       "lifecycle": "spot", "state": "failed",
                                       "instance_type": "m7i.4xlarge"}},
            "provenance": {"klt_version": "0.9.2"}, "corners": [c]}


def both_envelopes(obs=None, init=None):
    return {"obs": envelope("obs", obs if obs is not None else corner("obs")),
            "init": envelope("init", init if init is not None else corner("init"))}


def write_series(root: Path, envs: dict):
    """Materialize series ``s`` under ``root``: bodies, requests, and for each
    ``arm -> envelope`` (None: not run) the envelope and its invocation."""
    out = root / "s"
    for arm, env in envs.items():
        for name, data in kip.input_bytes(arm).items():
            (out / NOM.name).mkdir(parents=True, exist_ok=True)
            (out / NOM.name / name).write_bytes(data)
        if env is None:
            continue
        tag = kip.arm_tag(arm)
        (out / NOM.name / f"{tag}.envelope.json").write_text(json.dumps(env), encoding="utf-8")
        (out / NOM.name / f"{tag}.invocation.json").write_text(json.dumps(
            {"klt_version": "0.9.2", "env": {"KLT_SIM_BACKEND": "batch"},
             "request_sha256": kb._sha(out / NOM.name / f"{tag}.request.json"),
             "exit_code": 3, "started_utc": "x", "finished_utc": "y"}), encoding="utf-8")
    return out


def quiet():
    return contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO())


class Requests(unittest.TestCase):
    def test_request_is_the_165_request_at_the_sf_point(self):
        base = kb.compose_request(NOM)
        for arm in kip.ARMS:
            req = kip.request(arm)
            self.assertEqual(req["backend"], "batch")
            self.assertEqual(req["batch"], {"capacity_wait_s": 600})
            self.assertEqual(req["corners"], {"process": ["mos_sf"], "supply_v": {"vsup": [1.2]},
                                              "temperature_c": [-40]})
            for key in ("analysis", "models", "options", "engine", "netlist_source"):
                self.assertEqual(req[key], base[key], key)
            # the original cards come first, in the reference's own order
            self.assertEqual(req["measurements"][:len(base["measurements"])],
                             base["measurements"])
            self.assertEqual(req["_condition"]["issue"], 578)
            self.assertEqual(req["_condition"]["probe_arm"], arm)
            self.assertEqual(req["_condition"]["vcm_v"], 0.6)
            self.assertEqual(req["_condition"]["reference_series"], "20261011-165")
            self.assertEqual(req["_condition"]["point"],
                             {"process": "mos_sf", "supply_v": 1.2, "temperature_c": -40.0})
            self.assertNotIn("monte_carlo", req)
            names = [m["name"] for m in req["measurements"]]
            self.assertEqual(len(names), len(set(names)), "duplicate measurement names")
            self.assertTrue(any("578" in line for line in req["_comment"]))

    def test_arm_bodies(self):
        self.assertEqual(kip.body_name("obs"), kb.BODY_NAME)
        self.assertEqual(kip.body_name("init"), "kickback-init.body.spice")
        self.assertEqual(kip.request("obs")["netlist"], kb.BODY_NAME)
        self.assertEqual(kip.request("init")["netlist"], "kickback-init.body.spice")
        self.assertEqual(kip.arm_tag("obs"), "kickback-obs")
        self.assertEqual(kip.arm_tag("init"), "kickback-init")
        with self.assertRaises(ValueError):
            kip.request("repro")

    def test_obs_body_is_byte_identical_to_the_165_body(self):
        files = kip.input_bytes("obs")
        self.assertEqual(files[kb.BODY_NAME], REF_BODY.encode("utf-8"))
        kip.check_reference_body(files, "obs")  # does not raise

    def test_check_reference_body_refuses_a_changed_obs_body(self):
        files = dict(kip.input_bytes("obs"))
        files[kb.BODY_NAME] = files[kb.BODY_NAME] + b"* tampered\n"
        with self.assertRaises(kb.KickbackCmBandError):
            kip.check_reference_body(files, "obs")

    def test_submitted_body_hashes_are_pinned(self):
        # The submitted deck bytes (manifest + campaign summary). Editing even a
        # comment in init_supplement() changes the init hash, and the byte-identity
        # test below moves with it, so pin the submitted values here.
        import hashlib
        sha = lambda arm: hashlib.sha256(  # noqa: E731
            kip.expected_body(arm).encode("utf-8")).hexdigest()
        self.assertTrue(sha("init").startswith("670ed3368e3ad69e"))
        self.assertTrue(sha("obs").startswith("5d7c8b20db96fb84"))

    def test_init_body_is_the_165_body_plus_exactly_the_init_block(self):
        block = kip.init_supplement()
        self.assertEqual(kip.expected_body("init"), REF_BODY + block)
        self.assertEqual(kip.expected_body("obs"), REF_BODY)
        self.assertTrue(block.startswith("\n* ---- issue #578 supplement (arm init)"))
        self.assertEqual(kip.input_bytes("init")[kip.body_name("init")],
                         (REF_BODY + block).encode("utf-8"))
        dut = lambda text: text.split("* ==== BEGIN DUT")[1].split("* ==== END DUT")[0]  # noqa: E731
        self.assertEqual(dut(kip.expected_body("init")), dut(REF_BODY))
        # no solver hint, no analysis change: the only non-comment lines are
        # the control source, seven switches and the switch model
        active = [ln for ln in block.splitlines()
                  if ln.strip() and not ln.lstrip().startswith("*")]
        self.assertEqual(len(active), 9, active)
        self.assertEqual(active[0], "vclti clti 0 pulse(1 0 25n 100p 100p 1 2)")
        switches = active[1:-1]
        self.assertEqual([ln.split()[1:3] for ln in switches],
                         [["bpp", "bsp"], ["bpn", "bsn"], ["cpp", "csp"], ["cpn", "csn"],
                          ["douta", "0"], ["doutb", "0"], ["doutc", "0"]])
        for ln in switches:
            self.assertRegex(ln, r"^Sinit_\w+ \S+ \S+ clti 0 kb578init_sw$")
        self.assertEqual(active[-1], ".model kb578init_sw sw ron=200 roff=1e12 vt=0.5 vh=0.1")
        for forbidden in (".options", ".nodeset", ".ic ", ".tran", ".param", "uic"):
            self.assertNotIn(forbidden, "\n".join(active))

    def test_observables(self):
        obs = {m["name"]: m for m in kip.request("obs")["measurements"]}
        init = {m["name"]: m for m in kip.request("init")["measurements"]}
        for pin in PINS:
            for t in (1, 26, 29):
                self.assertEqual(obs[f"{pin}_{t}n"]["spice"],
                                 f".meas tran {pin}_{t}n find v({pin}) at={t}n")
                self.assertEqual(obs[f"{pin}_{t}n"]["unit"], "V")
        for br in ("a", "b", "c"):
            dp, dn, norm = kip.BRANCHES[br]
            for suffix, t in (("1n", 1), ("26n", 26), ("strobe", 30)):
                self.assertEqual(obs[f"{br}_vd_{suffix}"]["spice"],
                                 f".meas tran {br}_vd_{suffix} find {kip.VD_EXPR[br]} at={t}n")
            self.assertEqual(obs[f"{br}_vd_strobe"]["unit"], "V")
            for t in kip.SAMPLE_NS:
                self.assertEqual(obs[f"{br}_dp_{t}n"]["spice"], f".meas tran {br}_dp_{t}n find v({dp}) at={t}n")
                self.assertEqual(obs[f"{br}_dn_{t}n"]["spice"], f".meas tran {br}_dn_{t}n find v({dn}) at={t}n")
            self.assertEqual(obs[f"{br}_dp_29n"]["spice"], f".meas tran {br}_dp_29n find v({dp}) at=29n")
            self.assertEqual(obs[f"{br}_dn_29n"]["spice"], f".meas tran {br}_dn_29n find v({dn}) at=29n")
            self.assertEqual(obs[f"{norm}_29n"]["spice"], f".meas tran {norm}_29n find v({norm}) at=29n")
            self.assertEqual(obs[f"{norm}_29n"]["unit"], "V/V")
            # rising transitions only, searched from the strobe on
            for card in (f"{br}_t_half", f"{br}_t_pair"):
                self.assertIn(" td=30n rise=1", obs[card]["spice"])
                self.assertNotIn("cross", obs[card]["spice"])
                self.assertEqual(obs[card]["unit"], "s")
        self.assertEqual(kip.VD_EXPR, {"a": "par('v(apa)-v(ana)')", "b": "v(bd)", "c": "v(cd)"})
        # a bare difference of two vectors is read as one vector name by ngspice
        self.assertEqual(obs["a_vd_strobe"]["spice"],
                         ".meas tran a_vd_strobe find par('v(apa)-v(ana)') at=30n")
        self.assertEqual(obs["b_vd_strobe"]["spice"], ".meas tran b_vd_strobe find v(bd) at=30n")
        self.assertEqual(obs["b_t_half"]["spice"], ".meas tran b_t_half when v(dbn)=0.5 td=30n rise=1")
        self.assertEqual(obs["b_t_pair"]["spice"],
                         ".meas tran b_t_pair when v(doutb)=v(doutbb) td=30n rise=1")
        self.assertEqual(obs["a_t_half"]["spice"], ".meas tran a_t_half when v(dan)=0.5 td=30n rise=1")
        # the release is re-read from the run, init arm only
        self.assertFalse([n for n in obs if n.startswith("init_ctl_")])
        self.assertEqual([n for n in init if n.startswith("init_ctl_")],
                         ["init_ctl_1n", "init_ctl_29n", "init_ctl_30n", "init_ctl_55n"])
        self.assertEqual(init["init_ctl_29n"]["spice"], ".meas tran init_ctl_29n find v(clti) at=29n")
        self.assertEqual(kip.request("init")["_condition"]["body_supplement"], "init")
        self.assertEqual(kip.request("init")["_condition"]["release_ns"], 25.0)
        self.assertNotIn("body_supplement", kip.request("obs")["_condition"])

    def test_input_bytes_are_deterministic_and_json_round_trips(self):
        for arm in kip.ARMS:
            a, b = kip.input_bytes(arm), kip.input_bytes(arm)
            self.assertEqual(a, b)
            req_name = f"{kip.arm_tag(arm)}.request.json"
            self.assertEqual(set(a), {kip.body_name(arm), req_name})
            self.assertEqual(json.loads(a[req_name]), kip.request(arm))
            self.assertTrue(a[req_name].endswith(b"\n"))


class Qualification(unittest.TestCase):
    def q(self, arm, overrides=None, **corner_kw):
        return kip.evaluate_corner(corner(arm, overrides, **corner_kw), arm)

    def test_qualified_point_mets_the_target(self):
        for arm in kip.ARMS:
            r = self.q(arm)
            self.assertTrue(r["qualified"], r["failed"])
            self.assertEqual(r["failed"], [])
            self.assertEqual(r["residue_verdict"], "MET")
            self.assertEqual(r["residue_uv"], 9.5)
            self.assertEqual(r["residue_target_uv"], 100.0)
            self.assertEqual([x["name"] for x in r["rules"]],
                             ["release", "stimulus", "pre_strobe", "transitions", "gates"])
            self.assertEqual(r["rules"][0]["ok"], True if arm == "init" else None)
            self.assertFalse(r["qualified_with_warnings"])

    def test_qualified_point_above_the_target_is_not_met_not_unqualified(self):
        r = self.q("init", {"kick_sigdep_uv": 120.0})
        self.assertTrue(r["qualified"], r["failed"])
        self.assertEqual(r["residue_verdict"], "NOT MET")

    def test_unqualified_point_is_never_graded(self):
        r = self.q("init", {"kick_sigdep_uv": 120.0, "dbn_29n": 1.0})
        self.assertFalse(r["qualified"])
        self.assertIsNone(r["residue_verdict"])

    def test_collapsed_stimulus_is_the_165_failure_shape(self):
        # the committed #165 values: 0.552 mV / 55.2 mV instead of 1 mV / 100 mV
        r = self.q("obs", {"b_vd_strobe": 0.000552087, "c_vd_strobe": 0.0552081})
        self.assertFalse(r["qualified"])
        self.assertIsNone(r["residue_verdict"])
        self.assertEqual(len(r["failed"]), 1)
        self.assertIn("stimulus", r["failed"][0])
        self.assertIn("0.5521 mV", r["failed"][0])
        self.assertIn("55.21 mV", r["failed"][0])
        self.assertIn("2%", r["failed"][0])

    def test_stimulus_tolerance_is_two_percent_each_branch(self):
        for ok in (0.98e-3, 1.02e-3):
            self.assertEqual(self.q("obs", {"b_vd_strobe": ok})["residue_verdict"], "MET")
        for bad in (0.9799e-3, 1.0201e-3):
            self.assertIsNone(self.q("obs", {"b_vd_strobe": bad})["residue_verdict"])
        for ok in (0.098, 0.102):
            self.assertEqual(self.q("obs", {"c_vd_strobe": ok})["residue_verdict"], "MET")
        for bad in (0.09799, 0.10201):
            self.assertIsNone(self.q("obs", {"c_vd_strobe": bad})["residue_verdict"])

    def test_unmeasured_stimulus_is_named(self):
        r = self.q("init", {"c_vd_strobe": None})
        self.assertFalse(r["qualified"])
        self.assertTrue(any("c_vd_strobe" in f and "unmeasured" in f for f in r["failed"]))

    def test_output_already_high_before_the_strobe(self):
        r = self.q("init", {"doutb_29n": VDD, "dbn_29n": 1.0, "doutbb_29n": 0.0})
        self.assertFalse(r["qualified"])
        self.assertEqual(len(r["failed"]), 1)
        self.assertIn("pre_strobe", r["failed"][0])
        self.assertIn("branch-b", r["failed"][0])

    def test_output_already_high_at_the_strobe(self):
        r = self.q("obs", {"c_dp_30n": VDD})
        self.assertFalse(r["qualified"])
        self.assertTrue(any("transitions" in f and "already above half supply" in f
                            for f in r["failed"]))

    def test_missing_rising_crossing(self):
        # what ngspice leaves when a `rise=1` card finds no crossing: no value
        r = self.q("obs", {"b_t_half": None})
        self.assertFalse(r["qualified"])
        self.assertEqual(len(r["failed"]), 1)
        self.assertIn("transitions", r["failed"][0])
        self.assertIn("b_t_half", r["failed"][0])
        self.assertIn("missing", r["failed"][0])

    def test_crossing_outside_the_window(self):
        for t in (29.9e-9, 55.1e-9, 58e-9):
            r = self.q("obs", {"c_t_half": t})
            self.assertFalse(r["qualified"])
            self.assertTrue(any("c_t_half" in f and "outside" in f for f in r["failed"]), r["failed"])
        for t in (30.0e-9, 55.0e-9):
            self.assertEqual(self.q("obs", {"c_t_half": t})["residue_verdict"], "MET")

    def test_gate_below_minimum(self):
        r = self.q("init", {"dout_float_big_end": 0.89})
        self.assertFalse(r["qualified"])
        self.assertEqual(len(r["failed"]), 1)
        self.assertIn("gates", r["failed"][0])
        self.assertIn("dout_float_big_end", r["failed"][0])
        r = self.q("init", {"dout_1k_end": None})
        self.assertTrue(any("gates" in f and "dout_1k_end" in f and "unmeasured" in f
                            for f in r["failed"]))
        self.assertEqual(self.q("init", {"dout_float_small_end": 0.9})["residue_verdict"], "MET")

    def test_release_is_proven_from_the_run(self):
        for name, value in (("init_ctl_29n", 1.0), ("init_ctl_30n", 0.5),
                            ("init_ctl_55n", 0.01), ("init_ctl_1n", 0.0),
                            ("init_ctl_1n", None)):
            r = self.q("init", {name: value})
            self.assertFalse(r["qualified"], name)
            self.assertTrue(any(f.startswith("release") and name in f for f in r["failed"]),
                            (name, r["failed"]))
        self.assertEqual(self.q("init", {"init_ctl_29n": 5e-4})["residue_verdict"], "MET")
        # the release rule does not exist for the unmodified deck
        r = self.q("obs")
        self.assertIsNone(r["rules"][0]["ok"])
        self.assertIn("not applicable", r["rules"][0]["detail"])

    def test_convergence_warning_is_reported_not_hidden(self):
        r = self.q("init", warn=True)
        self.assertTrue(r["qualified"], r["failed"])
        self.assertEqual(r["residue_verdict"], "MET")
        self.assertEqual([d["code"] for d in r["diagnostics"]], ["nonconvergence"])
        self.assertEqual(r["convergence_warnings"],
                         ["nonconvergence: Warning: Dynamic gmin stepping failed"])
        self.assertTrue(r["qualified_with_warnings"])
        r = self.q("obs", {"b_vd_strobe": 0.0005}, warn=True)
        self.assertFalse(r["qualified"])
        self.assertEqual(len(r["convergence_warnings"]), 1)

    def test_klt_0_10_homotopy_recovery_is_narration(self):
        # klt 0.10 grades the corner, then adds an info record naming the
        # stepping method that found the DC operating point; like the
        # nonconvergence warning it is reported and never decides.
        c = corner("init")
        c["diagnostics"].append({
            "severity": "info", "code": "dc_homotopy_recovery",
            "recovered_via": "source_stepping",
            "message": "DC operating point recovered via source stepping after "
                       "dynamic gmin stepping failed"})
        r = kip.evaluate_corner(c, "init")
        self.assertTrue(r["qualified"], r["failed"])
        self.assertEqual(r["residue_verdict"], "MET")
        self.assertEqual(r["convergence_warnings"],
                         ["dc_homotopy_recovery: " + c["diagnostics"][0]["message"]])
        self.assertEqual(r["measurement_errors"], [])
        self.assertTrue(r["qualified_with_warnings"])

    def test_corner_status_error_alone_does_not_decide(self):
        # klt 0.9 leaves a corner `error` when the gmin-stepping diagnostic is
        # not "recovered" (some other card produced no value); with every
        # observation the rules consume present, the measured evidence decides
        c = corner("init", warn=True, status="error", engine_exit_code=0)
        r = kip.evaluate_corner(c, "init")
        self.assertEqual(r["corner_status"], "error")
        self.assertTrue(r["qualified"], r["failed"])
        self.assertTrue(r["qualified_with_warnings"])
        # any other error diagnostic is a validity failure naming its code
        c = corner("init")
        c["diagnostics"].append({"severity": "error", "code": "batch_job_failed",
                                 "message": "job died"})
        r = kip.evaluate_corner(c, "init")
        self.assertFalse(r["qualified"])
        self.assertEqual(r["failed"], ["diagnostic batch_job_failed: job died"])

    def test_dead_corner_is_unqualified_and_names_every_missing_value(self):
        # an aborted or unrun unit: no value at all; nothing is selected,
        # everything the rules need is named
        ms = [{"name": m["name"], "value": None, "unit": m["unit"], "status": "error",
               "margin": None} for m in kip.request("init")["measurements"]]
        c = {"corner_id": "mos_sf/1.200V/-40C", "process": "mos_sf",
             "supply_v": {"vsup": 1.2}, "temperature_c": -40, "status": "error",
             "measurements": ms, "diagnostics": [
                 {"severity": "error", "code": "nonconvergence",
                  "message": "Warning: Dynamic gmin stepping failed"},
                 {"severity": "error", "code": "measurement",
                  "message": "measurement 'b_t_half' produced no value -- ngspice reported: out of interval"}],
             "artifacts": {}, "monte_carlo": None}
        r = kip.evaluate_corner(c, "init")
        self.assertFalse(r["qualified"])
        self.assertIsNone(r["residue_verdict"])
        self.assertEqual(r["corner_status"], "error")
        self.assertTrue(any("supply probe vdd_meas missing" in f for f in r["failed"]), r["failed"])
        self.assertTrue(any("bd0 missing or not finite" in f for f in r["failed"]))
        self.assertTrue(any("release:" in f and "init_ctl_1n" in f for f in r["failed"]))
        self.assertTrue(any("b_t_half" in f and "missing" in f for f in r["failed"]))
        self.assertEqual(len(r["convergence_warnings"]), 1)
        self.assertEqual(len(r["measurement_errors"]), 1)

    def test_unmeasured_card_is_reported_with_the_rule_that_needs_it(self):
        # the realistic klt 0.9 shape: a `rise=1` card with no crossing is a
        # `measurement` diagnostic plus a valueless card; the corner is `error`
        c = corner("obs", {"c_t_half": None, "c_t_pair": None}, status="error")
        c["diagnostics"] = [
            {"severity": "error", "code": "nonconvergence",
             "message": "Warning: Dynamic gmin stepping failed"},
            {"severity": "error", "code": "measurement",
             "message": "measurement 'c_t_half' produced no value -- ngspice reported: out of interval"}]
        r = kip.evaluate_corner(c, "obs")
        self.assertFalse(r["qualified"])
        self.assertEqual(len(r["failed"]), 1)
        self.assertIn("c_t_half", r["failed"][0])
        self.assertEqual(len(r["convergence_warnings"]), 1)
        self.assertEqual(r["measurement_errors"], [
            "measurement 'c_t_half' produced no value -- ngspice reported: out of interval"])

    def test_wrong_point_or_common_mode_is_a_validity_failure(self):
        r = kip.evaluate_corner(corner("init", supply_v={"vsup": 1.08}), "init")
        self.assertFalse(r["qualified"])
        self.assertTrue(any("supply probe" in f for f in r["failed"]), r["failed"])
        r = self.q("init", {"vcm_meas": 0.55})
        self.assertFalse(r["qualified"])
        self.assertTrue(any("vcm_meas" in f for f in r["failed"]))
        r = kip.evaluate_corner(corner("init", corner_id="mos_tt/1.200V/-40C", process="mos_tt"),
                                "init")
        self.assertFalse(r["qualified"])
        self.assertTrue(any("not the issue #578 point" in f for f in r["failed"]), r["failed"])

    def test_duplicate_measurement_is_ambiguity_not_a_selection(self):
        c = corner("init")
        c["measurements"].append(dict(c["measurements"][0]))
        r = kip.evaluate_corner(c, "init")
        self.assertFalse(r["qualified"])
        self.assertTrue(any("duplicate" in f or "more than once" in f for f in r["failed"]),
                        r["failed"])

    def test_165_corner_under_the_578_rules(self):
        # the committed corner has no pre-strobe polarity or crossing cards, so
        # it can never qualify here; its 29 ns differential is the collapsed one
        r = kip.evaluate_corner(ref_corner(), "obs")
        self.assertFalse(r["qualified"])
        self.assertTrue(any("stimulus" in f for f in r["failed"]))
        self.assertTrue(any("pre_strobe" in f and "unmeasured" in f for f in r["failed"]))
        self.assertTrue(any("transitions" in f for f in r["failed"]))
        self.assertEqual(r["values"]["kick_sigdep_uv"], 6.60563)
        self.assertEqual(len(r["convergence_warnings"]), 1)


class Compare(unittest.TestCase):
    def test_compare_reads_both_arms_and_the_165_corner(self):
        obs = corner("obs", {"b_vd_strobe": 0.000552087, "c_vd_strobe": 0.0552081})
        # the obs arm reproduces #165 on the original cards
        ref_values = {m["name"]: m["value"] for m in ref_corner()["measurements"]}
        for m in obs["measurements"]:
            if m["name"] in ref_values:
                m["value"] = ref_values[m["name"]]
        with tempfile.TemporaryDirectory() as d:
            series = write_series(Path(d), both_envelopes(obs=obs))
            res = kip.compare(series, reference_dir=REF_DIR)
            self.assertEqual(res["problems"], [])
            self.assertEqual(res["issue"], 578)
            self.assertEqual(res["series"], "s")
            self.assertEqual(res["point"], "mos_sf/1.200V/-40C")
            ref = res["reference_165"]
            self.assertEqual(ref["corner_id"], "mos_sf/1.200V/-40C")
            self.assertEqual(ref["corner_status"], "pass")
            self.assertEqual(ref["values"]["bd0"], 0.000552087)
            self.assertEqual(ref["values"]["kick_sigdep_uv"], 6.60563)
            self.assertEqual(ref["values"]["dout_float_big_end"], 1.0)
            self.assertFalse(ref["stimulus_29ns"]["within_tolerance"])
            self.assertAlmostEqual(ref["stimulus_29ns"]["bd0_over_programmed"], 0.552087)
            self.assertAlmostEqual(ref["stimulus_29ns"]["cd0_over_programmed"], 0.552081)
            self.assertEqual([d_["code"] for d_ in ref["diagnostics"]], ["nonconvergence"])
            self.assertEqual(ref["environment"]["models_lib_sha256"],
                             REF_ENV["environment"]["models_lib_sha256"])
            self.assertEqual(ref["environment"]["job_id"], "klt-sim-a40b80ecb926")
            self.assertEqual(ref["environment"]["engine_version"], "46")
            self.assertEqual(ref["environment"]["klt_version"],
                             REF_ENV["provenance"]["klt_version"])
            arms = res["arms"]
            self.assertEqual(list(arms), ["obs", "init"])
            self.assertTrue(arms["obs"]["equals_165_on_original_cards"])
            self.assertEqual(arms["obs"]["differs_from_165"], [])
            self.assertFalse(arms["obs"]["qualification"]["qualified"])
            self.assertIsNone(arms["obs"]["qualification"]["residue_verdict"])
            self.assertFalse(arms["init"]["equals_165_on_original_cards"])
            self.assertIn("bd0", arms["init"]["differs_from_165"])
            self.assertTrue(arms["init"]["qualification"]["qualified"])
            self.assertEqual(arms["init"]["qualification"]["residue_verdict"], "MET")
            for arm in kip.ARMS:
                a = arms[arm]
                self.assertEqual(a["corner_status"], "pass")
                self.assertEqual(a["remote"]["job_id"], "klt-sim-test")
                self.assertEqual(a["klt_version"], "0.9.2")
                self.assertEqual(a["environment"]["engine_version"], "47")
                self.assertEqual(a["request_sha256"], kb._sha(
                    series / NOM.name / f"{kip.arm_tag(arm)}.request.json"))
                self.assertTrue(a["request_sha256_matches"])
                self.assertEqual(a["envelope_sha256"], kb._sha(
                    series / NOM.name / f"{kip.arm_tag(arm)}.envelope.json"))
                for name in ("bd0", "bd1", "cd0", "cd1", "kick_sigdep_uv", "a_dp_55n",
                             "dout_1k_end", "b_vd_strobe", "bpp_29n"):
                    self.assertIn(name, a["values"])
            self.assertIn("init_ctl_29n", arms["init"]["values"])
            self.assertNotIn("init_ctl_29n", arms["obs"]["values"])
            self.assertEqual(res["summary"]["qualified_arms"], ["init"])

    def test_missing_envelope_is_a_problem(self):
        with tempfile.TemporaryDirectory() as d:
            series = write_series(Path(d), {"obs": envelope("obs", corner("obs")), "init": None})
            res = kip.compare(series, reference_dir=REF_DIR)
            self.assertEqual(res["problems"], ["missing envelope vcm-nom/kickback-init"])
            self.assertNotIn("init", res["arms"])
            self.assertEqual(res["summary"]["qualified_arms"], ["obs"])
            self.assertEqual(res["summary"]["unqualified_arms"], {})

    def test_wrong_corner_is_a_problem(self):
        c = corner("init", corner_id="mos_tt/1.200V/-40C", process="mos_tt")
        with tempfile.TemporaryDirectory() as d:
            series = write_series(Path(d), both_envelopes(init=c))
            res = kip.compare(series, reference_dir=REF_DIR)
            self.assertEqual(res["problems"], ["mos_sf/1.200V/-40C not in the envelope vcm-nom/kickback-init"])
            self.assertNotIn("init", res["arms"])

    def test_duplicate_corner_is_a_problem(self):
        env = envelope("init", corner("init"))
        env["corners"].append(corner("init"))
        with tempfile.TemporaryDirectory() as d:
            series = write_series(Path(d), {"obs": envelope("obs", corner("obs")), "init": env})
            res = kip.compare(series, reference_dir=REF_DIR)
        self.assertEqual(len(res["problems"]), 2)
        self.assertIn("duplicate", res["problems"][0])
        self.assertIn("not in the envelope", res["problems"][1])

    def test_markdown_names_every_arm_and_the_165_row(self):
        collapsed = corner("obs", {"b_vd_strobe": 0.000552087, "c_vd_strobe": 0.0552081}, warn=True)
        with tempfile.TemporaryDirectory() as d:
            series = write_series(Path(d), both_envelopes(obs=collapsed))
            res = kip.compare(series, reference_dir=REF_DIR)
        md = kip.render_markdown(res)
        for needle in ("issue #578", "mos_sf/1.200V/-40C", "arm `obs`", "arm `init`", "#165",
                       "6.60563", "0.5521 mV", "55.21 mV", "9.5", "MET", "kick_sigdep_uv",
                       "klt-sim-test", "+/- 2%", "25 ns", "UNQUALIFIED", "not applicable",
                       "not graded", "Dynamic gmin stepping failed", "differs from #165 on"):
            self.assertIn(needle, md)
        self.assertLess(md.index("| `obs` | n/a | FAIL |"), md.index("## Observations, arm `obs`"))
        # raw pre-strobe outputs and the 30 ns sample are read from the branch cards
        self.assertIn("| a | 0 | 0 | 0 |", md)  # init arm: LOW before the strobe
        self.assertIn("| c | 30.9 ns | 30.9 ns | 0 |", md)
        self.assertIn("| drift 1 -> 29 ns (uV) | +0.0 | +0.0 | +0.0 | +0.0 | - | - | - |", md)
        # the #165 envelope is cited repo-relatively
        self.assertIn("- #165: `sim/comparator-kickback-cm-band/campaigns/20261011-165/vcm-nom/"
                      "kickback.envelope.json`", md)
        res["problems"] = ["missing envelope vcm-nom/kickback-init"]
        self.assertIn("missing envelope vcm-nom/kickback-init", kip.render_markdown(res))


class Runner(unittest.TestCase):
    def args(self, **kw):
        base = dict(series="20261130-578-sfcold", root=None, arm=None, klt="klt",
                    retry_refused=0, retry_wait=120, capacity_wait_s=600, skip_existing=False,
                    report_dir=None, check=False, force=False)
        base.update(kw)
        return mock.Mock(**base)

    def test_sf_build_writes_both_arms_and_refuses_a_change(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with quiet()[0], quiet()[1]:
                self.assertEqual(rkb.cmd_sf_build(self.args(root=root)), 0)
            out = root / "20261130-578-sfcold" / "vcm-nom"
            self.assertEqual(sorted(p.name for p in out.iterdir()),
                             ["kickback-init.body.spice", "kickback-init.request.json",
                              "kickback-obs.request.json", "kickback.body.spice"])
            self.assertEqual((out / kb.BODY_NAME).read_bytes(), REF_BODY.encode("utf-8"))
            self.assertEqual((out / "kickback-init.body.spice").read_bytes(),
                             (REF_BODY + kip.init_supplement()).encode("utf-8"))
            with quiet()[0], quiet()[1]:
                self.assertEqual(rkb.cmd_sf_build(self.args(root=root)), 0)  # identical rebuild
            (out / "kickback-obs.request.json").write_bytes(b"tampered")
            self.assertEqual(rkb.cmd_sf_build(self.args(root=root)), 1)
            self.assertEqual((out / "kickback-obs.request.json").read_bytes(), b"tampered")

    def test_sf_build_default_root_is_the_campaign_dir(self):
        with tempfile.TemporaryDirectory() as d:
            ref = Path(d) / "20261011-165" / "vcm-nom" / kb.BODY_NAME
            ref.parent.mkdir(parents=True)
            ref.write_text(REF_BODY, encoding="utf-8")
            with mock.patch.object(kb, "SERIES_DIR", Path(d)), quiet()[0], quiet()[1]:
                self.assertEqual(rkb.cmd_sf_build(self.args(root=None)), 0)
            self.assertTrue((Path(d) / "20261130-578-sfcold" / "vcm-nom" / kb.BODY_NAME).is_file())

    def test_sf_run_needs_a_request(self):
        with tempfile.TemporaryDirectory() as d:
            with quiet()[1] as err:
                self.assertEqual(rkb.cmd_sf_run(self.args(root=d, arm="init")), 1)
            self.assertIn("sf-build", err.getvalue())

    def test_sf_run_submits_on_the_batch_backend_with_capacity_wait(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rkb.cmd_sf_build(self.args(root=root))
            captured = {}

            def fake(request, out_dir, tag, args, extra=None, backend=None):
                captured.update(request=request, out_dir=out_dir, tag=tag, extra=extra,
                                backend=backend, capacity_wait_s=args.capacity_wait_s)
                return 0
            with mock.patch.object(kcli, "_submit_with_retry", side_effect=fake):
                self.assertEqual(rkb.cmd_sf_run(self.args(root=root, arm="init")), 0)
            self.assertEqual(captured["backend"], "batch")
            self.assertEqual(captured["capacity_wait_s"], 600)
            self.assertEqual(captured["tag"], "kickback-init")
            self.assertEqual(captured["extra"]["issue"], 578)
            self.assertEqual(captured["extra"]["probe_arm"], "init")
            self.assertEqual(captured["extra"]["point"]["process"], "mos_sf")
            self.assertEqual(captured["request"],
                             root / "20261130-578-sfcold" / "vcm-nom" / "kickback-init.request.json")

    def test_sf_run_passes_the_flags_to_klt(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rkb.cmd_sf_build(self.args(root=root))
            out = root / "20261130-578-sfcold" / "vcm-nom"
            proc = mock.Mock(returncode=0, stdout="{}\n", stderr="")
            with mock.patch.object(kcli.subprocess, "run", return_value=proc) as run, \
                    mock.patch.object(kcli, "_klt_version", return_value="0.9.2"), quiet()[1]:
                self.assertEqual(rkb.cmd_sf_run(self.args(root=root, arm="obs")), 0)
            cmd = run.call_args.args[0]
            self.assertEqual(cmd[:2], ["klt", "sim"])
            self.assertEqual(cmd[cmd.index("--backend") + 1], "batch")
            self.assertEqual(cmd[cmd.index("--wait-for-capacity") + 1], "600")
            self.assertTrue((out / "kickback-obs.envelope.json").is_file())
            inv = json.loads((out / "kickback-obs.invocation.json").read_text())
            self.assertEqual(inv["issue"], 578)
            self.assertEqual(inv["command"][1:], cmd[1:])
            # append-only: a second submit is refused
            with quiet()[1]:
                self.assertEqual(rkb.cmd_sf_run(self.args(root=root, arm="obs")), 1)

    def test_sf_run_refuses_a_graded_attempt_without_an_envelope(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rkb.cmd_sf_build(self.args(root=root))
            out = root / "20261130-578-sfcold" / "vcm-nom"
            (out / "attempts.jsonl").write_text(json.dumps({"tag": "kickback-init", "exit_code": 3}) + "\n")
            with mock.patch.object(kcli, "_submit_with_retry") as submit, quiet()[1] as err:
                self.assertEqual(rkb.cmd_sf_run(self.args(root=root, arm="init")), 1)
            submit.assert_not_called()
            self.assertIn("refusing to resubmit", err.getvalue())

    def test_sf_compare_publishes_the_pair_and_checks_it(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            series = write_series(root, both_envelopes())
            with quiet()[0], quiet()[1]:
                self.assertEqual(rkb.cmd_sf_compare(self.args(series="s", root=root)), 0)
            pair = {n: (series / n).read_bytes() for n in ("comparison.json", "comparison.md")}
            res = kip.compare(series, reference_dir=REF_DIR)
            self.assertEqual(json.loads(pair["comparison.json"]),
                             json.loads(json.dumps(res, sort_keys=True)))
            self.assertEqual(pair["comparison.md"].decode("utf-8"), kip.render_markdown(res))
            with quiet()[0], quiet()[1]:
                self.assertEqual(rkb.cmd_sf_compare(self.args(series="s", root=root, check=True)), 0)
                self.assertEqual(rkb.cmd_sf_compare(self.args(series="s", root=root)), 0)
            self.assertEqual({n: (series / n).read_bytes() for n in pair}, pair)
            # a changed analysis is refused in place; a new --report-dir cites the series
            with mock.patch.object(kip, "render_markdown", return_value="# other\n"), quiet()[1]:
                self.assertEqual(rkb.cmd_sf_compare(self.args(series="s", root=root)), 1)
                self.assertEqual(
                    rkb.cmd_sf_compare(self.args(series="s", root=root, report_dir=root / "new")), 0)
            self.assertIn(b"Source series", (root / "new" / "comparison.md").read_bytes())

    def test_sf_compare_exit_code_reports_problems(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            series = write_series(root, {"obs": envelope("obs", corner("obs")), "init": None})
            with quiet()[0], quiet()[1] as err:
                self.assertEqual(rkb.cmd_sf_compare(self.args(series="s", root=root)), 1)
            self.assertIn("missing envelope", err.getvalue())
            self.assertTrue((series / "comparison.json").is_file())

    def test_cli_wiring(self):
        for line in ("sf-build", "sf-run", "sf-compare"):
            self.assertIn(line, rkb.__doc__)
        captured = {}

        def fake(args):
            captured.update(vars(args))
            return 0
        for cmd, extra in (("sf_build", []), ("sf_run", ["--arm", "init", "--klt", "/x/klt"]),
                           ("sf_compare", ["--check"])):
            with mock.patch.object(rkb, "cmd_" + cmd, side_effect=fake), quiet()[1]:
                code = rkb.main([cmd.replace("_", "-"), "--series", "s", "--root", "/tmp/x", *extra])
            self.assertEqual(code, 0, cmd)
            self.assertEqual((captured["cmd"], captured["series"], captured["root"]),
                             (cmd.replace("_", "-"), "s", Path("/tmp/x")), cmd)
        self.assertEqual(captured["check"], True)
        self.assertEqual(captured["capacity_wait_s"], 600)
        # sf-run defaults: the capacity wait the host rule asks for
        argv = ["sf-run", "--series", "s", "--arm", "obs", "--retry-refused", "3"]
        with mock.patch.object(rkb, "cmd_sf_run", side_effect=fake), quiet()[1]:
            self.assertEqual(rkb.main(argv), 0)
        self.assertEqual((captured["arm"], captured["retry_refused"], captured["retry_wait"],
                          captured["capacity_wait_s"]), ("obs", 3, 120, 600))
        with self.assertRaises(SystemExit):
            with quiet()[1]:
                rkb.main(["sf-run", "--series", "s", "--arm", "repro"])


if __name__ == "__main__":
    unittest.main()
