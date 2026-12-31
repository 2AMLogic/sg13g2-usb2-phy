# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. The `_Generated:` stamp at the top of the generated region dates the snapshot; `git log -1 -- WORK_PLAN.md` finds the merge that wrote it.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-31T11:30:34Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#65**: sim: re-centre the PDK resistor mismatch draws (DR-0006, proposed) *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#52**: Run the D+ pull-up mismatch populations with calibration per seed *(held)*
- **#60**: PDK resistor mismatch models (rppd, rhigh, rsil) are centred one sigma off nominal, also with mm_ok=0
- **#64**: Re-run the three mismatch populations that ran with off-centre resistors *(held)*
- **#99**: Take the re-centred TX mismatch parameter check on the current TX design *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#4**: Design the SG13G2 Full-Speed transmitter and qualify its line drive
- **#60**: PDK resistor mismatch models (rppd, rhigh, rsil) are centred one sigma off nominal, also with mm_ok=0

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#97**: tx: remove the en_h overshoot and define the power-up enable state (#4) *(held)*

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#65**: sim: re-centre the PDK resistor mismatch draws (DR-0006, proposed) — closes #60 *(held: champion merge-risk hold)*

## Proposed

Issues carrying `loom:curated`.

- **#4**: Design the SG13G2 Full-Speed transmitter and qualify its line drive *(curated)*
- **#52**: Run the D+ pull-up mismatch populations with calibration per seed *(curated)* *(held)*
- **#60**: PDK resistor mismatch models (rppd, rhigh, rsil) are centred one sigma off nominal, also with mm_ok=0 *(curated)*
- **#64**: Re-run the three mismatch populations that ran with off-centre resistors *(curated)* *(held)*
- **#99**: Take the re-centred TX mismatch parameter check on the current TX design *(curated)* *(held)*

## Proposed (Architect / Hermit)

- **#103**: Remove the unused absolute-path deck format from the SG13G2 campaign *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 0 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 2 |
| Held, no other bucket | 3 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 1 |
| Curated | 5 |
| Architect / Hermit proposals | 1 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
