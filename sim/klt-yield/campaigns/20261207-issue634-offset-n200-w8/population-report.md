# N = 200 whole-latch offset on the 8 um input pair (issue #634)

**Pre-adoption evidence for draft DR-0033 ([PR #490](https://github.com/2AMLogic/sg13g2-comparator/pull/490)); no spec change, no ratification.** The 15 mV Row 1 Target and the 3 mV staircase are applied unchanged. This campaign is separate from the nominal N = 200 campaign `20261010-n200` (the committed 12 um pair).

## What ran

- DUT: `design/comparator.spice` sha256 `b31b936dd78634b224d882e5f43ceb3b43eb34e5c3400336f09213cef8a39b90` (committed input pair {"XM1": {"l": "0.34u", "w": "12u"}, "XM2": {"l": "0.34u", "w": "12u"}}), with the issue #92 override {"XM1.w": "8u", "XM2.w": "8u"} applied to the inlined DUT: input pair as simulated {"XM1": {"l": "0.34u", "w": "8u"}, "XM2": {"l": "0.34u", "w": "8u"}}, `dut_ib = 2e-05 A`, `dut_vcm = 0.6 V` (nominal).
- Bench: the issue #62 `offset_mc` at N = 200 per PVT point, base seed 20260916, five process parts x 9 PVT points, `klt sim` on the batch fleet with `--wait-for-capacity 600`. Source campaign (stored, see the summary beside this report): `sim/.work/issue-634/20261207-issue634-offset-n200-w8`.
- `klt yield`: `sim/klt-yield/campaigns/20261207-issue634-offset-n200-w8`, engine `klt 0.9.2`.

## Verdict

| check | result |
|---|---|
| distinct PVT corners | 45/45 |
| corners with 200 usable draws | 44/45 (min usable 199, max attempted 200, excluded draws 1) |
| 200 distinct recorded seeds per corner | yes |
| `sample_size.verdict = sufficient` | 45/45 |
| over-limit control `detected` | 45/45 |
| population complete | **NO** |
| ratified 3sigma point estimate, worst over valid corners | `fs_125c_1.08v` 13.369 mV vs <= 15 mV: **INCOMPLETE** (grader: 44/45 valid points) |
| binding corner, per-corner 95% upper bound | `fs_125c_1.08v` 14.660 mV vs strictly below 15.0 mV: **below** |
| binding corner, simultaneous 95% upper bound (Bonferroni, 45) | `fs_125c_1.08v` 15.867 mV: **NOT below** |
| corners with per-corner bound below 15.0 mV | 45/45 |
| corners with simultaneous bound below 15.0 mV | 40/45 |
| corners the engine rejects as non-normal (Anderson-Darling, 5 %) | 45/45 |

### Corners short of 200 usable draws

| point | attempted / usable | excluded draw(s) |
|---|---|---|
| `ss_125c_1.20v` | 200 / 199 | mc119: errored (analysis_aborted,measurement,timestep_too_small) |

Each excluded draw produced no value; it is excluded and counted, never substituted.

## Interval method

- Statistic: 3 x population sigma net of staircase quantization: 3*sqrt(s^2*(n-1)/n - step^2/12), s = Bessel sample sigma (grade.three_sigma_dr_basis, step = 3 mV).
- Upper bound: one-sided chi-square: sigma^2 <= (n-1)s^2 / chi2_{alpha,n-1}; the quantization variance step^2/12 is a known constant and is subtracted after bounding the population variance.
- Assumptions: independent identically distributed normal draws per corner; the bound's calibration rests on normality, which the engine's Anderson-Darling test assesses per corner.
- Per corner: confidence 95% (alpha = 0.050000); coverage is per corner.
- Simultaneous: confidence 95% (alpha = 0.001111); coverage: all 45 corners of this campaign at once (Bonferroni).
- The per-draw yield interval (fraction of draws inside +/-15 mV, Clopper-Pearson) is a separate column: it answers a different question and bounds nothing about 3sigma.

## Per-corner populations

| point | attempted / usable | excl. | seeds | sigma (mV) | corrected 3sigma (mV) | upper, per corner (mV) | upper, simult. (mV) | per-draw yield (95% CP) | Anderson-Darling A2* | normal | skew | ex. kurt. | sample size | control |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ff_-40c_1.08v` | 200 / 200 | 0 | 200 | 3.768 | 10.974 | 12.051 | 13.057 | 1.0000 (0.9817 .. 1.0000) | 5.202 vs 0.787 | rejected | -0.128 | -0.406 | sufficient | detected |
| `ff_-40c_1.20v` | 200 / 200 | 0 | 200 | 3.868 | 11.281 | 12.385 | 13.417 | 1.0000 (0.9817 .. 1.0000) | 5.332 vs 0.787 | rejected | -0.193 | -0.396 | sufficient | detected |
| `ff_-40c_1.32v` | 200 / 200 | 0 | 200 | 3.487 | 10.107 | 11.108 | 12.042 | 1.0000 (0.9817 .. 1.0000) | 6.076 vs 0.787 | rejected | -0.105 | -0.114 | sufficient | detected |
| `ff_125c_1.08v` | 200 / 200 | 0 | 200 | 4.493 | 13.192 | 14.466 | 15.659 | 1.0000 (0.9817 .. 1.0000) | 3.964 vs 0.787 | rejected | 0.305 | 0.135 | sufficient | detected |
| `ff_125c_1.20v` | 200 / 200 | 0 | 200 | 3.827 | 11.153 | 12.246 | 13.267 | 1.0000 (0.9817 .. 1.0000) | 5.719 vs 0.787 | rejected | 0.129 | 0.100 | sufficient | detected |
| `ff_125c_1.32v` | 200 / 200 | 0 | 200 | 3.774 | 10.992 | 12.071 | 13.079 | 1.0000 (0.9817 .. 1.0000) | 5.355 vs 0.787 | rejected | -0.046 | -0.019 | sufficient | detected |
| `ff_27c_1.08v` | 200 / 200 | 0 | 200 | 3.739 | 10.884 | 11.953 | 12.952 | 1.0000 (0.9817 .. 1.0000) | 5.790 vs 0.787 | rejected | 0.320 | -0.006 | sufficient | detected |
| `ff_27c_1.20v` | 200 / 200 | 0 | 200 | 3.750 | 10.916 | 11.988 | 12.989 | 1.0000 (0.9817 .. 1.0000) | 5.297 vs 0.787 | rejected | -0.055 | 0.062 | sufficient | detected |
| `ff_27c_1.32v` | 200 / 200 | 0 | 200 | 4.020 | 11.745 | 12.891 | 13.961 | 1.0000 (0.9817 .. 1.0000) | 4.818 vs 0.787 | rejected | -0.148 | 0.067 | sufficient | detected |
| `fs_-40c_1.08v` | 200 / 200 | 0 | 200 | 3.817 | 11.124 | 12.214 | 13.233 | 1.0000 (0.9817 .. 1.0000) | 5.098 vs 0.787 | rejected | -0.103 | -0.457 | sufficient | detected |
| `fs_-40c_1.20v` | 200 / 200 | 0 | 200 | 3.808 | 11.094 | 12.182 | 13.198 | 1.0000 (0.9817 .. 1.0000) | 5.271 vs 0.787 | rejected | -0.164 | -0.415 | sufficient | detected |
| `fs_-40c_1.32v` | 200 / 200 | 0 | 200 | 3.525 | 10.223 | 11.234 | 12.179 | 1.0000 (0.9817 .. 1.0000) | 6.019 vs 0.787 | rejected | -0.090 | -0.201 | sufficient | detected |
| `fs_125c_1.08v` | 200 / 200 | 0 | 200 | 4.551 | 13.369 | 14.660 | 15.867 | 1.0000 (0.9817 .. 1.0000) | 3.835 vs 0.787 | rejected | 0.204 | 0.031 | sufficient | detected |
| `fs_125c_1.20v` | 200 / 200 | 0 | 200 | 3.744 | 10.899 | 11.969 | 12.969 | 1.0000 (0.9817 .. 1.0000) | 6.190 vs 0.787 | rejected | 0.174 | 0.285 | sufficient | detected |
| `fs_125c_1.32v` | 200 / 200 | 0 | 200 | 3.846 | 11.211 | 12.309 | 13.335 | 1.0000 (0.9817 .. 1.0000) | 5.064 vs 0.787 | rejected | -0.038 | -0.177 | sufficient | detected |
| `fs_27c_1.08v` | 200 / 200 | 0 | 200 | 3.753 | 10.927 | 12.000 | 13.003 | 1.0000 (0.9817 .. 1.0000) | 6.007 vs 0.787 | rejected | 0.338 | 0.003 | sufficient | detected |
| `fs_27c_1.20v` | 200 / 200 | 0 | 200 | 3.722 | 10.832 | 11.897 | 12.891 | 1.0000 (0.9817 .. 1.0000) | 5.463 vs 0.787 | rejected | -0.088 | 0.133 | sufficient | detected |
| `fs_27c_1.32v` | 200 / 200 | 0 | 200 | 4.063 | 11.878 | 13.035 | 14.117 | 1.0000 (0.9817 .. 1.0000) | 4.640 vs 0.787 | rejected | -0.119 | 0.001 | sufficient | detected |
| `sf_-40c_1.08v` | 200 / 200 | 0 | 200 | 3.772 | 10.984 | 12.062 | 13.069 | 1.0000 (0.9817 .. 1.0000) | 5.170 vs 0.787 | rejected | -0.124 | -0.363 | sufficient | detected |
| `sf_-40c_1.20v` | 200 / 200 | 0 | 200 | 3.786 | 11.029 | 12.111 | 13.122 | 1.0000 (0.9817 .. 1.0000) | 5.331 vs 0.787 | rejected | -0.127 | -0.399 | sufficient | detected |
| `sf_-40c_1.32v` | 200 / 200 | 0 | 200 | 3.451 | 9.994 | 10.985 | 11.911 | 1.0000 (0.9817 .. 1.0000) | 6.287 vs 0.787 | rejected | -0.078 | -0.036 | sufficient | detected |
| `sf_125c_1.08v` | 200 / 200 | 0 | 200 | 4.410 | 12.938 | 14.190 | 15.361 | 1.0000 (0.9817 .. 1.0000) | 3.948 vs 0.787 | rejected | 0.297 | 0.073 | sufficient | detected |
| `sf_125c_1.20v` | 200 / 200 | 0 | 200 | 3.792 | 11.047 | 12.130 | 13.143 | 1.0000 (0.9817 .. 1.0000) | 6.325 vs 0.787 | rejected | 0.172 | 0.254 | sufficient | detected |
| `sf_125c_1.32v` | 200 / 200 | 0 | 200 | 3.776 | 10.997 | 12.076 | 13.085 | 1.0000 (0.9817 .. 1.0000) | 5.343 vs 0.787 | rejected | -0.084 | -0.073 | sufficient | detected |
| `sf_27c_1.08v` | 200 / 200 | 0 | 200 | 3.728 | 10.849 | 11.915 | 12.911 | 1.0000 (0.9817 .. 1.0000) | 5.650 vs 0.787 | rejected | 0.287 | -0.041 | sufficient | detected |
| `sf_27c_1.20v` | 200 / 200 | 0 | 200 | 3.760 | 10.947 | 12.022 | 13.026 | 1.0000 (0.9817 .. 1.0000) | 5.333 vs 0.787 | rejected | -0.025 | 0.125 | sufficient | detected |
| `sf_27c_1.32v` | 200 / 200 | 0 | 200 | 4.031 | 11.780 | 12.928 | 14.002 | 1.0000 (0.9817 .. 1.0000) | 4.706 vs 0.787 | rejected | -0.115 | 0.047 | sufficient | detected |
| `ss_-40c_1.08v` | 200 / 200 | 0 | 200 | 3.701 | 10.766 | 11.825 | 12.814 | 1.0000 (0.9817 .. 1.0000) | 5.370 vs 0.787 | rejected | -0.084 | -0.387 | sufficient | detected |
| `ss_-40c_1.20v` | 200 / 200 | 0 | 200 | 3.750 | 10.916 | 11.988 | 12.989 | 1.0000 (0.9817 .. 1.0000) | 5.392 vs 0.787 | rejected | -0.146 | -0.384 | sufficient | detected |
| `ss_-40c_1.32v` | 200 / 200 | 0 | 200 | 3.516 | 10.195 | 11.203 | 12.145 | 1.0000 (0.9817 .. 1.0000) | 6.035 vs 0.787 | rejected | -0.107 | -0.111 | sufficient | detected |
| `ss_125c_1.08v` | 200 / 200 | 0 | 200 | 4.427 | 12.990 | 14.246 | 15.421 | 1.0000 (0.9817 .. 1.0000) | 3.958 vs 0.787 | rejected | 0.231 | 0.160 | sufficient | detected |
| `ss_125c_1.20v` | 200 / 199 * | 1 | 200 | 3.728 | 10.848 | 11.918 | 12.917 | 1.0000 (0.9816 .. 1.0000) | 5.988 vs 0.787 | rejected | 0.140 | 0.285 | sufficient | detected |
| `ss_125c_1.32v` | 200 / 200 | 0 | 200 | 3.797 | 11.060 | 12.145 | 13.159 | 1.0000 (0.9817 .. 1.0000) | 5.235 vs 0.787 | rejected | -0.155 | 0.275 | sufficient | detected |
| `ss_27c_1.08v` | 200 / 200 | 0 | 200 | 3.704 | 10.776 | 11.836 | 12.826 | 1.0000 (0.9817 .. 1.0000) | 6.131 vs 0.787 | rejected | 0.327 | 0.070 | sufficient | detected |
| `ss_27c_1.20v` | 200 / 200 | 0 | 200 | 3.754 | 10.929 | 12.002 | 13.005 | 1.0000 (0.9817 .. 1.0000) | 5.394 vs 0.787 | rejected | -0.066 | 0.142 | sufficient | detected |
| `ss_27c_1.32v` | 200 / 200 | 0 | 200 | 4.062 | 11.875 | 13.032 | 14.114 | 1.0000 (0.9817 .. 1.0000) | 4.616 vs 0.787 | rejected | -0.109 | 0.002 | sufficient | detected |
| `tt_-40c_1.08v` | 200 / 200 | 0 | 200 | 3.808 | 11.094 | 12.182 | 13.198 | 1.0000 (0.9817 .. 1.0000) | 5.182 vs 0.787 | rejected | -0.117 | -0.480 | sufficient | detected |
| `tt_-40c_1.20v` | 200 / 200 | 0 | 200 | 3.807 | 11.091 | 12.178 | 13.194 | 1.0000 (0.9817 .. 1.0000) | 5.234 vs 0.787 | rejected | -0.153 | -0.415 | sufficient | detected |
| `tt_-40c_1.32v` | 200 / 200 | 0 | 200 | 3.464 | 10.034 | 11.029 | 11.958 | 1.0000 (0.9817 .. 1.0000) | 6.190 vs 0.787 | rejected | -0.088 | -0.064 | sufficient | detected |
| `tt_125c_1.08v` | 200 / 200 | 0 | 200 | 4.516 | 13.261 | 14.542 | 15.740 | 1.0000 (0.9817 .. 1.0000) | 3.817 vs 0.787 | rejected | 0.246 | 0.019 | sufficient | detected |
| `tt_125c_1.20v` | 200 / 200 | 0 | 200 | 3.744 | 10.898 | 11.968 | 12.969 | 1.0000 (0.9817 .. 1.0000) | 6.287 vs 0.787 | rejected | 0.139 | 0.286 | sufficient | detected |
| `tt_125c_1.32v` | 200 / 200 | 0 | 200 | 3.800 | 11.071 | 12.156 | 13.171 | 1.0000 (0.9817 .. 1.0000) | 5.251 vs 0.787 | rejected | -0.081 | -0.126 | sufficient | detected |
| `tt_27c_1.08v` | 200 / 200 | 0 | 200 | 3.765 | 10.964 | 12.041 | 13.046 | 1.0000 (0.9817 .. 1.0000) | 5.842 vs 0.787 | rejected | 0.328 | -0.026 | sufficient | detected |
| `tt_27c_1.20v` | 200 / 200 | 0 | 200 | 3.744 | 10.900 | 11.970 | 12.970 | 1.0000 (0.9817 .. 1.0000) | 5.362 vs 0.787 | rejected | -0.019 | 0.105 | sufficient | detected |
| `tt_27c_1.32v` | 200 / 200 | 0 | 200 | 4.030 | 11.777 | 12.926 | 13.999 | 1.0000 (0.9817 .. 1.0000) | 4.688 vs 0.787 | rejected | -0.104 | 0.047 | sufficient | detected |

`*` short of 200 usable draws (see above). Per-corner seeds (200 each, every excluded draw with its sample index and reason) and each corner's engine warnings are in `population-report.json`.

## Limitations

- The 3sigma upper bounds assume independent normal draws per corner; each corner's Anderson-Darling verdict is reported beside its bound, and a corner the engine rejects as non-normal has an indicative bound.
- A corner with fewer than 200 usable draws has its statistics computed on the usable draws; it is reported short of the requested population whatever its bound says, and the ratified grade treats it as invalid.
- The per-draw yield interval (fraction of draws inside +/-15 mV) is a different quantity from the 3sigma statistic and bounds nothing about it.
- Monte Carlo over the PDK's shipped mismatch models at one base seed per campaign; a different seed schedule is a different realization.
- Pre-adoption evidence for draft DR-0033 (PR #490) only: nothing is adopted or ratified by this report.
