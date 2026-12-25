# Work Log

Chronological record of completed work in this repository, maintained by the Guide role.

Entries are grouped by date, newest first. Each entry references the merged PR or closed issue.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

## Archives

## Entries

### 2026-12-25

- **PR #59**: verification: sweep receiver-output skew on the digital RX path
- **PR #57**: sim: remove the unused generic harness CLI and its ngspice runner path
- **Issue #53** (closed): Test the digital receiver path with skewed rx_diff, rx_dp and rx_dm
- **Issue #33** (closed): Remove the unused generic sim/harness CLI and its ngspice runner path (it cannot simulate this repo's benches)

### 2026-12-24

- **PR #50**: rpu: run the no-single-code control on the production die gate
- **Issue #44** (closed): Remove test-only single_code_verdict and run the spec's no-single-code control on the production die gate
- **PR #46**: rx: RX-DIFF mismatch populations, negative control and opposing-rail records; grade an unanswered delay step
- **PR #47**: campaign: state the resistor model in every record again
- **Issue #5** (closed): Design and characterize the SG13G2 wide-common-mode differential USB receiver
- **Issue #45** (closed): Campaign records no longer state the resistor model: the merge for #43 dropped the resistor_model_note call
- **PR #43**: attach: switched D+ pull-up with rppd trim, ATTACH benches and corrected grid evidence
- **Issue #32** (closed): Design the switched D+ pull-up with trim or a regulated source and show 1.5 kOhm +/-5% over corners
- **PR #41**: Design the SG13G2 single-ended Schmitt receivers and their benches
- **PR #39**: rx: RX-DIFF binding mismatch population and its parameter check
- **Issue #6** (closed): Design and characterize the SG13G2 single-ended Schmitt receivers for USB SE0
- **PR #38**: rx: RX-DIFF 45-point grid record from the fleet and the remaining receiver evidence
- **PR #37**: rx: SG13G2 wide-common-mode differential receiver, RX-DIFF bench and nominal record
- **PR #36**: rtl: protocol limits across clock, jitter, turnaround and bus reset (#31)
- **PR #35**: flow: place and route the UTMI digital partition with a real power grid and time it at three corners
- **Issue #31** (closed): Extend the protocol regression to clock limits, jitter, response turnaround and bus reset during transmit
- **Issue #30** (closed): Place and route the UTMI digital partition with a real power grid and time it at the three signoff corners

### 2026-12-21

- **PR #28**: docs: write the roadmap

### 2026-12-20

- **Issue #2** (closed): Pin reusable UTMI digital PHY RTL via reuse.lock.json, verify cocotb packet benches, and wire sg13g2_stdcell synthesis flow
- **PR #25**: test: verify USB stuffing at SYNC and error recovery in smoke
- **PR #17**: test: add cocotb packet and RX clock-offset regressions
- **Issue #22** (closed): Present RxError to the controller before the aborted packet ends
- **Issue #21** (closed): Count the last SYNC bit in the PHY transmit and receive stuffing runs
- **Issue #8** (closed): Run USB Full-Speed packet and 4x CDR regressions in Icarus CI
- **PR #23**: refactor(sim): share the tx-line-drive fixture with tx-mismatch
- **PR #18**: feat: add Yosys standard-cell mapping check for the UTMI partition
- **PR #15**: fix(sim): emit each deck metric once and drop unused slewstage params
- **Issue #20** (closed): Share the live TX line-drive SPICE fixture with mismatch campaigns
- **Issue #9** (closed): Check SG13G2 standard-cell mapping for the 48 MHz UTMI partition
- **Issue #14** (closed): sim: dead deck guard, mis-wired slewstage scale params, and a hardcoded TX-OFF metric
- **PR #13**: feat: pin shared USB RTL and integrate the 48 MHz UTMI partition
- **PR #12**: feat(sim): add SG13G2 full-speed TX driver, benches and evidence records
- **Issue #7** (closed): Pin shared USB Full-Speed RTL and integrate the 48 MHz UTMI partition
- **PR #10**: docs: specify the SG13G2 Full-Speed PHY targets and partition
- **Issue #1** (closed): Draft SG13G2 USB 2.0 Full-Speed PHY target specification and analog/digital partition boundary (spec/target-spec.md + DR-0001)
