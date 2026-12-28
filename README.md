# sg13g2-usb2-phy

A USB 2.0 Full-Speed (12 Mb/s) transceiver and UTMI PHY on the [IHP SG13G2](https://github.com/IHP-GmbH/IHP-Open-PDK) open PDK,
designed by AI agents driving
[klayout-tools](https://github.com/2AMLogic/klayout-tools) and the open-source
flow — cocotb + Icarus and Yosys/OpenROAD on the digital side, xschem + ngspice
on the analog side.

It connects a 3.3 V USB `D+`/`D-` differential cable pair to a 1.2 V on-chip USB controller over a standard parallel UTMI-style byte interface at 12 Mb/s Full-Speed.

## Status

```
Area (measured, post-layout): not yet measured
Design stage: schematic-sim
```

<!-- The two fields above are correct as they stand for a repo where nothing is
     built yet, so there is nothing to fill in here — only to keep current. They
     are a fixed-location summary a chip-level integrator reads without parsing
     the prose below, so the keys, their spelling, and their order do not change.

     Area (measured, post-layout): the as-built area of a DRC-clean,
     LVS-matched layout, as a number with units (e.g. 1.059 mm²), taken from
     this repo's own committed measurement. Never a target, a plan, or an
     estimate — the ratified bound is the AREA row of the target-specification
     table below. Until a layout exists, the literal "not yet measured".

     Design stage: exactly one token, from this ladder, in order —
     spec | schematic-sim | layout-DRC-LVS-clean | extracted-verified | silicon
     — describing what this repo has produced and recorded evidence for, never
     what it is aiming at. One token; not a range, not a hedge, not prose. -->

**Specification ratified through issue #1; the Full-Speed transmitter, the
differential receiver and the single-ended receivers are at schematic-level
simulation** (`design/usb2_fs_tx.spice`, `design/usb2_fs_rx.spice`,
`design/usb2_fs_rx_se.spice`, records under
`sim/`). Nothing has been taped out, and nothing has been measured on
silicon.

**Not being built yet:**
- **USB 2.0 High-Speed (480 Mb/s) current-mode signaling and 480 MHz CDR.** Scope is USB 2.0 Full-Speed (12 Mb/s, with Low-Speed 1.5 Mb/s tolerance checks as specified in `spec/`).
- **USB device MAC / endpoint SIE / descriptor RAM** and **48 MHz PLL clock generator** (`sg13g2-pll` supplies the 48 MHz reference clock).

## Built agent-native

Every specification, decision record, testbench, and line of documentation in
this repo is produced by AI agents working from a ratified spec and an
append-only evidence trail — not human-authored work that agents merely
assisted with. Verification is the product: every claim traces to a recorded
result. Where the agents hit friction with the open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) — that friction gets
filed as a public issue against the tool itself, so the fix benefits everyone
using IHP SG13G2, not just this repo.

## Target specification (proposed — see issue #1 and `spec/`)

| Parameter | Target | Stretch |
|---|---|---|
| Supplies (`VDD` digital core / `VDD33` analog I/O) | `VDD`: 1.2 V ± 10%; `VDD33`: 3.3 V ± 10% (`3.0–3.6 V` USB transceiver window) across `-40 °C` to `125 °C` | — |
| Full-Speed TX output levels (`V_OH`, `V_OL`, `Z_DRV` with series termination) | `V_OH`: `2.8–3.6 V`, `V_OL`: `0.0–0.3 V`, `R_out`: `28–44 ohm` per line | — |
| Full-Speed TX rise/fall time & `D+`/`D-` crossover (`C_L = 50 pF`) | `t_R`, `t_F`: `4–20 ns` (10%–90%), rise/fall matching within `±10%`, crossover `1.3–2.0 V` | — |
| Differential & single-ended RX thresholds | Differential sensitivity `|V_D+ - V_D-| >= 200 mV` over `0.8–2.5 V` CM; `SE0` / `V_IH` / `V_IL` per USB 2.0 §7.1.4 | — |
| Digital CDR / NRZI / bit-stuffing (`48 MHz` `4x` oversampled) | Error-free packet RX/TX under `±2500 ppm` frequency offset and injected edge jitter | — |
| Active / suspend current (`3.3 V` + `1.2 V`) | Active TX/RX ≤ 6 mA (`VDD33`); USB suspend ≤ 50 µA (excluding external pull-up current) | Suspend ≤ 15 µA |
| Area (analog transceiver + digital UTMI partition) | ≤ 0.080 mm² | ≤ 0.045 mm² |

Issue #1 takes this target spec through review. A separate EE reviewer and a
separate market reviewer, neither the author of the PR or of the design, read centrally pinned
instructions and record their reviews against the PR's current head; the
operator then ratifies, and the `2am/ratification` status turns green. The
review instructions are not stored in this repo, and a new push to the PR
starts the reviews over.

## Repo layout

```
design/        schematics (xschem)
flow/          synthesis + place-and-route (Yosys, OpenROAD)
layout/        physical verification (DRC/LVS) + its tooling; artifact locations set by the adopted flow
measurements/  silicon characterization (empty until tape-out)
rtl/           Verilog sources
sim/           analog testbenches + PVT corner results
spec/          ratified spec + decision records
verification/  cocotb testbenches
```

## License

Apache License 2.0 — see [LICENSE](LICENSE).
