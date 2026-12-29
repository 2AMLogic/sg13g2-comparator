"""Issue #61: make_offset_record.py derives a per-point offset Monte Carlo record from a `klt pex` envelope, and
the 11 records that brought the offset grid to one client are what they say.

The envelopes' bytes live in the artifact store (issue #318), so CI cannot re-derive the committed records from
them. These tests (a) compare each committed record with the record it supersedes, sample by sample, (b) tie it to
what is committed beside it (the stored-evidence manifest, the netlists and the layout it names by hash, the klt
build that minted it, the cited item-7 envelope's extraction) and (c) exercise the generator, the comparison and the
roll-up guard on synthetic envelopes. `make_offset_record.py --check <record> <fetched envelope>` is the
out-of-band freshness check.

The committed records were minted by `MINTED`, klt 0.9.2: the repo pin from #438 until #654 moved it to 0.10.0
without re-running them, so each record's `matches_repo_pin` is the dated statement it was written as. `PIN` is
the live pin file and is what the generator tests on synthetic envelopes use.

    python3 -m unittest discover -s sim/comparator-pex/tests -p 'test_*.py'
"""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PEX = REPO / "sim/comparator-pex"
sys.dont_write_bytecode = True
sys.path.insert(0, str(PEX))
import make_offset_record as mor  # noqa: E402

REPORTS = PEX / "reports"
RUN = "20261206-issue61-offsetmc"
MANIFEST = REPO / f"manifests/artifacts/comparator-pex-{RUN}.manifest.json"
STORED = f"sim/comparator-pex/reports/{RUN}"
TOOL = PEX / "make_offset_record.py"
# (record stem, run name, superseded record): the 11 offset grid points that kept development-client records.
POINTS = [("ff-27c-132v", "ff-27c-132v", "batch-mc-offset-ff-27c-132v-n60.20261101.json"),
          ("fs-m40c", "fs-m40c-120v", "batch-mc-offset-fs-m40c-n60.20261103.json"),
          ("fs-125c", "fs-125c-120v", "batch-mc-offset-fs-125c-n60.20261102.json"),
          ("sf-27c", "sf-27c-120v", "batch-mc-offset-sf-27c-n60.20261031-b.json"),
          ("ss-m40c-108v", "ss-m40c-108v", "batch-mc-offset-ss-m40c-108v-n60.20261101.json"),
          ("ss125", "ss-125c-108v", "batch-mc-offset-ss125-n60.20261031.json"),
          ("ss-27c-108v", "ss-27c-108v", "batch-mc-offset-ss-27c-108v-n60.20261101.json"),
          ("tt-m40c", "tt-m40c-120v", "batch-mc-offset-tt-m40c-n60.20261101.json"),
          ("tt-125c", "tt-125c-120v", "batch-mc-offset-tt-125c-n60.20261101.json"),
          ("nominal", "tt-27c-120v", "batch-mc-offset-nominal-n60.20261031.json"),
          ("tt-132v", "tt-27c-132v", "batch-mc-offset-tt-132v-n60.20261031.json")]
RESUMED = "ss-m40c-108v"  # the point whose first attempt was refused by capacity
ROWS = ("lowcount", "vos_mv", "vbias_mv")
PIN = json.loads((REPO / "manifests/klt-pin.json").read_text())
MINTED = {"klt_version": "0.9.2", "klt_commit": "046ba74652fc096bd97071fc3237f7159dd40183"}


def load(path):
    return json.loads(Path(path).read_text())


def sha256(path):
    return "sha256:" + hashlib.sha256(Path(path).read_bytes()).hexdigest()


def record(stem):
    return load(REPORTS / f"batch-mc-offset-{stem}-n60.20261206.json")


def run(*args):
    return subprocess.run([sys.executable, "-B", str(TOOL), *map(str, args)], capture_output=True, text=True, timeout=120)


def envelope(proc="tt", temp=27, vdd=1.2, n=60, client=None, dropped=0):
    """A single-corner `klt pex` envelope of this bench with `n` samples on both sides, two shard jobs per side."""
    client = client or PIN["klt_version"]
    cid = mor.corner_id(proc, temp, vdd)
    delta = []
    for i in range(n):
        for k, row in enumerate(ROWS):
            delta.append({"spec_row": row, "corner_id": f"{cid}/mc{i}", "status": "pass", "schematic_value": float(i + k),
                          "extracted_value": float(i + k) - 1.0, "delta_pct": -5.0})
    delta = delta[:len(delta) - dropped] if dropped else delta
    job = {"job_id": "klt-sim-000000000001", "state": "done", "exit_code": "0", "elapsed_seconds": 20,
           "instance_type": "m6i.4xlarge", "ami_id": "ami-0", "runner_klt_version": "0.9.0",
           "runner_compatibility": "match", "runner_request_features": {"status": "supported"}, "resumed": False}
    side = {"environment": {"engine": "ngspice", "engine_version": "47", "engine_host": "worker",
                            "remote": {"max_concurrent_jobs": 2, "fleet": [job, dict(job, job_id="klt-sim-000000000002")]}}}
    return {
        "schema_version": 2, "status": "pass", "passed": len(delta), "failed": 0, "errored": 0, "delta": delta,
        "reference_netlist_sha256": "sha256:ref",
        "extraction": {"netlist_sha256": "b313", "device_count": 64, "net_count": 18},
        "body_bias": {"status": "biased", "unbiased_device_count": 0, "unbiased_nets": [], "unbiased_pmos_body_nets": []},
        "model_mismatch": {"kind": "count_only"},
        "testbenches": [{"request_sha256": "sha256:req", "netlist_sha256": "sha256:tb",
                         "schematic_netlist_sha256": "sha256:dut", "measurement_names": list(ROWS),
                         "sides": {"schematic": side, "extracted": side}}],
        "provenance": {"klt_version": client, "klt_git_commit": PIN["klt_commit"],
                       "klt_reinstall_spec": f"klayout-tools=={client.split('+')[0]}", "klayout_version": "0.30.14",
                       "pdk": {"name": "ihp-sg13g2"}, "deck": {"name": "sg13g2", "released": True},
                       "input": {"content_hash": "sha256:gds", "role": "layout"}},
    }


MC = {"n": 60, "seed": 20260916, "vary": "mismatch"}
AXES = {"process": ["tt"], "temperature_c": [27], "params": {"vdd_val": [1.2]}}


def build(env, **overrides):
    return mor.build_record(env, "tt", 27, 1.2, MC, "mos_tt_mismatch", "sha256:env", None, AXES, **overrides)


def input_files(dir_, proc="tt", temp=27, vdd=1.2, mc=MC):
    """Write a submitted request and its matching synthetic envelope."""
    path = Path(dir_) / f"request.{proc}.{temp}.{vdd}.json"
    path.write_text(json.dumps({"monte_carlo": mc, "corners": {
        "process": [{"name": proc, "sections": [f"mos_{proc}_mismatch"]}], "temperature_c": [temp],
        "params": {"vdd_val": [vdd]}}}))
    env = envelope(proc, temp, vdd, n=mc["n"])
    env["testbenches"][0]["request_sha256"] = sha256(path)
    envelope_path = Path(dir_) / "envelope.json"
    envelope_path.write_text(json.dumps(env))
    return envelope_path, path


class Committed(unittest.TestCase):
    def test_each_record_is_its_superseded_record_sample_for_sample(self):
        for stem, _, old in POINTS:
            new = record(stem)
            c = mor.compare_points(new, load(REPORTS / old))
            with self.subTest(point=stem):
                self.assertTrue(c["same_point"])
                self.assertEqual(c["corner_index"], [0, None])  # the older records state no corner index
                self.assertEqual((c["values_compared"], c["largest_absolute_difference"]), (360, 0.0))
                self.assertEqual(sorted(c["rows"]), sorted(ROWS))
                for row in c["rows"].values():
                    self.assertEqual((row["samples_both"], row["values_compared"], row["largest_absolute_difference"]),
                                     (60, 120, 0.0))
                    self.assertEqual((row["samples_only_here"], row["samples_only_other"]), ([], []))
                self.assertEqual(sorted(mor.record_values(new)["vos_mv"]), list(range(60)))

    def test_records_are_the_released_client_at_corner_index_zero(self):
        cited = load(REPORTS / "pex.grid.pvt.20261206.json")["extraction"]["netlist_sha256"]
        for stem, run_name, _ in POINTS:
            d = record(stem)
            proc, temp, vdd, section = mor.parse_point(d)
            p, c, s = d["provenance"], d["provenance"]["client"], d["provenance"]["monte_carlo_seeding"]
            with self.subTest(point=stem):
                self.assertEqual((d["issue"], d["n"], d["seed"], d["vary"]), ("61", 60, 20260916, "mismatch"))
                self.assertEqual(section, f"mos_{proc}_mismatch")
                self.assertEqual(d["point"], f"{mor.point_key(proc, temp, vdd)} ({section})")
                self.assertEqual((d["status"], d["passed"], d["failed"], d["errored"]), ("pass", 180, 0, 0))
                self.assertEqual(len(d["rows"]), 180)
                self.assertTrue(all(r["status"] == "pass" and r["schematic_value"] is not None
                                    and r["extracted_value"] is not None for r in d["rows"]))
                self.assertEqual(sorted({r["spec_row"] for r in d["rows"]}), sorted(ROWS))
                self.assertEqual({r["corner_id"].rsplit("/mc", 1)[0] for r in d["rows"]}, {mor.corner_id(proc, temp, vdd)})
                self.assertEqual(d["extracted_netlist_sha256"], cited)  # the layout the item-7 report extracted
                self.assertEqual(d["body_bias"], {"status": "biased", "unbiased_device_count": 0, "unbiased_nets": [],
                                                  "unbiased_pmos_body_nets": []})
                self.assertEqual(d["klt_version"], MINTED["klt_version"])
                self.assertEqual(c, {"klt_version": MINTED["klt_version"], "klt_git_commit": MINTED["klt_commit"],
                                     "klt_reinstall_spec": f"klayout-tools=={MINTED['klt_version']}",
                                     "released_client": True, "klayout_version": "0.30.14",
                                     "matches_repo_pin": {"klt_version": True, "klt_commit": True,
                                                          "pin": f"manifests/klt-pin.json {MINTED['klt_version']} @ "
                                                                 f"{MINTED['klt_commit'][:12]}"}})
                self.assertEqual(s["seed_scope"], "per_corner")
                self.assertIn("does not declare monte_carlo.seed_scope", s["seed_scope_note"])
                self.assertEqual((s["corner_index_in_request"], s["request_corner_order"]),
                                 (0, [mor.point_key(proc, temp, vdd)]))
                self.assertEqual(s["request_axes"], {"process": [proc], "temperature_c": [temp],
                                                     "params": {"vdd_val": [vdd]}})
                self.assertEqual(s["submitted_request_sha256"], p["request_sha256"])
                self.assertEqual(p["shared_envelope"], {"schema_version": 2, "points": 1, "status": "pass",
                                                        "passed": 180, "failed": 0, "errored": 0, "delta_rows": 180})
                self.assertEqual(p["model_mismatch_kind"], "count_only")
                self.assertEqual(p["deck"]["released"], True)
                self.assertEqual(p["pdk"]["name"], "ihp-sg13g2")

    def test_every_fleet_job_finished_on_the_matching_runner(self):
        for stem, _, _ in POINTS:
            fleet = record(stem)["provenance"]["fleet"]
            with self.subTest(point=stem):
                self.assertEqual(sorted(fleet), ["extracted", "schematic"])
                for side, jobs in fleet.items():
                    self.assertEqual((len(jobs["job_ids"]), jobs["max_concurrent_jobs"]), (2, 2))
                    self.assertEqual(jobs["states"], ["done"] * 2)
                    self.assertEqual(jobs["exit_codes"], ["0"] * 2)
                    self.assertEqual(jobs["runner_klt_versions"], ["0.9.0"] * 2)
                    self.assertEqual(jobs["compatibility"], "match")
                    self.assertEqual(jobs["runner_request_features"], ["supported"])
                    self.assertEqual((jobs["engine_version"], jobs["engine_host"]), ("47", "worker"))
                    self.assertEqual(len(set(jobs["ami_ids"])), 1)
                    self.assertEqual(len(set(jobs["instance_types"])), 1)
                    resumed = stem == RESUMED and side == "extracted"
                    self.assertEqual(jobs["resumed"], [resumed] * 2)

    def test_records_tie_to_the_stored_envelopes_requests_and_committed_inputs(self):
        entries = {e["sha256"]: e["name"] for e in load(MANIFEST)["entries"]}
        self.assertEqual(len(entries), 25)
        self.assertIn(f"{STORED}/pex.offset-mc.probe.20261206.json", entries.values())
        self.assertIn(f"{STORED}/pex.offset-mc.{RESUMED}.first-attempt.20261206.json", entries.values())
        nets = {"testbench_netlist_sha256": sha256(PEX / "dut/tb_offset_mc.sp"),
                "schematic_netlist_sha256": sha256(PEX / "dut/comparator.schematic.sp"),
                "layout_sha256": sha256(REPO / "layout/comparator/comparator.gds")}
        for stem, run_name, _ in POINTS:
            p = record(stem)["provenance"]
            with self.subTest(point=stem):
                self.assertEqual(entries[p["envelope_file_sha256"][7:]], f"{STORED}/pex.offset-mc.{run_name}.20261206.json")
                self.assertEqual(entries[p["request_sha256"][7:]], f"{STORED}/requests/offset_mc.mc.{run_name}.json")
                for key, want in nets.items():
                    self.assertEqual(p[key], want)

    def test_the_resumed_point_says_so(self):
        p = record(RESUMED)["provenance"]
        self.assertEqual(p["fleet"]["schematic"]["job_ids"], ["klt-sim-8cc0e39542f6", "klt-sim-3fdaf8a24965"])
        self.assertEqual(p["fleet"]["extracted"]["job_ids"], ["klt-sim-fde12dfcbe73", "klt-sim-76a1364ad729"])
        for text in ("batch_no_capacity", "--resume", "klt-sim-0016ec6ae4ba", "klt-sim-27125e1c3a6d",
                     "largest difference 0", "pex.offset-mc.ss-m40c-108v.first-attempt.20261206.json"):
            self.assertIn(text, p["note"])
        for stem, _, _ in POINTS:
            self.assertEqual("note" in record(stem)["provenance"], stem == RESUMED)

    def test_the_roll_up_and_the_grid_statement_read_one_client(self):
        roll = load(REPORTS / "mc-rollup.20261206-b.json")
        self.assertEqual((roll["offset"]["points_with_data"], len(roll["offset"]["superseded"])), (45, 22))
        for e in roll["offset"]["points"]:
            with self.subTest(point=e["point"]):
                self.assertRegex(e["file"], r"^batch-mc-offset-.*-n60\.2026120[56]\.json$")
                self.assertEqual((e["n_compared"], e["envelope_status"]), (60, "pass"))
                d = load(REPORTS / e["file"])
                self.assertEqual(d["klt_version"], MINTED["klt_version"])
                self.assertTrue(d["provenance"]["client"]["released_client"])
        grid = load(REPORTS / "mc-grid.20261206-b.json")
        self.assertEqual(grid["source_rollup"], "mc-rollup.20261206-b.json")
        self.assertEqual(grid["row1_offset"]["clients"], {"released 0.9.2": 45})
        self.assertEqual(grid["row1_offset"]["seed_scope"], {"per_corner": 45})
        self.assertEqual(grid["row2_noise"], load(REPORTS / "mc-grid.20261206.json")["row2_noise"])
        for key in ("three_sigma_mv", "target_verdict", "stretch_verdict", "points_within_target",
                    "points_within_stretch"):
            self.assertEqual(grid["row1_offset"]["extracted"][key],
                             load(REPORTS / "mc-grid.20261206.json")["row1_offset"]["extracted"][key])


class Generator(unittest.TestCase):
    def test_point_counts_failed_and_errored_measurements(self):
        env = envelope()
        env["delta"][0]["status"] = "fail"
        result = build(env)
        keys = ("status", "passed", "failed", "errored")
        self.assertEqual(tuple(result[k] for k in keys), ("fail", 179, 1, 0))
        env["delta"][1]["status"] = "error"
        result = build(env)
        self.assertEqual(tuple(result[k] for k in keys), ("error", 178, 1, 1))

    def test_generation_rejects_a_duplicate_measurement(self):
        env = envelope()
        env["delta"].insert(0, dict(env["delta"][1], extracted_value=9999))
        with self.assertRaisesRegex(SystemExit, "duplicate"):
            build(env)

    def test_record_from_an_envelope(self):
        d = build(envelope())
        self.assertEqual(list(d), ["issue", "n", "seed", "vary", "point", "klt_version", "extracted_netlist_sha256",
                                   "body_bias", "status", "passed", "failed", "errored", "rows", "provenance"])
        self.assertEqual(d["point"], "tt/27C/1.20V (mos_tt_mismatch)")
        self.assertEqual(d["rows"][1], {"spec_row": "vos_mv", "corner_id": "tt/novdd/27C/params:vdd_val=1.2/mc0",
                                        "status": "pass", "schematic_value": 1.0, "extracted_value": 0.0,
                                        "delta_pct": -5.0})
        p = d["provenance"]
        self.assertEqual(p["monte_carlo_seeding"]["seed_scope"], "per_corner")
        self.assertIn("does not declare monte_carlo.seed_scope", p["monte_carlo_seeding"]["seed_scope_note"])
        self.assertEqual(p["monte_carlo_seeding"]["corner_index_in_request"], 0)
        self.assertEqual(p["monte_carlo_seeding"]["request_corner_order"], ["tt/27C/1.20V"])
        self.assertEqual(p["envelope_file_sha256"], "sha256:env")
        self.assertEqual((p["request_sha256"], p["layout_sha256"], p["model_mismatch_kind"]),
                         ("sha256:req", "sha256:gds", "count_only"))
        self.assertTrue(p["client"]["released_client"])
        self.assertNotIn("note", p)
        self.assertEqual(p["fleet"]["extracted"]["resumed"], [False, False])

    def test_requires_every_sample_and_the_named_corner(self):
        with self.assertRaises(SystemExit):
            build(envelope(dropped=1))
        with self.assertRaises(SystemExit):
            build(envelope(vdd=1.32))
        env = envelope()
        env["testbenches"].append(env["testbenches"][0])
        with self.assertRaises(SystemExit):
            build(env)

    def test_a_development_build_is_not_a_released_client(self):
        dev = envelope(client="0.8.1.dev1016+gbfe2862d8457")["provenance"]
        self.assertFalse(mor.released_client(dev))
        rel = envelope()["provenance"]
        self.assertTrue(mor.released_client(rel))
        self.assertFalse(mor.released_client(dict(rel, klt_reinstall_spec="klayout-tools @ git+https://x@046ba746")))
        self.assertFalse(mor.released_client({}))

    def test_repo_pin_match(self):
        prov = envelope()["provenance"]
        with tempfile.TemporaryDirectory() as t:
            pin = Path(t) / "klt-pin.json"
            self.assertIsNone(mor.repo_pin_match(prov, pin))
            pin.write_text(json.dumps({"klt_version": PIN["klt_version"], "klt_commit": PIN["klt_commit"]}))
            self.assertEqual(mor.repo_pin_match(prov, pin),
                             {"klt_version": True, "klt_commit": True,
                              "pin": f"manifests/klt-pin.json {PIN['klt_version']} @ {PIN['klt_commit'][:12]}"})
            self.assertEqual(mor.repo_pin_match(dict(prov, klt_git_commit="1" * 40), pin)["klt_commit"], False)

    def test_check_is_fresh_and_goes_stale_on_an_edit(self):
        with tempfile.TemporaryDirectory() as t:
            env, req = input_files(t)
            out = Path(t) / "r.json"
            r = run(env, "--proc", "tt", "--temp", 27, "--vdd", 1.2, "--request", req, "--out", out,
                    "--note", "kept")
            self.assertEqual((r.returncode, out.exists()), (0, True))
            d = json.loads(out.read_text())
            self.assertEqual(d["provenance"]["note"], "kept")
            self.assertEqual(d["provenance"]["client"]["matches_repo_pin"],
                             {"klt_version": True, "klt_commit": True,
                              "pin": f"manifests/klt-pin.json {PIN['klt_version']} @ {PIN['klt_commit'][:12]}"})
            r = run("--check", out, env)
            self.assertEqual((r.returncode, r.stdout.strip()), (0, "fresh"))
            d["rows"][0]["schematic_value"] += 0.001
            out.write_text(mor.render(d))
            r = run("--check", out, env)
            self.assertEqual((r.returncode, r.stdout.strip()), (1, "STALE"))
            d["n"] = 59
            out.write_text(mor.render(d))
            r = run("--check", out, env)
            self.assertEqual(r.returncode, 1)

    def test_refuses_to_overwrite_and_to_write_a_mismatched_request(self):
        with tempfile.TemporaryDirectory() as t:
            env, req = input_files(t)
            out = Path(t) / "r.json"
            args = [env, "--proc", "tt", "--temp", 27, "--vdd", 1.2, "--request", req, "--out", out]
            self.assertEqual(run(*args).returncode, 0)
            r = run(*args)
            self.assertEqual((r.returncode, "refusing to overwrite" in r.stderr), (2, True))
            r = run(env, "--proc", "tt", "--temp", 27, "--vdd", 1.2, "--out", out)  # no request
            self.assertEqual((r.returncode, "Traceback" in r.stderr), (2, False))
            r = run(env, "--proc", "ff", "--temp", 27, "--vdd", 1.2, "--request", req,
                    "--out", Path(t) / "x.json")  # --proc is not the request's one process axis
            self.assertEqual((r.returncode, (Path(t) / "x.json").exists()), (2, False))

    def test_requires_the_submitted_request_bytes(self):
        with tempfile.TemporaryDirectory() as t:
            env, req = input_files(t)
            original = load(req)
            for change, contents in (("seed", json.dumps(dict(original, monte_carlo=dict(MC, seed=123)))),
                                     ("whitespace", req.read_text() + "\n")):
                with self.subTest(change=change):
                    out = Path(t) / f"{change}.json"
                    req.write_text(contents)
                    r = run(env, "--proc", "tt", "--temp", 27, "--vdd", 1.2, "--request", req, "--out", out)
                    self.assertNotEqual(r.returncode, 0)
                    self.assertIn("request_sha256", r.stderr)
                    self.assertFalse(out.exists())

    def test_explicit_seed_scope_survives_check(self):
        for scope in ("per_corner", "point"):
            with self.subTest(scope=scope), tempfile.TemporaryDirectory() as t:
                env, req = input_files(t, mc=dict(MC, seed_scope=scope))
                out = Path(t) / "r.json"
                r = run(env, "--proc", "tt", "--temp", 27, "--vdd", 1.2, "--request", req, "--out", out)
                self.assertEqual(r.returncode, 0, r.stderr)
                seeding = load(out)["provenance"]["monte_carlo_seeding"]
                self.assertEqual(seeding["seed_scope"], scope)
                self.assertIn("declared by the request", seeding["seed_scope_note"])
                r = run("--check", out, env)
                self.assertEqual((r.returncode, r.stdout.strip()), (0, "fresh"))

    def test_refuses_a_name_the_roll_up_would_pass_over(self):
        """A record with as many compared samples under a name that sorts before an older record of its point is
        never read by make_mc_rollup.py; the tool refuses it and accepts the superseding name."""
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            older = "batch-mc-offset-fs-m40c-n60.20261103.json"
            (d / older).write_text((REPORTS / older).read_text())
            (d / "batch-mc-offset-tt-m40c-n60.20261101.json").write_text(  # another point, beside it
                (REPORTS / "batch-mc-offset-tt-m40c-n60.20261101.json").read_text())
            env, req = input_files(t, "fs", -40, 1.2)
            args = [env, "--proc", "fs", "--temp", -40, "--vdd", 1.2, "--request", req, "--out"]
            bad = d / "batch-mc-offset-fs-m40c-120v-n60.20261206.json"  # `1` sorts before the older record's `n`
            r = run(*args, bad)
            self.assertEqual((r.returncode, bad.exists()), (2, False))
            self.assertIn(f"would keep {older}", r.stderr)
            self.assertNotIn("tt-m40c", r.stderr)
            good = d / "batch-mc-offset-fs-m40c-n60.20261206.json"
            r = run(*args, good)
            self.assertEqual((r.returncode, good.exists()), (0, True))
            (d / older).unlink()
            (d / good).unlink()
            r = run(*args, bad)
            self.assertEqual((r.returncode, bad.exists()), (0, True))  # nothing of its point shadows it now

    def test_record_values_reads_the_three_committed_layouts(self):
        new = record("sf-27c")
        old_b = load(REPORTS / "batch-mc-offset-sf-27c-n60.20261031-b.json")
        self.assertIn("measurement", old_b["rows"][0])
        self.assertEqual(mor.record_values(new), mor.record_values(old_b))
        nominal = load(REPORTS / "batch-mc-offset-nominal-n60.20261031.json")
        self.assertIn("samples", nominal)
        self.assertEqual(mor.record_values(record("nominal")), mor.record_values(nominal))
        self.assertEqual(sorted(mor.record_values(nominal)), sorted(ROWS))
        two = {"rows": new["rows"] + [dict(r, corner_id=r["corner_id"].replace("sf/", "tt/")) for r in new["rows"]]}
        with self.assertRaises(SystemExit):
            mor.record_values(two)

    def test_compare_rejects_duplicate_keys_in_either_input_for_each_layout(self):
        for name, field in (("batch-mc-offset-nominal-n60.20261206.json", "rows"),
                            ("batch-mc-offset-sf-27c-n60.20261031-b.json", "rows"),
                            ("batch-mc-offset-nominal-n60.20261031.json", "samples")):
            original = REPORTS / name
            data = load(original)
            data[field].insert(0, data[field][0].copy())
            with self.subTest(name=name), tempfile.TemporaryDirectory() as t:
                invalid = Path(t) / name
                invalid.write_text(json.dumps(data))
                for args in ((invalid, original), (original, invalid)):
                    r = run("--compare", *args)
                    self.assertNotEqual(r.returncode, 0)
                    self.assertIn("duplicate", r.stderr)
                    self.assertEqual(r.stdout, "")

    def test_compare_points(self):
        a = record("tt-132v")
        same = mor.compare_points(a, a)
        self.assertEqual((same["same_point"], same["values_compared"], same["largest_absolute_difference"]), (True, 360, 0.0))
        self.assertEqual(same["corner_index"], [0, 0])
        moved = json.loads(mor.render(a))
        row = next(r for r in moved["rows"] if r["spec_row"] == "vos_mv" and r["corner_id"].endswith("/mc0"))
        row["extracted_value"] -= 0.5
        c = mor.compare_points(a, moved)
        self.assertEqual((c["values_compared"], c["largest_absolute_difference"]), (360, 0.5))
        self.assertEqual((c["rows"]["vos_mv"]["schematic_largest_absolute_difference"],
                          c["rows"]["vos_mv"]["extracted_largest_absolute_difference"],
                          c["rows"]["lowcount"]["largest_absolute_difference"]), (0.0, 0.5, 0.0))
        c = mor.compare_points(a, record("nominal"))
        self.assertEqual((c["same_point"], c["values_compared"], c["rows"]), (False, 0, {}))
        r = run("--compare", REPORTS / "batch-mc-offset-tt-132v-n60.20261206.json",
                REPORTS / "batch-mc-offset-tt-132v-n60.20261031.json")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(json.loads(r.stdout)["largest_absolute_difference"], 0.0)


if __name__ == "__main__":
    unittest.main()
