import json
import subprocess
import sys
import unittest
from pathlib import Path

PEX = Path(__file__).resolve().parents[1]
# Latest roll-up. Older stems are append-only history; they were fresh when written and are not re-checked.
STEM = PEX / "reports" / "mc-rollup.20261206"


class McRollup(unittest.TestCase):
    def test_committed_rollup_is_fresh(self):
        r = subprocess.run([sys.executable, str(PEX / "make_mc_rollup.py"), "--check", str(STEM)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_no_verdict_and_bounds_unchanged(self):
        d = json.loads(STEM.with_name(STEM.name + ".json").read_text())
        self.assertEqual(d["bounds_quoted"]["offset_3sigma_target_mv"], 15.0)
        self.assertEqual(d["bounds_quoted"]["noise_target_mv_rms"], 1.0)
        for e in d["offset"]["points"] + d["noise"]["points"]:
            self.assertLessEqual(e["n_compared"], e["n_requested"])
            if e["usable"] and "n_distinct_schematic" in e:
                self.assertLessEqual(e["n_distinct_schematic"], e["n_compared"])
                self.assertLessEqual(e["n_distinct_extracted"], e["n_compared"])

    def test_every_point_keeps_its_record_with_the_most_distinct_noise_trials(self):
        d = json.loads(STEM.with_name(STEM.name + ".json").read_text())
        self.assertEqual((d["offset"]["points_with_data"], d["noise"]["points_with_data"]), (45, 45))
        self.assertTrue(all(e["file"].endswith("-n80.20261206.json") for e in d["noise"]["points"]))
        self.assertEqual(len(d["noise"]["superseded"]), 13)
        most = max(min(s["n_distinct_schematic"], s["n_distinct_extracted"])
                   for s in d["noise"]["superseded"] if s["n_distinct_schematic"] is not None)
        least = min(min(e["n_distinct_schematic"], e["n_distinct_extracted"]) for e in d["noise"]["points"])
        self.assertLess(most, least)
        unresolved = [e["point"] for e in d["noise"]["points"] if not e["ext_slope_resolved"]]
        self.assertEqual(unresolved, ["ss/-40C/1.08V", "ss/-40C/1.20V", "ss/-40C/1.32V"])
        self.assertEqual(d["noise"]["points_with_resolved_slopes"], 42)

    def test_refuses_overwrite(self):
        r = subprocess.run([sys.executable, str(PEX / "make_mc_rollup.py"), str(STEM)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
