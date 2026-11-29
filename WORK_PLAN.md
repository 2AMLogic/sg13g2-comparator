# Work plan

<!-- guide:plan-body:start -->
## PR holds requiring operator attention

All four PRs have Judge approval (`loom:pr`) and an active hold (`loom:blocked`).

- **#166** — Ratifying DR-0004’s input common-mode range requires qualified measurements on the final geometry, fresh independent EE and market approvals, and an operator decision.
- **#490** — The proposed DR-0033 input-pair change remains on ratification hold.
- **#570** — The proposed DR-0034 Row 2 noise design direction remains on ratification hold.
- **#572** — Champion placed the Loom resync on a merge-risk hold because it changes the merge safeguards.

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#61**: Post-layout: klt pex extraction and spec re-run on the extracted netlist (T1 item 7)

## Ready

Human-approved issues ready for implementation (`loom:issue`).

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#476**: Draft the decision record on adopting the 8 µm input pair for Row 4a kickback
- **#480**: Row 2 noise, Phase 3: drafting-only decision record for the design direction (follows #477 and Phase 2)
- **#552**: Measure strobe-qualified kickback residue at the two DR-0004 cold edge corners

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#554**: sim: measure strobe-qualified kickback residue at the DR-0004 cold edges *(held)*

## Approved (Awaiting Merge)

All four approved PRs below remain on hold pending the actions listed above.

- **#166**: spec: draft DR-0004 input common-mode range row (evidence-gated, unratified)
- **#490**: spec: draft DR-0033 input-pair kickback adoption record (unratified, held for operator)
- **#570**: docs: draft DR-0034 Row 2 noise design-direction record (unratified)
- **#572**: chore: resync installed Loom surfaces

## Proposed

Issues carrying `loom:curated`.

- **#61**: Post-layout: klt pex extraction and spec re-run on the extracted netlist (T1 item 7) *(curated)*
- **#160**: Draft decision record: input common-mode range row for the ratified spec *(curated)*
- **#470**: Merge queue: add the merge_group trigger and adapt the PR-metadata gates *(curated)* *(held)*
- **#476**: Draft the decision record on adopting the 8 µm input pair for Row 4a kickback *(curated)*
- **#552**: Measure strobe-qualified kickback residue at the two DR-0004 cold edge corners *(curated)*
- **#556**: Collect and publish the four corrected cold-edge fleet results for PR #554 *(curated)* *(held)*

## Proposed (Architect / Hermit)

_None._

## Epics

- **#3**: Gap-to-T1 tracker: sg13g2-comparator artifact-presence survey *(held)*

## Backlog Balance

| Bucket | Count |
|------|-------|
| Approved PRs under hold | 4 |
| Very important | 0 |
| Important | 1 |
| Ready (`loom:issue`) | 0 |
| In Progress (`loom:building`) | 3 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 4 |
| Curated | 6 |
| Architect / Hermit proposals | 0 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
