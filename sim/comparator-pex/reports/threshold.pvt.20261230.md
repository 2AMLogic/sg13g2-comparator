# Static switching threshold of the whole latch: schematic, device-only, full PEX (issue #662) -- DIAGNOSTIC

**Diagnostic only. This is not compliance evidence for Row 1** or any other row, not a statistic and not a sigma: deterministic mismatch-off transients, one value per corner. DR-0002 bounds and the T1 verdicts are unchanged.

## Method

Bench `dut/tb_threshold.<leg>.sp` (`make_threshold.py`); the three legs differ in the `.include` line only. At each PVT point, a (direct), p (injected) and s (swapped) run in separate transients, each with one latch and its own substrate. Bisection of `vd = vinp - vinn` uses one reset-and-evaluate clock cycle per decision, final step 0.025 mV. Each threshold is the midpoint of the bracket between the highest tested `vd` that read low and the lowest that read high (latch core and `dout` must agree). Same sign as `vos_mv` of the Monte-Carlo offset bench. Measured endpoints must enclose a positive interval no wider than 0.05 mV before rounding. Quantisation: each threshold is at most +-0.025 mV, each difference of two thresholds +-0.05 mV. Solver: maximum time step 100 ps, `.options reltol=1e-4 vntol=1e-9 abstol=1e-13`. Each passing transient returned the full precision check with `set measureprec=15`.

## Result

| Threshold (mV), 45 corners | min .. max (mean, valid points) |
|---|---|
| schematic | +0.000 .. +0.000 (mean +0.000, n = 45) |
| device-only | +0.000 .. +0.000 (mean +0.000, n = 45) |
| full PEX | -0.725 .. -0.375 (mean -0.515, n = 45) |

| Shift (mV), per corner | min .. max (mean, valid points) |
|---|---|
| schematic -> device-only | -0.000 .. +0.000 (mean +0.000, n = 45) |
| device-only -> full PEX | -0.725 .. -0.375 (mean -0.515, n = 45) |
| schematic -> full PEX (total) | -0.725 .. -0.375 (mean -0.515, n = 45) |

**Comparison with the paired Monte-Carlo shift** (mean -0.91 mV, -1.3 to -0.45 mV over 45 corners; N = 60, 3 mV staircase): the deterministic total has mean -0.515 mV, +0.395 mV from it. The two are different quantities (a mismatch-off threshold and a mean over mismatch draws), so this is a comparison, not a validation. The two increments are conditional differences in a nonlinear circuit, not an additive decomposition; the device-only step changes finger count and junction geometry together.

## Controls

Positive: +0.5 mV in series with `vinp` must move the threshold by -0.5 mV to within the measured direct bracket width. Negative: with the inputs swapped the threshold must reverse sign and match the magnitude within that width where the direct magnitude exceeds it; elsewhere the swapped value must also lie within that width of 0, and no sign reversal is claimed.

| Leg | positive pass / fail / unresolved | positive shift (mV) | sign reversal pass / fail | within one bracket of 0 (no reversal claimed) pass / fail | negative unresolved |
|---|---|---|---|---|---|
| schematic | 45 / 0 / 0 | -0.500 .. -0.500 (mean -0.500, n = 45) | 0 / 0 | 45 / 0 | 0 |
| device-only | 45 / 0 / 0 | -0.500 .. -0.500 (mean -0.500, n = 45) | 0 / 0 | 45 / 0 | 0 |
| full PEX | 45 / 0 / 0 | -0.500 .. -0.475 (mean -0.499, n = 45) | 45 / 0 | 0 / 0 | 0 |

## Numerics and history checks (tt / 27 C / 1.20 V)

`nominal`: the grid settings run alone. `fine`: maximum time step 20 ps. `history`: first tested point -0.7875 mV instead of 0.0125 mV.

| Leg | check | a / p / s brackets (mV) | 45-corner grid a / p / s midpoints (mV) |
|---|---|---|---|
| schematic | nominal | [-0.012500, +0.012500] / [-0.512500, -0.487500] / [-0.012500, +0.012500] | +0.000 / -0.500 / +0.000 |
| schematic | fine | [-0.012500, +0.012500] / [-0.512500, -0.487500] / [-0.012500, +0.012500] | +0.000 / -0.500 / +0.000 |
| schematic | history | [-0.012500, +0.012500] / [-0.512525, -0.487525] / [-0.012500, +0.012500] | +0.000 / -0.500 / +0.000 |
| device-only | nominal | [-0.012500, +0.012500] / [-0.512500, -0.487500] / [-0.012500, +0.012500] | +0.000 / -0.500 / +0.000 |
| device-only | fine | [-0.012500, +0.012500] / [-0.512500, -0.487500] / [-0.012500, +0.012500] | +0.000 / -0.500 / +0.000 |
| device-only | history | [-0.012500, +0.012500] / [-0.512500, -0.487500] / [-0.012500, +0.012500] | +0.000 / -0.500 / +0.000 |
| full PEX | nominal | [-0.487465, -0.462465] / [-0.987500, -0.962500] / [+0.462500, +0.487500] | -0.475 / -0.975 / +0.475 |
| full PEX | fine | [-0.487500, -0.462500] / [-0.987500, -0.962500] / [+0.462500, +0.487500] | -0.475 / -0.975 / +0.475 |
| full PEX | history | [-0.487516, -0.462516] / [-0.987500, -0.962500] / [+0.462500, +0.487500] | -0.475 / -0.975 / +0.475 |

## Unresolved points

None: every corner, leg and instance has a valid bracket.

## Per corner (mV)

Brackets are `[lo, hi]` of the direct instance: `lo` read low, `hi` read high.

| Corner | schematic | device-only | full PEX | sch -> dev | dev -> pex | total |
|---|---|---|---|---|---|---|
| `tt/novdd/-40C/params:vdd_val=1.08` | [-0.012465, +0.012500] | [-0.012482, +0.012500] | [-0.437500, -0.412500] | -0.000 | -0.425 | -0.425 |
| `tt/novdd/-40C/params:vdd_val=1.2` | [-0.012484, +0.012500] | [-0.012500, +0.012500] | [-0.412500, -0.387500] | -0.000 | -0.400 | -0.400 |
| `tt/novdd/-40C/params:vdd_val=1.32` | [-0.012464, +0.012500] | [-0.012500, +0.012500] | [-0.387475, -0.362475] | -0.000 | -0.375 | -0.375 |
| `tt/novdd/27C/params:vdd_val=1.08` | [-0.012500, +0.012500] | [-0.012478, +0.012500] | [-0.537500, -0.512500] | +0.000 | -0.525 | -0.525 |
| `tt/novdd/27C/params:vdd_val=1.2` | [-0.012500, +0.012500] | [-0.012500, +0.012500] | [-0.487465, -0.462465] | -0.000 | -0.475 | -0.475 |
| `tt/novdd/27C/params:vdd_val=1.32` | [-0.012500, +0.012500] | [-0.012484, +0.012500] | [-0.487484, -0.462484] | +0.000 | -0.475 | -0.475 |
| `tt/novdd/125C/params:vdd_val=1.08` | [-0.012469, +0.012500] | [-0.012500, +0.012500] | [-0.712466, -0.687466] | -0.000 | -0.700 | -0.700 |
| `tt/novdd/125C/params:vdd_val=1.2` | [-0.012500, +0.012500] | [-0.012485, +0.012500] | [-0.662500, -0.637500] | +0.000 | -0.650 | -0.650 |
| `tt/novdd/125C/params:vdd_val=1.32` | [-0.012466, +0.012500] | [-0.012500, +0.012500] | [-0.637476, -0.612476] | -0.000 | -0.625 | -0.625 |
| `ff/novdd/-40C/params:vdd_val=1.08` | [-0.012500, +0.012500] | [-0.012486, +0.012500] | [-0.437471, -0.412471] | +0.000 | -0.425 | -0.425 |
| `ff/novdd/-40C/params:vdd_val=1.2` | [-0.012469, +0.012500] | [-0.012500, +0.012500] | [-0.412470, -0.387470] | -0.000 | -0.400 | -0.400 |
| `ff/novdd/-40C/params:vdd_val=1.32` | [-0.012500, +0.012500] | [-0.012500, +0.012500] | [-0.387500, -0.362500] | -0.000 | -0.375 | -0.375 |
| `ff/novdd/27C/params:vdd_val=1.08` | [-0.012500, +0.012500] | [-0.012500, +0.012500] | [-0.537484, -0.512484] | -0.000 | -0.525 | -0.525 |
| `ff/novdd/27C/params:vdd_val=1.2` | [-0.012469, +0.012500] | [-0.012500, +0.012500] | [-0.512468, -0.487468] | -0.000 | -0.500 | -0.500 |
| `ff/novdd/27C/params:vdd_val=1.32` | [-0.012476, +0.012500] | [-0.012468, +0.012500] | [-0.487500, -0.462500] | +0.000 | -0.475 | -0.475 |
| `ff/novdd/125C/params:vdd_val=1.08` | [-0.012500, +0.012500] | [-0.012500, +0.012500] | [-0.737485, -0.712485] | -0.000 | -0.725 | -0.725 |
| `ff/novdd/125C/params:vdd_val=1.2` | [-0.012500, +0.012500] | [-0.012500, +0.012500] | [-0.687480, -0.662480] | +0.000 | -0.675 | -0.675 |
| `ff/novdd/125C/params:vdd_val=1.32` | [-0.012500, +0.012500] | [-0.012500, +0.012500] | [-0.662500, -0.637500] | +0.000 | -0.650 | -0.650 |
| `ss/novdd/-40C/params:vdd_val=1.08` | [-0.012477, +0.012500] | [-0.012479, +0.012500] | [-0.412500, -0.387500] | -0.000 | -0.400 | -0.400 |
| `ss/novdd/-40C/params:vdd_val=1.2` | [-0.012477, +0.012500] | [-0.012500, +0.012500] | [-0.387500, -0.362500] | -0.000 | -0.375 | -0.375 |
| `ss/novdd/-40C/params:vdd_val=1.32` | [-0.012481, +0.012500] | [-0.012471, +0.012500] | [-0.387500, -0.362500] | +0.000 | -0.375 | -0.375 |
| `ss/novdd/27C/params:vdd_val=1.08` | [-0.012476, +0.012500] | [-0.012500, +0.012500] | [-0.512500, -0.487500] | -0.000 | -0.500 | -0.500 |
| `ss/novdd/27C/params:vdd_val=1.2` | [-0.012474, +0.012500] | [-0.012500, +0.012500] | [-0.487478, -0.462478] | -0.000 | -0.475 | -0.475 |
| `ss/novdd/27C/params:vdd_val=1.32` | [-0.012500, +0.012500] | [-0.012500, +0.012500] | [-0.462473, -0.437473] | -0.000 | -0.450 | -0.450 |
| `ss/novdd/125C/params:vdd_val=1.08` | [-0.012500, +0.012500] | [-0.012465, +0.012500] | [-0.687500, -0.662500] | +0.000 | -0.675 | -0.675 |
| `ss/novdd/125C/params:vdd_val=1.2` | [-0.012476, +0.012500] | [-0.012488, +0.012500] | [-0.637500, -0.612500] | -0.000 | -0.625 | -0.625 |
| `ss/novdd/125C/params:vdd_val=1.32` | [-0.012500, +0.012500] | [-0.012500, +0.012500] | [-0.612500, -0.587500] | -0.000 | -0.600 | -0.600 |
| `fs/novdd/-40C/params:vdd_val=1.08` | [-0.012500, +0.012500] | [-0.012500, +0.012500] | [-0.437500, -0.412500] | +0.000 | -0.425 | -0.425 |
| `fs/novdd/-40C/params:vdd_val=1.2` | [-0.012500, +0.012500] | [-0.012480, +0.012500] | [-0.412483, -0.387483] | +0.000 | -0.400 | -0.400 |
| `fs/novdd/-40C/params:vdd_val=1.32` | [-0.012500, +0.012500] | [-0.012500, +0.012500] | [-0.387500, -0.362500] | -0.000 | -0.375 | -0.375 |
| `fs/novdd/27C/params:vdd_val=1.08` | [-0.012468, +0.012500] | [-0.012500, +0.012500] | [-0.537500, -0.512500] | -0.000 | -0.525 | -0.525 |
| `fs/novdd/27C/params:vdd_val=1.2` | [-0.012500, +0.012500] | [-0.012500, +0.012500] | [-0.487481, -0.462481] | -0.000 | -0.475 | -0.475 |
| `fs/novdd/27C/params:vdd_val=1.32` | [-0.012467, +0.012500] | [-0.012465, +0.012500] | [-0.462500, -0.437500] | +0.000 | -0.450 | -0.450 |
| `fs/novdd/125C/params:vdd_val=1.08` | [-0.012500, +0.012500] | [-0.012474, +0.012500] | [-0.712486, -0.687486] | +0.000 | -0.700 | -0.700 |
| `fs/novdd/125C/params:vdd_val=1.2` | [-0.012500, +0.012500] | [-0.012464, +0.012500] | [-0.662500, -0.637500] | +0.000 | -0.650 | -0.650 |
| `fs/novdd/125C/params:vdd_val=1.32` | [-0.012500, +0.012500] | [-0.012472, +0.012500] | [-0.637466, -0.612466] | +0.000 | -0.625 | -0.625 |
| `sf/novdd/-40C/params:vdd_val=1.08` | [-0.012485, +0.012500] | [-0.012500, +0.012500] | [-0.437500, -0.412500] | -0.000 | -0.425 | -0.425 |
| `sf/novdd/-40C/params:vdd_val=1.2` | [-0.012470, +0.012500] | [-0.012468, +0.012500] | [-0.412500, -0.387500] | +0.000 | -0.400 | -0.400 |
| `sf/novdd/-40C/params:vdd_val=1.32` | [-0.012471, +0.012500] | [-0.012483, +0.012500] | [-0.387500, -0.362500] | -0.000 | -0.375 | -0.375 |
| `sf/novdd/27C/params:vdd_val=1.08` | [-0.012479, +0.012500] | [-0.012472, +0.012500] | [-0.537500, -0.512500] | +0.000 | -0.525 | -0.525 |
| `sf/novdd/27C/params:vdd_val=1.2` | [-0.012500, +0.012500] | [-0.012500, +0.012500] | [-0.487470, -0.462470] | -0.000 | -0.475 | -0.475 |
| `sf/novdd/27C/params:vdd_val=1.32` | [-0.012500, +0.012500] | [-0.012500, +0.012500] | [-0.487500, -0.462500] | +0.000 | -0.475 | -0.475 |
| `sf/novdd/125C/params:vdd_val=1.08` | [-0.012500, +0.012500] | [-0.012500, +0.012500] | [-0.712500, -0.687500] | -0.000 | -0.700 | -0.700 |
| `sf/novdd/125C/params:vdd_val=1.2` | [-0.012500, +0.012500] | [-0.012500, +0.012500] | [-0.662486, -0.637486] | -0.000 | -0.650 | -0.650 |
| `sf/novdd/125C/params:vdd_val=1.32` | [-0.012500, +0.012500] | [-0.012465, +0.012500] | [-0.662465, -0.637465] | +0.000 | -0.650 | -0.650 |

## Inputs

Raw envelopes and invocation records are in the artifact store (`manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json`). Each invocation binds the submitted request and envelope by SHA-256. The reducer verified the plain `mos_<process>` section for each process.

The model files column combines the source hashes of `cornerMOSlv.lib` and its includes with the names and hashes of the OSDI binaries in ngspice preload order. For batch runs the reducer checks each staged library file and the executed preload list on every worker.

| envelope | SHA-256 | request SHA-256 | model files SHA-256 | where | jobs | klt | status |
|---|---|---|---|---|---|---|---|
| `schematic.pvt.json` | `2adcf262e8678216...` | `68671108204994f4...` | `bae95319258d077dcbb8149500ae7bad59b75c8b28dc47bb622d35158be6326e` | batch | `klt-sim-b91ffb23bbc9` | 0.10.16.dev640+g35755b02c3cb | pass |
| `devonly.pvt.json` | `4dc05b9d280e2386...` | `f62e9ad2dd9699d3...` | `bae95319258d077dcbb8149500ae7bad59b75c8b28dc47bb622d35158be6326e` | batch | `klt-sim-844b4fe394bf` | 0.10.16.dev640+g35755b02c3cb | pass |
| `pex.pvt.json` | `046321e898a9a3bf...` | `77c0b5b3d62c1a82...` | `bae95319258d077dcbb8149500ae7bad59b75c8b28dc47bb622d35158be6326e` | batch | `klt-sim-f2fa83a133b4` | 0.10.16.dev640+g35755b02c3cb | pass |
| `schematic.nominal.json` | `4c55002b33bb9284...` | `6b49f1b75f280f83...` | `bae95319258d077dcbb8149500ae7bad59b75c8b28dc47bb622d35158be6326e` | local | - | 0.10.16.dev523+ga2ac7af09349 | pass |
| `schematic.fine.json` | `40304b8ac8e153c7...` | `7ef9115b92e9ccc2...` | `bae95319258d077dcbb8149500ae7bad59b75c8b28dc47bb622d35158be6326e` | local | - | 0.10.16.dev523+ga2ac7af09349 | pass |
| `schematic.history.json` | `ca7b3388a3c75401...` | `5edaef28482bffec...` | `bae95319258d077dcbb8149500ae7bad59b75c8b28dc47bb622d35158be6326e` | local | - | 0.10.16.dev523+ga2ac7af09349 | pass |
| `devonly.nominal.json` | `2661d97b8bd6a966...` | `87153ffd72885827...` | `bae95319258d077dcbb8149500ae7bad59b75c8b28dc47bb622d35158be6326e` | local | - | 0.10.16.dev523+ga2ac7af09349 | pass |
| `devonly.fine.json` | `712df7eb6bd85051...` | `547d3864ac7f03d2...` | `bae95319258d077dcbb8149500ae7bad59b75c8b28dc47bb622d35158be6326e` | local | - | 0.10.16.dev523+ga2ac7af09349 | pass |
| `devonly.history.json` | `ad552cd01a64fcef...` | `e3c216742ec5aeea...` | `bae95319258d077dcbb8149500ae7bad59b75c8b28dc47bb622d35158be6326e` | local | - | 0.10.16.dev523+ga2ac7af09349 | pass |
| `pex.nominal.json` | `7c027c51d6426339...` | `70a9c1a613fe0adb...` | `bae95319258d077dcbb8149500ae7bad59b75c8b28dc47bb622d35158be6326e` | local | - | 0.10.16.dev640+g35755b02c3cb | pass |
| `pex.fine.json` | `f95ae73a01277d9c...` | `a5232e0536470f9f...` | `bae95319258d077dcbb8149500ae7bad59b75c8b28dc47bb622d35158be6326e` | local | - | 0.10.16.dev640+g35755b02c3cb | pass |
| `pex.history.json` | `639a2c337e82b108...` | `d7c45147a86829a4...` | `bae95319258d077dcbb8149500ae7bad59b75c8b28dc47bb622d35158be6326e` | local | - | 0.10.16.dev640+g35755b02c3cb | pass |

Verify freshness (read-only):

```sh
mkdir -p sim/.work/t662 && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/schematic.pvt.json" -o "sim/.work/t662/schematic.pvt.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/schematic.pvt.invocation.json" -o "sim/.work/t662/schematic.pvt.invocation.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/devonly.pvt.json" -o "sim/.work/t662/devonly.pvt.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/devonly.pvt.invocation.json" -o "sim/.work/t662/devonly.pvt.invocation.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/pex.pvt.json" -o "sim/.work/t662/pex.pvt.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/pex.pvt.invocation.json" -o "sim/.work/t662/pex.pvt.invocation.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/schematic.nominal.json" -o "sim/.work/t662/schematic.nominal.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/schematic.nominal.invocation.json" -o "sim/.work/t662/schematic.nominal.invocation.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/schematic.fine.json" -o "sim/.work/t662/schematic.fine.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/schematic.fine.invocation.json" -o "sim/.work/t662/schematic.fine.invocation.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/schematic.history.json" -o "sim/.work/t662/schematic.history.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/schematic.history.invocation.json" -o "sim/.work/t662/schematic.history.invocation.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/devonly.nominal.json" -o "sim/.work/t662/devonly.nominal.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/devonly.nominal.invocation.json" -o "sim/.work/t662/devonly.nominal.invocation.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/devonly.fine.json" -o "sim/.work/t662/devonly.fine.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/devonly.fine.invocation.json" -o "sim/.work/t662/devonly.fine.invocation.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/devonly.history.json" -o "sim/.work/t662/devonly.history.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/devonly.history.invocation.json" -o "sim/.work/t662/devonly.history.invocation.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/pex.nominal.json" -o "sim/.work/t662/pex.nominal.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/pex.nominal.invocation.json" -o "sim/.work/t662/pex.nominal.invocation.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/pex.fine.json" -o "sim/.work/t662/pex.fine.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/pex.fine.invocation.json" -o "sim/.work/t662/pex.fine.invocation.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/pex.history.json" -o "sim/.work/t662/pex.history.json" && klt artifact get "manifests/artifacts/comparator-pex-20261230-issue662-threshold.manifest.json#sim/comparator-pex/reports/20261230-issue662-threshold/pex.history.invocation.json" -o "sim/.work/t662/pex.history.invocation.json" && \
python3 sim/comparator-pex/make_threshold_report.py --check sim/.work/t662 sim/comparator-pex/reports/threshold.pvt.20261230
```
