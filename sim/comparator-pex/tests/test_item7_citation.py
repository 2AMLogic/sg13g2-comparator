"""Issue #61: the T1 item 7 citation, the `klt pex` report it names and that report's inputs agree.

`klt signoff` reports a failing envelope as `check_failed` whatever the manifest's `content_hash` says, so for
item 7 the native grader cannot show whether the pin is right. These checks close that gap the way
`sim/characterize.sh report check` does for item 8: the pinned hash must equal the envelope's own
`provenance.input.content_hash` and re-hash the layout it names, every schematic-side input the envelope
records must re-hash to its recorded digest, and the envelope must be at the klt build that minted it.

That build is `MINTED`, klt 0.9.2: the repo pin from #438 until #654 moved it to 0.10.0 without re-running
this report. It is stated here as the dated fact it is rather than read back from `manifests/klt-pin.json`.
"""
import hashlib
import json
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PEX = REPO / "sim/comparator-pex"
MINTED = {"klt_version": "0.9.2", "klt_commit": "046ba74652fc096bd97071fc3237f7159dd40183"}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class Item7Citation(unittest.TestCase):
    def setUp(self):
        manifest = json.loads((REPO / "manifests/sg13g2-comparator.json").read_text())
        self.cite = manifest["evidence"]["7"]
        self.env = json.loads((REPO / self.cite["file"]).read_text())

    def repo_file(self, ref):
        self.assertEqual(ref["scope"], "repo", ref)
        return REPO / ref["path"]

    def test_cited_report_is_a_full_grid_pex_envelope(self):
        env = self.env
        self.assertIsInstance(env["delta"], list)  # the grader's `pex` recognition rule
        self.assertIn("reference_netlist", env)
        self.assertEqual((env["schema_version"], env["corner_count"]), (2, 45))
        self.assertEqual(len(env["delta"]),
                         sum(tb["corner_count"] * len(tb["measurement_names"]) for tb in env["testbenches"]))
        self.assertEqual(env["passed"] + env["failed"] + env["errored"], len(env["delta"]))
        self.assertEqual(env["errored"], len(env["coverage"]["skipped"]))
        self.assertEqual(env["coverage"]["nothing_checked"], False)
        self.assertEqual((env["schematic_failed"], env["backend_failure"], env["unfinished"]), (0, None, []))
        self.assertEqual(self.cite["file"], "sim/comparator-pex/reports/pex.grid.pvt.20261206.json")

    def test_pin_is_the_layout_hash(self):
        pin = self.cite["content_hash"]
        self.assertEqual(pin, self.env["provenance"]["input"]["content_hash"])
        self.assertEqual(self.env["provenance"]["input"]["role"], "layout")
        self.assertEqual("sha256:" + sha256(self.repo_file(self.env["layout"])), pin)

    def test_report_is_at_the_client_that_minted_it(self):
        self.assertEqual(self.env["provenance"]["klt_version"], MINTED["klt_version"])
        self.assertEqual(self.env["provenance"]["klt_git_commit"], MINTED["klt_commit"])

    def test_schematic_side_inputs_rehash(self):
        env = self.env
        for tb in env["testbenches"]:
            for role in ("request", "netlist", "schematic_netlist"):
                self.assertEqual("sha256:" + sha256(self.repo_file(tb[role])), tb[f"{role}_sha256"], role)
            self.assertTrue(tb["request"]["path"].startswith("sim/comparator-pex/requests/"), tb["request"])
        self.assertEqual("sha256:" + sha256(self.repo_file(env["reference_netlist"])),
                         env["reference_netlist_sha256"])
        self.assertEqual(sorted(tb["request"]["path"].split("/")[-1] for tb in env["testbenches"]),
                         ["kickback.pvt.json", "regeneration.pvt.json"])

    def test_extracted_side_is_the_committed_layout(self):
        env = self.env
        ex = env["extraction"]
        self.assertEqual((ex["deck"], ex["device_count"], ex["net_count"]), ("sg13g2", 64, 18))
        self.assertEqual(env["body_bias"]["status"], "biased")
        self.assertEqual((env["body_bias"]["unbiased_device_count"], env["body_bias"]["unbiased_nets"]), (0, []))
        for key in ("resistance", "capacitance", "coupling", "frequency"):
            self.assertTrue(ex["model"][key])
        self.assertEqual(ex["critical_nets"], [])  # no lateral coupling was modelled
        self.assertEqual(ex["distributed_rc"], False)
        earlier = json.loads((PEX / "reports/batch-extracted-grid.regeneration.20261031.json").read_text())
        self.assertEqual(ex["netlist_sha256"], earlier["extracted_netlist_sha256"])
        self.assertEqual(env["model_mismatch"]["kind"], "count_only")

    def test_signoff_report_keeps_item_7_unmet_check_failed(self):
        report = json.loads((REPO / "manifests/t1-signoff-report.json").read_text())
        item = next(i for i in report["items"] if i["id"] == 7)
        self.assertEqual((item["status"], item["reason"]), ("unmet", "check_failed"))
        self.assertIsNone(item["citation"])


if __name__ == "__main__":
    unittest.main()
