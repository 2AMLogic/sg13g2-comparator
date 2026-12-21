# 0036: Input common-mode window — Rows 3a and 4b pass at every cell; Row 1 fails its family-wise bound at 0.650 V and no span is enclosed, so no continuous row is proposed

> **Superseded by [`0037-input-common-mode-window-early-stop.md`](0037-input-common-mode-window-early-stop.md)
> (2026-12-21).** The plan's enclosure assessment has been applied: no span can be
> enclosed under the pre-run plan, so the campaign stops early under its own rule.
> The cell table and margins below are the measured evidence and are kept as history.

- **Status**: proposed, **unratified**. This is the written finding
  [#609](https://github.com/2AMLogic/sg13g2-comparator/issues/609) requires
  when no useful supported component survives. It ratifies nothing, relaxes
  nothing and edits no row of `README.md`'s ratified table. It supersedes
  the interim finding
  [`0035-input-common-mode-evidence-gap.md`](0035-input-common-mode-evidence-gap.md).
  Rows 2 (input noise) and 4a (peak injected charge) stay outside any
  proposed guarantee.
- **Date**: 2026-12-21
- **Decided by**: Builder agent, issue #609, drafting only. Whether a
  continuous window is specified is decided at a two-key ratification; the
  drafting agent holds neither key.
- **Related**:
  [`0035-input-common-mode-evidence-gap.md`](0035-input-common-mode-evidence-gap.md)
  (superseded interim finding); the
  [pre-run plan](../../sim/comparator-offset-cm-band/20261203-609-plan.md);
  the campaign summary
  [`20261221-609-window.md`](../../sim/comparator-offset-cm-band/campaigns/20261221-609-window.md)
  and its
  [manifest](../../manifests/artifacts/comparator-offset-cm-band-20261221-609-window.manifest.json).

## Finding

The seven initial voltages, 0.525 to 0.675 V in 25 mV steps, were screened
on the batch fleet at TT/FF/SS/FS/SF, 1.08/1.20/1.32 V and −40/27/125 °C
under the pre-run plan, and the Row 1 populations were run where the shared
fleet admitted them.

- **Row 3a, decision time.** 315 of 315 cells pass. The slowest decision at
  50 mV overdrive is 0.949 ns (SS, 1.32 V, 27 °C, 0.525 V) against the 1.5 ns
  limit; inside 0.550–0.650 V it is 0.911 ns (SS, 1.32 V, 125 °C, 0.550 V).
- **Row 4b, signal-dependent residue.** 315 of 315 cells pass with a verified
  1 mV / 100 mV stimulus, the initialization observed engaged at 1 ns and
  released at 29, 30 and 55 ns, and the output gates met. The largest
  residue is 15.74 µV (SS, 1.20 V, −40 °C, 0.575 V) against 100 µV.
- **Row 1, whole-latch offset.** Populations ran at 144 of 315 cells: all
  45 at 0.575 V and 0.600 V, FF and SF at 0.550 V, FF and FS at 0.625 V,
  TT and FF at 0.650 V. Every one has 256 attempts, 256 usable distinct
  draws and no exclusion. 143 pass with a family-wise central-bin upper
  bound on 3σ below 15 mV. **One cell fails at FF, 1.08 V, 125 °C and 0.650 V**,
  with 223 of 256 draws inside ±6 mV and an upper bound of **15.034 mV
  against 15 mV**. This campaign used base seed 20261203 and a 20 ps maximum
  step. The #577 campaigns used seed 20260916 and had two short populations
  at each edge. The TT population at 0.550 V and the SF population at 0.650 V
  are still unrun in this series. The earlier
  [#89 matched-draw experiment](../../sim/comparator-offset-cm-band/campaigns/20261105-58805e2fa-maxstep20p-r2-resume.md)
  completed both of its original low-edge aborting draws with the 20 ps
  maximum step and found a maximum offset change of 0.00078 mV over 1,978
  usable pairs.

**A measured failure.** Under the plan a failing point permanently cuts both
incident spans, so the 0.625–0.650 V and 0.650–0.675 V spans are cut. The
failure is marginal by the rule's own grain: one more draw inside the bin
would have passed (224 gives 14.880 mV), and the same cell passes the #577
chi-square bounds (12.850 mV per corner, 13.779 mV simultaneous over 45
corners). The pre-registered family-wise rule is the far more conservative
one and governs here. The largest passing bounds at the measured voltages,
all at 1.08 V and 125 °C, were 14.264 mV (FF, 0.550 V), 14.264 mV
(TT, 0.575 V), 14.418 mV (FF, 0.600 V), 14.572 mV (FF, 0.625 V) and
14.880 mV (TT, 0.650 V). At FF/1.08 V/125 °C the measured pass/fail
bracket is 14.572 mV at 0.625 V and 15.034 mV at 0.650 V. The plan's
bisection at 0.6375 V has not been run.

**An evidence gap.** No span between adjacent voltages is supported. The
plan accepts a span only when every voltage–temperature rectangle carries a
reviewed bound on the response's excursion in voltage and temperature plus a
validated numerical error allowance, and none was derived for any row. The
0.575–0.600 V span has all 90 vertices passing and is still unresolved.
`useful_component_uv` is `null`, the 0.570–0.630 V application band is not
evidenced as a continuous window, and no ratification PR is opened.

## Limiting cells and unresolved spans

| span | Row 1 rectangles with a missing or failing vertex | Rows 3a and 4b | status |
| --- | --- | --- | --- |
| 0.525–0.550 V | 30 of 30 | 30 rectangles without enclosure | unresolved |
| 0.550–0.575 V | 18 of 30 | 30 rectangles without enclosure | unresolved |
| 0.575–0.600 V | 0 of 30 | 30 rectangles without enclosure | unresolved |
| 0.600–0.625 V | 18 of 30 | 30 rectangles without enclosure | unresolved |
| 0.625–0.650 V | 25 of 30, including FF/1.08 V/125 °C failing at 0.650 V | 30 rectangles without enclosure | cut by the measured failure |
| 0.650–0.675 V | 30 of 30, including FF/1.08 V/125 °C failing at 0.650 V | 30 rectangles without enclosure | cut by the measured failure |

Each span has 90 rectangles: 15 process/supply cells × 2 temperature slabs ×
3 rows. The binding measured margins are named above; the per-cell table
with every margin, bin count and missing entry is the stored
`points-and-spans.json`. Between adjacent vertices the decision time changes
by at most 0.051 ns per 25 mV and 0.028 ns across a temperature slab, and
the residue by at most 6.4 µV per 25 mV and across a slab. The plan does not
accept these observed changes as bounds, and the residue at SS/1.20 V/−40 °C
is not monotone in voltage (15.57, 9.55 and 15.74 µV at 0.525, 0.550 and
0.575 V), which is the case the rule exists for.

## What is missing

1. **Excursion and numerical-error enclosures** for Rows 1, 3a and 4b over
   every rectangle, with their derivations. Until they exist, no span can be
   accepted at any voltage spacing; the plan's bisection floors do not
   remove this requirement.
2. **Row 1 populations** at the cells the fleet did not reach: all of
   0.525 V and 0.675 V, and at 0.550 V TT/SS/FS, 0.625 V TT/SS/SF and
   0.650 V SS/FS/SF. Thirteen parts were not submitted and six were refused
   at `batch_no_capacity` after the 600 s capacity wait; none launched, so
   each can be submitted again under a new attempt.
3. **The Row 1 pass/fail boundary** between 0.625 V and 0.650 V, at the
   plan's 12.5 mV and 6.25 mV bisection points, all rows and corners.

Items 2 and 3 complete the vertex table. Item 1 is the condition for any
continuous row. If the missing cells from 0.550 V to 0.625 V pass and
sufficient enclosures are derived for the intervening rectangles, a
supported component could reach 0.625 V. The outstanding bisection and
enclosures could place its upper endpoint on either side of the 0.630 V
application edge. All six initial spans remain unresolved.

## Row 4a, outside the guarantee

The kickback bench's inherited peak-charge card (`qkick_fc`, 25 fC limit)
fails at 17, 26, 33, 39, 43, 44 and 45 of 45 cells from 0.525 V to 0.675 V.
That is Row 4a, which this study does not grade; it is recorded so that any
future window row keeps Row 4a out of its guarantee as DR-0004 proposed.

## Evidence and replay

Every request, deck, envelope, invocation and attempt log is in the fleet
artifact store under the manifest above (166 objects); the summary records
each fleet job, instance, elapsed time and envelope verdict. All 166 objects
were fetched and re-hashed through the broker, and the report regenerated
from a clean restore is byte-identical to the stored one. Client klt
0.10.10.dev67, fleet runner klt 0.10.0, ngspice 47 and the pinned
`cornerMOSlv.lib` digest on every worker. Two replay rules were adapted to
the klt 0.10 runner's envelope and are described in the summary: its
post-grading DC-homotopy record is reported as narration, and its
executed-tree store record stands in for the release stamp its flat-layout
install cannot produce (2AMLogic/klayout-tools#10102). Neither moves a
measurement gate.
