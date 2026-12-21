# 0037: Input common-mode window — no span can be enclosed under the pre-run plan; the campaign stops early and the finding goes to the operator

- **Status**: proposed, **unratified**. This is the written finding
  [#609](https://github.com/2AMLogic/sg13g2-comparator/issues/609)
  requires when no useful supported component survives. It ratifies nothing,
  relaxes nothing and edits no row of `README.md`'s ratified table. It
  supersedes [`0036-input-common-mode-window-finding.md`](0036-input-common-mode-window-finding.md)
  after the plan's enclosure assessment. Rows 2 (input noise) and 4a (peak
  injected charge) stay outside any proposed guarantee.
- **Date**: 2026-12-21
- **Decided by**: Builder agent, issue #609, drafting only. Whether to
  accept this finding, revise the pre-run plan's enclosure rule or fund a
  verified-enclosure capability is the operator's decision; the drafting
  agent holds no key.
- **Related**: [DR-0036](0036-input-common-mode-window-finding.md)
  (superseded: the seven-voltage campaign result); the
  [pre-run plan](../../sim/comparator-offset-cm-band/20261203-609-plan.md);
  the [enclosure assessment](../../sim/comparator-offset-cm-band/campaigns/20261221-609-enclosures-r2.md)
  and its [manifest](../../manifests/artifacts/comparator-offset-cm-band-20261221-609-enclosures-r2.manifest.json);
  the [campaign summary](../../sim/comparator-offset-cm-band/campaigns/20261221-609-window.md)
  and its [manifest](../../manifests/artifacts/comparator-offset-cm-band-20261221-609-window.manifest.json);
  the tool gap [2AMLogic/klayout-tools#10125](https://github.com/2AMLogic/klayout-tools/issues/10125).

## Finding

The pre-run plan accepts a span between adjacent voltages only when every one
of its 90 voltage–temperature rectangles (15 process/supply cells × 2
temperature slabs × 3 rows) carries a reviewed bound on the response's
excursion in voltage and temperature plus a validated numerical error
allowance, with `H > Lv·ΔV/2 + Lt·ΔT/2 + E`. It names two valid sources for
`Lv` and `Lt`: an interval enclosure of the model response, or an independent
design bound valid over the whole rectangle. A largest observed secant, a
smooth plot or a passing midpoint does not qualify.

**Neither source exists for any row.** ngspice evaluates the PSP103 compact
model through a compiled OSDI binary at a point; the toolchain has no
interval or verified evaluation of that model, and no design bound covering
five process corners and 165 °C of it has been derived. The plan's stopping
rule applies: *"Stop at these floors, or earlier if the derivative/error
enclosure is unavailable regardless of spacing. Mark the corresponding
rectangle unresolved."* Every rectangle of every span is unresolved, no
component is supported, and under the plan no fleet run can change that.

For each rectangle with four passing vertices, the assessment compares H to
half the range of the four responses. Even opposite vertices differ by at
most Lv·ΔV + Lt·ΔT + 2E. A constant at midrange with E equal to half the
range fits all four values, so this is the sharp lower bound on cost from
the vertices alone. An independently validated interior enclosure can cost
more. H ÷ floor above one leaves qualification open.

| Row | Rectangles with four passing vertices | Smallest H ÷ floor (rounded) | Finding |
| --- | ---: | ---: | --- |
| 3a, decision time | 180 | 20.82 | No reviewed enclosure |
| 4b, residue | 180 | 27.23 | No reviewed enclosure |
| 1, offset, outside the 1.08 V / 27–125 °C class | 50 | 2.10 | No reviewed enclosure |
| 1, offset, at 1.08 V / 27–125 °C | 9 | 0.37 | All nine exhaust H at the point estimate |

At 1.08 V the largest temperature change in estimated whole-latch 3σ per
rectangle is 2.03–2.46 mV. Four-vertex floors of 1.09–1.30 mV exceed
family-wise headrooms of 0.43–0.89 mV. These floors use the estimated
spread of usable staircase midpoints. The plan reserves the chi-square
pivot for approximate comparison because the observations are grouped.
It gives no established confidence level for the floor. The per-vertex
qualification headrooms use the plan's separate central-bin count bound.

At both voltage edges of each of these nine rectangles, half the fixed-voltage
temperature chord already exceeds the headroom on that edge at the point
estimate. A voltage subdivision retaining an original temperature edge
inherits that obstruction. Voltage bisection can reduce a voltage-driven
floor elsewhere. A temperature split would change the 98 °C chord, but the
76 °C vertices are unmeasured and the enclosure source is still missing.

The hypothetical intersection uses observed axis secants and zero numerical
error. At scale 1 its cost is half the sum of the two axis changes, which can
exceed the four-vertex floor. It leaves no component at scales 1, 2, 3 and 5.
At scale 1 exactly five Row 1 rectangles limit the 0.575–0.600 V span, all
at 1.08 V in the 27–125 °C slab. At scale 3, 12 of that slab's 15 Row 1
rectangles fail the hypothetical inequality.

**The measured failure stands.** FF, 1.08 V, 125 °C and 0.650 V: 223 of 256
draws inside ±6 mV, family-wise upper bound 15.034 mV against 15 mV
(DR-0036). It cuts the 0.625–0.650 V and 0.650–0.675 V spans whatever any
enclosure says. The plan's bisection at 0.6375 V was not run.

## Limiting cells and unresolved spans

| span | Row 1 rectangles at 1.08 V, 27–125 °C (H, floor, mV) | Row 1 rectangles with a missing or failing vertex | Rows 3a and 4b | status |
| --- | --- | --- | --- | --- |
| 0.525–0.550 V | none measured | 30 missing | 60 without enclosure | unresolved; early stop |
| 0.550–0.575 V | FF (0.736, 1.205), SF (0.736, 1.194) | 18 missing | 60 without enclosure | unresolved; early stop |
| 0.575–0.600 V | TT (0.736, 1.248), FF (0.582, 1.245), SS (0.736, 1.265), FS (0.890, 1.233), SF (0.582, 1.303) | none | 60 without enclosure | unresolved; early stop |
| 0.600–0.625 V | FF (0.428, 1.089), FS (0.428, 1.154) | 18 missing | 60 without enclosure | unresolved; early stop |
| 0.625–0.650 V | none with four passing vertices | 25 missing or outside limit | 60 without enclosure | cut by the measured failure; early stop |
| 0.650–0.675 V | none measured | 30 missing or outside limit | 60 without enclosure | cut by the measured failure; early stop |

The limiting row is Row 1; the limiting cell class is 1.08 V in the 27–125 °C
slab; the limiting axis is temperature. The limitation is **insufficient
evidence** (no enclosure source) at every rectangle, with a measured failure
at 0.650 V and a point-estimate infeasibility at 1.08 V / 27–125 °C behind
it. The per-rectangle table with every headroom, chord and floor is the
stored `enclosure-feasibility.json`.

## What was not run, and why

Under the plan the remaining vertex-table work cannot change the outcome:
the 13 unsubmitted and 6 capacity-refused Row 1 parts (all of 0.525 V and
0.675 V; TT/SS/FS at 0.550 V; TT/SS/SF at 0.625 V; SS/FS/SF at 0.650 V), the
0.6375 V bisection and the 76 °C temperature split would complete vertices
but cannot enclose a span. They were not submitted. Each remains submittable
under a revised plan.

## What the operator decides

1. **Accept this finding.** The ratified specification records whole-latch
   offset compliance at nominal common mode (0.600 V). The ±50 mV sweep is
   characterization only. The proposed three-point row in PR #166 closed
   unmerged. [Ratified specification](../../README.md#target-specification-ratified--dr-0002)
   · [PR #166](https://github.com/2AMLogic/sg13g2-comparator/pull/166)
2. **Revise the plan's enclosure rule**, by decision record, and re-open the
   campaign under it. For example, evaluating the 76 °C split under a revised
   rule would require new measurements and a justification for grading each
   half of the slab. The vertex ratios alone cannot certify an interior bound.
3. **Fund a verified-enclosure capability** so the plan's own rule can be
   met (2AMLogic/klayout-tools#10125).
4. **Address the Row 1 offset margin in the design.** At 1.08 V supply,
   the nine assessed rectangles spanning 0.550–0.625 V common mode and
   27–125 °C have minimum headrooms of 0.43–0.89 mV (rounded). At 0.650 V
   common mode, 1.08 V supply and 125 °C, TT passes by +0.120 mV
   (15 − 14.880) and FF fails with −0.034 mV of headroom (15 − 15.034).
   A design change is outside #609. [Measured corner table](../../sim/comparator-offset-cm-band/campaigns/20261221-609-window.md#row-1-populations)

## Evidence and replay

The [campaign summary](../../sim/comparator-offset-cm-band/campaigns/20261221-609-window.md)
records the simulation toolchain and the pinned `cornerMOSlv.lib` digest.
Revision 2 of the assessment uses the same seven-voltage point report.
Its manifest names the assessment code commit, byte count and SHA-256.
The [replay recipe](../../sim/comparator-offset-cm-band/campaigns/20261221-609-enclosures-r2.md#reproduce--verify)
restores both manifests and compares the regenerated point report and
assessment against their respective stored objects.
