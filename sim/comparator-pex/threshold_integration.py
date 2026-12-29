"""Standalone PEX comparison with klt, ngspice and the pinned SG13G2 models."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import make_threshold as mt
import make_threshold_report as mtr

PEX = Path(__file__).resolve().parent


class ThresholdIntegration(unittest.TestCase):
    def test_pex_direct_matches_standalone_at_review_input(self):
        """Run the reviewer’s sensitive input through the mode sweep and a standalone latch."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            req = mt.request("pex", "nominal")
            params = req["corners"]["params"]
            params["vstart_mv"] = [-0.478125] * len(mt.MODES)

            def run(name):
                path = tmp / f"{name}.json"
                path.write_text(json.dumps(req))
                result = subprocess.run(["klt", "sim", str(path), "--backend", "local", "--format", "json"],
                                        check=True, stdout=subprocess.PIPE)
                corners = json.loads(result.stdout)["corners"]
                return [mtr.corner_values(c) for c in corners]

            req["netlist"] = str(PEX / "dut" / "tb_threshold.pex.sp")
            direct, injected, swapped = run("modes")
            # Standalone direct wiring with neither the series source nor the mode selector.
            body = mt.bench("pex").replace(mt.LEGS["pex"], str((PEX / "dut" / mt.LEGS["pex"]).resolve()))
            body = body.replace(".param mode=0\n.param polarity={1-2*(mode==2)}", ".param polarity=1")
            (tmp / "standalone.sp").write_text(body.split(".if")[0] + body.split(".else")[1].replace(".endif\n", ""))
            req["netlist"] = "standalone.sp"
            del params["mode"]
            params["vstart_mv"] = [-0.478125]
            params["vdd_val"] = [1.2]
            standalone, = run("standalone")
            for values in (direct, standalone):
                self.assertEqual(values["precision"], mt.PRECISION_CHECK)
                self.assertAlmostEqual(values["v0"] * 1e3, -0.478125)
                self.assertIs(mtr.decision(values["c0"], values["d0"]), False,
                              [(v["c0"], v["d0"]) for v in (direct, standalone, injected, swapped)])
            self.assertEqual(mtr.decision(direct["c0"], direct["d0"]), mtr.decision(standalone["c0"], standalone["d0"]))
            self.assertIs(mtr.decision(injected["c0"], injected["d0"]), True)
            self.assertIs(mtr.decision(swapped["c0"], swapped["d0"]), True)


if __name__ == "__main__":
    unittest.main()
