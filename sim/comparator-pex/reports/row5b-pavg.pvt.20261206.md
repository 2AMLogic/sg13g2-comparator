# DR-0002 Row 5b on the extracted netlist: the average power by the full-cycle instrument (issue #61)

Derived only from `pex.pavg.pvt.20261206.json` (sha256 `sha256:6ffff9aa5240728d22acbeb6eb4f6d6e2193ef00547a754de65d9d6886fbe0c4`); nothing was simulated for this file. Regenerate with `python3 sim/comparator-pex/make_row5b_table.py --check <fetched envelope> sim/comparator-pex/reports/row5b-pavg.pvt.20261206`. Envelope: klt 0.9.2 (git `046ba74652fc096bd97071fc3237f7159dd40183`), status `error`, 45 corners, 677 passed / 88 failed / 180 errored, layout content hash `sha256:583e99c6ee32474e0209d3aeaeb406393050e2bce9de4674bf091ee6a9e9d80d`, extracted netlist sha256 `b313a02db7afb50da9348e74baab116c9563156678d5e874564beffa27b51d47`, `body_bias` biased (0 unbiased devices), `model_mismatch` `count_only` (device counts differ between the two netlists: representation effects ride in the deltas with the parasitics). Basis: deterministic corner matrix, mismatch off: no Monte Carlo, no seed, no sigma.

The bench is the klt sim port `regeneration` (`sim/kltsim/benches.py`) on the klt-pex body `dut/tb_regeneration_pavg.sp`. Instance A (50 mV overdrive) alone sits on the supply source `vsupa`, so `p_avg` is the average of -v(vdda) x i(vsupa) over 30 ... 60 ns: one full 33.3 MHz cycle holding the input flip at 20 ns (a 1 ns ramp, before the window) and the clock's second rising edge at 40 ns, with the core and its own `dut_ib` reference branch both inside. `p_avg_uw` is that average in uW.

## Row 5b, average power

Stretch <= 20 uW, at every PVT point; met only if the worst valid point meets it. DR-0002 ratifies no Target-column power bound. No bound is changed.

- **schematic**: 27.90 uW (ss / 1.08 V / -40 C) to 38.78 uW (ff / 1.32 V / 125 C) at 45 valid points. **Stretch: NOT MET at 45 of 45 valid points (worst 38.780 uW at ff / 1.32 V / 125 C; limit 20 uW).** Over the Stretch at 45 of them.
- **extracted**: 29.56 uW (ss / 1.08 V / -40 C) to 42.47 uW (ff / 1.32 V / 125 C) at 45 valid points. **Stretch: NOT MET at 45 of 45 valid points (worst 42.467 uW at ff / 1.32 V / 125 C; limit 20 uW).** Over the Stretch at 45 of them.
- Extracted minus schematic at the 45 points valid on both legs, `p_avg_uw`: 1.65 uW (ss / 1.08 V / 27 C) to 3.69 uW (ff / 1.32 V / 125 C); extracted over schematic 1.0580 x (ss / 1.08 V / 125 C) to 1.0974 x (ff / 1.32 V / 27 C). The extracted netlist draws more at 45 of them.

## The schematic leg is the instrument the decision records measured with

- Against the decision records' own text: `p_avg_uw_min` 27.9043 against DR-0003's 27.90 at ss / 1.08 V / -40 C (within; this envelope reads it there); `p_avg_uw_max` 38.7798 against DR-0003's 38.78 at ff / 1.32 V / 125 C (within; this envelope reads it there); `i_static_ua_min` 20.2177 against DR-0002's 20.22 at ss / 1.32 V / -40 C (within; this envelope reads it there); `i_static_ua_max` 20.8335 against DR-0002's 20.83 at ff / 1.32 V / 125 C (within; this envelope reads it there).
- Against the klt-port schematic record (`sim/klt-corner-verification/campaigns/20261009-d73a9ac/regeneration.envelope.json`), `p_avg_uw` and `i_static_ua`: 90 values compared, 0 outside the 0.002 relative tolerance. The largest deviation is 0.0000% on `p_avg_uw` at `tt / 1.32 V / 27 C`. Points over the Stretch: 45 in the record, 45 on this leg.

## The static part and the cycle average above it (reported, not the row's statistic)

The static part is `i_static_ua` x the corner's supply, the 25 ... 29 ns current; the part above it is the cycle average less that product (1 uW over the 30 ns cycle is 30 fJ).

- **schematic**: static current 20.218 uA (ss / 1.32 V / -40 C) to 20.834 uA (ff / 1.32 V / 125 C); static power 21.84 uW (ss / 1.08 V / -40 C) to 27.50 uW (ff / 1.32 V / 125 C); above it 6.07 uW (ss / 1.08 V / -40 C) to 11.28 uW (ff / 1.32 V / 125 C).
- **extracted**: static current 20.230 uA (ss / 1.32 V / -40 C) to 20.652 uA (ff / 1.32 V / 125 C); static power 21.85 uW (ss / 1.08 V / -40 C) to 27.26 uW (ff / 1.32 V / 125 C); above it 7.71 uW (ss / 1.08 V / -40 C) to 15.21 uW (ff / 1.32 V / 125 C).
- The extracted-minus-schematic difference of `p_avg_uw` split the same way at the 45 points: static part -0.24 uW (ff / 1.32 V / 125 C) to 0.02 uW (ss / 1.32 V / 27 C); above it 1.64 uW (ss / 1.08 V / 27 C) to 3.93 uW (ff / 1.32 V / 125 C).

## What the units' diagnostics say

A point counts for Row 5b only with no engine diagnostic. klt's `ngspice_fatal` entry `Error in netlist line no. N, new internal line no. M:` is not one: it is the wrapper ngspice prints around a `.control` command that failed, with the cause on the next log line, which klt drops (klayout-tools#6401, closed after the pinned build). In this envelope it accompanies the measurements that have no value, listed below per leg; it is counted per corner as `failed_measurement_commands`, never as an engine code.

- **schematic**: unit status {'pass': 45}; the wrapper at 0 of 45 points; measurements without a value, by number of points: none.
- **extracted**: unit status {'error': 45}; the wrapper at 45 of 45 points; measurements without a value, by number of points: `resolve_decades` 45, `tau_ps` 45, `td_c` 45, `td_od01_ns` 45.

## Row 3 from the same envelope (corroboration; the statement of record is `batch-extracted-grid.pvt.20261206.md`)

- **3a** `td_od50_ns` (Target <= 1.5 ns; gates dout_od50_first, dout_od50_end):
  - **schematic**: 0.596 ns (ff / 1.08 V / -40 C) to 0.850 ns (ss / 1.32 V / 125 C) at 45 valid points. Target: met at every PVT grid point (worst 0.850 ns at ss / 1.32 V / 125 C, within 1.5 ns).
  - **extracted**: 1.338 ns (ff / 1.08 V / 125 C) to 2.994 ns (ss / 1.32 V / -40 C) at 45 valid points. Target: NOT MET at 43 of 45 valid points (worst 2.994 ns at ss / 1.32 V / -40 C; limit 1.5 ns).
- **3b** `tau_ps` (Target <= 250 ps; gates dout_od1_first, dout_od1_end, dout_od01_first, dout_od01_end):
  - **schematic**: 42.591 ps (ff / 1.32 V / -40 C) to 167.256 ps (ss / 1.08 V / -40 C) at 45 valid points. Target: met at every PVT grid point (worst 167.256 ps at ss / 1.08 V / -40 C, within 250 ps).
  - **extracted**: none at 0 valid points. Target: not established: no valid point; invalid: `no value for tau_ps` at 45 of them.
- **3c** `td_od01_ns` (Target <= 2 ns; gates dout_od01_first, dout_od01_end):
  - **schematic**: 0.910 ns (ff / 1.32 V / -40 C) to 1.662 ns (ss / 1.08 V / -40 C) at 45 valid points. Target: met at every PVT grid point (worst 1.662 ns at ss / 1.08 V / -40 C, within 2 ns).
  - **extracted**: none at 0 valid points. Target: not established: no valid point; invalid: `no value for td_od01_ns` at 45 of them.

## Row 5a coverage from this bench

- Of 45 in-grid points, both supply probes agree with the corner at 45 (schematic) and 45 (extracted), the temperature probe at 45 and 45.

## Run

- **schematic** leg: execution location `worker`. Backend `aws-batch-fleet`. Engine ngspice 47. Runner klt 0.9.0 (`match`, request features `supported`), jobs `klt-sim-b5b23b34ee08` done exit 0 in 26 s (m6i.4xlarge spot, us-east-1b), `klt-sim-4ed41c82e58c` done exit 0 in 25 s (m6i.4xlarge spot, us-east-1b), `klt-sim-a69343c05c38` done exit 0 in 25 s (m6i.4xlarge spot, us-east-1b).
- **extracted** leg: execution location `worker`. Backend `aws-batch-fleet`. Engine ngspice 47. Runner klt 0.9.0 (`match`, request features `supported`), jobs `klt-sim-e5065c8dd44d` failed exit 4 in 56 s (m6i.4xlarge spot, us-east-1b), `klt-sim-76d453eb8fad` failed exit 4 in 57 s (m6i.4xlarge spot, us-east-1b), `klt-sim-bf6bbda3bcf8` failed exit 4 in 55 s (m6i.4xlarge spot, us-east-1b).

| corner | P sch (uW) | P ext (uW) | ext - sch (uW) | static sch / ext (uW) | above sch / ext (uW) | decision gates sch / ext | klt's own gate verdict sch / ext |
|---|---|---|---|---|---|---|---|
| tt / 1.08 V / -40 C | 28.20 | 29.91 | +1.71 | 21.84 / 21.85 | 6.36 / 8.06 | ok / ok | pass/pass / pass/pass |
| tt / 1.2 V / -40 C | 32.01 | 34.23 | +2.22 | 24.26 / 24.28 | 7.75 / 9.95 | ok / ok | pass/pass / pass/pass |
| tt / 1.32 V / -40 C | 36.03 | 38.99 | +2.96 | 26.69 / 26.71 | 9.34 / 12.29 | ok / ok | pass/pass / pass/pass |
| tt / 1.08 V / 27 C | 28.47 | 30.19 | +1.72 | 21.89 / 21.91 | 6.58 / 8.28 | ok / ok | pass/pass / pass/pass |
| tt / 1.2 V / 27 C | 32.35 | 34.62 | +2.27 | 24.33 / 24.35 | 8.02 / 10.27 | ok / ok | pass/pass / pass/pass |
| tt / 1.32 V / 27 C | 36.47 | 39.55 | +3.08 | 26.76 / 26.78 | 9.71 / 12.77 | ok / ok | pass/pass / pass/pass |
| tt / 1.08 V / 125 C | 29.10 | 30.84 | +1.74 | 22.08 / 22.06 | 7.02 / 8.78 | ok / ok | pass/pass / pass/pass |
| tt / 1.2 V / 125 C | 33.13 | 35.49 | +2.35 | 24.54 / 24.51 | 8.60 / 10.98 | ok / ok | pass/pass / pass/pass |
| tt / 1.32 V / 125 C | 37.45 | 40.69 | +3.24 | 27.00 / 26.97 | 10.45 / 13.72 | ok / ok | pass/pass / pass/pass |
| ff / 1.08 V / -40 C | 28.55 | 30.36 | +1.81 | 21.84 / 21.85 | 6.71 / 8.51 | ok / ok | pass/pass / pass/pass |
| ff / 1.2 V / -40 C | 32.48 | 34.93 | +2.45 | 24.26 / 24.28 | 8.22 / 10.65 | ok / ok | pass/pass / pass/pass |
| ff / 1.32 V / -40 C | 36.68 | 40.13 | +3.45 | 26.69 / 26.71 | 9.99 / 13.42 | ok / ok | pass/pass / pass/pass |
| ff / 1.08 V / 27 C | 28.86 | 30.71 | +1.85 | 21.90 / 21.91 | 6.96 / 8.80 | ok / ok | pass/pass / pass/pass |
| ff / 1.2 V / 27 C | 32.88 | 35.43 | +2.55 | 24.34 / 24.35 | 8.55 / 11.08 | ok / ok | pass/pass / pass/pass |
| ff / 1.32 V / 27 C | 37.20 | 40.83 | +3.62 | 26.77 / 26.79 | 10.43 / 14.04 | ok / ok | pass/pass / pass/pass |
| ff / 1.08 V / 125 C | 29.92 | 31.72 | +1.80 | 22.47 / 22.27 | 7.45 / 9.45 | ok / ok | pass/pass / pass/pass |
| ff / 1.2 V / 125 C | 34.18 | 36.74 | +2.56 | 24.98 / 24.76 | 9.20 / 11.97 | ok / ok | pass/pass / pass/pass |
| ff / 1.32 V / 125 C | 38.78 | 42.47 | +3.69 | 27.50 / 27.26 | 11.28 / 15.21 | ok / ok | pass/pass / pass/pass |
| ss / 1.08 V / -40 C | 27.90 | 29.56 | +1.66 | 21.84 / 21.85 | 6.07 / 7.71 | ok / ok | pass/pass / pass/pass |
| ss / 1.2 V / -40 C | 31.63 | 33.72 | +2.09 | 24.26 / 24.28 | 7.37 / 9.45 | ok / ok | pass/pass / pass/pass |
| ss / 1.32 V / -40 C | 35.52 | 38.19 | +2.67 | 26.69 / 26.70 | 8.83 / 11.48 | ok / ok | pass/pass / pass/pass |
| ss / 1.08 V / 27 C | 28.15 | 29.80 | +1.65 | 21.89 / 21.91 | 6.26 / 7.89 | ok / ok | pass/pass / pass/pass |
| ss / 1.2 V / 27 C | 31.93 | 34.03 | +2.10 | 24.32 / 24.34 | 7.60 / 9.69 | ok / ok | pass/pass / pass/pass |
| ss / 1.32 V / 27 C | 35.89 | 38.61 | +2.72 | 26.76 / 26.78 | 9.14 / 11.84 | ok / ok | pass/pass / pass/pass |
| ss / 1.08 V / 125 C | 28.63 | 30.29 | +1.66 | 21.99 / 22.01 | 6.64 / 8.29 | ok / ok | pass/pass / pass/pass |
| ss / 1.2 V / 125 C | 32.53 | 34.68 | +2.16 | 24.44 / 24.45 | 8.09 / 10.23 | ok / ok | pass/pass / pass/pass |
| ss / 1.32 V / 125 C | 36.63 | 39.49 | +2.85 | 26.88 / 26.90 | 9.75 / 12.59 | ok / ok | pass/pass / pass/pass |
| fs / 1.08 V / -40 C | 28.31 | 30.04 | +1.73 | 21.84 / 21.85 | 6.47 / 8.19 | ok / ok | pass/pass / pass/pass |
| fs / 1.2 V / -40 C | 32.13 | 34.37 | +2.24 | 24.26 / 24.28 | 7.87 / 10.09 | ok / ok | pass/pass / pass/pass |
| fs / 1.32 V / -40 C | 36.16 | 39.14 | +2.98 | 26.69 / 26.71 | 9.47 / 12.44 | ok / ok | pass/pass / pass/pass |
| fs / 1.08 V / 27 C | 28.58 | 30.32 | +1.74 | 21.89 / 21.91 | 6.68 / 8.41 | ok / ok | pass/pass / pass/pass |
| fs / 1.2 V / 27 C | 32.47 | 34.76 | +2.28 | 24.33 / 24.34 | 8.14 / 10.41 | ok / ok | pass/pass / pass/pass |
| fs / 1.32 V / 27 C | 36.60 | 39.69 | +3.09 | 26.76 / 26.78 | 9.84 / 12.91 | ok / ok | pass/pass / pass/pass |
| fs / 1.08 V / 125 C | 29.26 | 30.99 | +1.72 | 22.16 / 22.08 | 7.11 / 8.91 | ok / ok | pass/pass / pass/pass |
| fs / 1.2 V / 125 C | 33.32 | 35.65 | +2.32 | 24.62 / 24.54 | 8.70 / 11.11 | ok / ok | pass/pass / pass/pass |
| fs / 1.32 V / 125 C | 37.65 | 40.85 | +3.20 | 27.09 / 27.00 | 10.56 / 13.85 | ok / ok | pass/pass / pass/pass |
| sf / 1.08 V / -40 C | 28.09 | 29.78 | +1.69 | 21.84 / 21.85 | 6.25 / 7.93 | ok / ok | pass/pass / pass/pass |
| sf / 1.2 V / -40 C | 31.89 | 34.09 | +2.20 | 24.26 / 24.28 | 7.63 / 9.81 | ok / ok | pass/pass / pass/pass |
| sf / 1.32 V / -40 C | 35.90 | 38.85 | +2.95 | 26.69 / 26.71 | 9.21 / 12.14 | ok / ok | pass/pass / pass/pass |
| sf / 1.08 V / 27 C | 28.36 | 30.06 | +1.70 | 21.89 / 21.91 | 6.46 / 8.15 | ok / ok | pass/pass / pass/pass |
| sf / 1.2 V / 27 C | 32.23 | 34.48 | +2.25 | 24.33 / 24.35 | 7.90 / 10.14 | ok / ok | pass/pass / pass/pass |
| sf / 1.32 V / 27 C | 36.33 | 39.40 | +3.06 | 26.76 / 26.78 | 9.57 / 12.62 | ok / ok | pass/pass / pass/pass |
| sf / 1.08 V / 125 C | 28.97 | 30.72 | +1.75 | 22.06 / 22.06 | 6.91 / 8.66 | ok / ok | pass/pass / pass/pass |
| sf / 1.2 V / 125 C | 33.00 | 35.36 | +2.36 | 24.52 / 24.52 | 8.48 / 10.84 | ok / ok | pass/pass / pass/pass |
| sf / 1.32 V / 125 C | 37.30 | 40.56 | +3.26 | 26.98 / 26.98 | 10.32 / 13.58 | ok / ok | pass/pass / pass/pass |
