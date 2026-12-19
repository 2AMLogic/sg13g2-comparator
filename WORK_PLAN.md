# Work plan

<!-- guide:plan-body:start -->
_Generated: 2026-12-02T08:39:30Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#166**: spec: draft DR-0004 input common-mode range row (evidence-gated, unratified) *(held: champion ratification hold not released: approved at 1ac2b2bf as a document-quality verdict only; ratification keys at this head read EE=approve, market=uncomp…)*
- **#490**: spec: draft DR-0033 input-pair kickback adoption record (unratified, held for operator) *(held: champion ratification hold)*
- **#589**: chore(loom): resync installed Loom to v0.20.70 *(held: champion merge-risk hold)*
- **#592**: chore(loom): resync installed Loom to v0.20.69 *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#61**: Post-layout: klt pex extraction and spec re-run on the extracted netlist (T1 item 7)

## Important

`loom:important`; taken before unlabelled work.

_None._

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#591**: Share manifest validation so the evidence writer rejects duplicate entries

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

- **#160**: Draft decision record: input common-mode range row for the ratified spec — open PR #166 (held)

## In Progress

Issues currently being built (`loom:building`).

- **#476**: Draft the decision record on adopting the 8 µm input pair for Row 4a kickback
- **#552**: Measure strobe-qualified kickback residue at the two DR-0004 cold edge corners

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#554**: sim: measure strobe-qualified kickback residue at the DR-0004 cold edges *(held)*

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#166**: spec: draft DR-0004 input common-mode range row (evidence-gated, unratified) — closes #160 *(held: champion ratification hold not released: approved at 1ac2b2bf as a document-quality verdict only; ratification keys at this head read EE=approve, market=uncomp…)*
- **#490**: spec: draft DR-0033 input-pair kickback adoption record (unratified, held for operator) *(held: champion ratification hold)*
- **#589**: chore(loom): resync installed Loom to v0.20.70 *(held: champion merge-risk hold)*
- **#592**: chore(loom): resync installed Loom to v0.20.69 *(held: champion merge-risk hold)*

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
| Operator merge-risk holds | 4 |
| Very important | 1 |
| Important | 0 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 1 |
| In Progress (`loom:building`) | 2 |
| Held, no other bucket | 5 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 4 |
| Curated | 6 |
| Architect / Hermit proposals | 0 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
