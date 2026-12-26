import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[3]
PEX = REPO / "sim/comparator-pex"
sys.dont_write_bytecode = True
sys.path.insert(0, str(PEX))
import make_devonly_report as mdr

# The raw batch envelopes live in the artifact store (issue #318); git holds the manifest and the record.
RUN = "20261213-issue61-devonly"
MANIFEST = REPO / f"manifests/artifacts/comparator-pex-{RUN}.manifest.json"
DEV_PVT_NAME = f"sim/comparator-pex/reports/{RUN}/devonly-pvt-batch.20261213.json"
DEV_PROBE_NAME = f"sim/comparator-pex/reports/{RUN}/devonly-nominal-probe.20261213.json"
PEX_GRID = PEX / "reports/pex.grid.pvt.20261206.json"
HIST_NOMINAL = PEX / "reports/devonly-attribution.20261011.json"
STEM = PEX / "reports/devonly-attribution.pvt.20261213"


def make_dev_corner(cid, td_a=1.5e-9, td_b=2.0e-9, td_c=2.2e-9,
                    dc_first=1e-6, status="pass", diagnostics=None):
    vals = {
        "vsup_v": 1.2,
        "td_a": td_a, "td_b": td_b, "td_c": td_c,
        "da_first": 1e-8, "db_first": 1e-8, "dc_first": dc_first,
        "da_end": 1.0, "db_end": 1.0, "dc_end": 1.0,
        "i_stat": -2e-5, "q_dec": -2e-13,
    }
    if status == "error":
        vals = {k: None for k in vals}
    return {
        "corner_id": cid,
        "status": status,
        "runtime_s": 1.0,
        "measurements": [
            {"name": k, "value": v, "unit": None,
             "status": "error" if v is None else "pass", "margin": None}
            for k, v in vals.items()
        ],
        "diagnostics": list(diagnostics or []),
    }


def make_dev_env(corners, client="0.10.0", runner="0.10.0", job_id="klt-sim-test1"):
    passed = sum(1 for c in corners if c["status"] == "pass")
    errored = sum(1 for c in corners if c["status"] == "error")
    failed = len(corners) - passed - errored
    return {
        "schema_version": 3,
        "netlist": {"path": "sim/comparator-pex/dut/tb_regeneration.devonly.sp", "scope": "repo"},
        "status": "error" if errored else "fail" if failed else "pass",
        "corner_count": len(corners),
        "passed": passed,
        "failed": failed,
        "errored": errored,
        "environment": {
            "engine": "ngspice",
            "engine_version": "47",
            "netlist_sha256": "aaa",
            "netlist_closure": [
                {"path": "sim/comparator-pex/dut/tb_regeneration.devonly.sp", "scope": "repo", "sha256": "aaa"},
                {"path": "sim/comparator-pex/dut/comparator.devonly.sp", "scope": "repo", "sha256": "bbb"},
            ],
            "remote": {
                "fleet": [{
                    "provider": "aws-batch-fleet",
                    "job_id": job_id,
                    "state": "done",
                    "exit_code": "0",
                    "elapsed_seconds": 30,
                    "instance_type": "m6i.4xlarge",
                    "ami_id": "ami-test",
                    "runner_klt_version": runner,
                    "client_klt_version": client,
                    "runner_compatibility": "match" if client == runner else "mismatch",
                    "runner_request_features": {"required": ["corners.params"], "missing": [], "status": "supported"},
                    "worker_environment": {
                        "pdk_stamp_comparison": {"status": "match"},
                        "engine_build_comparison": {"status": "match"},
                    },
                }],
                "job_ids": [job_id],
                "runner_compatibility": "match" if client == runner else "mismatch",
            },
        },
        "provenance": {
            "klt_version": client,
            "klt_git_commit": "0" * 40,
            "klt_reinstall_spec": f"klayout-tools=={client}",
            "pdk": {"name": "ihp-sg13g2", "version": "fetched:0.3.0"},
        },
        "corners": corners,
    }


def make_pex_delta(cid, sch_a=0.7e-9, ext_a=2.0e-9, sch_b=1.0e-9, ext_b=2.6e-9,
                   sch_c=1.1e-9, ext_c=None, dc_first_ext=1.0):
    rows = []
    pairs = [
        ("vsup_v", 1.2, 1.2),
        ("td_a", sch_a, ext_a),
        ("td_b", sch_b, ext_b),
        ("td_c", sch_c, ext_c),
        ("da_first", 1e-6, 1e-6),
        ("db_first", 1e-6, 1e-6),
        ("dc_first", 1e-6, dc_first_ext),
        ("da_end", 1.0, 1.0),
        ("db_end", 1.0, 1.0),
        ("dc_end", 1.0, 1.0),
        ("i_stat", -2e-5, -2e-5),
        ("q_dec", -2e-13, -2e-13),
    ]
    for name, s, x in pairs:
        entry = {
            "spec_row": f"regeneration.pvt.{name}",
            "corner_id": cid,
            "schematic_value": s,
            "extracted_value": x,
            "delta_pct": None if (s is None or x is None or s == 0) else (x - s) / abs(s) * 100.0,
            "status": "error" if (s is None or x is None) else "pass",
            "schematic_status": "error" if s is None else "pass",
            "extracted_status": "error" if x is None else "pass",
        }
        if x is None:
            entry["error"] = {
                "side": "extracted",
                "code": "measurement",
                "message": f"measurement '{name}' produced no value -- ngspice reported: out of interval",
            }
        rows.append(entry)
    return rows


def make_pex_env(delta_rows):
    return {
        "schema_version": 2,
        "status": "error" if any(r["status"] == "error" for r in delta_rows) else "pass",
        "extraction": {
            "netlist_sha256": "c" * 64,
            "device_count": 64,
            "net_count": 18,
        },
        "body_bias": {"status": "biased", "unbiased_device_count": 0},
        "provenance": {
            "klt_version": "0.9.2",
            "klt_git_commit": "046ba74652fc096bd97071fc3237f7159dd40183",
            "input": {"content_hash": "sha256:" + "d" * 64},
        },
        "delta": delta_rows,
    }


def write_json(directory, name, data):
    p = Path(directory) / name
    p.write_text(json.dumps(data, indent=2) + "\n")
    return p


class SyntheticPVT(unittest.TestCase):
    write_json = staticmethod(write_json)

    def test_synthetic_three_leg_increments_and_dominance(self):
        with tempfile.TemporaryDirectory() as tmp:
            c1 = "tt/novdd/27C/params:vdd_val=1.2"
            c2 = "ff/novdd/125C/params:vdd_val=1.08"
            dev = self.write_json(tmp, "dev.json", make_dev_env([
                make_dev_corner(c1, td_a=1.6e-9, td_b=2.1e-9, td_c=2.3e-9),
                make_dev_corner(c2, td_a=1.0e-9, td_b=1.4e-9, td_c=1.6e-9),
            ]))
            pex = self.write_json(tmp, "pex.json", make_pex_env(
                make_pex_delta(c1, sch_a=0.7e-9, ext_a=2.1e-9, sch_b=1.0e-9, ext_b=2.7e-9, sch_c=1.1e-9, ext_c=None)
                + make_pex_delta(c2, sch_a=0.7e-9, ext_a=1.7e-9, sch_b=1.0e-9, ext_b=2.2e-9, sch_c=1.1e-9, ext_c=2.0e-9, dc_first_ext=1e-6)
            ))
            rep = mdr.render_pvt(dev, pex)
            self.assertEqual(len(rep["corners"]), 2)
            r1, r2 = rep["corners"]
            self.assertAlmostEqual(r1["delays"]["td_a"]["schematic_to_device_only"], 0.9e-9)
            self.assertAlmostEqual(r1["delays"]["td_a"]["device_only_to_full_pex"], 0.5e-9)
            self.assertEqual(r1["delays"]["td_a"]["larger_increment"], "device_only")
            self.assertAlmostEqual(r2["delays"]["td_a"]["schematic_to_device_only"], 0.3e-9)
            self.assertAlmostEqual(r2["delays"]["td_a"]["device_only_to_full_pex"], 0.7e-9)
            self.assertEqual(r2["delays"]["td_a"]["larger_increment"], "routing_rc")
            s_a = rep["summary"]["td_a"]
            self.assertEqual(s_a["device_only_larger_count"], 1)
            self.assertEqual(s_a["routing_rc_larger_count"], 1)
            self.assertEqual(s_a["all_three_valid"], 2)

    def test_synthetic_missing_td_c_and_flipped_dc_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            c1 = "tt/novdd/27C/params:vdd_val=1.2"
            dev = self.write_json(tmp, "dev.json", make_dev_env([
                make_dev_corner(c1, td_c=2.23e-9, dc_first=3.8e-6),
            ]))
            pex = self.write_json(tmp, "pex.json", make_pex_env(
                make_pex_delta(c1, sch_c=1.106e-9, ext_c=None, dc_first_ext=1.0)
            ))
            rep = mdr.render_pvt(dev, pex)
            row = rep["corners"][0]
            tdc = row["delays"]["td_c"]
            self.assertAlmostEqual(tdc["device_only"], 2.23e-9)
            self.assertIsNone(tdc["full_pex"])
            self.assertAlmostEqual(tdc["schematic_to_device_only"], 2.23e-9 - 1.106e-9)
            self.assertIsNone(tdc["device_only_to_full_pex"])
            self.assertIsNone(tdc["larger_increment"])
            self.assertIn("full_pex", tdc["missing_reasons"])
            dcf = row["states"]["dc_first"]
            self.assertEqual((dcf["schematic_state"], dcf["device_only_state"], dcf["full_pex_state"]),
                             ("low", "low", "high"))
            md = mdr.render_pvt_md(rep, "synth")
            self.assertIn("conditional differences", md.lower())
            self.assertIn("not an additive", md.lower())
            self.assertIn("no value", md)
            self.assertIn("dc_first", md)

    def render_text(self, dev_corners, pex_rows):
        with tempfile.TemporaryDirectory() as tmp:
            dev = self.write_json(tmp, "dev.json", make_dev_env(dev_corners))
            pex = self.write_json(tmp, "pex.json", make_pex_env(pex_rows))
            rep = mdr.render_pvt(dev, pex)
            return rep, mdr.render_pvt_md(rep, "synth")

    def test_text_historical_all_error_input_makes_no_polarity_or_increment_claim(self):
        c1 = "tt/novdd/27C/params:vdd_val=1.2"
        c2 = "ss/novdd/-40C/params:vdd_val=1.08"
        err = [{"code": "batch_job_failed", "message": "batch_runner_version_mismatch"}]
        rep, md = self.render_text(
            [make_dev_corner(c1, status="error", diagnostics=err), make_dev_corner(c2, status="error", diagnostics=err)],
            make_pex_delta(c1) + make_pex_delta(c2),
        )
        br = rep["input_referred_shift_attribution"]["sampled_polarity_at_18ns"]
        self.assertEqual((br["dc_first_matched_corners"], br["dc_first_device_only_low_full_pex_high"]), (0, 0))
        self.assertIn("No corner has a usable device-only", br["reading"])
        self.assertNotIn("read LOW on device-only and HIGH on full PEX", md)
        self.assertNotIn("larger conditional increment at **2 of", md)
        self.assertIn("valid at **0 of 2** corners on device-only", md)

    def test_historical_input_keeps_its_own_path_and_has_no_restore_step(self):
        # The October envelope is not in this run's manifest: its provenance must name the real file and
        # the reproduction command must not claim to fetch it from the December store.
        hist = PEX / "reports/devonly-pvt-batch.20261011.json"
        rep = mdr.render_pvt(hist, PEX_GRID)
        md = mdr.render_pvt_md(rep, "devonly-attribution.pvt.hist")
        want = "sim/comparator-pex/reports/devonly-pvt-batch.20261011.json"
        self.assertEqual(rep["inputs"]["devonly_pvt"], want)
        self.assertEqual(rep["devonly_batch"]["envelope"], want)
        self.assertNotIn(RUN, rep["inputs"]["devonly_pvt"])
        self.assertNotIn("klt artifact get", md)
        self.assertIn(f"`{want}` (local file", md)
        self.assertIn(f"--check {want} ", md)

    def test_same_basename_different_bytes_is_not_attributed_to_the_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            c1 = "tt/novdd/27C/params:vdd_val=1.2"
            dev = self.write_json(tmp, "devonly-pvt-batch.20261213.json", make_dev_env([make_dev_corner(c1)]))
            pex = self.write_json(tmp, "pex.json", make_pex_env(make_pex_delta(c1)))
            rep = mdr.render_pvt(dev, pex)
            self.assertEqual(rep["inputs"]["devonly_pvt"], "devonly-pvt-batch.20261213.json")
            self.assertNotIn("klt artifact get", mdr.render_pvt_md(rep, "synth"))

    def test_text_nonnull_full_pex_td_c_reports_the_increment(self):
        c1 = "tt/novdd/27C/params:vdd_val=1.2"
        rep, md = self.render_text(
            [make_dev_corner(c1, td_c=2.2e-9)],
            make_pex_delta(c1, sch_c=1.1e-9, ext_c=2.5e-9, dc_first_ext=1e-6),
        )
        sc = rep["summary"]["td_c"]
        self.assertEqual((sc["full_pex_valid"], sc["device_only_to_full_pex_valid"]), (1, 1))
        self.assertAlmostEqual(rep["corners"][0]["delays"]["td_c"]["device_only_to_full_pex"], 0.3e-9)
        self.assertNotIn("has no value at any corner", md)
        self.assertNotIn("no value at the other", md.replace("no value at the other 0", ""))
        self.assertIn("available at **1 of 1** corners (+0.300 .. +0.300 ns", md)
        self.assertIn("valid at **1 of 1** corners (2.500 .. 2.500 ns", md)

    def test_text_polarity_counts_only_matched_usable_corners(self):
        c1 = "tt/novdd/27C/params:vdd_val=1.2"
        c2 = "ss/novdd/-40C/params:vdd_val=1.08"
        rep, md = self.render_text(
            [make_dev_corner(c1, dc_first=1e-6), make_dev_corner(c2, status="error", diagnostics=[])],
            make_pex_delta(c1, dc_first_ext=1.0) + make_pex_delta(c2, dc_first_ext=1.0),
        )
        br = rep["input_referred_shift_attribution"]["sampled_polarity_at_18ns"]
        self.assertEqual((br["dc_first_matched_corners"], br["dc_first_device_only_low_full_pex_high"]), (1, 1))
        self.assertIn("Of 1 corners with a usable", br["reading"])
        self.assertIn("not an equilibrium switching threshold", md)

    def test_synthetic_errored_devonly_corner_retained(self):
        with tempfile.TemporaryDirectory() as tmp:
            c1 = "tt/novdd/27C/params:vdd_val=1.2"
            c2 = "ss/novdd/-40C/params:vdd_val=1.08"
            dev = self.write_json(tmp, "dev.json", make_dev_env([
                make_dev_corner(c1, td_a=1.5e-9),
                make_dev_corner(c2, status="error", diagnostics=[{"code": "sim_timeout", "message": "timed out"}]),
            ]))
            pex = self.write_json(tmp, "pex.json", make_pex_env(
                make_pex_delta(c1) + make_pex_delta(c2)
            ))
            rep = mdr.render_pvt(dev, pex)
            self.assertEqual(len(rep["corners"]), 2)
            err = rep["corners"][1]
            self.assertEqual(err["dev_corner_status"], "error")
            self.assertIsNone(err["delays"]["td_a"]["device_only"])
            self.assertIsNone(err["delays"]["td_a"]["schematic_to_device_only"])
            self.assertIsNone(err["delays"]["td_a"]["device_only_to_full_pex"])
            self.assertEqual(rep["summary"]["td_a"]["device_only_valid"], 1)
            self.assertEqual(rep["summary"]["td_a"]["device_only_missing"], 1)

    def test_synthetic_rejects_duplicate_physical_corner(self):
        with tempfile.TemporaryDirectory() as tmp:
            dev = self.write_json(tmp, "dev.json", make_dev_env([
                make_dev_corner("tt/1.200V/27C"),
                make_dev_corner("tt/novdd/27C/params:vdd_val=1.2"),
            ]))
            pex = self.write_json(tmp, "pex.json", make_pex_env(
                make_pex_delta("tt/novdd/27C/params:vdd_val=1.2")
            ))
            with self.assertRaises(ValueError):
                mdr.render_pvt(dev, pex)

    def test_synthetic_rejects_negative_delay(self):
        with tempfile.TemporaryDirectory() as tmp:
            c1 = "tt/novdd/27C/params:vdd_val=1.2"
            dev = self.write_json(tmp, "dev.json", make_dev_env([
                make_dev_corner(c1, td_a=-1e-10),
            ]))
            pex = self.write_json(tmp, "pex.json", make_pex_env(make_pex_delta(c1)))
            with self.assertRaises(ValueError):
                mdr.render_pvt(dev, pex)

    def test_probe_agreement_and_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            c1 = "tt/novdd/27C/params:vdd_val=1.2"
            dev = self.write_json(tmp, "dev.json", make_dev_env([make_dev_corner(c1, td_a=1.5e-9)]))
            pex = self.write_json(tmp, "pex.json", make_pex_env(make_pex_delta(c1)))
            probe_ok = self.write_json(tmp, "probe_ok.json", make_dev_env([make_dev_corner(c1, td_a=1.5e-9)], job_id="klt-sim-probe1"))
            probe_bad = self.write_json(tmp, "probe_bad.json", make_dev_env([make_dev_corner(c1, td_a=1.6e-9)], job_id="klt-sim-probe2"))
            self.assertTrue(mdr.render_pvt(dev, pex, probe_ok)["probe"]["matches_grid_nominal"])
            self.assertFalse(mdr.render_pvt(dev, pex, probe_bad)["probe"]["matches_grid_nominal"])

    def test_cli_pvt_write_check_and_refuse_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            c1 = "tt/novdd/27C/params:vdd_val=1.2"
            dev = self.write_json(tmp, "dev.json", make_dev_env([make_dev_corner(c1)]))
            pex = self.write_json(tmp, "pex.json", make_pex_env(make_pex_delta(c1)))
            stem = Path(tmp) / "out.20261213"
            cmd = [sys.executable, "-B", str(PEX / "make_devonly_report.py"), "--pvt", str(dev), str(pex), str(stem)]
            r1 = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            self.assertEqual(r1.returncode, 0, r1.stderr)
            self.assertTrue(Path(str(stem) + ".json").exists())
            self.assertTrue(Path(str(stem) + ".md").exists())
            r_chk = subprocess.run([cmd[0], cmd[1], cmd[2], "--pvt", "--check", str(dev), str(pex), str(stem)],
                                   capture_output=True, text=True, timeout=30)
            self.assertEqual(r_chk.returncode, 0, r_chk.stdout + r_chk.stderr)
            self.assertEqual(r_chk.stdout.strip(), "fresh")
            r_dup = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            self.assertEqual(r_dup.returncode, 2)
            md_path = Path(str(stem) + ".md")
            md_path.write_text(md_path.read_text() + "drift\n")
            r_stale = subprocess.run([cmd[0], cmd[1], cmd[2], "--pvt", "--check", str(dev), str(pex), str(stem)],
                                     capture_output=True, text=True, timeout=30)
            self.assertEqual(r_stale.returncode, 1)
            self.assertEqual(r_stale.stdout.strip(), "STALE")


class SingleRead(unittest.TestCase):
    """Issue #672: each input envelope is read once, so the measurements, the sha256 and the stored name in the
    record describe the same bytes even when the file changes on disk right after the read."""

    def render_around_replacement(self, tmp, with_probe, manifest_holds):
        """Render one-corner envelopes, with or without the probe, while every input is rewritten on disk right
        after its bytes were read; the manifest holds the device and probe stored names under the digest of
        `manifest_holds` ("original" or "replacement"). Asserts one read per input and returns the report, its
        Markdown and the original bytes."""
        c1 = "tt/novdd/27C/params:vdd_val=1.2"
        files = {
            "dev": write_json(tmp, "devonly-pvt-batch.20261213.json",
                              make_dev_env([make_dev_corner(c1, td_a=1.5e-9)])),
            "pex": write_json(tmp, "pex.json", make_pex_env(make_pex_delta(c1))),
        }
        if with_probe:
            files["probe"] = write_json(tmp, "devonly-nominal-probe.20261213.json",
                                        make_dev_env([make_dev_corner(c1, td_a=1.5e-9)], job_id="klt-sim-probe1"))
        original = {k: p.read_bytes() for k, p in files.items()}
        later = {
            "dev": json.dumps(make_dev_env([make_dev_corner(c1, td_a=1.6e-9)], job_id="klt-sim-later")).encode(),
            "pex": json.dumps(make_pex_env(make_pex_delta(c1, sch_a=0.8e-9))).encode(),
            "probe": json.dumps(make_dev_env([make_dev_corner(c1, td_a=1.6e-9)], job_id="klt-sim-later")).encode(),
        }
        held = {"original": original, "replacement": later}[manifest_holds]
        entries = {f"{mdr.STORE_PREFIX}/{files[k].name}": hashlib.sha256(held[k]).hexdigest()
                   for k in files if k != "pex"}
        real_bytes, real_text = Path.read_bytes, Path.read_text
        watched, by_path, reads, swapped = set(files.values()), {p: k for k, p in files.items()}, [], set()

        def read_bytes(self):
            if self in watched:
                reads.append(self)
            data = real_bytes(self)
            if self in watched and self not in swapped:
                swapped.add(self)
                self.write_bytes(later[by_path[self]])
            return data

        def read_text(self, *args, **kwargs):
            if self in watched:
                reads.append(self)
            return real_text(self, *args, **kwargs)

        with mock.patch.object(Path, "read_bytes", read_bytes), \
                mock.patch.object(Path, "read_text", read_text), \
                mock.patch.object(mdr, "_store_entries", return_value=entries):
            rep = mdr.render_pvt(files["dev"], files["pex"], files.get("probe"))
            md = mdr.render_pvt_md(rep, "synth")
        self.assertEqual(swapped, watched)
        self.assertCountEqual(reads, files.values())
        return rep, md, original

    def assert_original_bytes(self, rep, original):
        """Measurements, digests and probe verdict come from the bytes read first, not from the replacement."""
        inp = rep["inputs"]
        td_a = rep["corners"][0]["delays"]["td_a"]
        # Exact equality: the values are copied from the JSON, and assertAlmostEqual's seven decimal places (of
        # seconds) would accept the replacement's nanosecond-scale delays too.
        self.assertEqual(td_a["schematic"], 0.7e-9)
        self.assertEqual(td_a["device_only"], 1.5e-9)
        self.assertEqual(inp["devonly_pvt_sha256"], hashlib.sha256(original["dev"]).hexdigest())
        self.assertEqual(inp["pex_grid_sha256"], hashlib.sha256(original["pex"]).hexdigest())
        if "probe" in original:
            self.assertEqual(inp["probe_sha256"], hashlib.sha256(original["probe"]).hexdigest())
            self.assertEqual(rep["probe"]["job_id"], "klt-sim-probe1")
            self.assertTrue(rep["probe"]["matches_grid_nominal"])
        else:
            self.assertNotIn("probe", inp)
            self.assertIsNone(rep["probe"])

    def test_stored_inputs_are_read_once_and_the_record_keeps_the_bytes_parsed(self):
        """The parsed bytes are the stored ones: the stored name, the digest and the restore commands stay theirs."""
        for with_probe in (True, False):
            with self.subTest(with_probe=with_probe), tempfile.TemporaryDirectory() as tmp:
                rep, md, original = self.render_around_replacement(tmp, with_probe, "original")
                self.assert_original_bytes(rep, original)
                self.assertEqual((rep["inputs"]["devonly_pvt"], rep["devonly_batch"]["envelope"]),
                                 (DEV_PVT_NAME, DEV_PVT_NAME))
                self.assertIn(f'klt artifact get "{mdr.STORE_MANIFEST}#{DEV_PVT_NAME}"', md)
                if with_probe:
                    self.assertEqual((rep["inputs"]["probe"], rep["probe"]["envelope"]),
                                     (DEV_PROBE_NAME, DEV_PROBE_NAME))
                    self.assertIn(f'klt artifact get "{mdr.STORE_MANIFEST}#{DEV_PROBE_NAME}"', md)

    def test_replacement_matching_the_manifest_lends_neither_its_name_nor_its_digest(self):
        """Only the replacement is in the manifest: the parsed bytes keep their local name and their own digest."""
        for with_probe in (True, False):
            with self.subTest(with_probe=with_probe), tempfile.TemporaryDirectory() as tmp:
                rep, md, original = self.render_around_replacement(tmp, with_probe, "replacement")
                self.assert_original_bytes(rep, original)
                self.assertEqual((rep["inputs"]["devonly_pvt"], rep["devonly_batch"]["envelope"]),
                                 ("devonly-pvt-batch.20261213.json",) * 2)
                self.assertNotIn("klt artifact get", md)
                if with_probe:
                    self.assertEqual((rep["inputs"]["probe"], rep["probe"]["envelope"]),
                                     ("devonly-nominal-probe.20261213.json",) * 2)


class ManifestListedPath(unittest.TestCase):
    """A file sitting at a manifest-listed path is recorded under that name whatever it holds, so only a digest
    match may label it stored or emit its fetch command (the fetch would hand back different bytes)."""

    def test_other_bytes_at_the_listed_path_are_a_local_file_with_no_fetch(self):
        c1 = "tt/novdd/27C/params:vdd_val=1.2"
        names = {"devonly_pvt": DEV_PVT_NAME, "probe": DEV_PROBE_NAME}
        for matching in ((), ("devonly_pvt",), ("probe",)):
            with self.subTest(matching=matching), tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / DEV_PVT_NAME).parent.mkdir(parents=True)
                files = {k: write_json(tmp, n, make_dev_env([make_dev_corner(c1)])) for k, n in names.items()}
                pex = write_json(tmp, "pex.json", make_pex_env(make_pex_delta(c1)))
                entries = {
                    n: hashlib.sha256(files[k].read_bytes()).hexdigest() if k in matching else "0" * 64
                    for k, n in names.items()
                }
                with mock.patch.object(mdr, "REPO", Path(tmp)), \
                        mock.patch.object(mdr, "_store_entries", return_value=entries):
                    rep = mdr.render_pvt(files["devonly_pvt"], pex, files["probe"])
                    md = mdr.render_pvt_md(rep, "synth")
                for key, name in names.items():
                    self.assertEqual(rep["inputs"][key], name)
                    arg = f"{mdr.RESTORE_DIR}/{name}" if key in matching else name
                    flag = "--check" if key == "devonly_pvt" else "--probe"
                    self.assertIn(f"{flag} {arg}", md)
                    where = "artifact store" if key in matching else "local file"
                    self.assertIn(f"`{name}` ({where},", md)
                    fetch = f'klt artifact get "{mdr.STORE_MANIFEST}#{name}"'
                    (self.assertIn if key in matching else self.assertNotIn)(fetch, md)


class CommittedPVT(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(Path(str(STEM) + ".json").read_text())
        cls.md = Path(str(STEM) + ".md").read_text()

    def test_committed_markdown_states_the_committed_json_findings(self):
        # The envelopes' bytes are in the store, so CI cannot re-derive the record from them;
        # `make_devonly_report.py --pvt --check <fetched envelopes> ...` is the out-of-band freshness check.
        # Here the Markdown must carry the JSON's own conclusions.
        br = self.d["input_referred_shift_attribution"]["sampled_polarity_at_18ns"]
        self.assertIn(br["reading"], self.md)
        sc = self.d["summary"]["td_c"]
        self.assertIn(f"valid at **{sc['full_pex_valid']} of {sc['total_corners']}** corners and has "
                      f"**no value at {sc['full_pex_missing']} of {sc['total_corners']}**", self.md)
        self.assertIn(f"available at **{sc['device_only_to_full_pex_valid']} of {sc['total_corners']}**", self.md)

    def test_stored_inputs_are_fetched_one_entry_at_a_time(self):
        # klayout-tools 0.10.0 has no `artifact get --all`; every published command fetches `MANIFEST#NAME -o FILE`.
        self.assertNotIn("--all", self.md)
        for name in (DEV_PVT_NAME, DEV_PROBE_NAME):
            self.assertIn(f'klt artifact get "manifests/artifacts/comparator-pex-{RUN}.manifest.json#{name}" '
                          f'-o "sim/.work/restore/{name}"', self.md)
        for doc in (PEX / "README.md", PEX / "reports/20261213-issue61-devonly.md"):
            self.assertNotIn("artifact get", "\n".join(l for l in doc.read_text().splitlines() if "--all" in l))

    def test_no_raw_envelope_in_git(self):
        self.assertEqual(sorted(p.name for p in (PEX / "reports").glob("devonly-*batch*.20261213.json")), [])
        self.assertEqual(sorted(p.name for p in (PEX / "reports").glob("devonly-nominal-probe.20261213.json")), [])

    def test_committed_all_45_points_and_hashes(self):
        self.assertEqual(self.d["kind"], "diagnostic-attribution-pvt")
        self.assertEqual(len(self.d["corners"]), 45)
        self.assertTrue(all(c["in_grid"] for c in self.d["corners"]))
        env = self.d["devonly_batch"]
        self.assertEqual((env["status"], env["corner_count"], env["passed"], env["failed"], env["errored"]),
                         ("pass", 45, 45, 0, 0))
        self.assertEqual(env["client_klt_version"], "0.10.0")
        self.assertEqual(env["runner_compatibility"], "match")
        self.assertEqual(len(env["shards"]), 3)
        self.assertTrue(all(s["state"] == "done" and s["exit_code"] == "0" and s["runner_klt_version"] == "0.10.0"
                            for s in env["shards"]))
        self.assertTrue(self.d["probe"]["matches_grid_nominal"])
        self.assertEqual(self.d["probe"]["runner_klt_version"], "0.10.0")
        self.assertEqual(self.d["probe"]["client_klt_version"], "0.10.0")
        entries = {e["name"]: e for e in json.loads(MANIFEST.read_text())["entries"]}
        self.assertEqual(sorted(entries), sorted([DEV_PVT_NAME, DEV_PROBE_NAME]))
        inp = self.d["inputs"]
        self.assertEqual(inp["devonly_pvt"], DEV_PVT_NAME)
        self.assertEqual(inp["probe"], DEV_PROBE_NAME)
        self.assertEqual(inp["devonly_pvt_sha256"], entries[DEV_PVT_NAME]["sha256"])
        self.assertEqual(inp["probe_sha256"], entries[DEV_PROBE_NAME]["sha256"])
        self.assertEqual(env["envelope"], DEV_PVT_NAME)
        self.assertEqual(self.d["probe"]["envelope"], DEV_PROBE_NAME)
        self.assertEqual(inp["pex_grid_sha256"], hashlib.sha256(PEX_GRID.read_bytes()).hexdigest())
        for e in entries.values():
            self.assertTrue(e["uri"].startswith("artifact:"), e["uri"])
        for sha in (inp["devonly_pvt_sha256"], inp["probe_sha256"]):
            self.assertIn(sha[:12], self.md)
        self.assertIn(f"manifests/artifacts/comparator-pex-{RUN}.manifest.json", self.md)

    def test_committed_nominal_matches_20261011_single_corner(self):
        hist = json.loads(HIST_NOMINAL.read_text())["rows"]
        nom = next(c for c in self.d["corners"] if c["corner_id"] == "tt/novdd/27C/params:vdd_val=1.2")
        for m in ("td_a", "td_b", "td_c"):
            self.assertAlmostEqual(nom["delays"][m]["schematic"], hist[m]["schematic"], places=15)
            self.assertAlmostEqual(nom["delays"][m]["device_only"], hist[m]["device_only"], places=15)
            if hist[m]["full_pex"] is None:
                self.assertIsNone(nom["delays"][m]["full_pex"])
            else:
                self.assertAlmostEqual(nom["delays"][m]["full_pex"], hist[m]["full_pex"], places=15)

    def test_committed_delay_attribution_findings(self):
        sa = self.d["summary"]["td_a"]
        sb = self.d["summary"]["td_b"]
        sc = self.d["summary"]["td_c"]
        self.assertEqual((sa["all_three_valid"], sa["device_only_larger_count"], sa["routing_rc_larger_count"]),
                         (45, 45, 0))
        self.assertEqual((sb["all_three_valid"], sb["device_only_larger_count"], sb["routing_rc_larger_count"]),
                         (45, 45, 0))
        self.assertEqual((sc["schematic_valid"], sc["device_only_valid"], sc["full_pex_valid"], sc["full_pex_missing"]),
                         (45, 45, 0, 45))
        ref_a = sa["dr0002_reference"]
        self.assertEqual((ref_a["schematic_exceeds_count"], ref_a["device_only_exceeds_count"],
                          ref_a["full_pex_exceeds_count"], ref_a["crosses_only_with_routing_count"]),
                         (0, 24, 43, 19))
        ref_c = sc["dr0002_reference"]
        self.assertEqual((ref_c["schematic_exceeds_count"], ref_c["device_only_exceeds_count"],
                          ref_c["full_pex_valid_count"]),
                         (0, 30, 0))
        dcf = self.d["state_summary"]["dc_first"]
        self.assertEqual((dcf["schematic"]["low"], dcf["device_only"]["low"], dcf["full_pex"]["high"]),
                         (45, 45, 45))

    def test_committed_disclosures_and_shift_attribution(self):
        sh = self.d["input_referred_shift_attribution"]
        self.assertFalse(sh["quantitative_device_only_shift_attributed"])
        self.assertIn("comparator-offset-transient-mc", sh["existing_paired_shift_source"]["bench"])
        self.assertIn("mc-grid.20261206-b", sh["existing_paired_shift_source"]["record"])
        self.assertTrue(sh["missing_capability"])
        br = sh["sampled_polarity_at_18ns"]
        self.assertEqual((br["schematic_dc_first_low"], br["device_only_dc_first_low"],
                          br["full_pex_dc_first_high"], br["full_pex_db_first_low"]),
                         (45, 45, 45, 45))
        self.assertEqual((br["dc_first_matched_corners"], br["dc_first_device_only_low_full_pex_high"]), (45, 45))
        for bad in ("static threshold >", "strictly inside", "strictly in (", "any corner", "bracket from regeneration"):
            self.assertNotIn(bad, self.md)
            self.assertNotIn(bad, json.dumps(sh))
        self.assertNotIn("deterministic_threshold_bracket_from_regeneration", sh)
        self.assertIn("lumped model", self.d["extraction_scope"])
        self.assertIn("conditional differences", self.md.lower())
        self.assertIn("not an additive", self.md.lower())
        self.assertIn("not compliance evidence", self.md.lower())
        self.assertIn("mc-grid.20261206-b", self.md)
        self.assertIn("no value", self.md)
        self.assertIn("18 ns", self.md)


if __name__ == "__main__":
    unittest.main()
