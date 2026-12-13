# 45-corner extracted-device-only attribution (issue #61, option a) -- DIAGNOSTIC

Not compliance evidence and not a statistic: deterministic 45-corner PVT transient (5 process x 3 supply x 3 temperature), no Monte Carlo, no seeds, no sigma. T1 item 7 remains `unmet` / `check_failed` (citing `pex.grid.pvt.20261206.json`), and DR-0002 bounds are unchanged. Schematic and full-PEX values are read directly from `pex.grid.pvt.20261206.json` without re-simulation.

The two increments (`schematic -> device-only` and `device-only -> full PEX`) are **conditional differences in a nonlinear circuit, not an additive decomposition**. The device-only leg changes finger count (24 -> 64) and drawn `AS/AD/PS/PD` junction geometry together; those two effects are not separated here. `dc_first` and missing `td_c` values are reported explicitly as such.

Verify freshness (read-only; stored envelopes are fetched hash-verified from the artifact store): `mkdir -p "sim/.work/restore/sim/comparator-pex/reports/20261213-issue61-devonly" && klt artifact get "manifests/artifacts/comparator-pex-20261213-issue61-devonly.manifest.json#sim/comparator-pex/reports/20261213-issue61-devonly/devonly-pvt-batch.20261213.json" -o "sim/.work/restore/sim/comparator-pex/reports/20261213-issue61-devonly/devonly-pvt-batch.20261213.json" && mkdir -p "sim/.work/restore/sim/comparator-pex/reports/20261213-issue61-devonly" && klt artifact get "manifests/artifacts/comparator-pex-20261213-issue61-devonly.manifest.json#sim/comparator-pex/reports/20261213-issue61-devonly/devonly-nominal-probe.20261213.json" -o "sim/.work/restore/sim/comparator-pex/reports/20261213-issue61-devonly/devonly-nominal-probe.20261213.json" && python3 sim/comparator-pex/make_devonly_report.py --pvt --check sim/.work/restore/sim/comparator-pex/reports/20261213-issue61-devonly/devonly-pvt-batch.20261213.json sim/comparator-pex/reports/pex.grid.pvt.20261206.json sim/comparator-pex/reports/devonly-attribution.pvt.20261213 --probe sim/.work/restore/sim/comparator-pex/reports/20261213-issue61-devonly/devonly-nominal-probe.20261213.json`

## Extraction scope

lumped model: one series R per net terminal, one ground C per net, vertical-overlap coupling only; no lateral coupling, no distributed RC, quasi-static. The device-only leg keeps all 64 fingers (model, W, L, AS, AD, PS, PD verbatim) and removes 252 terminal R (collapsed to parent nets), 16 ground C and 52 coupling C. The bias mirror XMB is outside the layout and identical on all legs. All SPICE elements of layout/comparator/comparator.pex.spice (sha256 9bd443be...980a, the source of dut/comparator.devonly.sp) are identical to the netlist extracted from the current GDS in pex.grid.pvt.20261206.json (sha256 b313a02d...b51d47; differing by one header comment line).

## Batch execution and bounded probe provenance

- **Device-only 45-corner PVT run**: `sim/comparator-pex/reports/20261213-issue61-devonly/devonly-pvt-batch.20261213.json` (artifact store, sha256 `a106639ab6dc5a3823a9b9fe545973945a266a6fadde5ff288c798f8d330fb3b`), status `pass`, 45 pass / 0 fail / 0 error of 45 corners retained; client `klt 0.10.0`, runner compatibility `match`, engine `ngspice 47`. Local fallback: none launched (host rule).
- **Bounded 1-corner probe**: `sim/comparator-pex/reports/20261213-issue61-devonly/devonly-nominal-probe.20261213.json` (artifact store, sha256 `e32231fdac6b6f3a6d941f0b3a4c9dd155eb4af7ab1b347470c79e6113f8bd98`, job `klt-sim-b23f74c27b69`, status `pass`, corner `tt/novdd/27C/params:vdd_val=1.2`, client `klt 0.10.0`, runner `klt 0.10.0`, compatibility `match`, 28 s); matches grid nominal corner value-for-value: `True`.
- **Schematic and full-PEX source**: `sim/comparator-pex/reports/pex.grid.pvt.20261206.json` (sha256 `6520791acd99...`, client `klt 0.9.2`, extracted netlist sha256 `b313a02db7af...`), not re-simulated.

| shard job | state | exit | elapsed | runner klt | client klt | compat | instance | AMI |
|---|---|---|---|---|---|---|---|---|
| `klt-sim-4b7afeb49587` | done | 0 | 57 s | 0.10.0 | 0.10.0 | match | m6i.4xlarge | `ami-01b98ef0fd8bb0910` |
| `klt-sim-9abc4a63ad58` | done | 0 | 54 s | 0.10.0 | 0.10.0 | match | m6i.4xlarge | `ami-01b98ef0fd8bb0910` |
| `klt-sim-973f7e0e919f` | done | 0 | 52 s | 0.10.0 | 0.10.0 | match | m6i.4xlarge | `ami-01b98ef0fd8bb0910` |

## Decision-time attribution summary across 45 PVT corners

| Measure | Valid (sch / dev / pex) | Schematic | Device-only | Full PEX | sch -> dev | dev -> pex | dev share of (pex - sch) | Larger increment (dev / rt) |
|---|---|---|---|---|---|---|---|---|
| `td_a` (50 mV overdrive) | 45 / 45 / 45 | 0.596 .. 0.850 ns (median 0.715 ns) | 0.999 .. 2.319 ns (median 1.536 ns) | 1.338 .. 2.994 ns (median 2.040 ns) | +0.379 .. +1.502 ns (median +0.821 ns) | +0.338 .. +0.686 ns (median +0.504 ns) | 52.4 .. 69.2 % (median 62.1 %) | 45 / 0 |
| `td_b` (1 mV overdrive) | 45 / 45 / 45 | 0.812 .. 1.277 ns (median 0.967 ns) | 1.366 .. 3.036 ns (median 2.020 ns) | 1.820 .. 3.896 ns (median 2.709 ns) | +0.496 .. +1.880 ns (median +1.044 ns) | +0.455 .. +0.946 ns (median +0.670 ns) | 52.2 .. 67.2 % (median 61.3 %) | 45 / 0 |
| `td_c` (0.1 mV overdrive) | 45 / 45 / 0 | 0.910 .. 1.662 ns (median 1.109 ns) | 1.558 .. 3.677 ns (median 2.232 ns) | no value | +0.556 .. +2.016 ns (median +1.136 ns) | no value | n/a | 0 / 0 |

Key findings (diagnostic; DR-0002 bounds unchanged):

- **`td_a` (50 mV overdrive, DR-0002 Row 3 reference <= 1.5 ns)**: `schematic -> device-only` is the larger conditional increment at **45 of 45** corners (routing RC larger at 0). Device representation/junction geometry alone pushes `td_a` above 1.5 ns at **24 of 45** corners (schematic: 0, full PEX: 43); the remaining 19 full-PEX misses cross 1.5 ns when routing RC is added on top of the extracted devices.
- **`td_b` (1 mV overdrive, ungraded)**: `schematic -> device-only` is the larger conditional increment at **45 of 45** corners (routing RC larger at 0).
- **`td_c` (0.1 mV overdrive, DR-0002 Row 3 reference <= 2.0 ns)**: valid at **45 of 45** corners on device-only (1.558 .. 3.677 ns (median 2.232 ns); already above 2.0 ns at 30 corners without routing RC); on full PEX it is valid at **0 of 45** corners and has **no value at 45 of 45**. `device-only -> full PEX` is available at **0 of 45** corners and has no value at the other 45.

### `td_a` conditional increments by temperature and process

| Slice | Corners | dev > rt | sch -> dev (ns) | dev -> pex (ns) | dev share |
|---|---|---|---|---|---|
| -40 C | 15 | 15/15 | +0.780 .. +1.502 ns (median +1.115 ns) | +0.459 .. +0.686 ns (median +0.563 ns) | 62.7 .. 69.2 % (median 66.3 %) |
| 27 C | 15 | 15/15 | +0.580 .. +1.133 ns (median +0.826 ns) | +0.407 .. +0.611 ns (median +0.504 ns) | 58.4 .. 65.2 % (median 62.1 %) |
| 125 C | 15 | 15/15 | +0.379 .. +0.740 ns (median +0.537 ns) | +0.338 .. +0.522 ns (median +0.424 ns) | 52.4 .. 58.7 % (median 55.9 %) |
| tt | 9 | 9/9 | +0.479 .. +1.210 ns (median +0.826 ns) | +0.412 .. +0.568 ns (median +0.504 ns) | 53.7 .. 68.0 % (median 62.1 %) |
| ff | 9 | 9/9 | +0.379 .. +0.978 ns (median +0.658 ns) | +0.338 .. +0.480 ns (median +0.420 ns) | 52.8 .. 67.1 % (median 61.1 %) |
| ss | 9 | 9/9 | +0.613 .. +1.502 ns (median +1.048 ns) | +0.505 .. +0.686 ns (median +0.610 ns) | 54.8 .. 69.0 % (median 63.4 %) |
| fs | 9 | 9/9 | +0.444 .. +1.115 ns (median +0.761 ns) | +0.403 .. +0.552 ns (median +0.491 ns) | 52.4 .. 66.9 % (median 60.8 %) |
| sf | 9 | 9/9 | +0.522 .. +1.320 ns (median +0.904 ns) | +0.424 .. +0.587 ns (median +0.519 ns) | 55.2 .. 69.2 % (median 63.5 %) |

## Decision states (`*_first` at 18 ns before input flip; `*_end` at 55 ns)

| State row | Expected | Schematic (low / high / indet / miss) | Device-only (low / high / indet / miss) | Full PEX (low / high / indet / miss) |
|---|---|---|---|---|
| `da_first` | low (<= 0.1) | 45 / 0 / 0 / 0 | 45 / 0 / 0 / 0 | 45 / 0 / 0 / 0 |
| `db_first` | low (<= 0.1) | 45 / 0 / 0 / 0 | 45 / 0 / 0 / 0 | 45 / 0 / 0 / 0 |
| `dc_first` | low (<= 0.1) | 45 / 0 / 0 / 0 | 45 / 0 / 0 / 0 | 0 / 45 / 0 / 0 |
| `da_end` | high (>= 0.9) | 0 / 45 / 0 / 0 | 0 / 45 / 0 / 0 | 0 / 45 / 0 / 0 |
| `db_end` | high (>= 0.9) | 0 / 45 / 0 / 0 | 0 / 45 / 0 / 0 | 0 / 45 / 0 / 0 |
| `dc_end` | high (>= 0.9) | 0 / 45 / 0 / 0 | 0 / 45 / 0 / 0 | 0 / 45 / 0 / 0 |

## Input-referred shift attribution

- **Source of the existing paired -0.9 mV shift**: `sim/comparator-offset-transient-mc (sim/comparator-pex/dut/tb_offset_mc.sp, requests/offset_mc.mc.json)` (Monte Carlo (mos_*_mismatch, N = 60 draws per PVT point, seed 20260916, seed_scope per_corner, 33-level 3 mV staircase -48 .. +48 mV) -- not a deterministic single-corner bench), recorded in `sim/comparator-pex/reports/mc-grid.20261206-b.{md,json} (make_mc_grid.py)` — paired shift (extracted minus schematic over the same 60 samples): -1.30 to -0.45 mV (mean -0.91 mV), negative at 45 of 45 corners, beyond 2 s.e. at 3 of 45.
- **Corroborating MC record**: sim/comparator-transient-noise (dut/tb_noise.sp, requests/noise.mc.json, N = 80 trials/rung, mc-grid.20261206-b.{md,json}): three-rung probit fit static threshold -0.70 to -0.10 mV extracted vs -0.14 to +0.20 mV schematic across 42 resolved points.
- **Quantitative attribution on device-only**: **not attributed** (`quantitative_device_only_shift_attributed: false`). No existing deterministic bench in the repository can resolve a sub-millivolt static input-referred shift on whole-latch comparator_dut. comparator-offset-transient-mc (dut/tb_offset_mc.sp) is a Monte Carlo mismatch bench with a 3 mV staircase step (..., -3, 0, +3, ... mV), which cannot resolve ~0.9 mV deterministically without mismatch dithering; running a new 45-corner Monte Carlo is out of scope for this study. comparator-offset-mc uses the loop-broken comparator_dut_analog sub-model with no layout or extracted-device counterpart. comparator-memory is a schematic-only pre-history hysteresis bracket bench, not a zero-history static-offset bench and not ported to comparator-pex.
- **Missing capability**: A deterministic fine-step static-offset / switching-threshold bench for whole-latch comparator_dut (mismatch off, differential step <= 0.05 mV or bisection/bracket sweep around 0 mV, ported to schematic, extracted-device-only and full-PEX legs).
- **Sampled polarity at 18 ns (not a threshold)**: dc_first (-0.1 mV input) and db_first (-1.0 mV input) are each one output sample at 18 ns, 8 ns after the first clock edge at 10 ns. Of 45 corners with a usable device-only and a usable full-PEX dc_first reading, 45 read LOW on device-only and HIGH on full PEX. Over all 45 corners, dc_first reads LOW at 45 on schematic and 45 on device-only and HIGH at 45 on full PEX, and db_first reads LOW at 45 on full PEX. These are sampled readings under this stimulus, not an equilibrium switching threshold, and they set no strict bounds on a static offset.
- **Netlist symmetry context**: Netlist context for the sampled polarity readings: dut/comparator.devonly.sp (64 fingers) is mirror-symmetric between the + and - halves up to MOSFET D/S swap with matched AS/AD and PS/PD, whereas layout/comparator/comparator.pex.spice adds asymmetric lumped ground capacitances (C_nn - C_np = +0.437 fF, C_vinn - C_vinp = +0.197 fF, C_doutb - C_dout = +0.170 fF, C_ln - C_lp = +0.164 fF). Recorded as netlist context, not as a measured offset or sigma.

## Per-corner attribution: `td_a` (50 mV) and `td_b` (1 mV)

| Corner | `td_a` sch | `td_a` dev | `td_a` pex | `td_a` sch->dev | `td_a` dev->pex | `td_a` dev% | `td_b` sch | `td_b` dev | `td_b` pex | `td_b` sch->dev | `td_b` dev->pex |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `tt/novdd/-40C/params:vdd_val=1.08` | 0.695 ns | 1.707 ns | 2.270 ns | +1.012 ns | +0.563 ns | 64.2 % | 1.044 ns | 2.424 ns | 3.165 ns | +1.380 ns | +0.740 ns |
| `tt/novdd/-40C/params:vdd_val=1.2` | 0.696 ns | 1.804 ns | 2.366 ns | +1.109 ns | +0.562 ns | 66.3 % | 0.955 ns | 2.360 ns | 3.130 ns | +1.405 ns | +0.769 ns |
| `tt/novdd/-40C/params:vdd_val=1.32` | 0.715 ns | 1.925 ns | 2.494 ns | +1.210 ns | +0.568 ns | 68.0 % | 0.930 ns | 2.450 ns | 3.244 ns | +1.521 ns | +0.793 ns |
| `tt/novdd/27C/params:vdd_val=1.08` | 0.707 ns | 1.452 ns | 1.951 ns | +0.745 ns | +0.499 ns | 59.9 % | 1.035 ns | 2.049 ns | 2.709 ns | +1.014 ns | +0.660 ns |
| `tt/novdd/27C/params:vdd_val=1.2` | 0.710 ns | 1.536 ns | 2.040 ns | +0.826 ns | +0.504 ns | 62.1 % | 0.963 ns | 2.005 ns | 2.682 ns | +1.042 ns | +0.676 ns |
| `tt/novdd/27C/params:vdd_val=1.32` | 0.732 ns | 1.645 ns | 2.160 ns | +0.912 ns | +0.516 ns | 63.9 % | 0.947 ns | 2.089 ns | 2.787 ns | +1.142 ns | +0.698 ns |
| `tt/novdd/125C/params:vdd_val=1.08` | 0.718 ns | 1.197 ns | 1.610 ns | +0.479 ns | +0.412 ns | 53.7 % | 1.022 ns | 1.667 ns | 2.217 ns | +0.645 ns | +0.550 ns |
| `tt/novdd/125C/params:vdd_val=1.2` | 0.722 ns | 1.260 ns | 1.684 ns | +0.537 ns | +0.424 ns | 55.9 % | 0.972 ns | 1.647 ns | 2.209 ns | +0.675 ns | +0.562 ns |
| `tt/novdd/125C/params:vdd_val=1.32` | 0.748 ns | 1.347 ns | 1.789 ns | +0.598 ns | +0.442 ns | 57.5 % | 0.966 ns | 1.718 ns | 2.304 ns | +0.752 ns | +0.586 ns |
| `ff/novdd/-40C/params:vdd_val=1.08` | 0.596 ns | 1.377 ns | 1.836 ns | +0.780 ns | +0.459 ns | 62.9 % | 0.870 ns | 1.914 ns | 2.539 ns | +1.044 ns | +0.625 ns |
| `ff/novdd/-40C/params:vdd_val=1.2` | 0.604 ns | 1.481 ns | 1.949 ns | +0.877 ns | +0.467 ns | 65.2 % | 0.816 ns | 1.925 ns | 2.568 ns | +1.109 ns | +0.643 ns |
| `ff/novdd/-40C/params:vdd_val=1.32` | 0.629 ns | 1.607 ns | 2.087 ns | +0.978 ns | +0.480 ns | 67.1 % | 0.812 ns | 2.055 ns | 2.720 ns | +1.243 ns | +0.665 ns |
| `ff/novdd/27C/params:vdd_val=1.08` | 0.610 ns | 1.189 ns | 1.596 ns | +0.580 ns | +0.407 ns | 58.8 % | 0.871 ns | 1.638 ns | 2.188 ns | +0.767 ns | +0.550 ns |
| `ff/novdd/27C/params:vdd_val=1.2` | 0.620 ns | 1.278 ns | 1.698 ns | +0.658 ns | +0.420 ns | 61.1 % | 0.830 ns | 1.658 ns | 2.225 ns | +0.828 ns | +0.567 ns |
| `ff/novdd/27C/params:vdd_val=1.32` | 0.648 ns | 1.389 ns | 1.826 ns | +0.741 ns | +0.437 ns | 62.9 % | 0.833 ns | 1.776 ns | 2.367 ns | +0.943 ns | +0.591 ns |
| `ff/novdd/125C/params:vdd_val=1.08` | 0.620 ns | 0.999 ns | 1.338 ns | +0.379 ns | +0.338 ns | 52.8 % | 0.870 ns | 1.366 ns | 1.820 ns | +0.496 ns | +0.455 ns |
| `ff/novdd/125C/params:vdd_val=1.2` | 0.632 ns | 1.064 ns | 1.418 ns | +0.432 ns | +0.354 ns | 55.0 % | 0.843 ns | 1.387 ns | 1.860 ns | +0.545 ns | +0.473 ns |
| `ff/novdd/125C/params:vdd_val=1.32` | 0.661 ns | 1.149 ns | 1.524 ns | +0.488 ns | +0.375 ns | 56.5 % | 0.853 ns | 1.483 ns | 1.985 ns | +0.630 ns | +0.501 ns |
| `ss/novdd/-40C/params:vdd_val=1.08` | 0.811 ns | 2.119 ns | 2.805 ns | +1.308 ns | +0.686 ns | 65.6 % | 1.277 ns | 3.036 ns | 3.893 ns | +1.759 ns | +0.858 ns |
| `ss/novdd/-40C/params:vdd_val=1.2` | 0.802 ns | 2.207 ns | 2.884 ns | +1.405 ns | +0.677 ns | 67.5 % | 1.125 ns | 2.911 ns | 3.821 ns | +1.785 ns | +0.910 ns |
| `ss/novdd/-40C/params:vdd_val=1.32` | 0.817 ns | 2.319 ns | 2.994 ns | +1.502 ns | +0.675 ns | 69.0 % | 1.070 ns | 2.950 ns | 3.896 ns | +1.880 ns | +0.946 ns |
| `ss/novdd/27C/params:vdd_val=1.08` | 0.826 ns | 1.793 ns | 2.404 ns | +0.967 ns | +0.611 ns | 61.3 % | 1.254 ns | 2.581 ns | 3.353 ns | +1.327 ns | +0.772 ns |
| `ss/novdd/27C/params:vdd_val=1.2` | 0.819 ns | 1.867 ns | 2.473 ns | +1.048 ns | +0.606 ns | 63.4 % | 1.130 ns | 2.462 ns | 3.265 ns | +1.332 ns | +0.802 ns |
| `ss/novdd/27C/params:vdd_val=1.32` | 0.835 ns | 1.969 ns | 2.579 ns | +1.133 ns | +0.610 ns | 65.0 % | 1.087 ns | 2.496 ns | 3.321 ns | +1.409 ns | +0.825 ns |
| `ss/novdd/125C/params:vdd_val=1.08` | 0.836 ns | 1.450 ns | 1.955 ns | +0.613 ns | +0.505 ns | 54.8 % | 1.219 ns | 2.067 ns | 2.727 ns | +0.848 ns | +0.659 ns |
| `ss/novdd/125C/params:vdd_val=1.2` | 0.830 ns | 1.505 ns | 2.015 ns | +0.674 ns | +0.510 ns | 56.9 % | 1.131 ns | 1.986 ns | 2.656 ns | +0.856 ns | +0.670 ns |
| `ss/novdd/125C/params:vdd_val=1.32` | 0.850 ns | 1.590 ns | 2.112 ns | +0.740 ns | +0.522 ns | 58.6 % | 1.102 ns | 2.020 ns | 2.709 ns | +0.918 ns | +0.689 ns |
| `fs/novdd/-40C/params:vdd_val=1.08` | 0.681 ns | 1.599 ns | 2.146 ns | +0.919 ns | +0.546 ns | 62.7 % | 1.041 ns | 2.347 ns | 3.054 ns | +1.306 ns | +0.706 ns |
| `fs/novdd/-40C/params:vdd_val=1.2` | 0.676 ns | 1.691 ns | 2.236 ns | +1.015 ns | +0.545 ns | 65.0 % | 0.945 ns | 2.248 ns | 2.991 ns | +1.303 ns | +0.743 ns |
| `fs/novdd/-40C/params:vdd_val=1.32` | 0.695 ns | 1.809 ns | 2.361 ns | +1.115 ns | +0.552 ns | 66.9 % | 0.910 ns | 2.305 ns | 3.071 ns | +1.394 ns | +0.767 ns |
| `fs/novdd/27C/params:vdd_val=1.08` | 0.695 ns | 1.376 ns | 1.862 ns | +0.681 ns | +0.485 ns | 58.4 % | 1.035 ns | 2.001 ns | 2.641 ns | +0.967 ns | +0.640 ns |
| `fs/novdd/27C/params:vdd_val=1.2` | 0.694 ns | 1.454 ns | 1.945 ns | +0.761 ns | +0.491 ns | 60.8 % | 0.955 ns | 1.925 ns | 2.584 ns | +0.969 ns | +0.659 ns |
| `fs/novdd/27C/params:vdd_val=1.32` | 0.715 ns | 1.561 ns | 2.064 ns | +0.846 ns | +0.503 ns | 62.7 % | 0.930 ns | 1.981 ns | 2.659 ns | +1.051 ns | +0.679 ns |
| `fs/novdd/125C/params:vdd_val=1.08` | 0.708 ns | 1.152 ns | 1.555 ns | +0.444 ns | +0.403 ns | 52.4 % | 1.020 ns | 1.638 ns | 2.179 ns | +0.618 ns | +0.541 ns |
| `fs/novdd/125C/params:vdd_val=1.2` | 0.709 ns | 1.209 ns | 1.624 ns | +0.500 ns | +0.415 ns | 54.7 % | 0.963 ns | 1.594 ns | 2.146 ns | +0.631 ns | +0.552 ns |
| `fs/novdd/125C/params:vdd_val=1.32` | 0.733 ns | 1.294 ns | 1.727 ns | +0.561 ns | +0.433 ns | 56.4 % | 0.949 ns | 1.645 ns | 2.218 ns | +0.696 ns | +0.572 ns |
| `sf/novdd/-40C/params:vdd_val=1.08` | 0.713 ns | 1.831 ns | 2.413 ns | +1.118 ns | +0.582 ns | 65.8 % | 1.047 ns | 2.515 ns | 3.286 ns | +1.468 ns | +0.771 ns |
| `sf/novdd/-40C/params:vdd_val=1.2` | 0.717 ns | 1.933 ns | 2.514 ns | +1.217 ns | +0.581 ns | 67.7 % | 0.966 ns | 2.494 ns | 3.291 ns | +1.528 ns | +0.796 ns |
| `sf/novdd/-40C/params:vdd_val=1.32` | 0.737 ns | 2.058 ns | 2.645 ns | +1.320 ns | +0.587 ns | 69.2 % | 0.951 ns | 2.614 ns | 3.436 ns | +1.663 ns | +0.822 ns |
| `sf/novdd/27C/params:vdd_val=1.08` | 0.724 ns | 1.544 ns | 2.059 ns | +0.821 ns | +0.515 ns | 61.5 % | 1.038 ns | 2.114 ns | 2.793 ns | +1.077 ns | +0.679 ns |
| `sf/novdd/27C/params:vdd_val=1.2` | 0.729 ns | 1.633 ns | 2.152 ns | +0.904 ns | +0.519 ns | 63.5 % | 0.975 ns | 2.107 ns | 2.802 ns | +1.132 ns | +0.695 ns |
| `sf/novdd/27C/params:vdd_val=1.32` | 0.753 ns | 1.745 ns | 2.275 ns | +0.992 ns | +0.530 ns | 65.2 % | 0.967 ns | 2.214 ns | 2.933 ns | +1.247 ns | +0.718 ns |
| `sf/novdd/125C/params:vdd_val=1.08` | 0.733 ns | 1.255 ns | 1.679 ns | +0.522 ns | +0.424 ns | 55.2 % | 1.028 ns | 1.710 ns | 2.270 ns | +0.682 ns | +0.560 ns |
| `sf/novdd/125C/params:vdd_val=1.2` | 0.740 ns | 1.321 ns | 1.757 ns | +0.581 ns | +0.435 ns | 57.2 % | 0.985 ns | 1.714 ns | 2.289 ns | +0.729 ns | +0.575 ns |
| `sf/novdd/125C/params:vdd_val=1.32` | 0.767 ns | 1.410 ns | 1.863 ns | +0.644 ns | +0.452 ns | 58.7 % | 0.987 ns | 1.802 ns | 2.402 ns | +0.816 ns | +0.600 ns |

## Per-corner attribution: `td_c` (0.1 mV) and `dc_first`

| Corner | `td_c` sch | `td_c` dev | `td_c` pex | `td_c` sch->dev | `td_c` dev->pex | `dc_first` sch | `dc_first` dev | `dc_first` pex |
|---|---|---|---|---|---|---|---|---|
| `tt/novdd/-40C/params:vdd_val=1.08` | 1.258 ns | 2.814 ns | no value | +1.556 ns | no value | 5.90e-07 (low) | 1.14e-08 (low) | 1 (high) |
| `tt/novdd/-40C/params:vdd_val=1.2` | 1.103 ns | 2.613 ns | no value | +1.510 ns | no value | 2.35e-08 (low) | 1.35e-08 (low) | 1 (high) |
| `tt/novdd/-40C/params:vdd_val=1.32` | 1.045 ns | 2.635 ns | no value | +1.590 ns | no value | 5.08e-08 (low) | 1.29e-06 (low) | 0.999998 (high) |
| `tt/novdd/27C/params:vdd_val=1.08` | 1.221 ns | 2.357 ns | no value | +1.136 ns | no value | 1.90e-08 (low) | 1.88e-08 (low) | 1 (high) |
| `tt/novdd/27C/params:vdd_val=1.2` | 1.106 ns | 2.230 ns | no value | +1.124 ns | no value | 3.32e-06 (low) | 3.81e-06 (low) | 0.999993 (high) |
| `tt/novdd/27C/params:vdd_val=1.32` | 1.064 ns | 2.272 ns | no value | +1.208 ns | no value | 3.09e-06 (low) | 3.22e-06 (low) | 1 (high) |
| `tt/novdd/125C/params:vdd_val=1.08` | 1.188 ns | 1.911 ns | no value | +0.722 ns | no value | 1.72e-07 (low) | 1.89e-07 (low) | 0.999980 (high) |
| `tt/novdd/125C/params:vdd_val=1.2` | 1.112 ns | 1.847 ns | no value | +0.736 ns | no value | 1.59e-07 (low) | 1.72e-07 (low) | 0.999983 (high) |
| `tt/novdd/125C/params:vdd_val=1.32` | 1.089 ns | 1.901 ns | no value | +0.812 ns | no value | 1.63e-07 (low) | 5.67e-06 (low) | 0.999986 (high) |
| `ff/novdd/-40C/params:vdd_val=1.08` | 1.022 ns | 2.188 ns | no value | +1.167 ns | no value | 3.84e-08 (low) | 3.56e-06 (low) | 1 (high) |
| `ff/novdd/-40C/params:vdd_val=1.2` | 0.935 ns | 2.117 ns | no value | +1.182 ns | no value | 2.79e-06 (low) | 4.56e-08 (low) | 1 (high) |
| `ff/novdd/-40C/params:vdd_val=1.32` | 0.910 ns | 2.225 ns | no value | +1.316 ns | no value | 2.55e-06 (low) | 5.82e-08 (low) | 1 (high) |
| `ff/novdd/27C/params:vdd_val=1.08` | 1.014 ns | 1.871 ns | no value | +0.856 ns | no value | 6.22e-08 (low) | 6.54e-08 (low) | 0.999999 (high) |
| `ff/novdd/27C/params:vdd_val=1.2` | 0.948 ns | 1.838 ns | no value | +0.890 ns | no value | 4.34e-06 (low) | 4.36e-06 (low) | 0.999999 (high) |
| `ff/novdd/27C/params:vdd_val=1.32` | 0.934 ns | 1.948 ns | no value | +1.013 ns | no value | 3.75e-06 (low) | 3.75e-06 (low) | 0.999999 (high) |
| `ff/novdd/125C/params:vdd_val=1.08` | 1.006 ns | 1.562 ns | no value | +0.556 ns | no value | 1.01e-05 (low) | 9.68e-06 (low) | 0.999972 (high) |
| `ff/novdd/125C/params:vdd_val=1.2` | 0.963 ns | 1.558 ns | no value | +0.596 ns | no value | 3.18e-07 (low) | 8.02e-06 (low) | 0.999989 (high) |
| `ff/novdd/125C/params:vdd_val=1.32` | 0.963 ns | 1.656 ns | no value | +0.693 ns | no value | 7.17e-06 (low) | 6.97e-06 (low) | 0.999989 (high) |
| `ss/novdd/-40C/params:vdd_val=1.08` | 1.662 ns | 3.677 ns | no value | +2.016 ns | no value | 3.46e-09 (low) | 8.35e-08 (low) | 1 (high) |
| `ss/novdd/-40C/params:vdd_val=1.2` | 1.329 ns | 3.272 ns | no value | +1.943 ns | no value | 1.25e-08 (low) | 4.06e-09 (low) | 1 (high) |
| `ss/novdd/-40C/params:vdd_val=1.32` | 1.210 ns | 3.173 ns | no value | +1.963 ns | no value | 9.15e-08 (low) | 1.71e-07 (low) | 1 (high) |
| `ss/novdd/27C/params:vdd_val=1.08` | 1.535 ns | 3.035 ns | no value | +1.500 ns | no value | 7.21e-09 (low) | 5.71e-09 (low) | 0.999998 (high) |
| `ss/novdd/27C/params:vdd_val=1.2` | 1.315 ns | 2.759 ns | no value | +1.444 ns | no value | 6.31e-09 (low) | 6.82e-09 (low) | 0.999997 (high) |
| `ss/novdd/27C/params:vdd_val=1.32` | 1.227 ns | 2.708 ns | no value | +1.481 ns | no value | 1.14e-06 (low) | 1.61e-06 (low) | 0.999997 (high) |
| `ss/novdd/125C/params:vdd_val=1.08` | 1.437 ns | 2.386 ns | no value | +0.949 ns | no value | 6.53e-06 (low) | 1.43e-07 (low) | 0.999999 (high) |
| `ss/novdd/125C/params:vdd_val=1.2` | 1.300 ns | 2.232 ns | no value | +0.932 ns | no value | 5.80e-06 (low) | 1.24e-07 (low) | 0.999999 (high) |
| `ss/novdd/125C/params:vdd_val=1.32` | 1.244 ns | 2.222 ns | no value | +0.979 ns | no value | 5.15e-06 (low) | 5.32e-06 (low) | 0.999999 (high) |
| `fs/novdd/-40C/params:vdd_val=1.08` | 1.261 ns | 2.762 ns | no value | +1.501 ns | no value | 6.09e-09 (low) | 1.14e-08 (low) | 1 (high) |
| `fs/novdd/-40C/params:vdd_val=1.2` | 1.097 ns | 2.518 ns | no value | +1.420 ns | no value | 6.64e-11 (low) | 5.87e-07 (low) | 1 (high) |
| `fs/novdd/-40C/params:vdd_val=1.32` | 1.029 ns | 2.490 ns | no value | +1.461 ns | no value | 4.78e-07 (low) | 2.05e-08 (low) | 1 (high) |
| `fs/novdd/27C/params:vdd_val=1.08` | 1.226 ns | 2.324 ns | no value | +1.098 ns | no value | 1.90e-06 (low) | 1.90e-08 (low) | 1 (high) |
| `fs/novdd/27C/params:vdd_val=1.2` | 1.101 ns | 2.159 ns | no value | +1.057 ns | no value | 2.70e-08 (low) | 2.88e-06 (low) | 0.999995 (high) |
| `fs/novdd/27C/params:vdd_val=1.32` | 1.049 ns | 2.161 ns | no value | +1.111 ns | no value | 2.39e-06 (low) | 2.53e-06 (low) | 1 (high) |
| `fs/novdd/125C/params:vdd_val=1.08` | 1.189 ns | 1.887 ns | no value | +0.698 ns | no value | 1.61e-07 (low) | 7.57e-06 (low) | 0.999988 (high) |
| `fs/novdd/125C/params:vdd_val=1.2` | 1.105 ns | 1.797 ns | no value | +0.693 ns | no value | 1.59e-07 (low) | 1.64e-07 (low) | 0.999990 (high) |
| `fs/novdd/125C/params:vdd_val=1.32` | 1.073 ns | 1.821 ns | no value | +0.748 ns | no value | 5.52e-06 (low) | 1.77e-07 (low) | 0.999991 (high) |
| `sf/novdd/-40C/params:vdd_val=1.08` | 1.254 ns | 2.880 ns | no value | +1.626 ns | no value | 1.59e-08 (low) | 1.61e-08 (low) | 0.999997 (high) |
| `sf/novdd/-40C/params:vdd_val=1.2` | 1.110 ns | 2.731 ns | no value | +1.621 ns | no value | 1.74e-06 (low) | 1.76e-08 (low) | 0.999996 (high) |
| `sf/novdd/-40C/params:vdd_val=1.32` | 1.063 ns | 2.805 ns | no value | +1.742 ns | no value | 1.87e-06 (low) | 2.09e-06 (low) | 0.999996 (high) |
| `sf/novdd/27C/params:vdd_val=1.08` | 1.220 ns | 2.408 ns | no value | +1.189 ns | no value | 4.69e-06 (low) | 5.57e-06 (low) | 1 (high) |
| `sf/novdd/27C/params:vdd_val=1.2` | 1.114 ns | 2.322 ns | no value | +1.208 ns | no value | 3.15e-08 (low) | 4.50e-06 (low) | 1 (high) |
| `sf/novdd/27C/params:vdd_val=1.32` | 1.083 ns | 2.405 ns | no value | +1.323 ns | no value | 3.52e-06 (low) | 3.52e-08 (low) | 0.999993 (high) |
| `sf/novdd/125C/params:vdd_val=1.08` | 1.192 ns | 1.949 ns | no value | +0.756 ns | no value | 2.10e-07 (low) | 9.47e-06 (low) | 0.999985 (high) |
| `sf/novdd/125C/params:vdd_val=1.2` | 1.123 ns | 1.913 ns | no value | +0.790 ns | no value | 1.87e-07 (low) | 2.19e-07 (low) | 1 (high) |
| `sf/novdd/125C/params:vdd_val=1.32` | 1.109 ns | 1.994 ns | no value | +0.885 ns | no value | 6.34e-06 (low) | 6.31e-06 (low) | 1 (high) |
