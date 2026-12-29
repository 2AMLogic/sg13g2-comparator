# DR-0035 — Input common-mode window, interim finding for the operator

> **Superseded by [`0036-input-common-mode-window-finding.md`](0036-input-common-mode-window-finding.md)
> (2026-12-21).** The fleet campaign this record was waiting for has run. The cell table and
> spans below describe the evidence on 2026-12-03 and are kept as history.

**Status — characterization in progress, 2026-12-03.** Withhold a
continuous-window row. The current evidence leaves gaps in Rows 1, 3a and
4b across the graded PVT grid. Whether the latch can meet the intended
window remains open. Rows 2 (input noise) and 4a (peak injected charge)
are outside this study. [Issue #609](https://github.com/2AMLogic/sg13g2-comparator/issues/609)

The [pre-run plan](../../sim/comparator-offset-cm-band/20261203-609-plan.md)
searches 0.525–0.675 V. The application assumption is a reference that may
vary from 0.570 to 0.630 V. Both temperature slabs, −40 to 27 °C and 27
to 125 °C, need support at all five processes and three supplies.

| Absolute CM | Row and limiting cells | Evidence |
| --- | --- | --- |
| 0.550 V | Row 1, TT/−40 °C/1.32 V (draw 12) and SF/−40 °C/1.20 V (draw 23) | Each retained 199/200 draws. The other 43 corners retained 200. The largest #577 simultaneous 95% upper bound was 12.982 mV at FF/125 °C/1.08 V. The count gate stays open. [Summary](../../sim/comparator-offset-cm-band/campaigns/20261201-577-vcm-m050-n200.md) · [Manifest](../../manifests/artifacts/comparator-offset-cm-band-20261201-577-vcm-m050-n200.manifest.json) |
| 0.650 V | Row 1, FF/27 °C/1.08 V (draw 75) and SF/125 °C/1.08 V (draw 114) | Each retained 199/200 draws. The other 43 retained 200. The largest #577 simultaneous upper bound was 14.438 mV at FF/125 °C/1.08 V. All 45 corners at each edge passed #577's yield and confidence checks. [Summary](../../sim/comparator-offset-cm-band/campaigns/20261201-577-vcm-p050-n200.md) · [Manifest](../../manifests/artifacts/comparator-offset-cm-band-20261201-577-vcm-p050-n200.manifest.json) |
| 0.550 and 0.650 V | Row 4b, SS/−40 °C at 1.20 V and 1.08 V, respectively | The original #165 decision gates rejected these cells. The #415 controls traced the gate readings to the initial state. Separate tests of the corrected cold-edge bench are tracked in [PR #554](https://github.com/2AMLogic/sg13g2-comparator/pull/554). [Original and supplementary evidence](../../sim/comparator-kickback-cm-band/README.md#supplementary-probe-of-the-two-rejects-issue-405) |
| 0.600 V | Row 4b, SF/−40 °C/1.20 V | The #165 stimulus collapsed despite passing the output gates. The separate #578 initialized run measured 10.2953 µV on a verified stimulus. [Summary](../../sim/comparator-kickback-cm-band/campaigns/20261130-578-sfcold.md) · [Manifest](../../manifests/artifacts/comparator-kickback-cm-band-20261130-578-sfcold.manifest.json) |
| 0.525, 0.575, 0.625 and 0.675 V | Rows 1, 3a and 4b, all 45 corners | The new fleet series has no archived populations at these voltages. A single-corner diagnostic cannot supply the missing corners or Row 1 population. At the other three voltages, historical results remain subject to the new qualification rules. [Historical decision-time grid](../../sim/comparator-decision-cm-band/README.md#evidence) |

The four offset exclusions above were reproduced from the committed #577
sample counts. Recalculation of both chi-square bounds agreed with each
of the 90 population reports. Those bounds covered 45 corners separately
at each edge. The new central-bin bound budgets coverage across the
whole search, including adaptive measurements.

The initial intervals in mV are 525–550, 550–575, 575–600, 600–625,
625–650 and 650–675. All six are unresolved. For example, even a valid
Row 3a result at 0.550 V and another at 0.600 V cannot supply the missing
45-corner offset population at 0.575 V. Each span also needs a justified
excursion allowance over voltage and temperature. There is no measured
violation of a continuous-window limit established by these gaps.

On the dispatch worker the pinned batch client stopped before launching
the interior 0.575 V request because the fleet provisioner was unavailable.
Live verification of the #577 manifests exited 2 at broker DNS resolution.
The seven-voltage, SS/−40 °C/1.20 V local diagnostic is reported on the
implementation PR. A fleet job, archived raw results, and a clean
hash-verified replay remain necessary before a two-key decision.
[Campaign and replay commands](../../sim/comparator-offset-cm-band/README.md#continuous-window-campaign-609)
