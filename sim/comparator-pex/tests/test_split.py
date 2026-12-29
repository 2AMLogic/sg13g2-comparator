"""Issue #686: the finger/junction split netlists obey the written scaling rule
(stdlib only; no PDK, ngspice or klt).

    python3 -m unittest discover -s sim/comparator-pex/tests -p 'test_*.py'
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent))
import make_split as ms  # noqa: E402

DUT = HERE.parent / "dut"


def card_totals(sch, fmap, cards):
    """(transistor, net) -> [AS+AD, PS+PD] of a netlist's cards."""
    owner = {f["name"]: name for name, fs in fmap.items() for f in fs}
    return {(name, net): v
            for name in sch
            for net, v in ms.totals([c for c in cards if owner.get(c["name"], c["name"]) == name]).items()}


class Split(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sch = ms.schematic_cards()
        cls.drawn = ms.cards(ms.DEVONLY)
        cls.fmap = ms.finger_map(cls.sch, cls.drawn)

    def assert_totals(self, got, want):
        self.assertEqual(set(got), set(want))
        for key in want:
            for g, w in zip(got[key], want[key]):
                self.assertAlmostEqual(g, w, places=6, msg=key)

    def test_all_64_fingers_map_onto_24_transistors(self):
        self.assertEqual((len(self.sch), sum(map(len, self.fmap.values()))), (24, 64))

    def test_64_fingers_carry_the_schematic_junctions_per_transistor_and_net(self):
        cards = ms.cards(DUT / "comparator.fingers64_schjunc.sp")
        self.assertEqual(len(cards), 64)
        want = {(n, net): list(ms.schematic_junction(c))
                for n, c in self.sch.items() for net in (c["nodes"][0], c["nodes"][2])}
        self.assert_totals(card_totals(self.sch, self.fmap, cards), want)
        drawn = {c["name"]: c for c in self.drawn}
        for c in cards:
            self.assertEqual((c["nodes"], c["p"]["w"], c["p"]["l"]),
                             (drawn[c["name"]]["nodes"], drawn[c["name"]]["p"]["w"], drawn[c["name"]]["p"]["l"]))

    def test_24_fingers_carry_the_drawn_junctions_per_transistor_and_net(self):
        cards = ms.cards(DUT / "comparator.fingers24_drawnjunc.sp")
        self.assertEqual([c["name"] for c in cards], list(self.sch))
        self.assert_totals(card_totals(self.sch, self.fmap, cards),
                           card_totals(self.sch, self.fmap, self.drawn))

    def test_drawn_totals_match_the_issue_record(self):
        total = card_totals(self.sch, self.fmap, self.drawn).values()
        self.assertAlmostEqual(sum(v[0] for v in total), 109.5, places=1)
        self.assertAlmostEqual(sum(v[1] for v in total), 528.0, places=1)

    def test_groups_cover_every_transistor_once(self):
        self.assertEqual(sorted(n for g in ms.GROUPS.values() for n in g), sorted(self.sch))
        self.assertEqual(sum(len(g) == 2 for g in ms.GROUPS.values()), 11)

    def test_generated_files_are_current(self):
        for path, text in ms.build().items():
            self.assertEqual(path.read_text(), text, path.name)

    def test_restoring_one_group_changes_only_that_group(self):
        base = ms.netlist("t", {}).splitlines()
        one = ms.netlist("t", {n: "schematic" for n in ms.GROUPS["M1_M2"]}).splitlines()
        self.assertEqual(len(base) - len(one), 8 - 2)
        self.assertEqual({l.split()[0] for l in set(one) - set(base)}, {"XM1", "XM2"})

    def test_sharing_only_removes_junction(self):
        for name in self.sch:
            shared = ms.totals(ms.cards_from(ms.variant_cards(self.sch, self.fmap, name, "share")))
            for net, (a, p) in ms.totals(self.fmap[name]).items():
                self.assertLessEqual(shared[net][0], a + 1e-9)
                self.assertLessEqual(shared[net][1], p + 1e-9)

    def test_decks(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "d"
            ms.write_decks(out)
            req = json.loads((out / "request.json").read_text())
            self.assertEqual(len(req["decks"]), len(ms.variants()) * len(ms.SLOW))
            deck = (out / "base__ss_-40_1.32.sp").read_text()
            for line in (".include base.dut.sp", ".param vdd_val=1.32", ".temp -40", ".tran 5p 60n"):
                self.assertIn(line, deck)
            self.assertIn('cornerMOSlv.lib" mos_ss', deck)

    def test_followup_changes_only_the_mirror(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "d"
            ms.write_decks(out, ("MT", "M1_M2", "M3_M4"))
            probe = (out / "base.mirror2x5__ss_-40_1.32.sp").read_text()
            self.assertEqual((probe.count("w=10u"), probe.count("XMB1 "), probe.count("XMB2 ")), (0, 1, 1))
            self.assertEqual((out / "base.mirror2x5.dut.sp").read_text().splitlines()[2:],
                             ms.netlist("t", {}).splitlines()[2:])


if __name__ == "__main__":
    unittest.main()
