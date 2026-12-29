# Work plan

<!-- guide:plan-body:start -->
_Generated: 2026-12-29T14:41:07Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#61**: Post-layout: klt pex extraction and spec re-run on the extracted netlist (T1 item 7) *(held)*

## Important

`loom:important`; taken before unlabelled work.

- **#556**: Collect and publish the four corrected cold-edge fleet results for PR #554 *(held)*
- **#662**: Add a fine-step static-offset bench for the whole latch on schematic, device-only and PEX netlists

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#662**: Add a fine-step static-offset bench for the whole latch on schematic, device-only and PEX netlists

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#674**: sim(comparator-pex): add bisection static-threshold bench for schematic, device-only and PEX (#662)

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

_None._

## Proposed

Issues carrying `loom:curated`.

- **#61**: Post-layout: klt pex extraction and spec re-run on the extracted netlist (T1 item 7) *(curated)* *(held)*
- **#556**: Collect and publish the four corrected cold-edge fleet results for PR #554 *(curated)* *(held)*
- **#662**: Add a fine-step static-offset bench for the whole latch on schematic, device-only and PEX netlists *(curated)*

## Proposed (Architect / Hermit)

- **#683**: Remove the Git helper’s unchecked mode for append-only evidence lookups *(hermit)*

## Epics

- **#3**: Gap-to-T1 tracker: sg13g2-comparator artifact-presence survey *(held)*

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 1 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 1 |
| Held, no other bucket | 2 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 0 |
| Curated | 3 |
| Architect / Hermit proposals | 1 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
