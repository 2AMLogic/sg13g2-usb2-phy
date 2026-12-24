# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. The `_Generated:` stamp at the top of the generated region dates the snapshot; `git log -1 -- WORK_PLAN.md` finds the merge that wrote it.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-24T10:15:59Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#5**: Design and characterize the SG13G2 wide-common-mode differential USB receiver

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#5**: Design and characterize the SG13G2 wide-common-mode differential USB receiver
- **#31**: Extend the protocol regression to clock limits, jitter, response turnaround and bus reset during transmit

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#4**: Design the SG13G2 Full-Speed transmitter and qualify its line drive
- **#6**: Design and characterize the SG13G2 single-ended Schmitt receivers for USB SE0
- **#30**: Place and route the UTMI digital partition with a real power grid and time it at the three signoff corners
- **#32**: Design the switched D+ pull-up with trim or a regulated source and show 1.5 kOhm +/-5% over corners

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

_None._

## Proposed

Issues carrying `loom:curated`.

- **#4**: Design the SG13G2 Full-Speed transmitter and qualify its line drive *(curated)*
- **#5**: Design and characterize the SG13G2 wide-common-mode differential USB receiver *(curated)*
- **#6**: Design and characterize the SG13G2 single-ended Schmitt receivers for USB SE0 *(curated)*
- **#30**: Place and route the UTMI digital partition with a real power grid and time it at the three signoff corners *(curated)*
- **#31**: Extend the protocol regression to clock limits, jitter, response turnaround and bus reset during transmit *(curated)*
- **#32**: Design the switched D+ pull-up with trim or a regulated source and show 1.5 kOhm +/-5% over corners *(curated)*

## Proposed (Architect / Hermit)

- **#33**: Remove the unused generic sim/harness CLI and its ngspice runner path (it cannot simulate this repo's benches) *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 1 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 2 |
| In Progress (`loom:building`) | 4 |
| Held, no other bucket | 2 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 0 |
| Curated | 6 |
| Architect / Hermit proposals | 1 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
