# DR-0006 — Centring of the PDK resistor mismatch draws

Status: RATIFIED

**Decision.** On every `*_mismatch` section, re-centre the local-mismatch counts of `rsil`, `rhigh` and `rppd` in the campaign's decks (drawn value minus 1) instead of running the PDK subcircuits as shipped. This record changes no specification row or bound and does not touch the installed PDK. It decides how the campaigns meet the "Mismatch" paragraph of [the target specification](../target-spec.md) ([issue #60](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/60)).

**Ratification.** This process record requires an independent EE review of the carrying pull request's head, followed by operator ratification and a green `2am/ratification` check on that head. The decision takes effect when that pull request merges. [Repository ratification procedure](../../CLAUDE.md)

## Model behaviour

In `resistors_mod_mismatch.lib` of IHP-Open-PDK 0.3.0 (`ihp-sg13g2`), each of the three resistor subcircuits `rsil`, `rhigh` and `rppd` sets `sw_mman=1` and, for each of `nsmm_rsh`, `nsmm_w` and `nsmm_l`:

```
nsmm_x = gauss(1, 1, (mm_ok != 1 ? 0 : 1))
```

The `r3_cmc` model reads these as counts of standard deviations (its own default is 0). So on a `res_*_mismatch` section:

| Setting | Counts in effect | Consequence |
|---|---|---|
| `mm_ok=0` | exactly 1 | not the resistor of the plain `res_*` section |
| `mm_ok=1` | normal, mean 1, standard deviation 1 | the population sits one standard deviation high in rsh, w and l |

The plain sections (`resistors_mod.lib`) also write `nsmm_*=1`, but with `sw_mman=0`, where the model ignores them. PVT grids are unaffected.

In ngspice, `gauss` takes a relative variation, so `gauss(0, 1, 1)` would not be a fix: it returns 0 at every draw.

## Choice: re-centre

| Option | Assessment |
|---|---|
| **Re-centre in the deck** (chosen) | The specification requires the parameter check, with mismatch disabled, to match the PVT binding point, and the corner's own process parameters in the population. Subtracting 1 from each drawn count gives exactly the plain resistor when disabled and the same standard normal deviates, centred on the corner, when enabled. |
| Keep as shipped and state the shift | The shift is small (+0.15 % to +0.62 % on the geometries first measured) but depends on geometry, moves ratios and bias currents, and sits inside the parameter checks' tolerances, so no check would notice it. It also leaves every population off the corner it names. |
| Vendor a corrected copy of the model library | A second copy of PDK model text to keep in step with the pinned release. |

## How it applies

- **Mechanism.** `sim/sg13g2/deck.py` (`compose_deck`) finds every resistor instance in the design and testbench netlists and writes one `alter` per count, after `setseed` / `reset`, on any deck with a `*_mismatch` section. There is no per-bench switch. A new `reset` in a bench's analysis block would redraw and undo it.
- **Parameter check.** Run with the re-centred decks. The parameter-check scripts ignore exactly these `alter` lines when they compare a mismatch deck with a plain one.
- **Future populations.** All are re-centred, and each record states it ("Resistor centring"). Work in progress on the pull-up population ([issue #52](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/52)) that pins `nsmm_*` to 0 for its parameter check stays consistent; its populations become re-centred when it takes this change, and it should not describe them as run as shipped.
- **Evidence for the mechanism.** `sim/res-centring/` (`python3 -m sg13g2.resistor_probe`): one deck on `res_typ_mismatch` with every resistor geometry the designs use, plus one `rsil` (no design instantiates it). The plain model is the same subcircuit with `sw_mman` altered to 0 (the run checks that the two PDK libraries differ in nothing else), and the uncentred resistor is the control that must differ. The counts do not depend on the resistor section; `res_bcs` and `res_wcs` were not probed. The record covering the current designs is `20261228-175232-bb128c4` (15 geometries); `20261225-161720-b299b90` covers the earlier TX netlist.

## Existing records

Records are not edited or deleted. "Needs re-run" means the record remains a true account of what it ran, on resistors one standard deviation high; it must not be cited as a population or check on the named corner until a new record replaces it.

| Records | Verdict under this decision |
|---|---|
| `tx-param-check` 20261220-034926, -034932, -034939 | already superseded by the -0551xx records |
| `tx-param-check` 20261220-055104, -055109, -055115 | replaced by new records in this pull request |
| `tx-param-check` 20261228-093433 (mismatch disabled, TX netlist `436e59d3`, on `main`) | **needs re-run**: ran as shipped before this decision; the records replacing -0551xx are on the earlier TX netlist `20927fb6` |
| `tx-mismatch` 20261220-040517 (nominal, 400 seeds) and its reconciliation | **needs re-run** |
| `tx-mismatch` 20261220-035148, -045328 (negative controls, `rser_scale` 1.6) | stand: they show the gate fails on a 1.6× termination, which a shift below 1 % does not decide |
| `rx-mismatch` 20261224-142715 (parameter check) | replaced by a new record in this pull request |
| `rx-mismatch` 20261224-142716 (binding, 400 seeds), -171643 (nominal, 400 seeds) | **need re-run** |
| `rx-mismatch` 20261224-174235 | already superseded by -180727 |
| `rx-mismatch` 20261224-180727 (negative control, 220 mV offset) | stands: the offset decides it |
| `rx-se` mismatch-section records (20261224-160035 … -162219) | stand unaffected: `usb2_fs_rx_se` contains no resistor |
| `rpu-*` | no record ran on a mismatch section |
| All plain-section records | unaffected |

## Out of scope

Reporting the model to IHP-Open-PDK is an operator decision and has not been done. The MOS mismatch models were not examined.
