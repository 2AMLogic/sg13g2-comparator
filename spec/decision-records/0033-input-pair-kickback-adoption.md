# 0033: Adopt the 8 µm / 0.34 µm input pair for Row 4a kickback — proposed, unratified

- **Status**: proposed, **unratified**. This record ratifies nothing, relaxes
  nothing and edits no row of `README.md`'s ratified table. It proposes that
  the comparator's input pair move from the committed
  `w=12u l=0.34u` to `w=8u l=0.34u`. The pair exists twice in
  `design/comparator.spice`, and **adoption covers both copies**: `XM1`/`XM2`
  (whole-latch path; the graded candidate's geometry override was
  `XM1.w=8u XM2.w=8u`) and `XM1A`/`XM2A` (loop-broken
  `comparator_dut_analog` sub-model, still `w=12u` at this head and not
  exercised by any graded number — see "Scope caveat"). The proposal keeps
  the 20 µA tail-bias reference `dut_ib` and `dut_vcm = 0.6 V`.
  [Bias and common-mode settings](../../sim/dut.json)
  Narrowing the pair reduced peak schematic pin charge from 31.4623 to 21.2025 fC/side. Of the
  45 candidate corners, 44 used ordinary initialization and one required a
  fallback. All 45 lack evidence of a fresh decision during the charge
  measurement. Adoption was expressly reserved to a separate
  decision record by the operator's 2026-10-15 ruling on
  [#92](https://github.com/2AMLogic/sg13g2-comparator/issues/92) ("Adoption
  and changes to ratified bounds or DR-0001 require a separate decision
  record"); this is that record. The ratification act is the two-key merge
  of the PR that lands it, exactly as
  [`0002-target-spec-ratification.md`](0002-target-spec-ratification.md)
  "How this record gets ratified" describes, and the PR is additionally
  **held for the operator** on the open question below, per the precedent of
  held PR
  [#166](https://github.com/2AMLogic/sg13g2-comparator/pull/166). **The
  drafting agent holds neither key, this PR must not be hand-merged, and
  until it is ratified no file under `design/`, `layout/`, `sim/` or
  `manifests/` changes** — the build is
  [#481](https://github.com/2AMLogic/sg13g2-comparator/issues/481), parked
  pending exactly this record.
- **Date**: 2026-11-21, revised 2026-12-03 after the Row 2 studies,
  2026-12-04 after EE review of kickback and 2026-12-06 after review of
  decision coverage on both sizing options
- **Decided by**: Builder agent, issue
  [#476](https://github.com/2AMLogic/sg13g2-comparator/issues/476),
  drafting only. The adoption decision itself is the operator's (see "The
  question this record puts to the operator").
- **Related**:
  [`0001-comparator-topology.md`](0001-comparator-topology.md) (the
  DR-0001 topology this sizes; unchanged by this record),
  [`0002-target-spec-ratification.md`](0002-target-spec-ratification.md)
  (every Target and Stretch cited below is its ratified bound, unchanged),
  [`0003-evidence-state-update-rows-1-4-5.md`](0003-evidence-state-update-rows-1-4-5.md)
  (the baseline Row 4a NOT MET finding this proposal answers),
  [#92](https://github.com/2AMLogic/sg13g2-comparator/issues/92) /
  PR [#121](https://github.com/2AMLogic/sg13g2-comparator/pull/121) (the
  sizing study and its operator ruling) /
  PR [#446](https://github.com/2AMLogic/sg13g2-comparator/pull/446) (the
  bias/latch study),
  [#3](https://github.com/2AMLogic/sg13g2-comparator/issues/3) (gap-to-T1
  tracker),
  [#477](https://github.com/2AMLogic/sg13g2-comparator/issues/477),
  [#479](https://github.com/2AMLogic/sg13g2-comparator/issues/479),
  [#480](https://github.com/2AMLogic/sg13g2-comparator/issues/480) (the
  Row 2 noise workstream),
  [#481](https://github.com/2AMLogic/sg13g2-comparator/issues/481) (the
  parked implementation),
  [#61](https://github.com/2AMLogic/sg13g2-comparator/issues/61) (post-layout
  verification whose evidence the layout hash ties down),
  [#447](https://github.com/2AMLogic/sg13g2-comparator/issues/447) (why
  Row 5a is cited from the per-candidate grade, not the sizesweep roll-up)
- **Supersedes**: none. No earlier record is edited or overridden; every
  DR-0002 bound stays exactly as ratified.
- **Superseded by**: none

## Context

DR-0003 recorded the baseline's Row 4a state: direct Q_kick measurement on
the committed 12 µm pair reads **23.58 … 31.46 fC per side** across the
45-point PVT grid, binding at `ff_125c_1.32v` (31.46 fC), so **39 of 45
corners exceed the ratified ≤ 25 fC/side Target** (and 45/45 exceed the
8 fC Stretch). That miss is T1 item 5's `sim__corner__failed_count = 39`
blocker and one of item 8's two blocking rows.

The original sizing proposal drew on two studies:

1. **Geometry sweep** (#92 / PR #121, campaign
   [`20261009-issue92`](../../sim/klt-corner-verification/campaigns/20261009-issue92/sizesweep.md)):
   a 9-candidate screen on a reduced 18-point grid (tt/ff/ss × 1.08/1.32 V ×
   −40/27/125 °C, deterministic, mismatch off — **not a 45-point verdict**),
   then three finalists on the full 45-point grid with Monte-Carlo Rows 1 and
   2. The requests record the Row 1 mismatch seeds (N = 60 per point).
   For Row 2 (N = 80 per rung), ngspice seeds TRNOISE from the process ID
   outside that seed contract. Separate jobs can share a noise draw.
   The finalist `w8_l034` met every bounded Target row it reports except
   Row 2, as graded; this record's audit of the archived logs leaves the
   Row 4a decision coverage and the Row 4b count open (below).
2. **Bias/latch study** (#92 / PR #446, campaigns
   [`20261115-issue92-bias`](../../sim/klt-corner-verification/campaigns/20261115-issue92-bias/sizesweep-final.md)
   and the stored MC evidence
   [`20261115-issue92-bias-mc.md`](../../sim/klt-corner-verification/campaigns/20261115-issue92-bias-mc.md)):
   three finalists on the 8 µm base at lower bias / larger latch devices.
   Each measured less than 25 fC/side at all 45 corners. Their archived
   benches graded Rows 4a and 4b PASS, but checked the latch outputs only
   at 55 ns. Fresh decisions and qualified residues are unverified for all three.
   Each misses Row 2 and has aborted mismatch draws leaving Row 1 incomplete
   (1, 2 and 1 affected points respectively).

The operator's 2026-10-15 ruling on #92 authorized further study and
reserved adoption. That study is now complete. On the 18-point grid,
adding 1, 2 or 4 fF per side at the integration nodes of the 10 µA
`ib10_sw20lat6` control gave noise means of 1.041, 1.022 and 1.025 mV rms,
respectively. All three met the 2.0 ns Row 3c screen and missed the 1.0 mV
noise screen. None advanced to 45 points. Other capacitances were untested.
[Capacitance screen](../../sim/klt-corner-verification/campaigns/20261121-issue497/capacitance-r2.md)
Of four matched PMOS load widths, only `w10` advanced to a full grade.
See the [Phase 2 comparison](../../sim/klt-corner-verification/campaigns/20261126-issue479-comparison.md).

[DR-0034](0034-row2-noise-design-direction.md), ratified by the merge of
[PR #570](https://github.com/2AMLogic/sg13g2-comparator/pull/570), keeps
DR-0001 and selects the load-width and bias investigation, with `w10` as
its measured reference. Sizing adoption remains the operator's decision.

## The question this record puts to the operator

**Adopt the 8 µm / 0.34 µm pair alone at 20 µA for kickback now, pursue a
separate adoption record for the same pair in the 10 µA `w10` design, or
keep the 12 µm pair while further Row 2 work proceeds?** Only the first
choice leads to ratification of this proposal and releases #481 on merge.
Every design with a full-grid grade still fails the 1.0 mV rms Row 2 Target.

## The measured evidence

Baseline grade: campaign
[`20261009-d73a9ac/grading.md`](../../sim/klt-corner-verification/campaigns/20261009-d73a9ac/grading.md)
(committed 12 µm pair). Candidate grade: campaign
[`20261009-issue92/full_w8_l034/grading.md`](../../sim/klt-corner-verification/campaigns/20261009-issue92/full_w8_l034/grading.md)
(exactly the override `XM1.w=8u XM2.w=8u` applied to it; `l` stays 0.34 µm).
Both are full 45-point `klt sim` grids, graded by `kltsim.grade` against the
DR-0002 bounds.

| Row (DR-0002 bound, unchanged) | Baseline, 12 µm pair | Candidate, 8 µm pair (`full_w8_l034`) |
|---|---|---|
| 4a peak injected charge at 1 kΩ / 100 fF, Target ≤ 25 fC/side | **Archived FAIL.** 23.5817–31.4623 fC/side. **39/45 corners over** (6 pass / 39 fail / 0 error). One of the six passes used fallback initialization (24.588 fC/side). | **Archived PASS.** The 44 corners with ordinary initialization span **16.2411–21.2025 fC/side**. The fallback printed 15.6459 fC/side. Both widths peak at `ff_125c_1.32v`. Neither original grid pairs any integral with a verified fresh decision. Both fail the 8 fC Stretch. |
| 1 offset 3σ, Target ≤ 15 mV (MC N = 60/point, shipped mismatch models) | PASS — 6.913 … 12.09 mV, binding `ff_125c_1.08v` | **PASS** on the DR-0002 statistic. The corrected 3σ estimates span 8.955 … 13.93 mV over **45/45 valid points**. The worst is at `tt_125c_1.08v`, 1.07 mV below Target. The EE key requests stronger evidence for that margin (see "Row 1 caveat"). Both designs fail the ≤ 8 mV Stretch. |
| 2 noise, Target ≤ 1 mV rms grid mean (probit, N = 80/rung) | FAIL — grid mean 1.289 mV rms (same injected 36.27 nV/√Hz density, `vn_na=5.735e-3`, `vn_ts=2e-11`) | **FAIL; difference from baseline unresolved** — grid mean 1.338 mV rms (vs 1.289) at the same injected 36.27 nV/√Hz density (`vn_na=5.735e-3`, `vn_ts=2e-11` in both committed bodies; worst point `ff_125c_1.08v`, 1.764). The grade's shared-draw caveat (1669/3600 samples repeat a raw draw at another grid point) applies as documented. The geometry study declines to infer a trend from the 3.8 % difference (sampling scatter, shared noise draws across corners). The injected density is the 12 µm front end's, not the 8 µm pair's own; the **TT-density projection** (not a measured grid result) is **1.555 mV rms** — see "Row 2 caveat" below. |
| 3a / 3b / 3c schematic strobe-to-decision time at 50 mV, regeneration τ, strobe-to-decision time at 0.1 mV | PASS | PASS — 0.8664 ns / 168.7 ps / 1.705 ns worst (`ss_125c_1.32v`, `ss_-40c_1.08v`, `ss_-40c_1.08v`); all 45/45 valid |
| 4b differential residue over the decision cycle (29 ns reference, 55 ns endpoint), 1 GΩ / 1 pF, Target ≤ 100 µV | PASS as graded. The original grid leaves decision coverage open. A later qualified run at `sf_-40c_1.20v` measured 10.2953 µV (see "Row 4b coverage"). | **INCOMPLETE — one confirmed invalid point; the other 44 await qualification.** `ss_-40c_1.08v` reported 2.3114 µV, but its 29 ns pin differentials were 0.018214 mV and 1.82139 mV against the programmed 1 mV and 100 mV (1.82 %), so that value is not a residue measurement and does not count toward a pass. For the other 44 points the archive supports only part of the qualification (see "Row 4b coverage"), so no worst valid residue is claimed. The grade's "45/45 valid" for this row is not adopted. |
| 4c peak single-ended excursion at 1 kΩ / 100 fF (reporting only, unbounded) | 87.66 … 143.3 mV | 62.74 … 96.03 mV |
| 5a PVT coverage (five process corners, 1.08–1.32 V, −40 to 125 °C) | PASS as graded for grid execution. Decision-qualified kickback coverage remains incomplete. | **PASS for grid execution.** The candidate grade records regeneration, kickback, offset MC and transient noise at all 45 points. **Decision-qualified kickback coverage is incomplete.** Fresh decisions still need verification across the grid. Row 4b has one confirmed invalid point (`ss_-40c_1.08v`) and 44 awaiting qualification. |
| 5b average power at 33.3 MHz including the tail-bias reference, Stretch ≤ 20 µW (no Target) | FAIL — worst 38.78 µW | FAIL — worst 37.61 µW, or 1.13 pJ/decision at one decision per clock |

**Row 4a decision coverage.** At SS/−40 °C/1.08 V, dynamic gmin stepping,
true gmin stepping and source stepping all failed. Ngspice then completed
transient operating-point initialization and printed **15.6459 fC/side** for
the 1 kΩ / 100 fF branch. All three outputs began at the 1.08 V rail. The
floating 1 mV arm reached only 0.018214 mV at 29 ns. Excluding this fallback,
the other 44 candidate charges span **16.2411–21.2025 fC/side**, all below
25 fC/side. [8 µm fallback log](../../sim/klt-corner-verification/campaigns/20261009-issue92/full_w8_l034/artifacts/kickback/mos_ss_1p080V_n40C/ngspice.log)

Across the six 45-corner kickback grids, only one other log shows this
fallback. The 12 µm baseline printed **24.588 fC/side** at SF/−40 °C/1.20 V.
A later initialized run at that same corner verified the transition and gave
**24.5862 fC/side**. The fallback occurred at zero corners in `w10` and the
three lower-bias finalists. [12 µm fallback log](../../sim/klt-corner-verification/campaigns/20261009-d73a9ac/artifacts/kickback/mos_sf_1p200V_n40C/ngspice.log)
· [Initialized baseline measurement](../../sim/comparator-kickback-cm-band/campaigns/20261130-578-sfcold.md)

Even at the peak-charge corner, the original 12 and 8 µm logs sample the
branch A output only at 55 ns. **Zero of 45 corners in each original grid**
pair the two pin-current integrals with a pre-strobe LOW at 29 ns and a
rising crossing after the 30 ns strobe. A decision-qualified comparison
requires those measurements together at every corner on both widths.

**Row 4b coverage.** The candidate's archived kickback logs give the realized
29 ns input-pin differentials at every corner (`bd0` for the 1 mV arm, `cd0`
for the 100 mV arm; per-corner `ngspice.log` under
[`full_w8_l034/artifacts/kickback/`](../../sim/klt-corner-verification/campaigns/20261009-issue92/full_w8_l034/artifacts/kickback/)).
The qualification rules in
[`20261130-578-sfcold`](../../sim/comparator-kickback-cm-band/campaigns/20261130-578-sfcold.md#qualification-rules-stated-before-grading-in-simkltsimkickback_init_probepy)
check both input differentials at 30 ns (±2 % of 1 mV / 100 mV). Each
normalized output must be LOW (≤ 0.1) at 29 ns, start at or below 0.5 at the
strobe, cross 0.5 rising during 30–55 ns and finish ≥ 0.9 at 55 ns. An
initialized run also checks release of the initialization switches. The
original sweep recorded the final gates and the following partial evidence.

- **Stimulus at 29 ns** (the archived sample; the rule is stated at 30 ns).
  `mos_ss_1p080V_n40C` realizes 1.82 % of the programmed differential
  (0.018214 mV and 1.82139 mV), a confirmed invalid point whose 2.3114 µV
  residue is excluded. Five more corners are also outside ±2 % at 29 ns:
  `ff_1.08v_125C` (97.9 %), `ff_1.20v_125C` (96.8 %), `ff_1.32v_125C`
  (95.1 %, the lowest of the five), `ff_1.32v_27C` (97.7 %) and
  `fs_1.32v_125C` (97.5 %). **Six candidate corners** are therefore outside
  the band at 29 ns. Whether they pass at 30 ns is not archived.
- **Pre-strobe output state.** The archive holds the initial solution and the
  final sample only. In the initial solution branch C is already at the rail
  at `fs_1.08v_125C`, `fs_1.20v_125C`, `fs_1.32v_125C`, `fs_1.32v_27C` and
  `ss_1.32v_27C`, and branches A, B and C are at the rail at
  `ss_1.08v_-40C`. All six end at the rail, which an initial-state or
  final-state sample alone cannot distinguish from a latch that never
  switched. At `fs_1.08v_125C` the input was 98.9856 mV at 29 ns (inside the
  band) yet the output read 0.999988 at both ends. No 29 ns output is
  archived for any corner.
- **Rising crossing.** Not archived at any corner.

Row 4b is therefore reported as **one confirmed invalid point
(`ss_-40c_1.08v`) and 44 points awaiting qualification**, with ten distinct
corners flagged by the partial checks. Six are outside the 29 ns stimulus
band and six have an initially HIGH branch C. SS/−40 °C/1.08 V and
FS/125 °C/1.32 V appear in both groups. The archive leaves the qualified
residue count and its maximum open. The unqualified values for the 44 range up to 10.29 µV
(`ss_-40c_1.20v`) against the 100 µV Target, which is informative, not
graded. Rerunning one point does not close coverage: qualifying the row needs
the initialized, strobe-qualified series at every corner whose stimulus,
pre-strobe state or crossing the archive does not establish, as additional
append-only series; the committed grade is not edited. The same checks on the
[45 original 12 µm logs](../../sim/klt-corner-verification/campaigns/20261009-d73a9ac/artifacts/kickback/)
find eight corners outside the 29 ns stimulus band and three with an initially
HIGH output. The baseline and candidate grids both lack the 30 ns stimulus
sample, 29 ns output sample and post-strobe crossing needed to compare qualified
residue counts. The later initialized run qualifies one baseline point,
`sf_-40c_1.20v`, at 10.2953 µV. Its original run delivered only 55.2 % of
the programmed differential at 29 ns.

**Earlier geometry and bias finalists.** Of the three 45-point geometry
finalists, `w8_l034` is the only one that keeps Row 1 passing:
`w6_l034` fails Row 1 outright (worst 15.79 mV at `ff_125c_1.08v`, 9 of 45
points over the Target, 45/45 valid) and `w8_l020` fails it worse (worst
17.98 mV at `sf_27c_1.32v`, 19 points over, 44/45 valid). The bias/latch
finalists — `ib10_sw20`, `ib10_sw20lat6`, `ib12p5_sw20` — cannot be
proposed now because each has aborted mismatch draws
(`timestep_too_small` → `analysis_aborted` at a fixed committed seed), so
Row 1 is **INCOMPLETE** on all three (44/45, 43/45 and 44/45 valid points,
i.e. 1, 2 and 1 points with 59 usable draws and one error each, per
`.rows[0].target.points_missing_or_invalid` in each candidate's
`grading.json`: `ib10_sw20` at `sf_125c_1.08v`; `ib10_sw20lat6` at
`ff_-40c_1.20v` and `sf_27c_1.32v`; `ib12p5_sw20` at `sf_27c_1.32v`;
worst valid 13.69 / 13.37 / 13.78 mV), and none closes Row 2 either
(1.192 / 1.096 / 1.255 mV rms, all FAIL). Proposing one of them would first
require re-running every errored unit (two for `ib10_sw20lat6`) with the
recorded seeds and showing the incomplete rows complete.

The 18-point screen numbers (e.g. `w8_l020` at 15.1 fC, `w6_l034` at
15.97 fC at the binding corner) used mismatch off. The Row 1 and Row 2
verdicts above come from the full-grid grades.

### The full-grid alternative on the same input pair

In `w10`, 10 µm is the PMOS **load** width. Both candidates use the
8 µm / 0.34 µm input pair. Relative to the pair-only proposal, `w10`
widens XM3/XM4 from 3 to 6 µm and XM5/XM6 from 3 to 10 µm, narrows XMSW
from 40 to 20 µm and lowers `dut_ib` from 20 to 10 µA. The comparison
therefore measures the combined changes. The grades also use different
simulator versions (ngspice 46 for `w8_l034`, 47 for `w10`).

| Schematic result over 45 PVT points | Pair only, `w8_l034` | Load/bias finalist, `w10` |
|---|---:|---:|
| Row 1 worst offset 3σ, Target ≤ 15 mV | 13.93 (TT/125 °C/1.08 V) | 13.37 (FF/125 °C/1.08 V), the lower observed maximum; no uncertainty on the comparison, so no offset improvement is claimed |
| Row 2 measured noise, grid mean at 36.27 nV/√Hz, Target ≤ 1.0 mV rms | 1.33778 (FAIL) | 1.04143 (FAIL) |
| Row 2 projected noise at each design's TT density, mV rms | 1.555 | 0.96930 |
| Row 3a worst decision time at 50 mV, Target ≤ 1.5 ns | 0.8664 | 1.188 |
| Row 3c worst decision time at 0.1 mV, Target ≤ 2.0 ns | 1.705 | 1.977 |
| Row 4a maximum measured schematic pin charge, Target ≤ 25 fC/side | 21.2025, archived PASS | 19.7572, archived PASS |
| Row 4b residue, Target ≤ 100 µV | Archived PASS. One point invalid, 44 awaiting qualification. | Archived PASS. All 45 await qualification. |
| Row 5b worst average power, Stretch ≤ 20 µW | 37.61 | 25.67 |

Both charge maxima occurred at FF/125 °C/1.32 V. The two kickback benches
sampled the branch A output only at 55 ns. Neither grid pairs its pin-current
integrals with a pre-strobe LOW and a rising crossing after the 30 ns strobe,
including at the maximum. Decision-qualified Row 4a coverage is open for both.
[Pair-only measurement cards](../../sim/klt-corner-verification/campaigns/20261009-issue92/full_w8_l034/kickback.request.json)
· [`w10` measurement cards](../../sim/klt-corner-verification/campaigns/20261121-issue498/full_w10/kickback.request.json)

At that same corner the `w10` floating branches received 0.951849 mV and
95.1621 mV at 29 ns against the programmed 1 mV and 100 mV. Five of its
45 corners were outside the ±2 % band at 29 ns. Those readings leave the
30 ns stimulus unresolved. The floating-branch outputs also lack the
29 ns state and the rising crossings required for Row 4b. Neither option
has a qualified worst-case residue.
[`w10` binding-corner log](../../sim/klt-corner-verification/campaigns/20261121-issue498/full_w10/artifacts/kickback/mos_ff_1p320V_125C/ngspice.log)

The [`w10` grade](../../sim/klt-corner-verification/campaigns/20261121-issue498/full_w10/grading.md)
has 45/45 valid offset points at N = 60. Both designs exceed the power
Stretch. At its own TT density of 33.758 nV/√Hz, `w10` projects below
1.0 mV rms. Only the fixed-injection measurement grades Row 2. The timing cost binds at
`ss_-40c_1.08v`, where `w10` has 23 ps of schematic Row 3c headroom against
295 ps for the pair-only design.

## Cost of each answer

**Adopt now (ratify this record).**

- The 44 ordinarily initialized 8 µm corners give 16.2411–21.2025 fC/side
  against the 25 fC Target. The remaining corner printed 15.6459 fC/side
  after fallback initialization. All 45 still need a verified branch A
  decision (see "Row 4a decision coverage"). Ratification
  authorizes #481. The [committed signoff report](../../manifests/t1-signoff-report.json)
  records, for the current 12 µm baseline, `failed_rows = [4a, 4b]`
  (the failing kickback envelope, with 39 failed corners) and
  `declared_gaps = [1, 2, 5a]`. Row 4b belongs to that failing envelope, not
  to the declared gaps. Clearing the blocker requires #481 to verify the
  implemented design, pin its passing kickback envelope and regenerate
  signoff. Separately, the 8 µm candidate's own Row 4b has the measurement
  gap described under "Row 4b coverage", which #481's qualified series must
  close. Item 5 remains unmet while the declared gaps for Rows 1, 2 and 5a
  persist. Item 8 likewise
  retains the baseline Row 4a and Row 2 failures until #481 produces and
  pins fresh characterization and regenerates signoff. Row 4a clears if the
  implemented design meets the charge limit with verified decisions at every
  corner. Reproducing the measured noise leaves Row 2 blocking item 8.
- The 25 fC Target exceeds the measured schematic peak of 21.2025 fC/side
  by **3.8 fC** (15.2 % of Target, or **+17.9 %** relative to that peak).
  Establishing layout margin requires a fresh decision paired with the
  charge measurement at each schematic corner and direct pin-current
  integrals during qualified decisions on the resized extracted layout.
  The existing 12 µm PEX comparison reports a median −7.8 % change in
  positive pin excursion. The GF180 sibling reports a 32 % increase in
  nominal peak positive pin voltage. Inferring charge from either voltage
  excursion would also require the time integral of source-resistor current.
  DR-0002 estimates that using peak voltage × 100 fF alone can understate
  charge by a factor of 1.3–2.9 for its modeled pulse durations.
  The newer SG13G2 extracted grid likewise identifies its peak-voltage ×
  100 fF figure as an estimate. The EE key requests matched charge integrals
  on the existing 12 µm schematic and layout before adoption. #61 and #481
  would verify the resized layout separately.
  [SG13G2 extracted kickback comparison](../../sim/comparator-pex/reports/batch-extracted-grid.kickback.20261031.md)
  · [Extracted-grid Row 4a estimator](../../sim/comparator-pex/reports/row45-grid.pvt.20261206.md)
  · [GF180 kickback evidence](https://github.com/2AMLogic/gf180-comparator/blob/667da3a7d2c45c4bd845f1eb5315579358e04994/spec/evidence-ledger.md#kickback)
- The Row 1 point-estimate margin falls from 2.91 mV to **1.07 mV** at
  N = 60. DR-0002 compares the worst quantization-corrected 3σ estimate
  across all 45 corners with the 15 mV Target. If the binding corner's
  sample σ stayed at 4.76317 mV at N = 200, its corrected estimate would
  be **14.015 mV**. The EE key also asks how much confidence the data give
  in that margin before adoption. In the same example the conditional 95 %
  upper bound would be **15.364 mV** for that corner, or **16.626 mV** with
  simultaneous coverage over 45 corners. For the respective bounds to fall
  to 15 mV at N = 200, sample σ would need to fall to about 4.65 mV or
  4.31 mV at that corner (see "Row 1 caveat").
- Row 2's bench grid means are 1.289 and 1.338 mV rms. Both fail the 1.0 mV Target,
  and the 3.8 % difference is unresolved (not a demonstrated worsening).
  Both grids use the same injected 36.27 nV/√Hz density, the 12 µm front
  end's. The **TT-density projection** with the 8 µm front end's own
  measured density is **1.555 mV rms** (+20.6 % over 1.289; "Row 2 caveat");
  it is a projection, not a grid measurement.
- Implementing the resize changes the GDS hash. #61's extracted evidence
  is tied to the current layout hash. The evidence a new layout would
  supersede already exists for the 12 µm layout: the item 7 extracted PVT
  grid is pinned
  ([`batch-extracted-grid.pvt.20261206.md`](../../sim/comparator-pex/reports/batch-extracted-grid.pvt.20261206.md)),
  and the offset and noise roll-up has baseline data at all 45 corners
  ([`mc-rollup.20261206.md`](../../sim/comparator-pex/reports/mc-rollup.20261206.md)).
  That extracted design misses Row 3a at 43/45 corners and has no extracted
  Row 3c delay at any corner
  ([Row 3 on the extracted netlist](../../sim/comparator-pex/reports/batch-extracted-grid.pvt.20261206.md#dr-0002-row-3-on-the-extracted-netlist-the-tables-delay_compliance_extracted)).
  These grids would all be superseded and must re-run on the adopted layout
  (earlier records stay committed, marked superseded — append-only evidence
  is not deleted).
  #481 then owns: schematic + netlist regeneration, layout regeneration,
  DRC/LVS/ERC/PEX re-run, a fresh 45-point campaign on Rows 1–5, a new
  N = 200 offset population and `klt yield` report (the cited
  [`20261010-n200`](../../sim/klt-yield/campaigns/20261010-n200/index.md)
  population was measured on the 12 µm pair), a re-minted characterization
  report, and the manifest repins.
- This proposal isolates the pair change and preserves 295 ps of **schematic**
  Row 3c headroom (no extracted Row 3c delay exists for either layout). DR-0034 keeps the topology and `w10` keeps the same
  pair. Adopting a different latch, switch and bias later would still
  require another layout and another round of verification.

**Pursue `w10` now.** Its measured schematic charge peak is lower
(19.7572 vs 21.2025 fC/side). Both options still need fresh decisions
verified for Row 4a and qualified residues for Row 4b. A separate adoption
record could weigh the lower observed offset maximum (13.37 vs 13.93 mV,
comparison uncertainty unquantified), lower projected noise and lower power
against the 23 ps **schematic** timing margin and larger layout change.
Choosing it first could avoid qualifying two layouts in succession.
It would still need extracted
timing and charge verification, new corner and yield evidence, and
characterization on its own layout. This choice leaves this PR unmerged
and #481 parked pending separate authorization for that sizing.

**Wait (defer; keep the 12 µm pair).**

- The 39 failing Row 4a corners stay as they are; item 5 keeps
  `sim__corner__failed_count = 39` and item 8 stays blocked, on Row 4a and
  Row 2 alike.
- No layout churn: #61's extracted evidence stays valid, and no
  layout/DRC/LVS/yield/characterization work is spent on a geometry that a
  later noise decision might change.
- The operator can wait for a sizing that meets Row 2 or for further
  evidence on `w10`'s timing margin (23 ps of **schematic** Row 3c headroom for `w10`). DR-0034 supplies the direction for
  that work. The current 12 µm layout remains the reference in the interim.

A decision to defer keeps #481 parked.

## Caveats the operator should weigh

**Market comparison.** The market key escalated the Row 2 failure. It cites
0.40 and 0.45 mV rms for two clocked comparators measured on research silicon
at nominal 1.2 V supply and 0.6 V common mode. The pair-only result of
1.338 mV rms is a simulated 45-corner mean.
Its simulated 13.93 mV worst-corner 3σ offset and 0.866 ns worst
strobe-to-decision time at 50 mV also use different definitions from the
TLV3603’s ±5 mV maximum offset and input-to-output propagation delay.
The review found no matched public comparator for the Row 4 fixtures or
absolute 0.1 mV strobe timing. For energy, the 20 µA pair-only design draws
1.13 pJ/decision at its worst power corner, including bias at 33.3 MHz
(37.61 µW, above the 20 µW Stretch). The review cites 0.034 pJ/decision
on nominal research silicon at 25 MHz and 1 mV input.
[Market-key review and comparison conditions](https://github.com/2AMLogic/sg13g2-comparator/pull/490#issuecomment-7453327158)

**Row 1 caveat — the N = 60 grade passes with a narrow margin.** DR-0002
grades the largest quantization-corrected 3σ point estimate across all 45
corners. For the 8 µm pair that estimate is 13.9297 mV at `tt_125c_1.08v`
against a 15 mV Target. Its 1.07 mV margin is smaller than the bench's
stated σ precision of ±9.1 % (about ±1.27 mV here). The grade also reports
a raw sample-window endpoint of 15.0896 mV, the sample mean (0.8001 mV)
plus three times the Bessel-corrected sample standard deviation (4.76317 mV).
That window fails its own check by 0.0896 mV. The separate Clopper–Pearson
yield interval describes the fraction of draws inside ±15 mV.
[8 µm candidate grade and sample statistics](../../sim/klt-corner-verification/campaigns/20261009-issue92/full_w8_l034/grading.json)

For this record we applied the 12 µm edge report's interval method to those
8 µm sample statistics. Assuming independent, identically distributed normal
draws within the corner, we bounded the variance with a one-sided χ² limit
(59 degrees of freedom), then subtracted the 3 mV staircase's quantization
variance before computing 3σ. The **95% upper bound is 16.67 mV** at this
corner (α = 0.05). With a Bonferroni adjustment for simultaneous 95%
coverage over 45 corners (α = 0.05/45), the upper bound **at the same
corner is 19.46 mV**. Both exceed 15 mV. The 12 µm edge report flags
departures from normality at all 45 corners and treats those bounds as
indicative. The 8 µm grade reports no normality test, so its bounds are
conditional on that assumption. Before adoption, the EE key requests an
8 µm N = 200 population with distribution checks, yield, and per-corner
and simultaneous upper bounds. Comparing the largest simultaneous bound
with 15 mV answers the EE key's confidence question. The DR-0002 grade
uses the largest corrected point estimate. If adopted, #481 would verify
the implemented pair. [12 µm edge report, interval method](../../sim/klt-yield/campaigns/20261201-577-vcm-p050-n200/edge-report.md#interval-method)

**Row 2 caveat — both benches fix the injection at 36.27 nV/√Hz.** Each
bench sets `vn_na=5.735e-3` and `vn_ts=2e-11` for three external white
`trnoise()` sources, one per whole-latch `comparator_dut` instance at
−1, 0 and +1 mV overdrive, with mismatch off. Those parameters set the
density to the 12 µm front end's TT calibration for both grids. The bench
defines the 12 µm `comparator_dut_analog` submodel but never instantiates
it in this signal path. The measured grid means are **1.289 mV rms** for
the 12 µm pair and **1.338 mV rms** for the 8 µm pair. Both fail the
1.0 mV rms Target. Sampling scatter and shared draws across corners leave
the 3.8 % difference unresolved. [Candidate transient-noise bench](../../sim/klt-corner-verification/campaigns/20261009-issue92/full_w8_l034/transient_noise.body.spice)

The separate front-end study measured TT densities of 36.27 and
42.16 nV/√Hz for the 12 and 8 µm pairs, respectively, as the gain fell
from 1.639 to 1.434 V/V. Scaling the 8 µm
grid mean by 42.16/36.27 gives a **TT-density projection of 1.555 mV rms**.
This uses a single density across all 45 decision bandwidths. The four
measured front-end points each showed a 16–17 % density increase. DR-0034
calls for measuring and injecting each candidate's own density at each
PVT point as a separate characterization. [Front-end density study and nominal recalibration](../../sim/comparator-preamp-noise/reports/20261120-issue477/pvt-batch.md)

**Scope caveat — a second input-pair copy.** `design/comparator.spice`
carries the pair twice: `XM1`/`XM2` (the whole-latch `comparator` /
`comparator_dut` path that all graded Row 1, 2 and 4a benches instantiate)
and `XM1A`/`XM2A` in the loop-broken `comparator_dut_analog` sub-model,
which stays `w=12u`. The candidate override touched only `XM1`/`XM2`, so no
graded number here depends on the sub-model, but adopting must resize both
or the netlist would carry two input-pair sizes. #481's netlist
regeneration owns the sub-model, and its Row 2 density characterization
must be re-run on the regenerated sub-model.

**Sibling precedent.** Both schematics showed less kickback with a narrower
input pair. On SKY130 at TT/27 °C, narrowing the pair from 10 to 5 µm
reduced the negative peak input excursion from −144.6 to −92.5 mV with a
1 kΩ source. SKY130 rejected the resize because closing the 29× voltage
gap by width alone would require an estimated 0.35 µm input width and compromise
its offset budget. SKY130 instead adopted an internal clock slew limiter
(RC ≈ 250 ps). At TT/27 °C, 1 kΩ and 50 mV overdrive, peak input excursion
fell from 144.6 to 85.7 mV (40.7 %), still above its 5 mV limit.
[SKY130 DR-003](https://github.com/2AMLogic/sky130-comparator/blob/714a37b35f709239e975c1dc0ac770e863d84702/spec/decision-records/DR-003-kickback-slew-limited-clock.md)

On the existing 12 µm SG13G2 design, the `edge-2n` characterization applied
2 ns clock edges. Both polarities decided correctly at 50, 1 and 0.1 mV at
all 45 timing corners. The mean paired offset shift was **+0.131 ± 0.112 mV**
(standard error, 320 paired draws across 20 corners). A slower edge can spread
a current pulse over time and reduce peak pin voltage. Its effect on the
integrated pin charge remains unknown. Testing slew as an alternative to
resizing would require measuring both pin-current integrals during verified
decisions and comparing them with the ratified 100 ps clock condition.
[SG13G2 clock-edge timing and offset characterization](../../sim/comparator-clock-supply-sensitivity/campaigns/20261011-ce8cb93/comparison.md)

Recovering injected charge from a resistively driven pin's voltage requires
both the change in capacitor charge and the signed integral of current from
the pin through the source resistor over the same interval. SG13G2 measures
Row 4a by integrating each input pin's current directly. At FF/125 °C/1.32 V,
narrowing the pair from 12 to 8 µm reduced peak charge from 31.4623 to
21.2025 fC/side. The charge ratio of 0.674 is specific to this SG13G2
comparison (width ratio 8/12 ≈ 0.667). The 44 candidate corners with
ordinary initialization span 16.2411–21.2025 fC/side. The 15.6459 fC/side
minimum used the fallback, and all 45 lack a verified decision. The
candidate’s observed offset headroom is 1.07 mV (see the Row 1 caveat).
[SG13G2 kickback bench](../../sim/klt-corner-verification/campaigns/20261009-issue92/full_w8_l034/kickback.body.spice)

**Divergence from both siblings on the offset and noise axis.** Both sibling
records rejected input-pair downsizing on offset and noise grounds. SKY130
DR-003 wrote that "the offset row's own Pelgrom basis (σ ∝ 1/√(W·L))
collapses first" for a 29× reduction. GF180 DR-0004 wrote that downsizing
"trades directly against the offset-σ and noise rows". The gap-magnitude
and preamp-topology differences above explain why a 1.5× narrowing is
not the 29× reduction SKY130 ruled out. They do not show that offset and noise
survive it, and on that axis this record's own evidence is weakest. A
1.5× narrowing predicts about +22 % pair offset σ (√1.5) at a fixed
bias. At 125 °C and 1.08 V, comparing the two widths at the same corner
gives a corrected whole-latch 3σ of 11.94 to 13.93 mV at TT (+16.7 %)
and 12.09 to 13.63 mV at FF (+12.7 %), from 60 offset draws per width
and corner. The 8 µm TT result and the 12 µm FF result are their respective
grid maxima. The 8 µm TT upper bounds exceed 15 mV (Row 1 caveat). At the
same fixed injection, the archived 45-corner Row 2 means are 1.28903 mV rms
for 12 µm and 1.33778 mV rms for 8 µm. Both miss 1.0 mV rms. The 8 µm grade
reports shared noise draws across corners, so the whole-latch noise
difference between the widths remains unresolved. The 1.555 mV rms figure
is a projection that uses the separately measured TT front-end density of
42.16 nV/√Hz, and it puts the 8 µm design at 1.555 mV rms (+20.6 % over
1.289 mV rms). The narrower pair has a smaller observed offset margin and
lower measured schematic pin charge. The record therefore proposes the
resize for Row 4a, not as a resolved divergence from the siblings, and
does not claim a measured Row 2 cost. The operator is asked to weigh the
offset and noise uncertainty knowingly.

The GF180 study protected offset and noise by adding cascodes to isolate
the input-pair drains in its 3.3 V preamp. SG13G2's 1.2 V DR-0001 latch
has no such preamp. The SG13G2 pair-only option retains that topology,
with a 13.93 mV observed offset maximum and a measured Row 2 FAIL. [GF180 DR-0004](https://github.com/2AMLogic/gf180-comparator/blob/667da3a7d2c45c4bd845f1eb5315579358e04994/spec/decision-records/DR-0004-preamp-input-cascode-kickback.md)

## Disposition of earlier review requests

| Request | Disposition in this record |
|---|---|
| Schematic charge and residue during fresh decisions | **Open before adoption.** The EE key requests a matched initialized 45-corner comparison of the 12 and 8 µm pairs at 20 µA. Pair both pin-current integrals with the branch A decision at each corner. To compare residues, verify the 30 ns stimulus and floating-branch transitions as described under “Row 4b coverage.” The 10 µA `w10` option also lacks these traces. |
| Extracted charge on the existing layout | **Open before adoption.** The EE key requested a direct charge integral on each pin of the committed 12 µm extracted layout. Its PVT report gives voltage excursions. A matched schematic/extracted measurement would quantify the layout contribution on that geometry. The resized 8 µm layout needs its own measurement under #61 if adopted. |
| 8 µm offset and yield evidence | **Open before adoption.** The 8 µm grade has N = 60 and both conditional upper bounds exceed 15 mV. The EE key requests an N = 200 population on the proposed geometry, yield, distribution checks and simultaneous bounds across all 45 corners before adoption. #481 schedules verification of the implemented geometry after ratification. Its future run cannot supply the requested pre-adoption evidence. |
| How the Row 2 shortfall can be recovered | **Open.** DR-0034 identifies wider PMOS loads as a way to lower front-end noise density. The 10 µA `w10` design still measures 1.04143 mV rms and its 0.96930 mV rms projection uses one TT density. Recovery within the 1.0 mV rms Target remains unproven. The market escalation on Row 2 awaits the operator. |
| A controlled `w10` comparison | **Deferred for adoption.** Both finalists use the 8 µm input pair. The Phase 2 load-width screen holds the other devices and bias at the 10 µA `ib10_sw20lat6` settings. The full-grid comparison to the 20 µA pair-only proposal also changes XM3/XM4, XMSW, bias and ngspice version (46 versus 47). The EE key requests one simulator version, each design’s measured density at each corner and uncertainty accounting for shared noise draws. |
| PDK revision and simulated geometry | **PDK revision open.** The grade hashes the committed 12 µm design. The 8 µm envelope separately hashes the simulated bench (`73d54549df40…`), which sets `XM1` and `XM2` to 8 µm. Both sizing envelopes record the same `cornerMOSlv.lib` hash as IHP release v0.3.0 (`03d505847c88…`). Only `w10` records `fetched:0.3.0`. The 8 µm version field is null and the top-level library includes other model files. Verifying the full model set or recording the PDK revision on the qualifying rerun remains open. [8 µm envelope](../../sim/klt-corner-verification/campaigns/20261009-issue92/full_w8_l034/kickback.envelope.json) · [`w10` envelope](../../sim/klt-corner-verification/campaigns/20261121-issue498/full_w10/kickback.envelope.json) · [IHP v0.3.0 library](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/v0.3.0/ihp-sg13g2/libs.tech/ngspice/models/cornerMOSlv.lib) · [Repository PDK pin](../../sim/pdk.json) |

The EE key has the schematic charge measurements, N = 60 offset population,
fixed-injection noise grades and schematic timing margins for its decision.
The open requests above can support a decision to defer. Ratification would
authorize #481 to implement the 8 µm pair, qualify Rows 4a and 4b, measure
offset and yield at N = 200, and regenerate signoff on the resized design.

## What this record does not do

It changes no Target, Stretch or spec row; `README.md` is untouched. It
changes no file under `design/`, `layout/`, `sim/` or `manifests/` — the
earlier campaigns and reports it cites stay unedited (append-only). It does
not decide the Row 2 question, relax any bound to make results pass, or
start any Phase B work: #481's own gate is a merged record that explicitly
authorizes adoption, and it stays parked until this record is ratified.

## How this record gets ratified

Per [`spec/README.md`](../README.md) and DR-0002: ratification is the
**two-key merge** of the PR landing this record — an EE-key review and a
market-key review, neither held by the author, posted with their
`RATIFY-KEY:` markers — and **the merge commit is the ratification record**.
The drafting agent holds neither key and must not hand-merge. Because the
adoption question is the operator's (reserved by the 2026-10-15 ruling on
#92), the PR is additionally **held for the operator** on the question
above, on the precedent of held PR #166. Merging ratifies the 20 µA
pair-only proposal and unparks #481. Deferring or pursuing a separate
`w10` adoption closes this PR unmerged, with the 12 µm pair still in the
design and #481 parked.
