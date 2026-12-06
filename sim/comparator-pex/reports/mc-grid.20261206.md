# DR-0002 Rows 1 and 2 on the extracted netlist, as grid results (issue #61)

Derived only from the per-point records that `mc-rollup.20261206.json` names; nothing was simulated for this file and nothing ran locally. Regenerate with `python3 sim/comparator-pex/make_mc_grid.py --check sim/comparator-pex/reports/mc-grid.20261206`. Bounds are quoted from DR-0002 and unchanged: Row 1 Target 3 sigma <= 15 mV, Stretch <= 8 mV; Row 2 Target <= 1.0 mV rms, Stretch <= 0.6 mV.

## Row 1, offset sigma (N = 60 per point)

Statistic: per point, 3 x population sigma net of the 3 mV staircase quantization (N = 60); met only if the worst point meets the bound. 45 of 45 points valid.

- **schematic**: 3 sigma 7.52 mV (ss/-40C/1.32V) to 11.12 mV (fs/125C/1.08V). Target: met at every PVT grid point (worst 11.120 mV at fs/125C/1.08V, within 15 mV). Stretch: NOT MET at 43 of 45 valid points (worst 11.120 mV at fs/125C/1.08V; limit 8 mV).
- **extracted**: 3 sigma 8.38 mV (ff/125C/1.32V) to 10.94 mV (tt/125C/1.08V). Target: met at every PVT grid point (worst 10.940 mV at tt/125C/1.08V, within 15 mV). Stretch: NOT MET at 45 of 45 valid points (worst 10.940 mV at tt/125C/1.08V; limit 8 mV).

Paired shift, extracted minus schematic over the same samples: -1.30 to -0.45 mV (mean -0.91 mV); negative at 45 of 45 points, positive at 0; beyond two standard errors at 3. Reported, not part of the row: the row's statistic is the sigma alone.

Records by client: development 0.8.1.dev1012: 2, development 0.8.1.dev1016: 1, development 0.8.1.dev1045: 1, development 0.8.1.dev1275: 1, development 0.8.1.dev914: 1, development 0.8.1.dev981: 1, development 0.8.1.dev998: 1, not recorded: 3, released 0.9.2: 34. Seeds recorded: 20260916. Seed scope: not recorded: 11 point(s), per_corner: 34 point(s).

| point | compared | client | 3 sigma sch | 3 sigma ext | mean sch | mean ext | paired shift (s.e.) | file |
|---|---|---|---|---|---|---|---|---|
| ff/-40C/1.08V | 60/60 | released 0.9.2 | 8.94 | 9.66 | +0.65 | -0.35 | -1.00 (0.63) | `batch-mc-offset-ff-m40c-108v-n60.20261205.json` |
| ff/-40C/1.20V | 60/60 | released 0.9.2 | 8.03 | 8.56 | -0.20 | -0.75 | -0.55 (0.57) | `batch-mc-offset-ff-m40c-120v-n60.20261205.json` |
| ff/-40C/1.32V | 60/60 | released 0.9.2 | 8.31 | 9.36 | +0.65 | -0.40 | -1.05 (0.59) | `batch-mc-offset-ff-m40c-132v-n60.20261205.json` |
| ff/125C/1.08V | 60/60 | released 0.9.2 | 10.72 | 10.85 | +0.65 | -0.65 | -1.30 (0.57) | `batch-mc-offset-ff-125c-108v-n60.20261205.json` |
| ff/125C/1.20V | 60/60 | released 0.9.2 | 8.85 | 9.51 | +0.05 | -0.40 | -0.45 (0.60) | `batch-mc-offset-ff-125c-120v-n60.20261205.json` |
| ff/125C/1.32V | 60/60 | released 0.9.2 | 8.38 | 8.38 | -0.00 | -0.95 | -0.95 (0.55) | `batch-mc-offset-ff-125c-132v-n60.20261205.json` |
| ff/27C/1.08V | 60/60 | released 0.9.2 | 10.50 | 9.54 | +0.80 | -0.30 | -1.10 (0.71) | `batch-mc-offset-ff-27c-108v-n60.20261205.json` |
| ff/27C/1.20V | 60/60 | released 0.9.2 | 9.44 | 10.21 | -0.00 | -0.85 | -0.85 (0.59) | `batch-mc-offset-ff-27c-120v-n60.20261205.json` |
| ff/27C/1.32V | 60/60 | development 0.8.1.dev1016 | 8.31 | 9.77 | +0.65 | -0.45 | -1.10 (0.60) | `batch-mc-offset-ff-27c-132v-n60.20261101.json` |
| fs/-40C/1.08V | 60/60 | released 0.9.2 | 9.27 | 9.66 | +0.60 | -0.35 | -0.95 (0.64) | `batch-mc-offset-fs-m40c-108v-n60.20261205.json` |
| fs/-40C/1.20V | 60/60 | development 0.8.1.dev1275 | 8.44 | 9.69 | +0.70 | -0.25 | -0.95 (0.61) | `batch-mc-offset-fs-m40c-n60.20261103.json` |
| fs/-40C/1.32V | 60/60 | released 0.9.2 | 8.04 | 8.63 | -0.10 | -0.85 | -0.75 (0.57) | `batch-mc-offset-fs-m40c-132v-n60.20261205.json` |
| fs/125C/1.08V | 60/60 | released 0.9.2 | 11.12 | 10.87 | +0.60 | -0.60 | -1.20 (0.59) | `batch-mc-offset-fs-125c-108v-n60.20261205.json` |
| fs/125C/1.20V | 60/60 | development 0.8.1.dev1045 | 9.24 | 10.28 | +0.65 | -0.50 | -1.15 (0.63) | `batch-mc-offset-fs-125c-n60.20261102.json` |
| fs/125C/1.32V | 60/60 | released 0.9.2 | 8.53 | 9.22 | +0.10 | -0.40 | -0.50 (0.57) | `batch-mc-offset-fs-125c-132v-n60.20261205.json` |
| fs/27C/1.08V | 60/60 | released 0.9.2 | 10.85 | 9.69 | +0.65 | -0.25 | -0.90 (0.74) | `batch-mc-offset-fs-27c-108v-n60.20261205.json` |
| fs/27C/1.20V | 60/60 | released 0.9.2 | 8.63 | 9.66 | +0.65 | -0.35 | -1.00 (0.62) | `batch-mc-offset-fs-27c-120v-n60.20261205.json` |
| fs/27C/1.32V | 60/60 | released 0.9.2 | 9.15 | 10.28 | -0.05 | -0.75 | -0.70 (0.58) | `batch-mc-offset-fs-27c-132v-n60.20261205.json` |
| sf/-40C/1.08V | 60/60 | released 0.9.2 | 9.27 | 9.82 | +0.60 | -0.30 | -0.90 (0.64) | `batch-mc-offset-sf-m40c-108v-n60.20261205.json` |
| sf/-40C/1.20V | 60/60 | released 0.9.2 | 8.51 | 9.54 | +0.60 | -0.30 | -0.90 (0.60) | `batch-mc-offset-sf-m40c-120v-n60.20261205.json` |
| sf/-40C/1.32V | 60/60 | released 0.9.2 | 7.88 | 8.63 | -0.05 | -0.85 | -0.80 (0.57) | `batch-mc-offset-sf-m40c-132v-n60.20261205.json` |
| sf/125C/1.08V | 60/60 | released 0.9.2 | 10.62 | 10.85 | +0.60 | -0.65 | -1.25 (0.56) | `batch-mc-offset-sf-125c-108v-n60.20261205.json` |
| sf/125C/1.20V | 60/60 | released 0.9.2 | 8.69 | 8.43 | +0.05 | -0.90 | -0.95 (0.58) | `batch-mc-offset-sf-125c-120v-n60.20261205.json` |
| sf/125C/1.32V | 60/60 | released 0.9.2 | 8.37 | 8.74 | +0.10 | -0.45 | -0.55 (0.56) | `batch-mc-offset-sf-125c-132v-n60.20261205.json` |
| sf/27C/1.08V | 60/60 | released 0.9.2 | 10.47 | 9.41 | +0.65 | -0.25 | -0.90 (0.71) | `batch-mc-offset-sf-27c-108v-n60.20261205.json` |
| sf/27C/1.20V | 60/60 | not recorded | 8.51 | 9.80 | +0.60 | -0.35 | -0.95 (0.61) | `batch-mc-offset-sf-27c-n60.20261031-b.json` |
| sf/27C/1.32V | 60/60 | released 0.9.2 | 8.69 | 10.07 | -0.10 | -0.85 | -0.75 (0.55) | `batch-mc-offset-sf-27c-132v-n60.20261205.json` |
| ss/-40C/1.08V | 60/60 | development 0.8.1.dev1012 | 9.44 | 9.66 | +0.55 | -0.35 | -0.90 (0.64) | `batch-mc-offset-ss-m40c-108v-n60.20261101.json` |
| ss/-40C/1.20V | 60/60 | released 0.9.2 | 8.97 | 9.55 | +0.60 | -0.25 | -0.85 (0.62) | `batch-mc-offset-ss-m40c-120v-n60.20261205.json` |
| ss/-40C/1.32V | 60/60 | released 0.9.2 | 7.52 | 8.63 | -0.10 | -0.85 | -0.75 (0.56) | `batch-mc-offset-ss-m40c-132v-n60.20261205.json` |
| ss/125C/1.08V | 60/60 | development 0.8.1.dev914 | 9.84 | 10.83 | +0.80 | -0.40 | -1.20 (0.64) | `batch-mc-offset-ss125-n60.20261031.json` |
| ss/125C/1.20V | 60/60 | released 0.9.2 | 10.30 | 9.60 | +0.45 | -0.50 | -0.95 (0.55) | `batch-mc-offset-ss-125c-120v-n60.20261205.json` |
| ss/125C/1.32V | 60/60 | released 0.9.2 | 8.82 | 8.94 | +0.25 | -0.35 | -0.60 (0.56) | `batch-mc-offset-ss-125c-132v-n60.20261205.json` |
| ss/27C/1.08V | 60/60 | development 0.8.1.dev1012 | 9.27 | 9.66 | +0.60 | -0.35 | -0.95 (0.64) | `batch-mc-offset-ss-27c-108v-n60.20261101.json` |
| ss/27C/1.20V | 60/60 | released 0.9.2 | 10.87 | 9.14 | +0.60 | -0.15 | -0.75 (0.73) | `batch-mc-offset-ss-27c-120v-n60.20261205.json` |
| ss/27C/1.32V | 60/60 | released 0.9.2 | 8.69 | 10.31 | -0.05 | -0.70 | -0.65 (0.56) | `batch-mc-offset-ss-27c-132v-n60.20261205.json` |
| tt/-40C/1.08V | 60/60 | released 0.9.2 | 9.27 | 9.66 | +0.60 | -0.35 | -0.95 (0.64) | `batch-mc-offset-tt-m40c-108v-n60.20261205.json` |
| tt/-40C/1.20V | 60/60 | development 0.8.1.dev998 | 8.63 | 9.68 | +0.65 | -0.30 | -0.95 (0.61) | `batch-mc-offset-tt-m40c-n60.20261101.json` |
| tt/-40C/1.32V | 60/60 | released 0.9.2 | 8.51 | 9.36 | +0.60 | -0.40 | -1.00 (0.59) | `batch-mc-offset-tt-m40c-132v-n60.20261205.json` |
| tt/125C/1.08V | 60/60 | released 0.9.2 | 9.88 | 10.94 | +0.75 | -0.45 | -1.20 (0.64) | `batch-mc-offset-tt-125c-108v-n60.20261205.json` |
| tt/125C/1.20V | 60/60 | development 0.8.1.dev981 | 9.24 | 9.92 | +0.65 | -0.40 | -1.05 (0.63) | `batch-mc-offset-tt-125c-n60.20261101.json` |
| tt/125C/1.32V | 60/60 | released 0.9.2 | 8.37 | 8.43 | +0.15 | -0.90 | -1.05 (0.56) | `batch-mc-offset-tt-125c-132v-n60.20261205.json` |
| tt/27C/1.08V | 60/60 | released 0.9.2 | 8.54 | 8.67 | +0.00 | -0.80 | -0.80 (0.59) | `batch-mc-offset-tt-27c-108v-n60.20261205.json` |
| tt/27C/1.20V | 60/60 | not recorded | 8.63 | 9.82 | +0.65 | -0.30 | -0.95 (0.62) | `batch-mc-offset-nominal-n60.20261031.json` |
| tt/27C/1.32V | 60/60 | not recorded | 8.31 | 9.77 | +0.65 | -0.45 | -1.10 (0.60) | `batch-mc-offset-tt-132v-n60.20261031.json` |

## Row 2, input-referred noise (N = 80 trials per rung per point)

Statistic: per point, the two-rung probit-slope sigma 2*od_x/(PhiInv(p+) - PhiInv(p-)) at od_x = 1.0 mV (N = 80); DR-designated summary: the grid-wide mean. A point is valid only under the grader's rules: exactly N trials compared, no repeated trial, the zero-overdrive hit fraction inside [0.1, 0.9] on that leg, and no saturated or inverted rung pair.

- **schematic**:
  - Target: not established: 19 of 45 points valid; partial mean 1.188 mV over them, not graded (limit 1 mV). Stretch: not established: 19 of 45 points valid; partial mean 1.188 mV over them, not graded (limit 0.6 mV).
  - Lenient: 45 points with a value, 0.940 mV (ss/125C/1.20V) to 1.419 mV (ff/125C/1.20V), mean 1.182 mV: above the 1.0 mV Target, not graded.
  - Three-rung fit (not the designated statistic): 45 resolved slopes, 0.940 mV (ss/125C/1.20V) to 1.414 mV (ff/125C/1.20V), mean 1.181 mV; static threshold -0.14 mV (fs/-40C/1.08V) to 0.20 mV (ss/-40C/1.32V).
- **extracted**:
  - Target: not established: 12 of 45 points valid; partial mean 0.670 mV over them, not graded (limit 1 mV). Stretch: not established: 12 of 45 points valid; partial mean 0.670 mV over them, not graded (limit 0.6 mV).
  - Lenient: 30 points with a value, 0.536 mV (tt/-40C/1.32V) to 14.053 mV (ss/-40C/1.20V), mean 1.131 mV: above the 1.0 mV Target, not graded.
  - Three-rung fit (not the designated statistic): 42 resolved slopes, 0.433 mV (tt/-40C/1.32V) to 1.049 mV (ff/125C/1.08V), mean 0.641 mV; static threshold -0.70 mV (tt/125C/1.08V) to -0.10 mV (ss/27C/1.08V).

| point | compared | distinct sch / ext | zero rung sch / ext | 2-rung sch | 2-rung ext | 3-rung ext | valid sch / ext | file |
|---|---|---|---|---|---|---|---|---|
| ff/-40C/1.08V | 80/80 | 80 / 80 | 0.475 / 0.725 | 1.243 | 0.667 | 0.617 | yes | yes | `batch-mc-noise-ff-m40c-108v-n80.20261206.json` |
| ff/-40C/1.20V | 79/80 | 79 / 79 | 0.506 / 0.772 | 1.301 | 0.741 | 0.676 | N | N | `batch-mc-noise-ff-m40c-120v-n80.20261206.json` |
| ff/-40C/1.32V | 79/80 | 79 / 79 | 0.456 / 0.734 | 1.234 | 0.613 | 0.605 | N | N | `batch-mc-noise-ff-m40c-132v-n80.20261206.json` |
| ff/125C/1.08V | 79/80 | 79 / 79 | 0.557 / 0.722 | 1.376 | 1.011 | 1.049 | N | N | `batch-mc-noise-ff-125c-108v-n80.20261206.json` |
| ff/125C/1.20V | 79/80 | 79 / 79 | 0.544 / 0.810 | 1.419 | 0.860 | 0.714 | N | N | `batch-mc-noise-ff-125c-120v-n80.20261206.json` |
| ff/125C/1.32V | 78/80 | 78 / 78 | 0.474 / 0.756 | 0.989 | 0.732 | 0.819 | N | N | `batch-mc-noise-ff-125c-132v-n80.20261206.json` |
| ff/27C/1.08V | 80/80 | 80 / 80 | 0.463 / 0.787 | 1.313 | 0.658 | 0.628 | yes | yes | `batch-mc-noise-ff-27c-108v-n80.20261206.json` |
| ff/27C/1.20V | 77/80 | 77 / 77 | 0.480 / 0.727 | 1.187 | none | 0.736 | N | N S+ | `batch-mc-noise-ff-27c-120v-n80.20261206.json` |
| ff/27C/1.32V | 80/80 | 80 / 80 | 0.525 / 0.725 | 1.288 | none | 0.805 | yes | S+ | `batch-mc-noise-ff-27c-132v-n80.20261206.json` |
| fs/-40C/1.08V | 77/80 | 75 / 77 | 0.547 / 0.740 | 1.373 | 0.737 | 0.712 | N R | N | `batch-mc-noise-fs-m40c-108v-n80.20261206.json` |
| fs/-40C/1.20V | 80/80 | 80 / 80 | 0.438 / 0.738 | 1.220 | 0.590 | 0.561 | yes | yes | `batch-mc-noise-fs-m40c-120v-n80.20261206.json` |
| fs/-40C/1.32V | 80/80 | 80 / 80 | 0.500 / 0.725 | 1.157 | 0.610 | 0.612 | yes | yes | `batch-mc-noise-fs-m40c-132v-n80.20261206.json` |
| fs/125C/1.08V | 80/80 | 80 / 80 | 0.525 / 0.775 | 1.323 | 0.805 | 0.785 | yes | yes | `batch-mc-noise-fs-125c-108v-n80.20261206.json` |
| fs/125C/1.20V | 80/80 | 80 / 80 | 0.512 / 0.812 | 1.155 | none | 0.706 | yes | S+ | `batch-mc-noise-fs-125c-120v-n80.20261206.json` |
| fs/125C/1.32V | 79/80 | 79 / 79 | 0.506 / 0.759 | 1.169 | 0.699 | 0.746 | N | N | `batch-mc-noise-fs-125c-132v-n80.20261206.json` |
| fs/27C/1.08V | 79/80 | 79 / 79 | 0.468 / 0.747 | 1.231 | 0.652 | 0.667 | N | N | `batch-mc-noise-fs-27c-108v-n80.20261206.json` |
| fs/27C/1.20V | 79/80 | 79 / 79 | 0.468 / 0.823 | 1.234 | 0.642 | 0.555 | N | N | `batch-mc-noise-fs-27c-120v-n80.20261206.json` |
| fs/27C/1.32V | 78/80 | 78 / 78 | 0.462 / 0.782 | 1.149 | 0.645 | 0.608 | N | N | `batch-mc-noise-fs-27c-132v-n80.20261206.json` |
| sf/-40C/1.08V | 77/80 | 77 / 77 | 0.455 / 0.623 | 1.043 | 0.737 | 0.842 | N | N | `batch-mc-noise-sf-m40c-108v-n80.20261206.json` |
| sf/-40C/1.20V | 80/80 | 80 / 80 | 0.500 / 0.725 | 1.220 | 0.668 | 0.562 | yes | yes | `batch-mc-noise-sf-m40c-120v-n80.20261206.json` |
| sf/-40C/1.32V | 78/80 | 78 / 78 | 0.474 / 0.769 | 1.119 | 0.654 | 0.467 | N | N | `batch-mc-noise-sf-m40c-132v-n80.20261206.json` |
| sf/125C/1.08V | 80/80 | 80 / 80 | 0.487 / 0.825 | 1.323 | 0.695 | 0.639 | yes | yes | `batch-mc-noise-sf-125c-108v-n80.20261206.json` |
| sf/125C/1.20V | 80/80 | 80 / 80 | 0.463 / 0.800 | 1.187 | none | 0.658 | yes | S+ | `batch-mc-noise-sf-125c-120v-n80.20261206.json` |
| sf/125C/1.32V | 78/80 | 78 / 78 | 0.423 / 0.872 | 0.979 | none | 0.547 | N | N S+ | `batch-mc-noise-sf-125c-132v-n80.20261206.json` |
| sf/27C/1.08V | 80/80 | 80 / 80 | 0.487 / 0.762 | 1.157 | 0.750 | 0.635 | yes | yes | `batch-mc-noise-sf-27c-108v-n80.20261206.json` |
| sf/27C/1.20V | 80/80 | 80 / 80 | 0.475 / 0.812 | 1.042 | 0.748 | 0.629 | yes | yes | `batch-mc-noise-sf-27c-120v-n80.20261206.json` |
| sf/27C/1.32V | 78/80 | 78 / 78 | 0.474 / 0.756 | 1.061 | 0.635 | 0.621 | N | N | `batch-mc-noise-sf-27c-132v-n80.20261206.json` |
| ss/-40C/1.08V | 78/80 | 78 / 78 | 0.538 / 0.000 | 1.117 | none | 1.595 (unresolved) | N | N S- Z | `batch-mc-noise-ss-m40c-108v-n80.20261206.json` |
| ss/-40C/1.20V | 77/80 | 77 / 77 | 0.480 / 0.312 | 1.123 | 14.053 | 10.104 (unresolved) | N | N | `batch-mc-noise-ss-m40c-120v-n80.20261206.json` |
| ss/-40C/1.32V | 79/80 | 79 / 79 | 0.380 / 0.000 | 1.023 | none | 1.684 (unresolved) | N | N S+ Z | `batch-mc-noise-ss-m40c-132v-n80.20261206.json` |
| ss/125C/1.08V | 78/80 | 78 / 78 | 0.449 / 0.821 | 1.179 | 0.722 | 0.688 | N | N | `batch-mc-noise-ss-125c-108v-n80.20261206.json` |
| ss/125C/1.20V | 80/80 | 80 / 80 | 0.512 / 0.787 | 0.940 | none | 0.712 | yes | S+ | `batch-mc-noise-ss-125c-120v-n80.20261206.json` |
| ss/125C/1.32V | 80/80 | 80 / 80 | 0.438 / 0.850 | 1.069 | none | 0.546 | yes | S+ | `batch-mc-noise-ss-125c-132v-n80.20261206.json` |
| ss/27C/1.08V | 77/80 | 77 / 77 | 0.480 / 0.558 | 1.260 | 0.595 | 0.615 | N | N | `batch-mc-noise-ss-27c-108v-n80.20261206.json` |
| ss/27C/1.20V | 80/80 | 80 / 80 | 0.475 / 0.812 | 1.098 | none | 0.535 | yes | S+ | `batch-mc-noise-ss-27c-120v-n80.20261206.json` |
| ss/27C/1.32V | 80/80 | 80 / 80 | 0.438 / 0.738 | 1.011 | 0.543 | 0.483 | yes | yes | `batch-mc-noise-ss-27c-132v-n80.20261206.json` |
| tt/-40C/1.08V | 80/80 | 79 / 80 | 0.468 / 0.800 | 1.101 | 0.588 | 0.440 | R | yes | `batch-mc-noise-tt-m40c-108v-n80.20261206.json` |
| tt/-40C/1.20V | 80/80 | 79 / 80 | 0.430 / 0.738 | 1.231 | none | 0.541 | R | S+ | `batch-mc-noise-tt-m40c-120v-n80.20261206.json` |
| tt/-40C/1.32V | 76/80 | 76 / 76 | 0.434 / 0.789 | 1.355 | 0.536 | 0.433 | N | N | `batch-mc-noise-tt-m40c-132v-n80.20261206.json` |
| tt/125C/1.08V | 80/80 | 80 / 80 | 0.487 / 0.887 | 1.361 | 0.723 | 0.577 | yes | yes | `batch-mc-noise-tt-125c-108v-n80.20261206.json` |
| tt/125C/1.20V | 79/80 | 79 / 79 | 0.430 / 0.810 | 1.133 | none | 0.734 | N | N S+ | `batch-mc-noise-tt-125c-120v-n80.20261206.json` |
| tt/125C/1.32V | 79/80 | 79 / 79 | 0.443 / 0.861 | 1.079 | none | 0.599 | N | N S+ | `batch-mc-noise-tt-125c-132v-n80.20261206.json` |
| tt/27C/1.08V | 80/80 | 80 / 80 | 0.512 / 0.787 | 1.254 | none | 0.660 | yes | S+ | `batch-mc-noise-tt-27c-108v-n80.20261206.json` |
| tt/27C/1.20V | 79/80 | 79 / 79 | 0.430 / 0.785 | 1.137 | 0.613 | 0.552 | N | N | `batch-mc-noise-tt-27c-120v-n80.20261206.json` |
| tt/27C/1.32V | 80/80 | 80 / 80 | 0.450 / 0.800 | 1.218 | none | 0.594 | yes | S+ | `batch-mc-noise-tt-27c-132v-n80.20261206.json` |

Why a point is not valid: `N` fewer than 80 trials compared (errored trials, listed per point in the JSON); `R` a trial repeats another trial's outcome; `S+` / `S-` the +1 mV or the -1 mV rung is saturated, so it has no finite probit; `Z` the zero-overdrive hit fraction is outside [0.1, 0.9]; `O` the rungs do not rise with overdrive.
