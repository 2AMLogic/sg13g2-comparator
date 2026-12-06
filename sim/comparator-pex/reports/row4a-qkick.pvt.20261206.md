# DR-0002 Row 4a on the extracted netlist: the injected charge by the direct instrument (issue #61)

Derived only from `pex.qkick.pvt.20261206.json` (sha256 `sha256:a3347e220c323ef7b8f613b32e4c1640c4acc79609880a2a57d1fbaf07d8c050`); nothing was simulated for this file and nothing ran locally. Regenerate with `python3 sim/comparator-pex/make_row4a_table.py --check <fetched envelope> sim/comparator-pex/reports/row4a-qkick.pvt.20261206`. Envelope: klt 0.9.2 (git `046ba74652fc096bd97071fc3237f7159dd40183`), status `fail`, 45 corners, 1174 passed / 41 failed / 0 errored, layout content hash `sha256:583e99c6ee32474e0209d3aeaeb406393050e2bce9de4674bf091ee6a9e9d80d`, extracted netlist sha256 `b313a02db7afb50da9348e74baab116c9563156678d5e874564beffa27b51d47`, `body_bias` biased (0 unbiased devices), `model_mismatch` `count_only` (device counts differ between the two netlists: representation effects ride in the deltas with the parasitics).

The bench is the klt sim port `kickback` (`sim/kltsim/benches.py`) on the klt-pex body `dut/tb_kickback_qkick.sp`: each branch-A input pin is reached through a 0 V ammeter whose current is integrated onto 1 pF, so `qkick_p_fc` and `qkick_n_fc` are the peak |q(t) - q(29 ns)| x 1e3 over 30 ... 45 ns on the + and the - input (1 kohm / 100 fF drive), and `qkick_fc` is their maximum, the worst side. The instrument was validated against known charge in `sim/klt-corner-verification/campaigns/20261009-issue78`.

## Row 4a, injected charge

Target <= 25 fC/side, Stretch <= 8 fC/side, at every PVT point; met only if the worst valid point meets it. No bound is changed.

- **schematic**: 23.58 fC/side (ss/novdd/-40C/params:vdd_val=1.08) to 31.46 fC/side (ff/novdd/125C/params:vdd_val=1.32) at 45 valid points; + input 23.36 fC/side (ss/novdd/-40C/params:vdd_val=1.08) to 30.87 fC/side (ff/novdd/125C/params:vdd_val=1.32), - input 23.58 fC/side (ss/novdd/-40C/params:vdd_val=1.08) to 31.46 fC/side (ff/novdd/125C/params:vdd_val=1.32). **Target: NOT MET at 39 of 45 valid points (worst 31.462 fC/side at ff/novdd/125C/params:vdd_val=1.32; limit 25 fC/side). Stretch: NOT MET at 45 of 45 valid points (worst 31.462 fC/side at ff/novdd/125C/params:vdd_val=1.32; limit 8 fC/side).** Over the Target at 39 and over the Stretch at 45 of the valid points.
  - klt's own limit verdict on this leg agrees with the bound at 45 of 45 valid points (39 fail, 6 pass).
  - The estimator `kick_1k_peak_mv x 100 fF` reads 8.77 fC/side (ss/novdd/-40C/params:vdd_val=1.08) to 14.33 fC/side (ff/novdd/125C/params:vdd_val=1.32); the direct value is 2.09 x (ff/novdd/-40C/params:vdd_val=1.32) to 2.79 x (ss/novdd/125C/params:vdd_val=1.08) of it.
- **extracted**: 23.86 fC/side (ss/novdd/-40C/params:vdd_val=1.08) to 31.56 fC/side (ff/novdd/125C/params:vdd_val=1.32) at 45 valid points; + input 23.59 fC/side (ss/novdd/-40C/params:vdd_val=1.08) to 30.94 fC/side (ff/novdd/125C/params:vdd_val=1.32), - input 23.86 fC/side (ss/novdd/-40C/params:vdd_val=1.08) to 31.56 fC/side (ff/novdd/125C/params:vdd_val=1.32). **Target: NOT MET at 41 of 45 valid points (worst 31.564 fC/side at ff/novdd/125C/params:vdd_val=1.32; limit 25 fC/side). Stretch: NOT MET at 45 of 45 valid points (worst 31.564 fC/side at ff/novdd/125C/params:vdd_val=1.32; limit 8 fC/side).** Over the Target at 41 and over the Stretch at 45 of the valid points.
  - klt's own limit verdict on this leg agrees with the bound at 45 of 45 valid points (41 fail, 4 pass).
  - The estimator `kick_1k_peak_mv x 100 fF` reads 7.93 fC/side (ss/novdd/-40C/params:vdd_val=1.08) to 13.38 fC/side (ff/novdd/125C/params:vdd_val=1.32); the direct value is 2.27 x (ff/novdd/-40C/params:vdd_val=1.32) to 3.07 x (ss/novdd/125C/params:vdd_val=1.08) of it.
- Extracted minus schematic, the worst side of each, at the 45 points valid on both legs: -0.02 fC/side (sf/novdd/125C/params:vdd_val=1.08) to 0.83 fC/side (sf/novdd/-40C/params:vdd_val=1.2); the extracted netlist injects more at 44 of them.

## The schematic leg is the instrument DR-0003 measured with

- Against DR-0003's own text (the schematic leg and the quoted figure, both at 0.01 fC; binding point ff / 1.32 V / 125 C): `qkick_fc_min` 23.5817 against 23.58 (within); `qkick_fc_max` 31.4623 against 31.46 (within); `binding_p_fc` 30.8702 against 30.87 (within); `binding_n_fc` 31.4623 against 31.46 (within); `points_over_target` 39 against 39 (within); `points_over_stretch` 45 against 45 (within).
- Against the klt-port schematic record it quotes (`sim/klt-corner-verification/campaigns/20261009-d73a9ac/kickback.envelope.json`, 90 sides at 45 corners, tolerance 0.002 relative): the largest deviation is 0.0491% on `qkick_n_fc` at `ff/novdd/27C/params:vdd_val=1.2`; 0 sides sit outside the tolerance. The record was made by another client and engine build; this agreement is what makes the extracted leg of this envelope a reading of the same instrument.

## Rows 4b and 4c from the same envelope (corroboration; the statement of record is `row45-grid.pvt.20261206.md`)

- **schematic**: signal-dependent residue 2.03 uV (fs/novdd/125C/params:vdd_val=1.32) to 15.63 uV (ss/novdd/-40C/params:vdd_val=1.08) at 44 valid points; Target: not established: no violation at the 44 valid points of 45 (worst 15.633 uV at ss/novdd/-40C/params:vdd_val=1.08; limit 100 uV); Stretch: not established: no violation at the 44 valid points of 45 (worst 15.633 uV at ss/novdd/-40C/params:vdd_val=1.08; limit 30 uV). Peak excursion 87.66 mV (ss/novdd/-40C/params:vdd_val=1.08) to 143.28 mV (ff/novdd/125C/params:vdd_val=1.32).
  - invalid for the residue: `sf/novdd/-40C/params:vdd_val=1.2` (decision gate dout_float_big_end below 0.9).
  - `sf/novdd/-40C/params:vdd_val=1.2` carries the engine diagnostic `nonconvergence`.
  - Floating-input branches at 29 ns, before the decision: the +100 mV branch's differential `cd0` 0.0215 V (sf/novdd/-40C/params:vdd_val=1.2) to 0.1000 V (ss/novdd/-40C/params:vdd_val=1.08); the +1 mV branch's `bd0` 0.000215 V (sf/novdd/-40C/params:vdd_val=1.2) to 0.001000 V (ss/novdd/-40C/params:vdd_val=1.08) and its common mode `bc0` -0.4645 V (sf/novdd/-40C/params:vdd_val=1.2) to 0.0164 V (ff/novdd/125C/params:vdd_val=1.32).
- **extracted**: signal-dependent residue 3.35 uV (ff/novdd/125C/params:vdd_val=1.32) to 16.54 uV (ss/novdd/-40C/params:vdd_val=1.08) at 45 valid points; Target: met at every PVT grid point (worst 16.542 uV at ss/novdd/-40C/params:vdd_val=1.08, within 100 uV); Stretch: met at every PVT grid point (worst 16.542 uV at ss/novdd/-40C/params:vdd_val=1.08, within 30 uV). Peak excursion 79.34 mV (ss/novdd/-40C/params:vdd_val=1.08) to 133.79 mV (ff/novdd/125C/params:vdd_val=1.32).
  - Floating-input branches at 29 ns, before the decision: the +100 mV branch's differential `cd0` 0.0930 V (ff/novdd/125C/params:vdd_val=1.32) to 0.1000 V (ss/novdd/-40C/params:vdd_val=1.08); the +1 mV branch's `bd0` 0.000930 V (ff/novdd/125C/params:vdd_val=1.32) to 0.001000 V (sf/novdd/-40C/params:vdd_val=1.08) and its common mode `bc0` 0.0001 V (ss/novdd/-40C/params:vdd_val=1.08) to 0.0165 V (ff/novdd/125C/params:vdd_val=1.32).

## Row 5a coverage from this bench

- Of 45 in-grid points, the supply probe agrees with the corner at 45 (schematic) and 45 (extracted), the temperature probe at 45 and 45. This is the first klt-pex request that carries a temperature probe.

## Run

- **schematic** leg: runner klt 0.9.0 (`match`, request features `supported`), engine ngspice 47; jobs `klt-sim-34ec9f026a7a` failed exit 3 in 46 s (m6i.4xlarge spot, us-east-1b), `klt-sim-b1cabbef0552` failed exit 3 in 26 s (m6i.4xlarge spot, us-east-1b), `klt-sim-51caaba45073` failed exit 3 in 23 s (m6i.4xlarge spot, us-east-1b).
- **extracted** leg: runner klt 0.9.0 (`match`, request features `supported`), engine ngspice 47; jobs `klt-sim-741cd305cfe8` failed exit 3 in 53 s (m6i.4xlarge spot, us-east-1b), `klt-sim-5c8d5ffad82e` failed exit 3 in 54 s (m6i.4xlarge spot, us-east-1b), `klt-sim-08255db5e4c9` failed exit 3 in 54 s (m6i.4xlarge spot, us-east-1d).

| corner | Q + sch | Q - sch | Q sch | Q + ext | Q - ext | Q ext | peak sch / ext (mV) | direct over estimator sch / ext | charge gate sch / ext | klt's own verdict sch / ext |
|---|---|---|---|---|---|---|---|---|---|---|
| tt / 1.08 V / -40 C | 25.00 | 25.24 | 25.24 | 25.35 | 25.65 | 25.65 | 103.73 / 94.65 | 2.43 / 2.71 | ok / ok | fail / fail |
| tt / 1.2 V / -40 C | 26.00 | 26.27 | 26.27 | 26.43 | 26.79 | 26.79 | 114.38 / 105.44 | 2.30 / 2.54 | ok / ok | fail / fail |
| tt / 1.32 V / -40 C | 26.97 | 27.30 | 27.30 | 27.44 | 27.88 | 27.88 | 123.04 / 114.40 | 2.22 / 2.44 | ok / ok | fail / fail |
| tt / 1.08 V / 27 C | 25.74 | 26.04 | 26.04 | 25.93 | 26.30 | 26.30 | 105.16 / 95.95 | 2.48 / 2.74 | ok / ok | fail / fail |
| tt / 1.2 V / 27 C | 26.74 | 27.10 | 27.10 | 27.01 | 27.46 | 27.46 | 115.82 / 106.60 | 2.34 / 2.58 | ok / ok | fail / fail |
| tt / 1.32 V / 27 C | 27.72 | 28.15 | 28.15 | 28.02 | 28.55 | 28.55 | 124.54 / 115.49 | 2.26 / 2.47 | ok / ok | fail / fail |
| tt / 1.08 V / 125 C | 26.98 | 27.40 | 27.40 | 26.99 | 27.44 | 27.44 | 108.29 / 99.06 | 2.53 / 2.77 | ok / ok | fail / fail |
| tt / 1.2 V / 125 C | 27.97 | 28.47 | 28.47 | 28.04 | 28.57 | 28.57 | 118.37 / 109.06 | 2.40 / 2.62 | ok / ok | fail / fail |
| tt / 1.32 V / 125 C | 28.93 | 29.50 | 29.50 | 29.05 | 29.66 | 29.66 | 126.76 / 117.56 | 2.33 / 2.52 | ok / ok | fail / fail |
| ff / 1.08 V / -40 C | 27.02 | 27.24 | 27.24 | 27.35 | 27.68 | 27.68 | 121.92 / 112.22 | 2.23 / 2.47 | ok / ok | fail / fail |
| ff / 1.2 V / -40 C | 28.03 | 28.33 | 28.33 | 28.42 | 28.81 | 28.81 | 132.13 / 122.75 | 2.14 / 2.35 | ok / ok | fail / fail |
| ff / 1.32 V / -40 C | 29.01 | 29.36 | 29.36 | 29.44 | 29.88 | 29.88 | 140.38 / 131.44 | 2.09 / 2.27 | ok / ok | fail / fail |
| ff / 1.08 V / 27 C | 27.73 | 28.05 | 28.05 | 27.88 | 28.29 | 28.29 | 123.35 / 113.48 | 2.27 / 2.49 | ok / ok | fail / fail |
| ff / 1.2 V / 27 C | 28.75 | 29.13 | 29.13 | 28.96 | 29.42 | 29.42 | 133.49 / 123.80 | 2.18 / 2.38 | ok / ok | fail / fail |
| ff / 1.32 V / 27 C | 29.73 | 30.17 | 30.17 | 29.97 | 30.49 | 30.49 | 141.77 / 132.40 | 2.13 / 2.30 | ok / ok | fail / fail |
| ff / 1.08 V / 125 C | 28.91 | 29.36 | 29.36 | 28.89 | 29.38 | 29.38 | 125.98 / 116.12 | 2.33 / 2.53 | ok / ok | fail / fail |
| ff / 1.2 V / 125 C | 29.91 | 30.43 | 30.43 | 29.93 | 30.49 | 30.49 | 135.46 / 125.72 | 2.25 / 2.42 | ok / ok | fail / fail |
| ff / 1.32 V / 125 C | 30.87 | 31.46 | 31.46 | 30.94 | 31.56 | 31.56 | 143.28 / 133.79 | 2.20 / 2.36 | ok / ok | fail / fail |
| ss / 1.08 V / -40 C | 23.36 | 23.58 | 23.58 | 23.59 | 23.86 | 23.86 | 87.66 / 79.34 | 2.69 / 3.01 | ok / ok | pass / pass |
| ss / 1.2 V / -40 C | 24.27 | 24.54 | 24.54 | 24.68 | 25.04 | 25.04 | 98.90 / 90.63 | 2.48 / 2.76 | ok / ok | pass / fail |
| ss / 1.32 V / -40 C | 25.21 | 25.53 | 25.53 | 25.70 | 26.14 | 26.14 | 107.84 / 99.81 | 2.37 / 2.62 | ok / ok | fail / fail |
| ss / 1.08 V / 27 C | 24.07 | 24.33 | 24.33 | 24.25 | 24.57 | 24.57 | 88.77 / 80.50 | 2.74 / 3.05 | ok / ok | pass / pass |
| ss / 1.2 V / 27 C | 25.04 | 25.38 | 25.38 | 25.35 | 25.74 | 25.74 | 100.03 / 91.58 | 2.54 / 2.81 | ok / ok | fail / fail |
| ss / 1.32 V / 27 C | 25.99 | 26.40 | 26.40 | 26.37 | 26.87 | 26.87 | 109.16 / 100.79 | 2.42 / 2.67 | ok / ok | fail / fail |
| ss / 1.08 V / 125 C | 25.27 | 25.65 | 25.65 | 25.31 | 25.71 | 25.71 | 91.93 / 83.75 | 2.79 / 3.07 | ok / ok | fail / fail |
| ss / 1.2 V / 125 C | 26.25 | 26.72 | 26.72 | 26.37 | 26.86 | 26.86 | 102.64 / 94.16 | 2.60 / 2.85 | ok / ok | fail / fail |
| ss / 1.32 V / 125 C | 27.19 | 27.73 | 27.73 | 27.37 | 27.95 | 27.95 | 111.52 / 102.96 | 2.49 / 2.71 | ok / ok | fail / fail |
| fs / 1.08 V / -40 C | 26.43 | 26.64 | 26.64 | 26.87 | 27.14 | 27.14 | 107.70 / 98.40 | 2.47 / 2.76 | ok / ok | fail / fail |
| fs / 1.2 V / -40 C | 27.42 | 27.70 | 27.70 | 27.95 | 28.33 | 28.33 | 120.06 / 110.64 | 2.31 / 2.56 | ok / ok | fail / fail |
| fs / 1.32 V / -40 C | 28.43 | 28.75 | 28.75 | 29.00 | 29.43 | 29.43 | 129.96 / 120.75 | 2.21 / 2.44 | ok / ok | fail / fail |
| fs / 1.08 V / 27 C | 27.19 | 27.47 | 27.47 | 27.47 | 27.81 | 27.81 | 108.72 / 99.42 | 2.53 / 2.80 | ok / ok | fail / fail |
| fs / 1.2 V / 27 C | 28.21 | 28.56 | 28.56 | 28.56 | 28.98 | 28.98 | 121.00 / 111.40 | 2.36 / 2.60 | ok / ok | fail / fail |
| fs / 1.32 V / 27 C | 29.21 | 29.63 | 29.63 | 29.60 | 30.12 | 30.12 | 130.98 / 121.45 | 2.26 / 2.48 | ok / ok | fail / fail |
| fs / 1.08 V / 125 C | 28.47 | 28.88 | 28.88 | 28.54 | 28.98 | 28.98 | 111.60 / 102.37 | 2.59 / 2.83 | ok / ok | fail / fail |
| fs / 1.2 V / 125 C | 29.49 | 29.98 | 29.98 | 29.62 | 30.16 | 30.16 | 123.22 / 113.64 | 2.43 / 2.65 | ok / ok | fail / fail |
| fs / 1.32 V / 125 C | 30.46 | 31.03 | 31.03 | 30.65 | 31.26 | 31.26 | 132.78 / 123.17 | 2.34 / 2.54 | ok / ok | fail / fail |
| sf / 1.08 V / -40 C | 23.73 | 23.96 | 23.96 | 23.98 | 24.28 | 24.28 | 99.67 / 91.03 | 2.40 / 2.67 | ok / ok | pass / pass |
| sf / 1.2 V / -40 C | 24.29 | 24.59 | 24.59 | 25.02 | 25.42 | 25.42 | 108.84 / 100.50 | 2.26 / 2.53 | ok / ok | pass (nonconvergence) / fail |
| sf / 1.32 V / -40 C | 25.64 | 25.98 | 25.98 | 26.00 | 26.47 | 26.47 | 116.38 / 108.36 | 2.23 / 2.44 | ok / ok | fail / fail |
| sf / 1.08 V / 27 C | 24.43 | 24.73 | 24.73 | 24.56 | 24.91 | 24.91 | 101.39 / 92.54 | 2.44 / 2.69 | ok / ok | pass / pass |
| sf / 1.2 V / 27 C | 25.41 | 25.78 | 25.78 | 25.60 | 26.05 | 26.05 | 110.61 / 101.92 | 2.33 / 2.56 | ok / ok | fail / fail |
| sf / 1.32 V / 27 C | 26.35 | 26.78 | 26.78 | 26.59 | 27.12 | 27.12 | 118.20 / 109.86 | 2.27 / 2.47 | ok / ok | fail / fail |
| sf / 1.08 V / 125 C | 25.61 | 26.03 | 26.03 | 25.57 | 26.00 | 26.00 | 104.68 / 95.77 | 2.49 / 2.71 | ok / ok | fail / fail |
| sf / 1.2 V / 125 C | 26.57 | 27.07 | 27.07 | 26.59 | 27.11 | 27.11 | 113.41 / 104.62 | 2.39 / 2.59 | ok / ok | fail / fail |
| sf / 1.32 V / 125 C | 27.50 | 28.07 | 28.07 | 27.56 | 28.16 | 28.16 | 120.76 / 112.18 | 2.32 / 2.51 | ok / ok | fail / fail |
