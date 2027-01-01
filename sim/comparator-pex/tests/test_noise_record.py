"""Issue #61: the transient-noise per-point record derives from a `klt pex` envelope with one
committed fit routine, and the committed grid records follow from their own counts (stdlib only;
no PDK, ngspice or klt).

    python3 -m unittest discover -s sim/comparator-pex/tests -p 'test_*.py'
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent))
import make_noise_record as mnr  # noqa: E402

PEX = HERE.parent
REPORTS = PEX / "reports"
GRID = sorted(REPORTS.glob("batch-mc-noise-*-n80.20261206.json"))
OLD = sorted(REPORTS.glob("batch-mc-noise-*-n80.2026103*.json")) + sorted(
    REPORTS.glob("batch-mc-noise-*-n80.20261101.json"))
UNCONVERGED = ("batch-mc-noise-ff-40c-n80.20261031.json", "batch-mc-noise-fs-27c-n80.20261031.json",
               "batch-mc-noise-sf-27c-n80.20261031.json")


def load(name):
    return json.loads((REPORTS / name).read_text())


def load_module(path):
    spec = importlib.util.spec_from_file_location("bench_probit", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def trial(i, schematic, extracted):
    s = {"sample": i}
    for rung, a, b in zip(mnr.RUNGS, schematic, extracted):
        s[rung] = {"schematic": a, "extracted": b, "schematic_status": "pass", "extracted_status": "pass"}
    return s


def noise_envelope():
    """A single-corner `klt pex` envelope of this bench, 8 trials on both sides and one job per side; the HIGH
    counts rise with overdrive (schematic 4/6/2, extracted 5/7/3 of 8)."""
    high = {"schematic": (4, 6, 2), "extracted": (5, 7, 3)}
    delta = [{"spec_row": rung, "corner_id": f"tt/novdd/27C/params:vdd_val=1.2/mc{i:03d}", "status": "pass",
              "schematic_value": float(i < high["schematic"][k]), "extracted_value": float(i < high["extracted"][k]),
              "schematic_status": "pass", "extracted_status": "pass"}
             for i in range(8) for k, rung in enumerate(mnr.RUNGS)]
    job = {"job_id": "klt-sim-000000000001", "state": "done", "exit_code": "0", "elapsed_seconds": 20,
           "instance_type": "m6i.4xlarge", "ami_id": "ami-0", "runner_klt_version": "0.9.0",
           "runner_compatibility": "match", "runner_request_features": {"status": "supported"}}
    side = {"environment": {"engine": "ngspice", "engine_version": "47", "engine_host": "worker",
                            "remote": {"max_concurrent_jobs": 1, "fleet": [job]}}}
    return {
        "schema_version": 2, "status": "pass", "passed": len(delta), "failed": 0, "errored": 0, "delta": delta,
        "reference_netlist_sha256": "sha256:ref",
        "extraction": {"netlist_sha256": "b313", "pdk": {"name": "ihp-sg13g2"}},
        "body_bias": {"status": "biased", "unbiased_device_count": 0, "unbiased_nets": [], "unbiased_pmos_body_nets": []},
        "model_mismatch": {"kind": "count_only"},
        "testbenches": [{"request_sha256": "sha256:envelope-reported", "netlist_sha256": "sha256:tb",
                         "schematic_netlist_sha256": "sha256:dut", "sides": {"schematic": side, "extracted": side}}],
        "provenance": {"klt_version": "0.9.2", "klt_git_commit": "046ba74652fc096bd97071fc3237f7159dd40183",
                       "klt_reinstall_spec": "klayout-tools==0.9.2", "klayout_version": "0.30.14",
                       "deck": {"name": "sg13g2"}},
    }


def noise_request(seed, process="tt"):
    return {"monte_carlo": {"n": 8, "seed": seed, "vary": "mismatch"},
            "corners": {"process": [{"name": process, "sections": [f"mos_{process}"]}], "temperature_c": [27],
                        "params": {"vdd_val": [1.2]}}}


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def build(request_path):
    return mnr.build_record(noise_envelope(), "tt", 27, 1.2, request_path, 8, None, "synth")


def run_cli(*args):
    return subprocess.run([sys.executable, "-B", str(PEX / "make_noise_record.py"), *map(str, args)],
                          capture_output=True, text=True, timeout=120)


class ProbitFit(unittest.TestCase):
    def test_reproduces_the_committed_20261101_fits(self):
        checked = 0
        for path in OLD:
            d = json.loads(path.read_text())
            if not d.get("fit"):
                continue
            for side in mnr.SIDES:
                c = mnr.compare_fit(d, side)
                if path.name in UNCONVERGED:
                    continue
                self.assertEqual(c["state"], "reproduced", (path.name, side, c))
                checked += 1
        self.assertEqual(checked, 16)

    def test_never_worse_than_a_committed_fit(self):
        for path in OLD:
            d = json.loads(path.read_text())
            if not d.get("fit"):
                continue
            for side in mnr.SIDES:
                c = mnr.compare_fit(d, side)
                self.assertIn(c["state"], ("reproduced", "lower_sse"), (path.name, side, c))
                self.assertLessEqual(c["sse_routine"], c["sse_committed"] * (1 + 1e-3) + 1e-9)

    def test_three_20261031_fits_had_not_converged(self):
        for name in UNCONVERGED:
            d = load(name)
            for side in mnr.SIDES:
                c = mnr.compare_fit(d, side)
                self.assertEqual(c["state"], "lower_sse", (name, side, c))
                self.assertLess(c["sse_routine"], c["sse_committed"])

    def test_reference_fit(self):
        f = mnr.probit_fit([34, 75, 12], [80, 80, 80])
        self.assertAlmostEqual(f["sigma_mv"], 0.7843, places=3)
        self.assertAlmostEqual(f["theta_mv"], 0.0513, places=3)
        self.assertEqual((f["clamped_rungs"], f["slope_resolved"]), ([], True))

    def test_clamped_rung_is_marked_but_keeps_a_slope(self):
        f = mnr.probit_fit([54, 80, 14], [80, 80, 80])
        self.assertEqual(f["clamped_rungs"], ["d_plus"])
        self.assertAlmostEqual(f["sigma_mv"], 0.698, places=3)
        self.assertTrue(f["slope_resolved"])

    def test_shallow_valley_finds_the_least_squares_optimum(self):
        f = mnr.probit_fit([0, 15, 0], [80, 80, 80])
        self.assertAlmostEqual(f["sigma_mv"], 0.62, places=2)
        self.assertEqual(f["clamped_rungs"], ["d_zero", "d_minus"])
        self.assertFalse(f["rungs_monotone"])
        self.assertFalse(f["slope_resolved"])

    def test_flat_and_one_sided_rungs_are_not_a_slope(self):
        flat = mnr.probit_fit([24, 28, 24], [77, 77, 77])
        self.assertTrue(flat["sigma_at_search_bound"])
        self.assertFalse(flat["slope_resolved"])
        low = mnr.probit_fit([0, 0, 0], [79, 79, 79])
        self.assertEqual(low["clamped_rungs"], list(mnr.RUNGS))
        self.assertFalse(low["rungs_monotone"])
        self.assertFalse(low["slope_resolved"])

    def test_two_rung_slope_is_the_bench_estimator(self):
        self.assertAlmostEqual(mnr.probit(0.975), 1.959964, places=6)
        bench = load_module(str(PEX.parent / "comparator-transient-noise" / "probit.py"))
        for p in (0.05, 0.2, 0.5, 0.8, 0.95):
            self.assertAlmostEqual(mnr.probit(p), bench.probit(p), places=12)
        trials = [(1, 1, 1)] * 12 + [(1, 1, 0)] * 22 + [(0, 1, 0)] * 41 + [(0, 0, 0)] * 5
        counts, _ = mnr.rung_counts(trials)
        two = mnr.two_rung_slope(counts)
        self.assertAlmostEqual(two["sigma_mv"], 0.778, places=3)
        self.assertAlmostEqual(two["theta_mv"], -0.194, places=3)
        self.assertIsNone(mnr.two_rung_slope({r: {"high": h, "n": 80} for r, h in
                                              zip(mnr.RUNGS, (54, 80, 14))}))

    def test_depends_on_the_counts_alone(self):
        a = mnr.probit_fit([38, 66, 20], [80, 80, 80])
        b = mnr.probit_fit([38, 66, 20], [80, 80, 80])
        self.assertEqual(a, b)
        self.assertAlmostEqual(a["sigma_mv"], 1.257, places=3)


class DistinctTrials(unittest.TestCase):
    def test_outcome_groups_collapse_repeats_in_first_seen_order(self):
        samples = [trial(0, (1.0, 1.0, 0.0), (0.9, 0.9, 0.1)), trial(1, (0.0, 1.0, 0.0), (0.9, 0.9, 0.1)),
                   trial(2, (1.0, 1.0, 0.0), (0.2, 0.3, 0.1)), trial(3, (1.0, 1.0, 0.0), (0.2, 0.3, 0.1))]
        g = mnr.outcome_groups(samples, "schematic")
        self.assertEqual(list(g.values()), [[0, 2, 3], [1]])
        self.assertEqual(mnr.outcome_groups(samples, "extracted"), mnr.outcome_groups(samples, "extracted"))
        self.assertEqual([len(v) for v in mnr.outcome_groups(samples, "extracted").values()], [2, 2])
        st = mnr.side_statistics(samples, "schematic")
        self.assertEqual((st["n"], st["distinct"], st["repeated"]), (4, 2, 2))
        self.assertEqual(st["counts"]["d_zero"], {"high": 3, "n": 4, "frac_high": 0.75, "wilson95": [0.301, 0.954]})
        self.assertEqual(st["counts_distinct"]["d_zero"]["n"], 2)
        self.assertEqual(st["fit_distinct"], mnr.fit_of(st["counts_distinct"]))

    def test_distinct_trials_prefers_the_record_block(self):
        d = {"trials": {"schematic": {"distinct": 5}}, "samples": [trial(0, (1.0, 1.0, 1.0), (0.0, 0.0, 0.0))]}
        self.assertEqual(mnr.distinct_trials(d, "schematic"), 5)
        self.assertEqual(mnr.distinct_trials(d, "extracted"), 1)

    def test_shared_outcomes_report_the_trial_offset(self):
        a = {"samples": [trial(0, (1.0, 0.5, 0.0), (0.1, 0.2, 0.3)), trial(1, (0.3, 0.2, 0.1), (0.1, 0.2, 0.3))]}
        b = {"samples": [trial(0, (0.9, 0.9, 0.9), (0.1, 0.2, 0.3)), trial(1, (1.0, 0.5, 0.0), (0.1, 0.2, 0.3)),
                         trial(2, (0.3, 0.2, 0.1), (0.1, 0.2, 0.3)), trial(3, (1.0, 0.5, 0.0), (0.1, 0.2, 0.3))]}
        s = mnr.shared_outcomes(a, b, "schematic")
        self.assertEqual((s["trials"], s["shared_trials"], s["matching_pairs"]), (2, 2, 3))
        self.assertEqual(s["offsets"], {1: 2, 3: 1})
        e = mnr.shared_outcomes(a, b, "extracted")
        self.assertEqual((e["shared_trials"], e["matching_pairs"]), (2, 8))
        self.assertEqual(e["offsets"], {-1: 1, 0: 2, 1: 2, 2: 2, 3: 1})


class PointEnvelope(unittest.TestCase):
    def test_repo_pin_match_compares_the_full_commit(self):
        prov = {"klt_version": "0.9.2", "klt_git_commit": "a" * 39 + "b"}
        with tempfile.TemporaryDirectory() as t:
            pin = Path(t) / "klt-pin.json"
            pin.write_text(json.dumps({"klt_version": "0.9.2", "klt_commit": "a" * 40}))
            self.assertEqual(mnr.repo_pin_match(prov, pin),
                             {"klt_version": True, "klt_commit": False,
                              "pin": "manifests/klt-pin.json 0.9.2 @ aaaaaaaaaaaa"})

    def test_point_counts_failed_and_errored_measurements(self):
        rows = [{"status": "pass"} for _ in range(239)] + [{"status": "fail"}]
        self.assertEqual(mnr.point_status(rows), "fail")
        keys = ("status", "passed", "failed", "errored")
        self.assertEqual(tuple(mnr.point_counts(rows)[k] for k in keys), ("fail", 239, 1, 0))
        rows[1]["status"] = "error"
        self.assertEqual(tuple(mnr.point_counts(rows)[k] for k in keys), ("error", 238, 1, 1))


class CommittedGrid(unittest.TestCase):
    def assert_two_rung_equal(self, recorded, recomputed):
        """The recorded slope is a float computed through `erf`, whose last bits differ between
        libm builds (a zero `theta` comes back as -0.0 or ~1e-16), so compare to 1e-9 mV, far
        below the 1e-3 mV the record is reported to, rather than bit for bit."""
        if recorded is None or recomputed is None:
            self.assertIsNone(recorded)
            self.assertIsNone(recomputed)
            return
        self.assertEqual(recorded["rungs"], recomputed["rungs"])
        for key in ("sigma_mv", "theta_mv"):
            self.assertAlmostEqual(recorded[key], recomputed[key], places=9)

    def assert_fit_equal(self, recorded, recomputed):
        """Same libm-tolerance rule as the two-rung slope: floats to 1e-9 mV, everything else exact."""
        self.assertEqual(recorded.keys(), recomputed.keys())
        for key, value in recorded.items():
            if key in ("sigma_mv", "theta_mv"):
                self.assertAlmostEqual(value, recomputed[key], places=9, msg=key)
            else:
                self.assertEqual(value, recomputed[key], key)

    def test_45_points_in_one_job_per_side_with_the_released_client(self):
        seen = set()
        for path in GRID:
            d = json.loads(path.read_text())
            p = d["point"]
            seen.add((p["process"].split()[0], p["temperature_c"], p["vdd_v"]))
            self.assertEqual(d["n"], 80)
            self.assertEqual(d["n_compared"], len(d["samples"]))
            self.assertEqual(d["envelope"]["passed"] + d["envelope"]["errored"] + d["envelope"]["failed"], 240)
            self.assertEqual(d["klt_version"], "0.9.2")
            pin = d["provenance"]["matches_repo_pin"]
            self.assertEqual((pin["klt_version"], pin["klt_commit"]), (True, True))
            self.assertTrue(pin["pin"].startswith("manifests/klt-pin.json "))
            streams = d["provenance"]["noise_streams"]
            self.assertEqual((streams["units_per_job"], streams["trials_of_a_side_in_one_job"]), (80, True))
            for side in mnr.SIDES:
                self.assertEqual(d["trials"][side]["n"], d["n_compared"])
                self.assertGreaterEqual(d["trials"][side]["distinct"], d["n_compared"] - 5)
                self.assertEqual(d["trials"][side]["distinct"] + d["trials"][side]["repeated"], d["n_compared"])
                self.assert_fit_equal(d["fit"][side], mnr.fit_of(d["counts"][side]))
                self.assert_fit_equal(d["fit_distinct"][side], mnr.fit_of(d["counts_distinct"][side]))
                self.assert_two_rung_equal(d["two_rung"][side], mnr.two_rung_slope(d["counts"][side]))
                self.assertEqual(d["errored_schematic_samples"], [])
                self.assertEqual(len(d["provenance"]["fleet"][side]["job_ids"]), 1)
        self.assertEqual(len(seen), 45)
        self.assertEqual(len(GRID), 45)

    def test_schematic_leg_reads_like_the_ratified_record(self):
        sigmas = []
        for path in GRID:
            d = json.loads(path.read_text())
            self.assertIsNotNone(d["two_rung"]["schematic"])
            sigmas.append(d["two_rung"]["schematic"]["sigma_mv"])
        self.assertAlmostEqual(sum(sigmas) / len(sigmas), 1.183, places=3)

    def test_three_slow_cold_points_have_no_extracted_slope(self):
        unresolved = []
        for path in GRID:
            d = json.loads(path.read_text())
            if not d["fit"]["extracted"]["slope_resolved"]:
                p = d["point"]
                unresolved.append((p["process"].split()[0], p["temperature_c"], p["vdd_v"]))
        self.assertEqual(unresolved, [("ss", -40, 1.08), ("ss", -40, 1.2), ("ss", -40, 1.32)])

    def test_jobs_of_one_corner_share_noise_streams(self):
        probe = load("batch-mc-probe.noise.20261206.json")
        one = load("batch-mc-probe.noise-onejob.20261206.json")
        grid = load("batch-mc-noise-tt-27c-120v-n80.20261206.json")
        self.assertEqual(probe["n"], 3)
        s = mnr.shared_outcomes(probe, one, "schematic")
        self.assertEqual((s["shared_trials"], s["offsets"]), (2, {1: 2}))
        self.assertEqual(mnr.shared_outcomes(probe, one, "extracted")["shared_trials"], 0)
        self.assertGreaterEqual(mnr.shared_outcomes(one, grid, "schematic")["shared_trials"], 40)
        self.assertGreaterEqual(mnr.shared_outcomes(one, grid, "extracted")["shared_trials"], 30)

    def test_earlier_records_repeated_streams_across_jobs(self):
        least = min(min(mnr.distinct_trials(json.loads(p.read_text()), side) for side in mnr.SIDES) for p in OLD)
        most = max(max(mnr.distinct_trials(json.loads(p.read_text()), side) for side in mnr.SIDES) for p in OLD)
        self.assertEqual((least, most), (19, 50))
        self.assertEqual(len(OLD), 13)

    def test_refuses_overwrite_and_mispaired_shared(self):
        target = REPORTS / "batch-mc-noise-tt-27c-120v-n80.20261206.json"
        r = subprocess.run([sys.executable, str(PEX / "make_noise_record.py"), "/dev/null", "--proc", "tt",
                            "--temp", "27", "--vdd", "1.2", "--out", str(target)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        other = REPORTS / "batch-mc-noise-tt-125c-120v-n80.20261206.json"
        r = subprocess.run([sys.executable, str(PEX / "make_noise_record.py"), "--shared", str(target), str(other)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("point differs", r.stderr + r.stdout)


class SubmittedRequest(unittest.TestCase):
    """Issue #679: the submitted request is read once, so the recorded seed, request axes and submitted digest
    describe the same bytes even when the file is replaced on disk right after the read."""

    def test_one_read_and_the_record_follows_the_bytes_parsed(self):
        """The submitted digest is of the bytes behind the seed and the axes, not of a replacement hashed on a
        second read; the envelope's own `request_sha256` stays a separate field."""
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "request.json"
            original, later = json.dumps(noise_request(1)).encode(), json.dumps(noise_request(2, "ss")).encode()
            path.write_bytes(original)
            real_bytes, real_text, reads, swapped = Path.read_bytes, Path.read_text, [], []

            def read(self, how, *args, **kwargs):
                data = real_bytes(self) if how == "bytes" else real_text(self, *args, **kwargs)
                if self == path:
                    reads.append(self)
                    if not swapped:
                        swapped.append(self)
                        self.write_bytes(later)
                return data

            with mock.patch.object(Path, "read_bytes", lambda self: read(self, "bytes")), \
                    mock.patch.object(Path, "read_text", lambda self, *a, **kw: read(self, "text", *a, **kw)):
                rec = build(str(path))
            self.assertEqual(swapped, [path])
            self.assertEqual(path.read_bytes(), later)
            self.assertEqual(reads, [path])
            prov = rec["provenance"]
            self.assertEqual(rec["seed_recorded"], 1)
            self.assertEqual(prov["monte_carlo_seeding"]["monte_carlo"], {"n": 8, "seed": 1, "vary": "mismatch"})
            self.assertEqual(prov["monte_carlo_seeding"]["request_axes"], noise_request(1)["corners"])
            self.assertEqual(prov["submitted_request_sha256"], digest(original))
            self.assertEqual(prov["request_sha256"], "sha256:envelope-reported")
            self.assertNotEqual(prov["submitted_request_sha256"], prov["request_sha256"])

    def test_cli_keeps_the_record_keys_and_the_null_digest_without_a_request(self):
        """With a stable request on disk the CLI writes the record keys of the committed grid records in order and
        the submitted digest is the file's; without `--request` the digest is null and no request metadata is
        read."""
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            envelope, request = d / "envelope.json", d / "request.json"
            envelope.write_text(json.dumps(noise_envelope()))
            request.write_text(json.dumps(noise_request(1)))
            args = [envelope, "--proc", "tt", "--temp", "27", "--vdd", "1.2", "--units-per-job", "8", "--source", "synth"]
            with_req = run_cli(*args, "--out", d / "with.json", "--request", request)
            without = run_cli(*args, "--out", d / "without.json")
            self.assertEqual((with_req.returncode, without.returncode), (0, 0), with_req.stderr + without.stderr)
            committed = json.loads(GRID[0].read_text())
            for name in ("with.json", "without.json"):
                rec = json.loads((d / name).read_text())
                self.assertEqual((list(rec), list(rec["provenance"])), (list(committed), list(committed["provenance"])))
                self.assertEqual(rec["provenance"]["request_sha256"], "sha256:envelope-reported")
            rec = json.loads((d / "with.json").read_text())
            self.assertEqual(rec["seed_recorded"], 1)
            self.assertEqual(rec["provenance"]["monte_carlo_seeding"]["request_axes"], noise_request(1)["corners"])
            self.assertEqual(rec["provenance"]["submitted_request_sha256"], digest(request.read_bytes()))
            rec = json.loads((d / "without.json").read_text())
            self.assertIsNone(rec["provenance"]["submitted_request_sha256"])
            seeding = rec["provenance"]["monte_carlo_seeding"]
            self.assertEqual((rec["seed_recorded"], seeding["monte_carlo"], seeding["request_axes"]), (None, {}, None))

    def test_request_keeps_plain_json_decoding(self):
        """`--request` is decoded as `json.loads(read_text())` always did, so a non-finite constant that the
        generator accepted before is accepted still (the envelope loaders refuse it)."""
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "request.json"
            req = noise_request(1)
            req["options"] = {"trnoise": float("nan")}
            path.write_text(json.dumps(req))
            rec = build(str(path))
            self.assertEqual(rec["seed_recorded"], 1)
            self.assertEqual(rec["provenance"]["submitted_request_sha256"], digest(path.read_bytes()))


if __name__ == "__main__":
    unittest.main()
