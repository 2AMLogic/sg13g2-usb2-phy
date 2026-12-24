# flow

Synthesis and place-and-route recipes (Yosys, OpenROAD), driven through klt.
The one exception is the standard-cell mapping check in `flow/synth/`, which
calls Yosys directly through a script this repository owns.

## Standard-cell mapping check

`flow/synth/` maps the 48 MHz UTMI digital partition,
[`rtl/sg13g2_usb_utmi_phy.v`](../rtl/README.md), onto `sg13g2_stdcell`. It
establishes one thing: the RTL maps completely to that library with the
48 MHz clock target applied. It is not a timing result. Setup, hold and
pulse-width closure at the library corners is a separate deliverable, and the
protocol behaviour of the RTL stays with the cocotb regression.

Replay from the repository root:

```
make -C flow/synth check
```

The RTL is read-only to the check. Its inputs are pinned by
`flow/synth/Makefile`:

| Input | Value |
|---|---|
| Sources | `rtl/common/usb_*.v` and `rtl/sg13g2_*.v`, the two globs of `verification/Makefile`, without the bench |
| Top | `sg13g2_usb_utmi_phy`, flattened to one module |
| Yosys | the `yosys` on `PATH`. The run below used `Yosys 0.67+post (git sha1 b8e7da6f40ae8f552c116bf6c359b07c6533e159)` |
| Liberty | `ihp-sg13g2/libs.ref/sg13g2_stdcell/lib/sg13g2_stdcell_typ_1p20V_25C.lib` from an IHP-Open-PDK 0.3.0 install: library `sg13g2_stdcell_typ_1p20V_25C`, the typ corner at 1.2 V and 25 °C, 84 cells |
| Clock target | 48 MHz, a 20.833 ns period, applied as `abc -D 20833`: Yosys' `abc -D` takes picoseconds, while the deck's `time_unit` is 1 ns |

`PDK_ROOT` names the PDK install. When it is unset, the Makefile takes the
first of `/usr/share/pdk`, `/usr/local/share/pdk` and `~/share/pdk` that holds
the deck, and `LIBERTY=<file>` overrides the deck itself.

### What fails the check

| Defect | Rejected by |
|---|---|
| A module the top instantiates that the file set does not define | `hierarchy -check -top` in `flow/synth/synth.ys` |
| An inferred latch | `check -assert -nolatches -latchonly` in the script, run as soon as the processes are converted, then the cell census in `check_synth.py` |
| An internal cell that no library cell replaced | `check -assert -nolatches -mapped` in the script, on the mapped design, then the census and the netlist in `check_synth.py` |
| A cell of any other library | `check_synth.py`: every cell must be defined in the pinned deck, whose name must carry the `sg13g2_stdcell` family |
| An unresolved design | `check_synth.py`: the census must hold the top alone, with no submodule, process or memory |

Two findings shaped that table. Yosys accepts an inferred latch unless `check`
is asked about it, and a latch is best refused before any optimization runs:
in the negative control below, the optimizer folds the latch into constants
that hold every flip-flop in reset, and the design maps to no cell at all.
The other is that `write_verilog` prints an internal latch or flip-flop cell
as an `always` block, not as an instance, so the netlist text cannot show the
very cells the check exists to reject. The census (`stat -json`) is therefore
the authority on what the design contains, and the netlist is scanned beside
it: every instance must be a cell of the pinned deck, and the per-type
instance counts must equal the census.

### Output

Everything lands under `flow/build/synth/`, which is not committed: the
rendered `synth.ys`, `yosys.log`, `netlist.v`, `stat.json` and `summary.json`.
The summary is written on every run, pass or fail, with a `status` and the
violations. It names the top, the clock target, the library with its corner
and SHA-256, the Yosys version, the SHA-256 of each source, and the cell
counts.

On 2026-12-20 the check passed on `main` at `41b48ba`: 713 cells of 26 types,
181 of them `sg13g2_dfrbpq_1` flip-flops and no latch. The deck's SHA-256 is
`7677a8918689f452e80405ad16a83e744709342574f2aedcc507c2758986b396` and the
netlist's is
`a0c06857419598b43698e2932e1a73b363cf6ada0991b33263e78b36bee0ed64`. Three
consecutive runs gave the same netlist, census, summary and rendered script.
Of the flip-flops, 177 are clocked by `clk_48m` directly. The four falling-edge
capture flip-flops of `usb_bit_sync` map to the same positive-edge cell, each
behind its own clock inverter, which the timing and place-and-route work
inherits.

On 2026-12-24 the check passed on `main` at `9c5072b` with the RTL as it
stands after #17 and #25 and one addition to `synth.ys`: 740 cells of 27
types, 182 of them `sg13g2_dfrbpq_1` flip-flops and no latch, netlist SHA-256
`41f23edade7b338818550e0516452f7f7d89af0ded585bf435568ad5624b1726`. The RTL
had changed since the record above (738 cells and 182 flip-flops before the
addition). The addition is the script's last three lines. A constant left as
a bare `1'h1` in the netlist cannot be routed: OpenROAD types its implicit
net as power and TritonRoute refuses it (`DRT-0305`, see the place-and-route
record below). `synth.ys` therefore ends with `setundef -zero` and
`hilomap`, the pair `klt synthesize` runs for this library, and the two `D`
inputs tied high are driven by `sg13g2_tiehi` cells. The netlist of that run
is committed at `flow/par/netlist/sg13g2_usb_utmi_phy.v`;
`make -C flow/par netlist-check` re-synthesizes and compares it byte for
byte. Before the addition the same RTL mapped to 738 cells and 182 flip-flops,
and `klt place-and-route` refused that netlist at the route stage:
`[ERROR DRT-0305] Net one_ of signal type POWER is not routable by
TritonRoute`. The self-test below passes on the amended script.

### Negative controls

```
make -C flow/synth selftest
```

runs the check on throwaway copies under `flow/build/synth/selftest/`, never
under `rtl/`, and requires each copy to be rejected for the defect injected
into it:

- **latch**: the top's reset synchronizer loses its clock edge and its else
  branch, so it holds level-sensitively. Rejected as `is a latch of type
  $adlatch`.
- **missing**: `common/usb_linestate.v` is removed from the copy. Rejected as
  `Module ... is not part of the design`.
- **unmapped**: in a copy of the passing run's netlist and census, one
  inverter is relabelled with Yosys' internal `$_NOT_`. Rejected as
  `unmapped cell: 1 x $_NOT_`.

A control passes only when the run fails and its output names the injected
defect. A run that fails for another reason proves nothing about the check,
and a run that passes is a hole in it; both fail the self-test.

## Structural power delivery (T1 item 11)

**Every `klt place-and-route` request in this directory carries a `power`
block, and every digital claim built on one is gated on three reads, not
one.** Without `request.power`, `klt place-and-route` still reaches
`target_stage: "route"` and reports `status: "ok"` having run no `tapcell`,
no `global_connect`, no `pdngen` and no filler placement — the routed DEF
has no `SPECIALNETS` section at all, and gate-level LVS still reports
`match`, because a signal-only compare has nothing to say about power. That
is the exact shape `sky130-fpga#41` and `sky130-usb2-phy#59` shipped with.

**`power.row_rail.emitted: true` in a response is not evidence of a PDN
either.** It is a `sky130_fd_sc_hd`-only routing-obstruction fallback
(klayout-tools issue #1442): a real, drawn row-rail shape that keeps the
router from treating a standard cell's own `VPWR`/`VGND` rail as open space
even when `request.power` was omitted entirely. It draws no strap grid, runs
no `tapcell`, and inserts no filler — `emitted: true` only means the
fallback fired, never that a PDN exists.

The three gates, and where each is read:

1. **`power.pdn: true`** in the P&R response, with the tapcell master named.
   For a library that verifiably ships no tap or endcap cells the master is
   `null` and the response says so itself: `power.tapless: true` and
   `power.placed.tapcells: 0`. `sg13g2_stdcell` is that library (IHP's own
   LibreLane configuration sets `FP_TAPCELL_DIST 0` and notes that there are
   no endcap or welltie cells), so for it gate 1 reads `power.pdn: true`,
   `power.tapless: true` and `tapcell_master: null`, together with
   `SPECIALNETS` for both supplies and placed fillers.
2. **`power_connectivity.status: "match"`** in a `klt lvs` response — which
   requires `reference.form: "gate-level-verilog"`, the only reference form
   for which `klt lvs` runs the power/ground half of the compare at all.
   Gate on **both** `status` and `power_connectivity.status`; the exit code
   reflects the signal verdict only.
3. **A `klt erc` supply read** declaring `power_net`/`ground_net` as
   `"kind": "supply"` over every strap layer, reporting one electrical
   island per supply and zero `missing_tie`.

The request that reaches gate 1 is `flow/par/request-par.json`. Its
`power` block is `{"preset": "sg13g2"}`, klt's shipped recipe for this
library: `Metal1` followpin rails of 0.44 µm, `TopMetal1` vertical and
`TopMetal2` horizontal straps of 2.2 µm on a 75.6 µm pitch, transcribed from
IHP-Open-PDK v0.3.0's `libs.tech/librelane/config.tcl`. No strap geometry
was written by hand, and none needs the scaffold generator's `pnr_power_*`
tables. The three gates are read by `flow/par/check_record.py` on the
committed reports; the record follows.

## Place-and-route record (issue #30)

Recorded 2026-12-24 on `main` at `9c5072b` plus this record. It is a record
of one run of one request, not a pass claim on spec row STA: the two
quantities the row asks for that no document specifies (the I/O delays and
the clock uncertainty) are assumptions stated below, and the row stays open
until they are ratified. Replay from the repository root:

```
make -C flow/par record      # route, three STA runs, extract, LVS, ERC: about 4 minutes
make -C flow/par check       # reads flow/par/reports against the gates above
make -C flow/par selftest    # the negative controls below
```

`KLT` names the klt command and may be several words; the run below used
`uvx --from git+https://github.com/2AMLogic/klayout-tools@77c037faabfc8144bceabcbbe2c200178ae776da klt`.
Every target first runs `layout/toolchain_pin.py`, which checks the
install's commit and command list against `layout/toolchain.json`, and
`check_record.py` also requires the pin in every report's own provenance.

### Inputs and tools

| Input | Value |
|---|---|
| Netlist | `flow/par/netlist/sg13g2_usb_utmi_phy.v`, SHA-256 `41f23edade7b338818550e0516452f7f7d89af0ded585bf435568ad5624b1726`: the output of `make -C flow/synth check` above, committed; `make -C flow/par netlist-check` re-synthesizes and compares it |
| Yosys | `Yosys 0.67+post (git sha1 b8e7da6f…)`, mapping deck `sg13g2_stdcell_typ_1p20V_25C`, SHA-256 `7677a891…6b396`; the ten RTL source hashes are in `flow/par/netlist/summary.json` |
| klt | `0.10.11.dev1148+g77c037faabfc`, the pin in `layout/toolchain.json` |
| OpenROAD | `26Q3-1510-g6cb3f2b704` |
| KLayout | `0.30.14` |
| PDK | IHP-Open-PDK 0.3.0, variant `ihp-sg13g2`, install SHA-256 `b3943b5757f106b62bf54d3477f76e4ea6deed9ff3e9772dab598e03b9f4b863` |
| Liberty, slow 1.08 V / 125 °C | `sg13g2_stdcell__slow_1p08V_125C`, SHA-256 `1ac6a030…588c3` |
| Liberty, typ 1.20 V / 25 °C | `sg13g2_stdcell__typ_1p20V_25C`, SHA-256 `7677a891…6b396` |
| Liberty, fast 1.32 V / −40 °C | `sg13g2_stdcell__fast_1p32V_m40C`, SHA-256 `f191a313…9ae701` |

The reports carry every hash in full: `reports/par.json` names the netlist
(`provenance.input.content_hash`) and the repair deck, each `corners[]` entry
of `reports/sta.json` its own deck, and `reports/lvs.json` the as-built
netlist it compared (`environment.reference_sha256`).

### Route

`request-par.json` reads the committed netlist with `seed: 1`, a 40 %
utilization floorplan on `CoreSite` with a 4 µm core margin, pins on
`Metal2`/`Metal3`, `{"power": {"preset": "sg13g2"}}`, and repair aimed at the
slow corner with `hold_margin_ns: 0.4`. `post_route_spef: true` extracts the
parasitics of the routed block. The response: `status: "ok"`,
`stage_reached: "route"`, `route_drc_violation_count: 0` (the router's own
count went 295, 140, 89, 0 over its repair iterations),
`congestion.completeness.unrouted_net_count: 0` with no partially routed
net,
`antenna_violation_count: 0`, `timing_status: "constrained"`,
`timing_coverage.unclocked_registers: 0`, `warnings: []`, and zero
max-transition or max-capacitance violations at all three corners.

| | |
|---|---|
| Die | 198.23 × 198.23 µm = 39 295 µm²; core 35 117.7 µm² |
| Instances | 849 standard cells as built and 5 103 fillers. Against the netlist's 740 the as-built census adds 40 `sg13g2_buf_1` and 11 `sg13g2_inv_1` from repair, 9 `sg13g2_dlygate4sd3_1` hold buffers and 49 `sg13g2_buf_16` clock buffers |
| Standard-cell area | 17 195 µm², 48.96 % of the core |
| Routing | 853 signal nets and 2 special nets, 24 608 µm of wire, 5 901 vias |
| Clock | one root, `clk_48m`, 182 sinks; maximum network latency 0.480 ns (slow), 0.311 ns (typ), 0.213 ns (fast) |

The four falling-edge registers keep their clock inverters: CTS treated the
inverters' inputs as sinks ("Net `_0036_` has 1 sinks. Skipping…", and the
same for three more), so the tree is balanced to the inverter of each, and
the inverter delay is the whole difference between the rising and falling
capture latencies. The die is 0.039 mm² of the specification's 0.080 mm²
bounding box for the assembled macro; the analog front end has not been
laid out, so that is a fact for the area work, not a result for row AREA.

Artifacts, committed under `flow/par/route/`: the routed DEF (SHA-256
`1471dc07…c4a7e`), the merged GDS (`bc2f6764…050`), the as-built gate-level
netlist (`b5718282…630a`) and the extracted SPEF (`a106d698…25ce`). The
`.odb` checkpoints and OpenROAD logs of the run are not committed.

### The three power-grid gates

| Gate | Read | Result |
|---|---|---|
| 1. PDN | `reports/par.json` | `power.pdn: true`, `power.preset: "sg13g2"`, `power.tapless: true`, `tapcell_master: null`, `endcap_master: null`; `power.placed.status: "complete"` over 5 952 components with 0 tapcells, 0 endcaps, 5 103 fillers; `VDD` and `VSS` each carry 25 followpin segments, 390 stripe segments and 384 vias over `Metal1` to `TopMetal2` |
| 2. LVS | `reports/lvs.json` | `status: "match"` and `power_connectivity.status: "match"` against `reference.form: "gate-level-verilog"`, 5 952 instances, power pins `VDD`, `VSS`, 0 findings, 0 error-severity mismatches; 866 layout nets and 855 pins against 864 nets and 36 pins on the reference |
| 3. ERC | `reports/erc.json` | `erc_status: "clean"`; `VDD` and `VSS` each resolve to 1 electrical island; `erc.missing_tie` computed for both declared ties (`nwell_vdd`, `psub_vss`) with 0 findings; 0 findings of any kind |

No tap or endcap master is named in gate 1 because the library has none, and
the response says so itself rather than through a fabricated name. The
layout side of gate 2 is `klt extract --deck sg13g2 --abstract-cells
'sg13g2_*' --def-net-names` of the routed GDS (`reports/extract.json`, 31
cell types abstracted, 0 devices). The compare's five warning-severity
entries are the 2 filler types pruned as power-only and 3 top-level ports
(`LineState[0]`, `LineState[1]`, `suspended`) the netlist declares through
an `assign` alias.

Gate 3 runs on `erc-spec.json`, written by hand because klt's spec generator
covers only the Sky130 HD platform: IHP's layer numbers from
`libs.tech/klayout/tech/sg13g2.lyp`, both supplies declared `kind: supply`,
and two ties. `sg13g2_stdcell` draws no n+ implant (n+ is the default
doping), so an n-well tap is active inside `NWell` with no `pSD` over it,
and a substrate tap is active under `pSD`; both reach `Metal1` through
`Cont`. The library ships no tap cells and ties each well inside every
cell, which is what the two in-cell ties assert. `--findings-only` skips
the antenna half, which the route already reports; the exit code is
therefore 4 on a clean block.

### STA at the three corners

`request-sta.json` reads the routed DEF and the extracted SPEF with
propagated clocks, `pdk.corners` naming the three signoff decks, and:

- **Period 20.53137 ns**, `1 / 48.12 MHz − 0.25 ns` rounded down. The
  period variation is counted once, here.
- **Clock uncertainty 0.10 ns on setup and on hold.** *Assumption.* The
  specification gives no uncertainty; the IF-CLK tolerance is already in
  the period, and the spec counts it once. 0.10 ns stands in for
  clock-tree variation between launch and capture that single-corner STA
  does not model, about half of the tree's 0.21–0.48 ns insertion delay.
- **Input delay 2.0 ns and output delay 2.0 ns on every port.** *Assumption.*
  No I/O timing budget exists for this macro: IF-BYTE states no setup or
  hold numbers, and the analog seam is not a synchronous interface. A port
  is therefore taken to launch and capture against the rising edge, 2.0 ns
  being a plausible external register and route at this corner spread.
- **No path is excluded.** The requests carry no false path, no multicycle
  exception and no case analysis; `constraint_completeness` is `complete`
  at every corner (0 unconstrained endpoints, 0 unclocked registers).

| Corner | Setup WNS | Setup TNS | Hold WNS | Hold TNS | Violating endpoints (setup, hold) | Clock skew | Annotated design nets |
|---|---|---|---|---|---|---|---|
| slow 1.08 V / 125 °C | 7.812 ns | 0 | 0.316 ns | 0 | 0, 0 | 0.163 ns | 855 / 855 |
| typ 1.20 V / 25 °C | 7.947 ns | 0 | 0.156 ns | 0 | 0, 0 | 0.141 ns | 855 / 855 |
| fast 1.32 V / −40 °C | 8.030 ns | 0 | 0.070 ns | 0 | 0, 0 | 0.128 ns | 855 / 855 |

The worst setup path at every corner is `rx_dm -> _1284_/D`, the first
falling-edge sampler stage, and the worst hold path is `_1168_/Q ->
_1302_/D` (`rx_active` into `rx_active_prev`). `fmax_mhz` is 247.0, 302.5
and 344.6 MHz. `liberty_warnings.count` is 0, so no timing model was
discarded. `electrical_checks` reports 0 max-transition and 0
max-capacitance violations at every corner.

The route's own in-flow `spef_sta` pass read 743 of 855 design nets from the
SPEF and says so (`annotation_complete: false`); it is not used here. The
standalone runs annotate all 855, and `check_record.py` requires it.

**Sensitivity to the assumptions** (`request-sta-unc025.json`, read, not
gated): with 0.25 ns on both sides, setup keeps 7.662 / 7.797 / 7.880 ns
(slow / typ / fast) and hold reads 0.166 / 0.006 / **−0.080 ns**, 153
violating endpoints at the fast corner (total negative hold slack
−5.231 ns). That larger value double-covers the specification, and the hold
repair that would meet it was not available in two trial runs (scratch,
not part of this record): OpenROAD stops `repair_timing -hold` at a
hold-buffer budget (`RSZ-0060`, max buffer count reached, after 157 hold
buffers, about a fifth of the instances) for a 0.7 ns margin at the slow
corner, and for a 0.4 ns margin aimed at the fast corner. A ratified
uncertainty above 0.10 ns on hold therefore reopens hold at the fast
corner.

### Half-cycle paths at the 9.239 ns separation

Four registers capture on the falling edge through their own clock
inverter (`_1282_`, `_1283_`, `_1284_`, `_1285_`: the two-stage falling-edge
sampler of `usb_bit_sync`), so rising-to-falling and falling-to-rising paths
have `0.45 × 20.53137 ns = 9.239 ns` of edge separation at the duty-cycle
extremes, not half of 20.53137 ns. A full-period constraint does not cover
them.

`klt sta` has no clock waveform or duty-cycle field, so the extremes cannot
be declared (klayout-tools #11012). **Bounding method:**
`request-sta-halfcycle.json` is the signoff analysis at a period of
18.47823 ns, `2 × 0.45 × 20.53137` rounded down. Its 50 %-duty half cycle is
9.239115 ns, at or below the minimum separation at both extremes, and
because the tree's rise-to-fall latency difference does not depend on the
period, every opposite-edge path is checked at the separation the
specification asks for. It is a bound: full-cycle paths are also tightened
to 18.47823 ns, and each direction is read from this run.

| Corner | Rising-to-falling, worst setup | Falling-to-rising, worst setup | Opposite-edge hold |
|---|---|---|---|
| slow | 6.786 ns, `rx_dm -> _1284_/D` (data); 7.438 ns recovery, `_1304_/Q -> _1283_/RESET_B` | 7.572 ns, `_1283_/Q -> _1131_/D` | ≥ 9.705 ns either direction |
| typ | 6.920 ns, `rx_dm -> _1284_/D`; 8.033 ns recovery | 8.149 ns, `_1283_/Q -> _1131_/D` | ≥ 9.495 ns |
| fast | 7.003 ns, `rx_dm -> _1284_/D`; 8.417 ns recovery | 8.499 ns, `_1283_/Q -> _1131_/D` | ≥ 9.373 ns |

Global setup WNS in that run is 6.786 / 6.920 / 7.003 ns with 0 violating
endpoints; both directions exist and are reported for all four registers.
An input port launches against the rising edge, so the sampler's input
paths are rising-to-falling. Opposite-edge hold checks have about half a
period of margin by construction; the binding hold checks are the same-edge
ones in the table above. `check_record.py` derives the four falling-edge
registers from the netlist, requires both STA requests to name exactly them
and the audited registers below, and fails if a direction has no reported
path.

### Minimum pulse widths at 45 % and 55 % duty

The same bounding run covers the pulse widths. At a 50 % duty and
18.47823 ns the source's high and low pulses are both 9.239 ns, which is
what they are at the signoff period on the 45 % (high) and 55 % (low)
extremes; the sinks see those pulses plus the tree's rise-to-fall latency
difference, identically in both cases. `electrical_checks.min_pulse_width`
is `checked` against the Liberty limits with 0 violating pins at all three
corners in that run, and also in the signoff run. `worst_slack_ns` is not
reported when nothing violates, so the margin on this check is not in the
record; only its sign is.

### Synchronizer audit

Edges are the registers' own, traced from the routed netlist; slacks are
from the signoff run at the slow corner unless a half-cycle path is named,
which the bounding run times at 9.239 ns.

| Synchronizer | Registers and edges | Resolution time | Worst timed path |
|---|---|---|---|
| Reset (`rst_n`) | `_1303_` → `_1304_` (`rst_n_48m`), both rising | one period, 20.53137 ns | recovery of `rst_n` at `_1303_` 18.645 ns, removal 1.629 ns; `_1303_/Q -> _1304_/D` setup 19.395 ns |
| `attach_req` | `_1294_` → `_1295_` (`rpu_en`), rising | one period | `attach_req -> _1294_/D` 18.657 ns; `_1294_/Q -> _1295_/D` 19.398 ns |
| `rx_dm` single-ended | `_1296_` → `_1298_`, rising | one period | `rx_dm -> _1296_/D` 18.657 ns; `_1296_/Q -> _1298_/D` 19.373 ns |
| `rx_dm` line state | `_1279_` → `_1280_` → `_1281_`, rising | one period per stage | `rx_dm -> _1279_/D` 18.021 ns; stage to stage 19.374 and 17.613 ns |
| `rx_dm` sampler | `_1284_` (`dm_f1`) → `_1285_` (`dm_f2`), both falling | one period between stages | `rx_dm -> _1284_/D` **6.786 ns** at 9.239 ns; `_1284_/Q -> _1285_/D` 17.279 ns |
| Capture-index transfer | `_1283_`/`_1285_` (falling) into `_1131_`, `_1155_`, `_1293_` (rising); `edge_idx[4:0]` (`_1286_`–`_1290_`) rising | half a period, 9.239 ns | `_1283_/Q -> _1131_/D` **7.572 ns**, `_1285_/Q -> _1131_/D` 7.729 ns at 9.239 ns |

- **Aperture.** The sampler's aperture is its setup and hold window plus
  the spread of the port-to-`D` delay. The slowest port-to-`D` path is
  `rx_dm -> _1284_/D` at 0.625 ns (slow). Over the whole slew table of
  `sg13g2_dfrbpq_1` at the slow corner the setup constraint reaches 0.83 ns
  and the hold constraint 0.31 ns, so the aperture is bounded by 1.77 ns at
  the worst slews, against the 7.730 ns late margin the specification's
  budget leaves before receiver and sampling uncertainty. The
  specification asks for that uncertainty to be bounded in each direction
  on the integrated design; this records the digital half.
- **Resolution time.** Every two-stage synchronizer has a full period
  between its stages, and the sampler's two falling-edge stages a full
  period as well. No metastability characterization of this library is on
  record in this repository, so no MTBF is stated.
- **Reset release.** `rst_n_48m` is released on a rising edge and also
  resets the four falling-edge registers, so its recovery into them is a
  rising-to-falling path: 7.438 ns (`_1283_`) and 7.830 ns (`_1285_`) at
  9.239 ns. Every removal check is positive; the smallest is
  `rst_n_48m` into `_1151_` (`suspend_en`) at 0.444 ns (slow) and 0.118 ns
  (fast).

### Negative controls

`make -C flow/par selftest` injects each defect into a copy of the record's
own inputs and requires the gate it targets to fail for that defect's own
reason, and to pass on the committed record. The outcome is committed in
`flow/par/reports/selftest.json`.

- **Over-tight clock.** `request-sta-tight.json` is the signoff analysis
  at 2.0 ns on the committed DEF and SPEF. The STA gate fails at all
  three corners with negative setup slack: −2.048 ns over 234 violating
  endpoints (slow), −1.319 ns over 80 (typ), −1.236 ns over 55 (fast).
- **Power straps removed.** `request-par-nopower.json` is the route request
  without its `power` block. The route still finishes (`status: "ok"`,
  0 router violations) with 849 components and no fillers: gate 1 reads
  `power.pdn: false`, `power.placed.status: "absent"` and no `VDD` or `VSS`
  special net. The signal compare still says `status: "match"`, which is
  the trap this section opens with; `power_connectivity.status` is
  `"mismatch"` with two `power.inconsistent_pin_net` findings (`VDD` over
  145 distinct nets, `VSS` over 159), and `klt erc` reports
  `erc_status: "violations"` with `VDD` on 183 islands and `VSS` on 159.

### What this record does not cover

- `klt drc` of the merged GDS. The router's own DRC count is 0; the deck
  has not been run on this block.
- The analog front end, the seam to it and the assembled macro.
- The I/O delays and the clock uncertainty, which are the assumptions
  above and need an interface budget and an uncertainty number to replace
  them.
- Row STA itself, which the specification gates on recorded evidence for
  the row and on those two numbers.
