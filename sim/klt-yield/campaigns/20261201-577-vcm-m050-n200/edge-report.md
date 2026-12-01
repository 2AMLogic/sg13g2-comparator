# DR-0004 edge offset evidence at 0.55 V (`vcm-m050`, issue #577)

**Supplementary evidence for the DR-0004 draft ([PR #166](https://github.com/2AMLogic/sg13g2-comparator/pull/166)); no spec change, no ratification.** The 15 mV Row 1 Target and the 3 mV staircase are applied unchanged. The #79 parent (`20261009-5185f52`, N = 60) and the historical nominal ratification (N = 60) stay identifiable; this campaign is separate.

## What ran

- DUT: `design/comparator.spice` sha256 `b31b936dd78634b224d882e5f43ceb3b43eb34e5c3400336f09213cef8a39b90`, input pair {"XM1": {"l": "0.34u", "w": "12u"}, "XM2": {"l": "0.34u", "w": "12u"}} (the DR-0001 geometry PR #166 proposes to qualify), `dut_ib = 2e-05 A`, absolute input common mode **0.55 V** (`dut_vcm` override; nominal 0.6 V -50 mV).
- Bench: the issue #62 `offset_mc` at N = 200 per PVT point, base seed 20260916, five process parts x 9 PVT points, `klt sim` on the batch fleet with `--wait-for-capacity 600`. Source campaign (stored, see the summary beside this report): `sim/.work/issue-577/20261201-577-vcm-m050-n200`.
- `klt yield`: `sim/klt-yield/campaigns/20261201-577-vcm-m050-n200`, engine `klt 0.9.2`.

## Verdict

| check | result |
|---|---|
| distinct PVT corners | 45/45 |
| corners with >= 200 usable draws | 43/45 (min usable 199, max attempted 200, excluded draws 2) |
| usable-draw gate (200 at every corner) | **NOT met** |
| 200 distinct recorded seeds per corner | yes |
| `sample_size.verdict = sufficient` | 45/45 |
| over-limit control `detected` | 45/45 |
| yield gate (both 45/45) | **met** |
| population complete | **NO** |
| binding corner, per-corner 95% upper bound | `ff_125c_1.08v` 11.981 mV vs strictly below 15.0 mV: **below** |
| binding corner, simultaneous 95% upper bound (Bonferroni, 45) | `ff_125c_1.08v` 12.982 mV: **below** |
| corners with per-corner bound below 15.0 mV | 45/45 |
| corners with simultaneous bound below 15.0 mV | 45/45 |
| engine non-normal warnings | 45/45 |
| DR-0004 offset gate (yield 45/45, 200 usable everywhere, bound below 15.0 mV) | **NOT met: unqualified edge** |

### Corners short of 200 usable draws

| point | attempted / usable | excluded draw(s) |
|---|---|---|
| `sf_-40c_1.20v` | 200 / 199 | mc23: errored (analysis_aborted,measurement,timestep_too_small) |
| `tt_-40c_1.32v` | 200 / 199 | mc12: errored (analysis_aborted,measurement,timestep_too_small) |

Each excluded draw aborted in ngspice and produced no value; it is excluded and counted, never substituted. The population at such a corner is short of the DR-0004 requirement, so the edge is unqualified at it whatever its bound says.

## Interval method

- Statistic: 3 x population sigma net of staircase quantization: 3*sqrt(s^2*(n-1)/n - step^2/12), s = Bessel sample sigma (grade.three_sigma_dr_basis, step = 3 mV).
- Upper bound: one-sided chi-square: sigma^2 <= (n-1)s^2 / chi2_{alpha,n-1}; the quantization variance step^2/12 is a known constant and is subtracted after bounding the population variance.
- Assumptions: independent identically distributed normal draws per corner; the bound's calibration rests on normality, which the engine's Anderson-Darling test assesses per corner.
- Per corner: confidence 95% (alpha = 0.050000); coverage is per corner.
- Simultaneous: confidence 95% (alpha = 0.001111); coverage: all 45 corners of this edge at once (Bonferroni).
- The per-draw yield interval (fraction of draws inside +/-15 mV, Clopper-Pearson) is a separate column: it answers a different question and bounds nothing about 3sigma.

## Per-corner populations

| point | attempted / usable | excl. | seeds | sigma (mV) | corrected 3sigma (mV) | upper, per corner (mV) | upper, simult. (mV) | per-draw yield (95% CP) | sample size | control | non-normal |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `ff_-40c_1.08v` | 200 / 200 | 0 | 200 | 3.112 | 8.944 | 9.845 | 10.684 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ff_-40c_1.20v` | 200 / 200 | 0 | 200 | 3.138 | 9.023 | 9.930 | 10.776 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ff_-40c_1.32v` | 200 / 200 | 0 | 200 | 2.836 | 8.079 | 8.906 | 9.676 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ff_125c_1.08v` | 200 / 200 | 0 | 200 | 3.748 | 10.909 | 11.981 | 12.982 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ff_125c_1.20v` | 200 / 200 | 0 | 200 | 3.022 | 8.663 | 9.540 | 10.357 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ff_125c_1.32v` | 200 / 200 | 0 | 200 | 3.268 | 9.429 | 10.371 | 11.250 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ff_27c_1.08v` | 200 / 200 | 0 | 200 | 3.252 | 9.378 | 10.316 | 11.191 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ff_27c_1.20v` | 200 / 200 | 0 | 200 | 3.123 | 8.976 | 9.879 | 10.721 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ff_27c_1.32v` | 200 / 200 | 0 | 200 | 3.267 | 9.425 | 10.367 | 11.246 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_-40c_1.08v` | 200 / 200 | 0 | 200 | 3.145 | 9.046 | 9.955 | 10.803 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_-40c_1.20v` | 200 / 200 | 0 | 200 | 3.123 | 8.976 | 9.879 | 10.721 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_-40c_1.32v` | 200 / 200 | 0 | 200 | 2.837 | 8.083 | 8.911 | 9.681 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_125c_1.08v` | 200 / 200 | 0 | 200 | 3.681 | 10.704 | 11.758 | 12.742 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_125c_1.20v` | 200 / 200 | 0 | 200 | 3.052 | 8.756 | 9.640 | 10.464 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_125c_1.32v` | 200 / 200 | 0 | 200 | 3.252 | 9.377 | 10.315 | 11.190 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_27c_1.08v` | 200 / 200 | 0 | 200 | 3.239 | 9.337 | 10.271 | 11.143 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_27c_1.20v` | 200 / 200 | 0 | 200 | 3.089 | 8.872 | 9.766 | 10.600 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_27c_1.32v` | 200 / 200 | 0 | 200 | 3.281 | 9.468 | 10.413 | 11.296 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `sf_-40c_1.08v` | 200 / 200 | 0 | 200 | 3.133 | 9.008 | 9.914 | 10.759 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `sf_-40c_1.20v` | 200 / 199 * | 1 | 200 | 3.099 | 8.902 | 9.802 | 10.641 | 0.9816 .. 1.0000 | sufficient | detected | yes |
| `sf_-40c_1.32v` | 200 / 200 | 0 | 200 | 2.837 | 8.083 | 8.910 | 9.681 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `sf_125c_1.08v` | 200 / 200 | 0 | 200 | 3.642 | 10.584 | 11.627 | 12.601 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `sf_125c_1.20v` | 200 / 200 | 0 | 200 | 3.036 | 8.707 | 9.587 | 10.408 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `sf_125c_1.32v` | 200 / 200 | 0 | 200 | 3.200 | 9.216 | 10.140 | 11.001 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `sf_27c_1.08v` | 200 / 200 | 0 | 200 | 3.167 | 9.114 | 10.029 | 10.882 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `sf_27c_1.20v` | 200 / 200 | 0 | 200 | 3.047 | 8.740 | 9.623 | 10.446 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `sf_27c_1.32v` | 200 / 200 | 0 | 200 | 3.294 | 9.510 | 10.459 | 11.345 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_-40c_1.08v` | 200 / 200 | 0 | 200 | 3.061 | 8.783 | 9.670 | 10.497 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_-40c_1.20v` | 200 / 200 | 0 | 200 | 3.096 | 8.892 | 9.787 | 10.623 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_-40c_1.32v` | 200 / 200 | 0 | 200 | 2.821 | 8.032 | 8.855 | 9.621 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_125c_1.08v` | 200 / 200 | 0 | 200 | 3.632 | 10.555 | 11.595 | 12.567 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_125c_1.20v` | 200 / 200 | 0 | 200 | 3.052 | 8.756 | 9.640 | 10.464 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_125c_1.32v` | 200 / 200 | 0 | 200 | 3.153 | 9.070 | 9.981 | 10.831 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_27c_1.08v` | 200 / 200 | 0 | 200 | 3.062 | 8.786 | 9.673 | 10.500 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_27c_1.20v` | 200 / 200 | 0 | 200 | 3.106 | 8.923 | 9.822 | 10.660 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_27c_1.32v` | 200 / 200 | 0 | 200 | 3.294 | 9.510 | 10.459 | 11.345 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `tt_-40c_1.08v` | 200 / 200 | 0 | 200 | 3.159 | 9.091 | 10.004 | 10.855 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `tt_-40c_1.20v` | 200 / 200 | 0 | 200 | 3.093 | 8.883 | 9.778 | 10.613 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `tt_-40c_1.32v` | 200 / 199 * | 1 | 200 | 2.858 | 8.150 | 8.985 | 9.763 | 0.9816 .. 1.0000 | sufficient | detected | yes |
| `tt_125c_1.08v` | 200 / 200 | 0 | 200 | 3.606 | 10.473 | 11.506 | 12.471 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `tt_125c_1.20v` | 200 / 200 | 0 | 200 | 3.052 | 8.756 | 9.640 | 10.464 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `tt_125c_1.32v` | 200 / 200 | 0 | 200 | 3.228 | 9.303 | 10.235 | 11.104 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `tt_27c_1.08v` | 200 / 200 | 0 | 200 | 3.167 | 9.115 | 10.030 | 10.884 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `tt_27c_1.20v` | 200 / 200 | 0 | 200 | 3.105 | 8.921 | 9.819 | 10.657 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `tt_27c_1.32v` | 200 / 200 | 0 | 200 | 3.267 | 9.425 | 10.366 | 11.245 | 0.9817 .. 1.0000 | sufficient | detected | yes |

`*` short of the usable-draw requirement (see above). Per-corner seeds (200 each, every excluded draw with its sample index and reason) are in `edge-report.json`.

## Limitations

- The 3sigma upper bounds assume normal draws per corner; corners the engine flags as non-normal are marked and their bounds are indicative.
- A corner with fewer than 200 usable draws has its bound computed on the usable draws and is reported as short of the DR-0004 requirement; its bound is indicative and the edge is unqualified at that corner.
- The per-draw yield interval (fraction of draws inside +/-15 mV) is a different quantity from the 3sigma statistic and bounds nothing about it.
- Monte Carlo over the PDK's shipped mismatch models at one base seed per campaign; a different seed schedule is a different realization.
- Evidence for the DR-0004 draft (PR #166) only: no common-mode range is ratified by this report, and it covers the sampled common mode alone.
