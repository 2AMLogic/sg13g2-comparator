# DR-0002 Rows 4 and 5 on the extracted netlist (issue #61)

Derived only from the node rows of `pex.grid.pvt.20261206.json`; nothing was simulated for this file and nothing ran locally. Regenerate with `python3 sim/comparator-pex/make_row45_table.py --check sim/comparator-pex/reports/row45-grid.pvt.20261206`. Envelope: klt 0.9.2, status `error`, layout content hash `sha256:583e99c6ee32474e0209d3aeaeb406393050e2bce9de4674bf091ee6a9e9d80d`, extracted netlist sha256 `b313a02db7afb50da9348e74baab116c9563156678d5e874564beffa27b51d47`, `body_bias` biased (0 unbiased devices), `model_mismatch` `count_only` (device counts differ between the two netlists: representation effects ride in the deltas with the parasitics). The extraction model is quoted in full in the envelope.

The committed requests emit node measurements, so each quantity is the bench's own, rebuilt from the nodes (`sim/kltsim/benches.py`): `kick_1k_peak_mv = max(|ad_pos|, |ad_neg|) x 1e3`; `kick_sigdep_uv = |(cd1 - cd0) - (bd1 - bd0)| x 1e6`; gates `da_end`, `db_end`, `dc_end`, each >= 0.9; `i_static_ua = |i_stat| x 1e6`.

## Row 4, kickback

- **Signal-dependent residue (4b)**, Target <= 100 uV, Stretch <= 30 uV, valid only with both floating-input decision gates correct:
  - **schematic**: 1.74 uV (ff/novdd/125C/params:vdd_val=1.32) to 15.42 uV (ss/novdd/-40C/params:vdd_val=1.08) at 45 valid points. Target: met at every PVT grid point (worst 15.422 uV at ss/novdd/-40C/params:vdd_val=1.08, within 100 uV). Stretch: met at every PVT grid point (worst 15.422 uV at ss/novdd/-40C/params:vdd_val=1.08, within 30 uV).
  - **extracted**: 3.18 uV (ff/novdd/125C/params:vdd_val=1.32) to 16.44 uV (ss/novdd/-40C/params:vdd_val=1.08) at 45 valid points. Target: met at every PVT grid point (worst 16.441 uV at ss/novdd/-40C/params:vdd_val=1.08, within 100 uV). Stretch: met at every PVT grid point (worst 16.441 uV at ss/novdd/-40C/params:vdd_val=1.08, within 30 uV).
- **Peak excursion at 1 kohm / 100 fF (4c)**, a reporting requirement, unbounded:
  - **schematic**: 87.66 mV (ss/novdd/-40C/params:vdd_val=1.08) to 143.30 mV (ff/novdd/125C/params:vdd_val=1.32); common-mode shift of the floating inputs -1673.4 uV (ss/novdd/-40C/params:vdd_val=1.32) to -8.3 uV (ff/novdd/125C/params:vdd_val=1.32); `dout_1k_end` at least 0.999982.
  - **extracted**: 79.37 mV (ss/novdd/-40C/params:vdd_val=1.08) to 133.79 mV (ff/novdd/125C/params:vdd_val=1.32); common-mode shift of the floating inputs -1879.0 uV (ss/novdd/-40C/params:vdd_val=1.32) to -71.4 uV (ff/novdd/125C/params:vdd_val=1.08); `dout_1k_end` at least 0.999982.
- **Injected charge (4a)**, Target <= 25 fC/side, Stretch <= 8 fC/side. The committed request derives from the harness bench, which emits no Q_kick, so neither leg is certified from this envelope. Estimator `kick_1k_peak_mv` x 100 fF:
  - **schematic**: 8.77 fC/side (ss/novdd/-40C/params:vdd_val=1.08) to 14.33 fC/side (ff/novdd/125C/params:vdd_val=1.32); with DR-0002 Row 4 (b)'s 1.3 to 2.9x under-reporting range about 11.4 to 41.56 fC/side. Target: not certified: the estimator spans 8.77 to 14.33 fC/side and, with DR-0002's 1.3 to 2.9x range, about 11.4 to 41.6 fC/side, which straddles the 25 fC Target.
  - **extracted**: 7.94 fC/side (ss/novdd/-40C/params:vdd_val=1.08) to 13.38 fC/side (ff/novdd/125C/params:vdd_val=1.32); with DR-0002 Row 4 (b)'s 1.3 to 2.9x under-reporting range about 10.32 to 38.8 fC/side. Target: not certified: the estimator spans 7.94 to 13.38 fC/side and, with DR-0002's 1.3 to 2.9x range, about 10.3 to 38.8 fC/side, which straddles the 25 fC Target.

Schematic leg against the schematic numbers DR-0002 quotes (record 20260916-022249-36773c7); the difference is this envelope's schematic leg minus the quoted value: `kick_1k_peak_mv` (87.6581, 143.297) against (87.7, 143.3) (difference [-0.0419, -0.003], within 0.05); `kick_sigdep_uv` (1.743, 15.422) against (1.7, 15.4) (difference [0.043, 0.022], within 0.05); `dout_1k_end_min` 0.999982 against 0.99998 (difference [2e-06], within floor); `kick_cm_abs_mv_max` 1.6734 against 1.67 (difference [0.0034], within 0.005); `q_kick_est_fc` (8.7658, 14.3297) against (8.8, 14.3) (difference [-0.0342, 0.0297], within 0.05); `i_static_ua` (20.2177, 20.8335) against (20.22, 20.83) (difference [-0.0023, 0.0035], within 0.01).

| corner | peak sch | peak ext | Q est sch | Q est ext | residue sch | residue ext | Q est ext with 1.3 to 2.9x | gates min sch / ext |
|---|---|---|---|---|---|---|---|---|
| tt/novdd/-40C/params:vdd_val=1.08 | 103.72 | 94.66 | 10.37 | 9.47 | 12.51 | 14.24 | 12.3 to 27.5 | 1.000000 / 1.000000 |
| tt/novdd/-40C/params:vdd_val=1.2 | 114.39 | 105.45 | 11.44 | 10.54 | 12.71 | 14.16 | 13.7 to 30.6 | 1.000000 / 1.000000 |
| tt/novdd/-40C/params:vdd_val=1.32 | 123.03 | 114.39 | 12.30 | 11.44 | 12.54 | 13.86 | 14.9 to 33.2 | 1.000000 / 1.000000 |
| tt/novdd/27C/params:vdd_val=1.08 | 105.16 | 95.96 | 10.52 | 9.60 | 9.09 | 11.21 | 12.5 to 27.8 | 1.000000 / 1.000000 |
| tt/novdd/27C/params:vdd_val=1.2 | 115.82 | 106.60 | 11.58 | 10.66 | 9.05 | 10.86 | 13.9 to 30.9 | 1.000000 / 1.000000 |
| tt/novdd/27C/params:vdd_val=1.32 | 124.53 | 115.49 | 12.45 | 11.55 | 8.82 | 10.75 | 15.0 to 33.5 | 1.000000 / 1.000000 |
| tt/novdd/125C/params:vdd_val=1.08 | 108.29 | 99.06 | 10.83 | 9.91 | 2.92 | 5.71 | 12.9 to 28.7 | 0.999994 / 0.999995 |
| tt/novdd/125C/params:vdd_val=1.2 | 118.38 | 109.08 | 11.84 | 10.91 | 2.64 | 5.26 | 14.2 to 31.6 | 0.999995 / 0.999996 |
| tt/novdd/125C/params:vdd_val=1.32 | 126.76 | 117.55 | 12.68 | 11.76 | 2.70 | 4.88 | 15.3 to 34.1 | 0.999996 / 0.999996 |
| ff/novdd/-40C/params:vdd_val=1.08 | 121.92 | 112.22 | 12.19 | 11.22 | 10.98 | 12.72 | 14.6 to 32.5 | 1.000000 / 1.000000 |
| ff/novdd/-40C/params:vdd_val=1.2 | 132.13 | 122.75 | 13.21 | 12.28 | 10.89 | 12.76 | 16.0 to 35.6 | 1.000000 / 1.000000 |
| ff/novdd/-40C/params:vdd_val=1.32 | 140.38 | 131.38 | 14.04 | 13.14 | 10.25 | 12.45 | 17.1 to 38.1 | 1.000000 / 1.000000 |
| ff/novdd/27C/params:vdd_val=1.08 | 123.37 | 113.50 | 12.34 | 11.35 | 7.17 | 9.43 | 14.8 to 32.9 | 0.999999 / 1.000000 |
| ff/novdd/27C/params:vdd_val=1.2 | 133.50 | 123.81 | 13.35 | 12.38 | 6.95 | 9.03 | 16.1 to 35.9 | 0.999999 / 1.000000 |
| ff/novdd/27C/params:vdd_val=1.32 | 141.77 | 132.43 | 14.18 | 13.24 | 6.53 | 8.65 | 17.2 to 38.4 | 0.999999 / 1.000000 |
| ff/novdd/125C/params:vdd_val=1.08 | 125.98 | 116.11 | 12.60 | 11.61 | 2.34 | 3.65 | 15.1 to 33.7 | 0.999982 / 0.999982 |
| ff/novdd/125C/params:vdd_val=1.2 | 135.46 | 125.72 | 13.55 | 12.57 | 1.99 | 3.37 | 16.3 to 36.5 | 0.999984 / 0.999984 |
| ff/novdd/125C/params:vdd_val=1.32 | 143.30 | 133.79 | 14.33 | 13.38 | 1.74 | 3.18 | 17.4 to 38.8 | 0.999986 / 0.999986 |
| ss/novdd/-40C/params:vdd_val=1.08 | 87.66 | 79.37 | 8.77 | 7.94 | 15.42 | 16.44 | 10.3 to 23.0 | 1.000000 / 1.000000 |
| ss/novdd/-40C/params:vdd_val=1.2 | 98.90 | 90.62 | 9.89 | 9.06 | 15.31 | 16.32 | 11.8 to 26.3 | 1.000000 / 1.000000 |
| ss/novdd/-40C/params:vdd_val=1.32 | 107.85 | 99.81 | 10.79 | 9.98 | 14.91 | 15.79 | 13.0 to 28.9 | 1.000000 / 1.000000 |
| ss/novdd/27C/params:vdd_val=1.08 | 88.77 | 80.53 | 8.88 | 8.05 | 12.21 | 14.45 | 10.5 to 23.4 | 1.000000 / 1.000000 |
| ss/novdd/27C/params:vdd_val=1.2 | 100.03 | 91.59 | 10.00 | 9.16 | 12.14 | 14.27 | 11.9 to 26.6 | 1.000000 / 1.000000 |
| ss/novdd/27C/params:vdd_val=1.32 | 109.17 | 100.79 | 10.92 | 10.08 | 12.13 | 13.91 | 13.1 to 29.2 | 1.000000 / 1.000000 |
| ss/novdd/125C/params:vdd_val=1.08 | 91.92 | 83.76 | 9.19 | 8.38 | 6.94 | 9.32 | 10.9 to 24.3 | 0.999999 / 1.000000 |
| ss/novdd/125C/params:vdd_val=1.2 | 102.65 | 94.16 | 10.27 | 9.42 | 6.58 | 8.99 | 12.2 to 27.3 | 0.999999 / 1.000000 |
| ss/novdd/125C/params:vdd_val=1.32 | 111.50 | 102.98 | 11.15 | 10.30 | 6.44 | 8.66 | 13.4 to 29.9 | 0.999999 / 1.000000 |
| fs/novdd/-40C/params:vdd_val=1.08 | 107.69 | 98.36 | 10.77 | 9.84 | 11.67 | 13.80 | 12.8 to 28.5 | 1.000000 / 1.000000 |
| fs/novdd/-40C/params:vdd_val=1.2 | 120.07 | 110.64 | 12.01 | 11.06 | 11.65 | 13.38 | 14.4 to 32.1 | 1.000000 / 1.000000 |
| fs/novdd/-40C/params:vdd_val=1.32 | 129.95 | 120.70 | 12.99 | 12.07 | 11.53 | 13.14 | 15.7 to 35.0 | 1.000000 / 1.000000 |
| fs/novdd/27C/params:vdd_val=1.08 | 108.72 | 99.42 | 10.87 | 9.94 | 8.35 | 10.64 | 12.9 to 28.8 | 1.000000 / 1.000000 |
| fs/novdd/27C/params:vdd_val=1.2 | 121.02 | 111.40 | 12.10 | 11.14 | 7.88 | 10.03 | 14.5 to 32.3 | 1.000000 / 1.000000 |
| fs/novdd/27C/params:vdd_val=1.32 | 131.00 | 121.45 | 13.10 | 12.15 | 7.97 | 9.74 | 15.8 to 35.2 | 1.000000 / 1.000000 |
| fs/novdd/125C/params:vdd_val=1.08 | 111.60 | 102.37 | 11.16 | 10.24 | 2.16 | 4.67 | 13.3 to 29.7 | 0.999988 / 0.999988 |
| fs/novdd/125C/params:vdd_val=1.2 | 123.22 | 113.63 | 12.32 | 11.36 | 1.87 | 4.26 | 14.8 to 33.0 | 0.999989 / 0.999990 |
| fs/novdd/125C/params:vdd_val=1.32 | 132.78 | 123.16 | 13.28 | 12.32 | 1.79 | 3.78 | 16.0 to 35.7 | 0.999990 / 0.999991 |
| sf/novdd/-40C/params:vdd_val=1.08 | 99.67 | 91.02 | 9.97 | 9.10 | 13.91 | 15.55 | 11.8 to 26.4 | 1.000000 / 1.000000 |
| sf/novdd/-40C/params:vdd_val=1.2 | 108.83 | 100.50 | 10.88 | 10.05 | 13.79 | 15.06 | 13.1 to 29.1 | 1.000000 / 1.000000 |
| sf/novdd/-40C/params:vdd_val=1.32 | 116.38 | 108.36 | 11.64 | 10.84 | 13.68 | 14.90 | 14.1 to 31.4 | 1.000000 / 1.000000 |
| sf/novdd/27C/params:vdd_val=1.08 | 101.39 | 92.55 | 10.14 | 9.25 | 10.54 | 12.62 | 12.0 to 26.8 | 1.000000 / 1.000000 |
| sf/novdd/27C/params:vdd_val=1.2 | 110.60 | 101.92 | 11.06 | 10.19 | 10.40 | 12.52 | 13.2 to 29.6 | 1.000000 / 1.000000 |
| sf/novdd/27C/params:vdd_val=1.32 | 118.23 | 109.85 | 11.82 | 10.98 | 10.34 | 12.28 | 14.3 to 31.9 | 1.000000 / 1.000000 |
| sf/novdd/125C/params:vdd_val=1.08 | 104.67 | 95.78 | 10.47 | 9.58 | 4.83 | 7.44 | 12.5 to 27.8 | 0.999998 / 0.999999 |
| sf/novdd/125C/params:vdd_val=1.2 | 113.39 | 104.63 | 11.34 | 10.46 | 4.62 | 7.03 | 13.6 to 30.3 | 0.999998 / 0.999999 |
| sf/novdd/125C/params:vdd_val=1.32 | 120.76 | 112.17 | 12.08 | 11.22 | 4.33 | 6.82 | 14.6 to 32.5 | 0.999998 / 0.999999 |

## Row 5, supply / power

- Coverage (5a): 45 in-grid kickback points and 45 in-grid regeneration points with a value on both legs; the supply is verified by the regeneration bench's `vsup_v` on both legs at 45 (schematic) and 45 (extracted) points. Neither request probes the temperature.
- **schematic**: static current 20.22 uA (ss/novdd/-40C/params:vdd_val=1.32) to 20.83 uA (ff/novdd/125C/params:vdd_val=1.32). Power Stretch <= 20 uW: not established as the designated statistic; the static part alone is 21.84 to 27.50 uW, above the 20 uW Stretch at 45 of 45 supply-verified points.
- **extracted**: static current 20.23 uA (ss/novdd/-40C/params:vdd_val=1.32) to 20.65 uA (ff/novdd/125C/params:vdd_val=1.32). Power Stretch <= 20 uW: not established as the designated statistic; the static part alone is 21.85 to 27.26 uW, above the 20 uW Stretch at 45 of 45 supply-verified points.

| corner | i stat sch (uA) | i stat ext (uA) | static power sch (uW) | static power ext (uW) | supply verified sch / ext |
|---|---|---|---|---|---|
| tt/novdd/-40C/params:vdd_val=1.08 | 20.220 | 20.233 | 21.838 | 21.852 | yes / yes |
| tt/novdd/-40C/params:vdd_val=1.2 | 20.220 | 20.233 | 24.264 | 24.280 | yes / yes |
| tt/novdd/-40C/params:vdd_val=1.32 | 20.220 | 20.233 | 26.691 | 26.708 | yes / yes |
| tt/novdd/27C/params:vdd_val=1.08 | 20.273 | 20.288 | 21.894 | 21.911 | yes / yes |
| tt/novdd/27C/params:vdd_val=1.2 | 20.273 | 20.288 | 24.327 | 24.345 | yes / yes |
| tt/novdd/27C/params:vdd_val=1.32 | 20.273 | 20.288 | 26.760 | 26.780 | yes / yes |
| tt/novdd/125C/params:vdd_val=1.08 | 20.446 | 20.423 | 22.082 | 22.057 | yes / yes |
| tt/novdd/125C/params:vdd_val=1.2 | 20.450 | 20.426 | 24.540 | 24.512 | yes / yes |
| tt/novdd/125C/params:vdd_val=1.32 | 20.453 | 20.430 | 26.998 | 26.967 | yes / yes |
| ff/novdd/-40C/params:vdd_val=1.08 | 20.218 | 20.231 | 21.836 | 21.850 | yes / yes |
| ff/novdd/-40C/params:vdd_val=1.2 | 20.219 | 20.232 | 24.262 | 24.278 | yes / yes |
| ff/novdd/-40C/params:vdd_val=1.32 | 20.219 | 20.232 | 26.690 | 26.706 | yes / yes |
| ff/novdd/27C/params:vdd_val=1.08 | 20.279 | 20.290 | 21.901 | 21.913 | yes / yes |
| ff/novdd/27C/params:vdd_val=1.2 | 20.280 | 20.291 | 24.336 | 24.349 | yes / yes |
| ff/novdd/27C/params:vdd_val=1.32 | 20.281 | 20.293 | 26.771 | 26.786 | yes / yes |
| ff/novdd/125C/params:vdd_val=1.08 | 20.803 | 20.623 | 22.467 | 22.273 | yes / yes |
| ff/novdd/125C/params:vdd_val=1.2 | 20.818 | 20.637 | 24.981 | 24.764 | yes / yes |
| ff/novdd/125C/params:vdd_val=1.32 | 20.834 | 20.652 | 27.500 | 27.260 | yes / yes |
| ss/novdd/-40C/params:vdd_val=1.08 | 20.218 | 20.231 | 21.836 | 21.850 | yes / yes |
| ss/novdd/-40C/params:vdd_val=1.2 | 20.218 | 20.231 | 24.262 | 24.277 | yes / yes |
| ss/novdd/-40C/params:vdd_val=1.32 | 20.218 | 20.230 | 26.687 | 26.704 | yes / yes |
| ss/novdd/27C/params:vdd_val=1.08 | 20.271 | 20.287 | 21.892 | 21.910 | yes / yes |
| ss/novdd/27C/params:vdd_val=1.2 | 20.270 | 20.286 | 24.325 | 24.343 | yes / yes |
| ss/novdd/27C/params:vdd_val=1.32 | 20.270 | 20.286 | 26.757 | 26.777 | yes / yes |
| ss/novdd/125C/params:vdd_val=1.08 | 20.363 | 20.377 | 21.992 | 22.007 | yes / yes |
| ss/novdd/125C/params:vdd_val=1.2 | 20.363 | 20.377 | 24.436 | 24.453 | yes / yes |
| ss/novdd/125C/params:vdd_val=1.32 | 20.364 | 20.378 | 26.880 | 26.898 | yes / yes |
| fs/novdd/-40C/params:vdd_val=1.08 | 20.219 | 20.232 | 21.837 | 21.851 | yes / yes |
| fs/novdd/-40C/params:vdd_val=1.2 | 20.219 | 20.232 | 24.263 | 24.279 | yes / yes |
| fs/novdd/-40C/params:vdd_val=1.32 | 20.219 | 20.232 | 26.689 | 26.706 | yes / yes |
| fs/novdd/27C/params:vdd_val=1.08 | 20.273 | 20.287 | 21.894 | 21.910 | yes / yes |
| fs/novdd/27C/params:vdd_val=1.2 | 20.273 | 20.287 | 24.327 | 24.344 | yes / yes |
| fs/novdd/27C/params:vdd_val=1.32 | 20.273 | 20.287 | 26.760 | 26.779 | yes / yes |
| fs/novdd/125C/params:vdd_val=1.08 | 20.517 | 20.446 | 22.159 | 22.082 | yes / yes |
| fs/novdd/125C/params:vdd_val=1.2 | 20.520 | 20.448 | 24.624 | 24.538 | yes / yes |
| fs/novdd/125C/params:vdd_val=1.32 | 20.523 | 20.451 | 27.090 | 26.995 | yes / yes |
| sf/novdd/-40C/params:vdd_val=1.08 | 20.219 | 20.232 | 21.837 | 21.851 | yes / yes |
| sf/novdd/-40C/params:vdd_val=1.2 | 20.219 | 20.232 | 24.263 | 24.278 | yes / yes |
| sf/novdd/-40C/params:vdd_val=1.32 | 20.219 | 20.232 | 26.689 | 26.706 | yes / yes |
| sf/novdd/27C/params:vdd_val=1.08 | 20.272 | 20.288 | 21.894 | 21.911 | yes / yes |
| sf/novdd/27C/params:vdd_val=1.2 | 20.272 | 20.288 | 24.327 | 24.345 | yes / yes |
| sf/novdd/27C/params:vdd_val=1.32 | 20.273 | 20.288 | 26.760 | 26.780 | yes / yes |
| sf/novdd/125C/params:vdd_val=1.08 | 20.425 | 20.429 | 22.059 | 22.063 | yes / yes |
| sf/novdd/125C/params:vdd_val=1.2 | 20.430 | 20.434 | 24.516 | 24.521 | yes / yes |
| sf/novdd/125C/params:vdd_val=1.32 | 20.436 | 20.440 | 26.976 | 26.981 | yes / yes |
