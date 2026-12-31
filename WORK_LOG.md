# Work Log

Chronological record of completed work in this repository, maintained by the Guide role.

Entries are grouped by date, newest first. Each entry references the merged PR or closed issue.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

## Archives

## Entries

### 2026-12-31

- **PR #104**: Return the resistor section mapping directly from _read_sheets
- **Issue #100** (closed): Return only the resistor section mapping from _read_sheets

### 2026-12-28

- **PR #96**: tx: bound the released XNC stress to the pad (XNPD); record the six TX grids on 86a9716a and characterise the en_h / mx overshoots
- **PR #95**: sim: grade every simulation limit from the captured manifest checks
- **PR #94**: sim: qualify the TX on 436e59d3 — six grids pass, pad-stress recovery recorded, SUP verdict and bindings resolved (#4)
- **PR #92**: Restore TX slew margins and measure released-pad impedance and internal stress (#4)
- **PR #91**: design: draw the TX xschem sheets and check them against usb2_fs_tx.spice (#4)
- **PR #19**: fix(sim): hold the pad through each TX edge so rise and fall match
- **Issue #93** (closed): Use captured bench checks as the source of simulation grading limits

### 2026-12-27

- **PR #90**: rx: qualify the line after the synchronizers; re-derive the skew range (#58)
- **Issue #58** (closed): RX tolerates about 9 ns receiver-output skew at clock and jitter extremes, below the estimated range

### 2026-12-26

- **PR #88**: sim: remove the unused relative-spread checks and per-axis sensitivity (#66)
- **PR #86**: sim: compare RX-SE analysis commands from the verified decks (#83)
- **PR #85**: fix(sim): export metrics.csv from the frozen testbench, not a reloaded manifest
- **PR #84**: sim: qualify the revised rx-se wake fixture on the fleet (#73)
- **PR #81**: fix: resolve RX-SE wake transitions at the binding corner
- **PR #82**: sim: share the recorded deck and include validation across the TX and RX-SE parameter checks (#75)
- **PR #79**: refactor(sim): share the rpu-attach fixture with rpu-mismatch
- **PR #78**: test: validate trim bit values in the ATTACH and calibration fixtures
- **PR #76**: sim: rx-se power-up transient at 0.05 ns; grid, opposing rails and nominal population recorded (#73)
- **PR #74**: sim: record the rx-se grid, opposing rails, nominal population and negative control (#51)
- **PR #61**: rpu: mismatch population flow with calibration per seed (runs pending)
- **PR #70**: sim: remove the never-called mark_incomplete and two unused imports
- **Issue #66** (closed): Simplify: remove the unused relative-spread checks and per-axis sensitivity from sim/harness
- **Issue #51** (closed): Record the single-ended receiver's 45-point grid, supply extremes and mismatch populations
- **Issue #83** (closed): Compare RX-SE analysis commands from the verified decks
- **Issue #80** (closed): Use the captured testbench when exporting simulation metrics
- **Issue #73** (closed): RX-SE: wake-transient timestep collapses stop 6 of 400 binding-corner mismatch seeds
- **Issue #75** (closed): Share recorded deck and include validation across TX and RX-SE parameter checks
- **Issue #77** (closed): Share the live ATTACH SPICE fixture with pull-up mismatch campaigns
- **Issue #71** (closed): Check the ATTACH trim decoder directly in the SPICE fixtures
- **Issue #72** (closed): Route the RX-SE campaign to a Builder with batch submission access
- **Issue #68** (closed): Simplify: remove the never-called mark_incomplete and two unused imports in sim/

### 2026-12-25

- **PR #69**: sim: derive the mismatch manifests from their source benches
- **PR #67**: rx: accept EOP J up to one bit time after SE0
- **Issue #63** (closed): Simplify: derive the rx-mismatch and tx-mismatch manifests from their source benches instead of copying them
- **Issue #56** (closed): RX misses EOP when rx_diff rises later than rx_dp after SE0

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
