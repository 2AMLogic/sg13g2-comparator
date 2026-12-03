# DR-0004 edge offset evidence at 0.65 V (`vcm-p050`, issue #577)

**Supplementary evidence for the DR-0004 draft ([PR #166](https://github.com/2AMLogic/sg13g2-comparator/pull/166)); no spec change, no ratification.** The 15 mV Row 1 Target and the 3 mV staircase are applied unchanged. The #79 parent (`20261009-5185f52`, N = 60) and the historical nominal ratification (N = 60) stay identifiable; this campaign is separate.

## What ran

- DUT: `design/comparator.spice` sha256 `b31b936dd78634b224d882e5f43ceb3b43eb34e5c3400336f09213cef8a39b90`, input pair {"XM1": {"l": "0.34u", "w": "12u"}, "XM2": {"l": "0.34u", "w": "12u"}} (the DR-0001 geometry PR #166 proposes to qualify), `dut_ib = 2e-05 A`, absolute input common mode **0.65 V** (`dut_vcm` override; nominal 0.6 V +50 mV).
- Bench: the issue #62 `offset_mc` at N = 200 per PVT point, base seed 20260916, five process parts x 9 PVT points, `klt sim` on the batch fleet with `--wait-for-capacity 600`. Source campaign (stored, see the summary beside this report): `sim/.work/issue-577/20261201-577-vcm-p050-n200`.
- `klt yield`: `sim/klt-yield/campaigns/20261201-577-vcm-p050-n200`, engine `klt 0.9.2`.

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
| binding corner, per-corner 95% upper bound | `ff_125c_1.08v` 13.333 mV vs strictly below 15.0 mV: **below** |
| binding corner, simultaneous 95% upper bound (Bonferroni, 45) | `ff_125c_1.08v` 14.438 mV: **below** |
| corners with per-corner bound below 15.0 mV | 45/45 |
| corners with simultaneous bound below 15.0 mV | 45/45 |
| engine non-normal warnings | 45/45 |
| DR-0004 offset gate (yield 45/45, 200 usable everywhere, bound below 15.0 mV) | **NOT met: unqualified edge** |

### Corners short of 200 usable draws

| point | attempted / usable | excluded draw(s) |
|---|---|---|
| `ff_27c_1.08v` | 200 / 199 | mc75: errored (analysis_aborted,measurement,timestep_too_small) |
| `sf_125c_1.08v` | 200 / 199 | mc114: errored (analysis_aborted,measurement,timestep_too_small) |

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
| `ff_-40c_1.08v` | 200 / 200 | 0 | 200 | 3.383 | 9.786 | 10.759 | 11.667 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ff_-40c_1.20v` | 200 / 200 | 0 | 200 | 3.318 | 9.583 | 10.538 | 11.430 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ff_-40c_1.32v` | 200 / 200 | 0 | 200 | 2.931 | 8.377 | 9.230 | 10.024 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ff_125c_1.08v` | 200 / 200 | 0 | 200 | 4.152 | 12.151 | 13.333 | 14.438 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ff_125c_1.20v` | 200 / 200 | 0 | 200 | 3.169 | 9.119 | 10.034 | 10.888 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ff_125c_1.32v` | 200 / 200 | 0 | 200 | 3.410 | 9.869 | 10.849 | 11.764 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ff_27c_1.08v` | 200 / 199 * | 1 | 200 | 3.473 | 10.063 | 11.063 | 11.997 | 0.9816 .. 1.0000 | sufficient | detected | yes |
| `ff_27c_1.20v` | 200 / 200 | 0 | 200 | 3.355 | 9.698 | 10.663 | 11.564 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ff_27c_1.32v` | 200 / 200 | 0 | 200 | 3.386 | 9.794 | 10.768 | 11.676 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_-40c_1.08v` | 200 / 200 | 0 | 200 | 3.330 | 9.619 | 10.578 | 11.472 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_-40c_1.20v` | 200 / 200 | 0 | 200 | 3.331 | 9.625 | 10.584 | 11.479 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_-40c_1.32v` | 200 / 200 | 0 | 200 | 2.947 | 8.427 | 9.283 | 10.081 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_125c_1.08v` | 200 / 200 | 0 | 200 | 4.101 | 11.993 | 13.161 | 14.252 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_125c_1.20v` | 200 / 200 | 0 | 200 | 3.183 | 9.163 | 10.082 | 10.940 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_125c_1.32v` | 200 / 200 | 0 | 200 | 3.367 | 9.736 | 10.705 | 11.609 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_27c_1.08v` | 200 / 200 | 0 | 200 | 3.532 | 10.245 | 11.258 | 12.204 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_27c_1.20v` | 200 / 200 | 0 | 200 | 3.229 | 9.307 | 10.239 | 11.108 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `fs_27c_1.32v` | 200 / 200 | 0 | 200 | 3.375 | 9.759 | 10.730 | 11.636 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `sf_-40c_1.08v` | 200 / 200 | 0 | 200 | 3.281 | 9.468 | 10.413 | 11.296 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `sf_-40c_1.20v` | 200 / 200 | 0 | 200 | 3.302 | 9.535 | 10.486 | 11.374 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `sf_-40c_1.32v` | 200 / 200 | 0 | 200 | 2.931 | 8.377 | 9.230 | 10.024 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `sf_125c_1.08v` | 200 / 199 * | 1 | 200 | 4.021 | 11.748 | 12.897 | 13.972 | 0.9816 .. 1.0000 | sufficient | detected | yes |
| `sf_125c_1.20v` | 200 / 200 | 0 | 200 | 3.125 | 8.985 | 9.889 | 10.732 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `sf_125c_1.32v` | 200 / 200 | 0 | 200 | 3.353 | 9.691 | 10.656 | 11.556 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `sf_27c_1.08v` | 200 / 200 | 0 | 200 | 3.346 | 9.669 | 10.632 | 11.531 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `sf_27c_1.20v` | 200 / 200 | 0 | 200 | 3.186 | 9.172 | 10.092 | 10.950 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `sf_27c_1.32v` | 200 / 200 | 0 | 200 | 3.362 | 9.719 | 10.687 | 11.590 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_-40c_1.08v` | 200 / 200 | 0 | 200 | 3.252 | 9.378 | 10.315 | 11.190 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_-40c_1.20v` | 200 / 200 | 0 | 200 | 3.251 | 9.375 | 10.312 | 11.187 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_-40c_1.32v` | 200 / 200 | 0 | 200 | 2.947 | 8.427 | 9.283 | 10.081 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_125c_1.08v` | 200 / 200 | 0 | 200 | 3.910 | 11.408 | 12.523 | 13.566 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_125c_1.20v` | 200 / 200 | 0 | 200 | 3.154 | 9.075 | 9.986 | 10.836 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_125c_1.32v` | 200 / 200 | 0 | 200 | 3.239 | 9.339 | 10.273 | 11.145 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_27c_1.08v` | 200 / 200 | 0 | 200 | 3.347 | 9.674 | 10.638 | 11.537 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_27c_1.20v` | 200 / 200 | 0 | 200 | 3.228 | 9.303 | 10.235 | 11.104 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `ss_27c_1.32v` | 200 / 200 | 0 | 200 | 3.360 | 9.714 | 10.681 | 11.584 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `tt_-40c_1.08v` | 200 / 200 | 0 | 200 | 3.331 | 9.624 | 10.583 | 11.478 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `tt_-40c_1.20v` | 200 / 200 | 0 | 200 | 3.345 | 9.667 | 10.629 | 11.528 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `tt_-40c_1.32v` | 200 / 200 | 0 | 200 | 2.947 | 8.426 | 9.283 | 10.080 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `tt_125c_1.08v` | 200 / 200 | 0 | 200 | 4.057 | 11.860 | 13.015 | 14.096 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `tt_125c_1.20v` | 200 / 200 | 0 | 200 | 3.169 | 9.119 | 10.034 | 10.888 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `tt_125c_1.32v` | 200 / 200 | 0 | 200 | 3.340 | 9.652 | 10.614 | 11.511 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `tt_27c_1.08v` | 200 / 200 | 0 | 200 | 3.480 | 10.085 | 11.085 | 12.018 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `tt_27c_1.20v` | 200 / 200 | 0 | 200 | 3.200 | 9.216 | 10.140 | 11.001 | 0.9817 .. 1.0000 | sufficient | detected | yes |
| `tt_27c_1.32v` | 200 / 200 | 0 | 200 | 3.374 | 9.758 | 10.728 | 11.634 | 0.9817 .. 1.0000 | sufficient | detected | yes |

`*` short of the usable-draw requirement (see above). Per-corner seeds (200 each, every excluded draw with its sample index and reason) are in `edge-report.json`.

## Limitations

- The 3sigma upper bounds assume normal draws per corner; corners the engine flags as non-normal are marked and their bounds are indicative.
- A corner with fewer than 200 usable draws has its bound computed on the usable draws and is reported as short of the DR-0004 requirement; its bound is indicative and the edge is unqualified at that corner.
- The per-draw yield interval (fraction of draws inside +/-15 mV) is a different quantity from the 3sigma statistic and bounds nothing about it.
- Monte Carlo over the PDK's shipped mismatch models at one base seed per campaign; a different seed schedule is a different realization.
- Evidence for the DR-0004 draft (PR #166) only: no common-mode range is ratified by this report, and it covers the sampled common mode alone.
