# Roadmap

This project is a USB 2.0 Full-Speed (12 Mb/s) transceiver and UTMI-style digital PHY on the open IHP SG13G2 PDK: it connects a 3.3 V `D+`/`D-` cable pair to a 1.2 V on-chip USB controller through an 8-bit byte interface clocked by one external 48 MHz reference. It is driving toward one mixed-signal macro, an `sg13_hv` analog front end plus a digital partition in `sg13g2_stdcell`, in which every row of [`spec/target-spec.md`](spec/target-spec.md) is closed by recorded evidence taken on the actual design, inside a bounding box of at most 0.080 mm². It is also a canary for the open-source flow: tool friction met on the way is filed against klayout-tools, and no claim stands without a testbench ([`CLAUDE.md`](CLAUDE.md)).

Status as of 2026-12-21, `main` @ `690ddce`. This file orders the work. It is not evidence: the contract is [`spec/target-spec.md`](spec/target-spec.md) and the decision records beside it, and the results of record are the append-only records under [`sim/`](sim/README.md), [`verification/`](verification/README.md) and [`flow/`](flow/README.md). `WORK_PLAN.md` is a generated snapshot of the tracker, not direction.

## Where it stands

The [README](README.md) status block reads `Design stage: schematic-sim` and `Area (measured, post-layout): not yet measured`. Nothing has been laid out, extracted, taped out or measured.

**Specification.** The target specification and [DR-0001](spec/decision-records/DR-0001-target-spec.md) merged through #1. They fix the analog/digital partition, the pin contract, the electrical, protocol, power and area rows, and the qualification method (a 45-point PVT grid and 400-seed mismatch populations per analog leaf). Both files still carry `Status: proposed`; see the first open question.

**Digital partition, evidenced in simulation and mapping only.**

- The shared USB RTL is pinned in [`reuse.lock.json`](reuse.lock.json) and integrated as the 48 MHz top `rtl/sg13g2_usb_utmi_phy.v` (#7). The local divergences are recorded in DR-0002, DR-0003 and DR-0005 ([`spec/`](spec/README.md)).
- The cocotb regressions pass 18/18 packet tests, 6/6 clock tests and 216/216 clock-offset cases, and the Icarus smoke bench passes 8,167 checks (#8, #21, #22; [recorded runs](verification/README.md#recorded-runs)).
- The partition maps completely onto `sg13g2_stdcell`: 713 cells of 26 types, 181 flip-flops, no latch (#9). [`flow/README.md`](flow/README.md) is explicit that this is not a timing result.

**Analog front end, transmitter, receivers and pull-up, at schematic level.** [`design/usb2_fs_tx.spice`](design/usb2_fs_tx.spice), [`design/usb2_fs_rx_se.spice`](design/usb2_fs_rx_se.spice), [`design/usb2_fs_rx.spice`](design/usb2_fs_rx.spice) and [`design/usb2_fs_rpu.spice`](design/usb2_fs_rpu.spice) are the committed circuits. On `main` ([recorded results](design/README.md#recorded-results)):

- The nominal TT / 25 °C / 3.3 V run passes TX-DC, TX-Z and TX-EDGE.
- On `436e59d3`, the 45-point line-drive grid (record `122405-d153ac8`) passes TX-DC, TX-Z and TX-EDGE at all 45 points, and so do the opposing-rail and resistor-corner grids ([records](sim/tx-line-drive/README.md#grid-records-on-the-revised-slew-bias-436e59d3)). The first attempt on this DUT stopped at TT / 125 °C / 3.0 V with no transient operating point; a ramp-bias `.nodeset` in the bench fixed it and the error record is kept.
- TX-OFF passes on the revised high side: the released-pad incremental impedance is 883 kΩ at its least over the 45-point grid, the opposing rail extremes and the resistor corners (least 755 kΩ) against 300 kΩ, with at most 65.9 nA into a powered 3.6 V pad and no back-power into `VDD33` once the rails are up ([TX-OFF records](sim/tx-off/README.md#grid-records-on-the-revised-slew-bias-436e59d3)). After the pad stress is removed the pad-domain rail returns to `VDD33` slowly (0.03–0.31 V above it 2 µs later, at most 40 nA per pad); the bench records it.
- The first nominal mismatch population completed 399 of 400 seeds, 371 passing; the corrected-fixture population is pending.
- [`design/usb2_fs_rpu.spice`](design/usb2_fs_rpu.spice) is the switched D+ pull-up (#32): a trimmed `rppd` network behind an `sg13_hv` PMOS switch, calibrated once per die at 25 °C. With the code held it passes the envelope on 15 of 15 dies over the 45-point grid at each resistor section and at both opposing rail extremes, and fails the mid-code negative control; the evidence and what is still open are in [`design/README.md`](design/README.md). Its mismatch populations are not run (#52: the flow is in [`sim/rpu-mismatch`](sim/rpu-mismatch/README.md), the runs wait for fleet capacity), so row ATTACH stays unmet.
- The single-ended receivers pass RX-SE on the revised wake fixture, recorded on the fleet from `73ac5cf`: at all 45 grid points, with trip voltages of 1.15–1.79 V and at least 0.21 V of clearance to the 0.8 V / 2.0 V window ([grid record](sim/rx-se/records/20261226-135218-73ac5cf.md)), at all 30 opposing-rail points with no smaller clearance ([opposing-rail record](sim/rx-se/records/20261226-135432-73ac5cf.md)), and at TT / 25 °C / 3.3 V ([nominal record](sim/rx-se/records/20261226-130217-917ce04.md)).
- The receiver stress bench fails at `VDD33` 3.3 V and 3.0 V: a 3.6 V pad puts V_GS = V_GD = 3.60 V on the input NMOS and V_GD = 3.60 V on the input PMOS, above the HV model's 3.3 V, so row SUP stays open on this evidence too ([3.3 V record](sim/rx-se-stress/records/20261224-161243-279df8d.md), [3.0 V record](sim/rx-se-stress/records/20261224-161244-279df8d.md)).
- On the revised RX-SE fixture all 400 nominal mismatch seeds pass and the eight-seed negative control fails as required. The grid selects SF / 125 °C / 3.6 V for the parameter check and two draws, and the binding population there completes 400 of 400 inside every limit; on the earlier fixture it completed 394/400 because six seeds stopped in the wake transient (#73). [Nominal population](sim/rx-se/records/20261226-135434-73ac5cf.md), [binding population](sim/rx-se/records/20261226-141342-73ac5cf.md), [parameter check](sim/rx-se/records/20261226-143402-73ac5cf.parameter-check.txt), [negative control](sim/rx-se/records/20261226-145118-73ac5cf.md) and [wake replays](sim/rx-se/README.md#timestep-collapses-73).
- The differential receiver (#5) passes RX-DIFF, suspend and current at its nominal point, at all 45 grid points, at both opposing rail extremes, and at 400 of 400 seeds in each mismatch population; its negative control fails the gate on the RX-DIFF limits. The pad-coupled terminal stress reaches 3.60 V at the 3.6 V rail, so the grid record and the (3.6 V, 1.08) V record read FAIL on `st_pad_max_v`, and row SUP stays open on this evidence too ([records](sim/rx-diff/README.md#records), [populations](sim/rx-mismatch/README.md#records)).

**Not started.** The receiver and pull-up xschem sheets (the transmitter's are drawn, and `design/netlist.py --check` holds them to `usb2_fs_tx.spice`), routed timing, place-and-route, any layout, DRC/LVS and extraction. [`layout/toolchain.json`](layout/toolchain.json) is still a bootstrap starter with a placeholder klt pin.

## Now

- **#4, the Full-Speed transmitter and its line drive.** On `436e59d3` the six TX grids pass at every point: TX-DC, TX-Z and TX-EDGE at the 45 points, the opposing rail extremes and the PDK resistor corners; TX-OFF at the same three selections; recovery after the pad stress recorded. The 45-point bundle resolves the four mismatch bindings. Left on #4: the 400-seed populations, the parameter check and the enabled draws at those binding points (they wait on #60), and the TX-leaf terminal stresses that stay failing SUP items: the `en_h` gate overshoot (4.5 V) and the `mx` overshoot in sequencing, with the pad-facing 3.6 V stresses bounded only by the integrator's clamp path. The xschem sheets are drawn and `design/netlist.py --check` reproduces the committed netlist from them ([open items](design/README.md#open-items)).

## Next

- **#6, the single-ended Schmitt receivers** (RX-SE, SE0 detection, wake sensing in suspend). The revised wake fixture is qualified on the fleet (#73): the grid, the opposing rails, both 400-seed populations, the negative control and the binding-corner parameter check with two draws, all recorded from `73ac5cf`. The binding-corner evidence #51 asked for is on `main`. What remains is what no schematic-level record can close: the pad-coupled stress of row SUP, the xschem sheets and the extracted-view repetition once a layout exists. [RX-SE records](sim/rx-se/README.md#recorded-results) and [open items](design/README.md#open-items).
- **#5, the wide-common-mode differential receiver** (RX-DIFF). Designed and benched at the schematic level, with every record its acceptance criteria list on `main`: the nominal point, the 45-point grid, both 400-seed mismatch populations with their parameter check, the negative control and the two opposing-rail records ([`sim/rx-diff`](sim/rx-diff/README.md#records), [`sim/rx-mismatch`](sim/rx-mismatch/README.md#records)). Its bench names its own design through the per-manifest `dut` key and the LV-rail override it added to `sim/sg13g2/`. What remains is what no record above can close: the pad-coupled stress at the 3.6 V rail (row SUP), the xschem sheets, and the extracted-view repetition every analog leaf shares ([open items](design/README.md#open-items)).
- **The switched D+ pull-up** (ATTACH) was designed under #32 (closed); its mismatch populations are #52.
- **The remaining protocol qualification.** [Issue #31](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/31) added the digital regression: the DUT clock at its three rates and duty extremes crossed with the host rates and Table 7-9 jitter, the response turnaround, the gap between packets and bus reset during a transmission ([`verification/README.md`](verification/README.md#protocol-limits-bench)). Still open in [`rtl/README.md`](rtl/README.md#gaps-carried-to-the-analog-integration-and-synthesis-issues): the RX completion margin and turnaround with receiver delays, skew and IF-CLK period-jitter sequences and at the pads; the two numbers the specification does not give (release latency after `bus_reset`, the device's own inter-packet gap), proposed in #31; and the provisional `attach_req` port that the pin table does not list.

## Later

In the order the README's stage ladder implies (`schematic-sim`, `layout-DRC-LVS-clean`, `extracted-verified`, `silicon`). None of these has an issue yet.

- **Routed multi-corner STA** for row STA, including the half-cycle paths of the falling-edge capture schedule, at the three library corners named under "Digital timing" in the specification.
- **Digital place-and-route with a real power network.** [`flow/README.md`](flow/README.md) requires a `power` block on every request and three gates before any digital claim. No `request-par.json` exists, and the tap and endcap masters and strap layers for this PDK are still to be established.
- **The seam check** between the analog receivers and the digital partition, with skewed receiver outputs, plus the suspend, resume and attach sequences at the boundary (IF-RX, IF-CTRL).
- **Analog and top-level layout**, DRC and LVS through klayout-tools, then the extracted-view repetition of every affected measurement. This starts with choosing the klt pin in `layout/toolchain.json`.
- **AREA and AREA-EFF** on the DRC-clean, LVS-matched top layout, which is also what fills in the README's measured area.
- **PWR-ACT and PWR-SUSP** on the assembled design across the full grid.
- **Silicon characterization.** [`measurements/`](measurements/README.md) is empty until tape-out.

## Blocked and waiting

- **#4's mismatch populations** wait on #60 (PDK resistor mismatch draws one sigma off centre; the fix is the unmerged, conflicting PR #65). Populations recorded as final evidence need that fix on the tree; the other #4 items do not wait on it.
- **#3**, the analog front-end tracker, stays open until its sub-issues' combined evidence is checked against the specification.
- **Rows SUP and IF-PAD** are excluded by row ID from any ratification until assembled connector-path stress and recovery evidence exists (DR-0001). That path includes the integrator's pad ring, which this repository does not own.
- **Ratification of any row** waits on recorded evidence for that row, distinct EE and market reviews of the ratifying PR head, and the operator ([`CLAUDE.md`](CLAUDE.md)).

## Not planned

Each line is something the repository already rules out.

- USB 2.0 High-Speed (480 Mb/s) signaling and a 480 MHz CDR. Full-Speed is the only transmit mode; Low-Speed appears only as the LS-TOL tolerance check ([README](README.md), [`spec/target-spec.md`](spec/target-spec.md)).
- A USB device MAC, endpoint SIE or descriptor RAM. The controller owns PIDs, CRC, endpoints, descriptors and requests.
- A 48 MHz clock generator. The integrator supplies the reference; the README names `sg13g2-pll` as its source.
- The chip-wide pad ring, its clamps and their rail returns, which belong to the integrator.
- A third from-scratch NRZI, bit-stuffing or 4x CDR implementation. The digital RTL is pinned from the sibling PHYs through `reuse.lock.json`, and a divergence needs a decision record ([`CLAUDE.md`](CLAUDE.md)).
- Relaxing a specification row to make a result pass, or narrowing the 3.0–3.6 V `VDD33` window to meet device stress limits.

## Open direction questions

1. Is the target specification ratified? The README says "Specification ratified through issue #1", while `spec/target-spec.md` and DR-0001 both read `Status: proposed` and DR-0001 says every row stays proposed until its evidence is recorded. Which is the status of record, and which file should change?
2. Which issue owns the switched D+ pull-up (row ATTACH, trim or regulated source)? Resolved by #32 (a sub-issue of #3); its mismatch populations are #52.
3. No issue covers the digital back end (routed multi-corner STA, place-and-route with a power network) or the remaining protocol regression (jitter, duty cycle, response turnaround, TX during bus reset). Should that work be opened now, in parallel with the analog leaves, or held until they reach schematic-level evidence?
4. How far along the README's stage ladder should planning reach? The ladder ends at `silicon` and `measurements/` waits for a tape-out, but the repository names no shuttle, integration target or integrator. Is the working endpoint `extracted-verified`, or a tape-out?
