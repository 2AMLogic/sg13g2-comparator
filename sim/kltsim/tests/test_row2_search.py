"""Issue #665 search driver: the planned inputs are bench overrides only."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import run_row2_search as rs  # noqa: E402

from kltsim import build as build_mod  # noqa: E402
from kltsim import grade as grade_mod  # noqa: E402
from kltsim import sizesweep as sw  # noqa: E402

ROOT = Path("/nonexistent-row2-search")


class PlanTests(unittest.TestCase):
    def test_w10_base_matches_the_measured_candidate(self):
        self.assertEqual(rs._candidate()["geometry"], rs.W10)
        self.assertEqual(rs.W10["XM1.w"], "8u")
        self.assertEqual(rs.W10["XM5.w"], "10u")

    def test_noise_parts_tile_the_screen_grid_once(self):
        files = rs.plan_noise(ROOT, "p10")
        seen = []
        for path, data in files:
            if not path.name.endswith(".request.json"):
                continue
            corners = json.loads(data)["corners"]
            seen += [sw._pt(p, v, t) for p in corners["process"]
                     for v in corners["supply_v"]["vsup"] for t in corners["temperature_c"]]
        self.assertEqual(sorted(seen), sorted(sw.EXPECTED_POINTS))

    def test_bodies_declare_the_override_and_leave_the_dut_file_alone(self):
        dut = build_mod.REPO_ROOT / "design" / "comparator.spice"
        before = dut.read_bytes()
        body = next(d for p, d in rs.plan_full(ROOT, "p10")
                    if p.name == "kickback.body.spice").decode()
        self.assertEqual(build_mod.extract_geometry(body), rs.CANDIDATES["p10"]["geometry"])
        self.assertEqual(dut.read_bytes(), before)

    def test_full_plan_covers_the_graded_grid_and_the_qualified_kickback(self):
        files = dict((p.name, d) for p, d in rs.plan_full(ROOT, "p10"))
        regen = json.loads(files["regeneration.request.json"])
        self.assertEqual(regen["corners"],
                         grade_mod._expected_request(rs.REGENERATION, "regeneration")["corners"])
        init = json.loads(files["kickback-init.request.json"])
        self.assertEqual(init["netlist"], "kickback-init.body.spice")
        self.assertIn("Sinit_", files["kickback-init.body.spice"].decode())


if __name__ == "__main__":
    unittest.main()
