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

1. **`power.pdn: true`** in the P&R response, with a named tapcell master.
2. **`power_connectivity.status: "match"`** in a `klt lvs` response — which
   requires `reference.form: "gate-level-verilog"`, the only reference form
   for which `klt lvs` runs the power/ground half of the compare at all.
   Gate on **both** `status` and `power_connectivity.status`; the exit code
   reflects the signal verdict only.
3. **A `klt erc` supply read** declaring `power_net`/`ground_net` as
   `"kind": "supply"` over every strap layer, reporting one electrical
   island per supply and zero `missing_tie`.

No `request-par.json` is scaffolded here, so gate 1 above stays out of
reach until one is: the scaffold generator (`everyblock/scaffold.sh`) has
no PDN strap geometry for this PDK — no verified tap and endcap masters or
strap layers to put in a `power` block. That is a gap in the generator's
coverage, not a statement about this PDK's standard-cell library, which the
generator has not characterized. To enable gate 1, establish which tap and
endcap masters and strap layers this PDK's flow uses, and write the
`power` block from what you establish — or add that geometry to the
generator's `pnr_power_*` tables and regenerate.
