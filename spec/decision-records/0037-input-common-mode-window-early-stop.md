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
  the [enclosure assessment](../../sim/comparator-offset-cm-band/campaigns/20261221-609-enclosures.md)
  and its [manifest](../../manifests/artifacts/comparator-offset-cm-band-20261221-609-enclosures.manifest.json);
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

**The stored measurements show where a bound would bind.** For each
rectangle with four passing vertices the assessment computes the least
excursion any valid enclosure could claim from the vertex chords alone,
independently of the error allowance: a valid `Lv` is at least the response's
true chord across the span, and that chord is at least the observed chord
less twice `E`, so over every `E ≥ 0` no valid enclosure claims less than
half the larger axis chord.

| Row | Rectangles with four passing vertices | Least slack, H ÷ floor | Status |
| --- | --- | --- | --- |
| 3a, decision time | 180 of 180 measured | ≥ 22× (0.525–0.550 V, SS/1.32 V/−40–27 °C) | A valid bound many times the observed chord would pass; none exists |
| 4b, residue | 180 of 180 measured | ≥ 27× (0.550–0.575 V, SS/1.20 V/−40–27 °C) | Same |
| 1, offset, at 1.20 V and 1.32 V and in the −40–27 °C slab | 50 of 50 measured | ≥ 2× | Same |
| 1, offset, at 1.08 V in the 27–125 °C slab | 9 of 9 measured | **floor ≥ H in all nine** | Infeasible for any valid enclosure at the point estimate |

At 1.08 V the population 3σ of the whole-latch offset rises 2.0–2.5 mV
between 27 °C and 125 °C at every process, while the family-wise headroom at
125 °C is 0.43–0.89 mV. Half that chord, 1.02–1.23 mV, already exceeds the
headroom, so no valid `Lt` over the 98 °C slab can satisfy the inequality.
This is a caution rather than a proof: with 256 draws the one-sided 95 %
interval on a vertex's 3σ is about ±0.8 mV, and the ≥ 95 % joint lower bound
on the floor (0.00–0.04 mV) does not reach H. The plan's one permitted
temperature split at 76 °C would halve the slab; with a 3σ linear in T the
[76, 125] °C floor would be about 0.55 mV against H = 0.582 mV, and the graded
vertices show the rise accelerating toward 125 °C (0.36–0.57 mV over
[−40, 27] °C against 2.0–2.5 mV over [27, 125] °C at 1.08 V). The 76 °C
vertex has not been measured.

**A hypothetical rule would not rescue the span.** Intersecting the stored
points with bounds equal to the observed vertex secants, which the plan
forbids and which are the least any valid enclosure could claim, leaves no
component at any scale from 1 to 5. At scale 1 the 0.575–0.600 V span, whose
90 vertices all pass, fails on exactly its five Row 1 rectangles at 1.08 V in
the 27–125 °C slab. At scale 3, 12 of the 15 Row 1 rectangles of that slab in
the same span fail.

**The measured failure stands.** FF, 1.08 V, 125 °C and 0.650 V: 223 of 256
draws inside ±6 mV, family-wise upper bound 15.034 mV against 15 mV
(DR-0036). It cuts the 0.625–0.650 V and 0.650–0.675 V spans whatever any
enclosure says. The plan's bisection at 0.6375 V was not run.

## Limiting cells and unresolved spans

| span | Row 1 rectangles at 1.08 V, 27–125 °C (H, floor, mV) | other Row 1 vertices | Rows 3a and 4b | status |
| --- | --- | --- | --- | --- |
| 0.525–0.550 V | none measured | 30 missing | 60 without enclosure | unresolved; early stop |
| 0.550–0.575 V | FF (0.736, 1.142), SF (0.736, 1.122) | 18 missing | 60 without enclosure | unresolved; early stop |
| 0.575–0.600 V | TT (0.736, 1.186), FF (0.582, 1.135), SS (0.736, 1.225), FS (0.890, 1.211), SF (0.582, 1.232) | none | 60 without enclosure, ≥ 30× slack | unresolved; early stop |
| 0.600–0.625 V | FF (0.428, 1.017), FS (0.428, 1.075) | 18 missing | 60 without enclosure | unresolved; early stop |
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

1. **Accept this finding.** No continuous-window row is proposed; the
   ratified table is unchanged; the three-point row stays as it is.
2. **Revise the plan's enclosure rule**, by decision record, and re-open the
   campaign under it. The stored data show what a revised rule would have to
   accept: for Rows 3a and 4b a bound within roughly 20–50× of the observed
   chord suffices at every measured rectangle; for Row 1 at 1.08 V the
   27–125 °C slab needs either the 76 °C vertex with a bound tighter than the
   observed mean slope, or a stated monotonicity assumption on σ(T) that
   lets the 125 °C family-wise bound stand for the whole slab.
3. **Fund a verified-enclosure capability** so the plan's own rule can be
   met (2AMLogic/klayout-tools#10125).
4. **Address the Row 1 headroom at 1.08 V and 125 °C in the design**, which
   is 0.43–0.89 mV across 0.550–0.650 V and negative at 0.650 V. That is a
   design change outside #609.

## Evidence and replay

The campaign's 166 objects were restored through the broker by hash and the
report regenerated byte for byte from the clean restore; the assessment is
`sim/run_cm_window.py assess` on that report and reproduces the stored
`enclosure-feasibility.json` byte for byte. Client klt 0.10.10, fleet runner
klt 0.10.0, ngspice 47 and the pinned `cornerMOSlv.lib` digest on every
worker, as recorded in the campaign summary. The reproduce commands are in
the [enclosure assessment](../../sim/comparator-offset-cm-band/campaigns/20261221-609-enclosures.md#reproduce--verify).
