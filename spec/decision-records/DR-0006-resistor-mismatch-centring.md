# DR-0006 — Centring of the PDK resistor mismatch draws

Status: RATIFIED

**Decision.** On every `*_mismatch` section, re-centre the local-mismatch counts of `rsil`, `rhigh` and `rppd` in the campaign's decks (drawn value minus 1) instead of running the PDK subcircuits as shipped. This record changes no specification row or bound and does not touch the installed PDK. It decides how the campaigns meet the "Mismatch" paragraph of [the target specification](../target-spec.md) ([issue #60](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/60)). **Scope:** this applies to the model text of IHP-Open-PDK 0.3.0 quoted below, the release `sim/toolchain.json` pins, and to no other release (see [Retirement](#retirement)).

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
| Keep as shipped and state the shift | With mismatch disabled, the shipped resistance exceeded the plain value by +0.021 % to +1.176 % in the [first probe](../../sim/res-centring/records/20261225-161720-b299b90.md) and +0.021 % to +0.622 % in the [probe of the current designs](../../sim/res-centring/records/20261228-175232-bb128c4.md). The shift depends on geometry, moves ratios and bias currents, and leaves each population off its named corner even when the parameter check passes. |
| Vendor a corrected copy of the model library | A second copy of PDK model text to keep in step with the pinned release. |
| Move the pin to v0.4.0, which centres the draws upstream | Not taken here. That release also changes PSP, the resistor widths and the set of model libraries, so checked values move and records on v0.3.0 would need review. [The organisation's PDK reference](https://github.com/2AMLogic/pdks/blob/main/pdks/ihp-sg13g2/README.md#pin-held-at-v030) evaluated it on 2026-12-19 and held v0.3.0: adoption is a separate decision, and it brings two HV leakage values closer to their limits. |

The [sg13g2-ldo bench](https://github.com/2AMLogic/sg13g2-ldo/blob/8a515b273cffbf7a80ae0b213470f32ae82200eb/sim/ldo-cmos5l-monte-carlo/README.md) and [sg13g2-aib probe](https://github.com/2AMLogic/sg13g2-aib/blob/fda4ee67a001a54a5a88813e6728bdc69ab3a20c/sim/mc/probe_rppd_mismatch.cir) document the mean-one draws and use them as shipped. The common shift cancels in the LDO's equal-geometry divider ratio. Here TX-Z limits the absolute impedance of each line, including its series resistor, so the shift contributes directly to the measurement.

## How it applies

- **Mechanism.** `sim/sg13g2/deck.py` (`compose_deck`) finds every resistor instance in the design and testbench netlists and writes one `alter` per count, after `setseed` / `reset`, on decks using the resistor mismatch sections. The generator rejects conditional netlists and bench commands that reseed or reset. With `mm_en` 0 and no `res_nominal_point`, `sim/sg13g2/rpu_population.py` adds a prelude that intentionally restores every `nsmm_*` to the as-shipped 1. `check-as-shipped` in `sim/rpu-mismatch/campaign.check.json` uses it, and its records identify it under "Resistor centring". [Pull-up mismatch README](../../sim/rpu-mismatch/README.md)
- **Parameter check.** The replay verifies that the initial draw setup carries the exact corrections for the recorded netlists before the bench commands and that no later reset redraws the counts. It then compares the setup and metrics with the plain deck. For a centred comparison it checks the execution report of each contributing unit, including a plain PVT reference reused from a grid. For TX it checks the unit's stdout SHA-256 before reading the reference resistance. Use `--uncentred` to replay historical records with the shipped offsets. The oldest of those records have only an archived log, which the replay identifies as lacking a stdout digest.
- **RX population replay.** Each successful CSV row must name a distinct enabled seed at the disabled unit's PVT point. The replay checks its deck against both the worker report and the disabled deck with that seed and mismatch enabled. New CSV rows also carry the deck digest. [RX mismatch replay](../../sim/rx-mismatch/README.md#parameter-check)
- **Future populations.** All are re-centred, and each record states it ("Resistor centring"). Work in progress on the pull-up population ([issue #52](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/52)) that pins `nsmm_*` to 0 for its parameter check stays consistent; its populations become re-centred when it takes this change, and it should not describe them as run as shipped.
- **Evidence for the mechanism.** `sim/res-centring/` (`python3 -m sg13g2.resistor_probe`): one deck on `res_typ_mismatch` with every resistor geometry the designs use, plus one `rsil` (no design instantiates it). The plain model is the same subcircuit with `sw_mman` altered to 0 (the run checks that the two PDK libraries differ in nothing else), and the uncentred resistor is the control that must differ. The counts do not depend on the resistor section; `res_bcs` and `res_wcs` were not probed. The record covering the current designs is `20261228-175232-bb128c4` (15 geometries); `20261225-161720-b299b90` covers the earlier TX netlist.

## Retirement

Release v0.4.0 (tag `v.0.4.0`) already draws `nsmm_* = agauss(0, 1, ...)` in `resistors_mod.lib` and drops `resistors_mod_mismatch.lib`. Subtracting 1 there would put every count one standard deviation **low**. The campaign deck generator and the probe require the resolved IHP-Open-PDK release to be 0.3.0, even when the campaign permits toolchain drift.

For a batch run that applies this correction, the campaign and probe also verify the release stamp of the executed PDK in the `klt sim` report for every worker job, including each shard of a split run. Shard indices and job IDs must be unique. The unit lists must cover each requested and returned unit exactly once. The stamp must identify the expected variant and the 0.3.0 store release. A missing, mismatched or image-only stamp stops the run before grading or writing an evidence record. The report retains the observed stamps. They establish the worker's PDK release through its store marker. [klt worker PDK provenance](https://github.com/2AMLogic/klayout-tools/blob/main/docs/cli/sim.md#requiring-a-pdk-revision-match)

A change to the pin in `sim/toolchain.json` needs to remove the re-centring and its pull-up control with the upgrade, or justify the correction using the new model text under a new decision record.

## Existing records

Records are not edited or deleted. "Needs re-run" means the record remains a true account of what it ran, on resistors one standard deviation high; it must not be cited as a population or check on the named corner until a new record replaces it.

| Records | Verdict under this decision |
|---|---|
| `tx-param-check` 20261220-034926, -034932, -034939 | already superseded by the -0551xx records |
| `tx-param-check` 20261220-055104, -055109, -055115 | **needs re-run**: the 20261225-142722, -142729 and -142736 records (PVT reference `tx-line-drive` 20261225-142753) supersede them on TX netlist `20927fb6` only (4 DUT resistors), not on the current `86a9716a` (10); [issue #99](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/99) |
| `tx-param-check` 20261228-093433 (mismatch disabled, TX netlist `436e59d3`, on `main`) | **needs re-run**: ran as shipped before this decision; the records superseding -0551xx are on the earlier TX netlist `20927fb6`; [issue #99](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/99) |
| `tx-mismatch` 20261220-040517 (nominal, 400 seeds) and its reconciliation | **needs re-run** under [issue #64](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/64) |
| `tx-mismatch` 20261220-035148, -045328 (negative controls, `rser_scale` 1.6) | stand as negative controls. With the 1.6× termination, all four impedances exceeded the 44 Ω limit in runs [20261220-035148](../../sim/tx-mismatch/records/20261220-035148-1c2a9a2.md) and [-045328](../../sim/tx-mismatch/records/20261220-045328-6df87bb.md) (minimum 45.5039 Ω). The [first probe](../../sim/res-centring/records/20261225-161720-b299b90.md) measured +1.176 % on the 0.93 µm × 14 µm `rhigh` bias geometry (`XRBP`, `XRBN` on TX `588f3f32`). Both controls deliberately lengthened the separate series resistors by 60 % |
| `rx-mismatch` 20261224-142715 (parameter check) | replaced by a new record in this pull request |
| `rx-mismatch` 20261224-142716 (binding, 400 seeds), -171643 (nominal, 400 seeds) | **need re-run** under [issue #64](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/64) |
| `rx-mismatch` 20261224-174235 | already superseded by -180727 |
| `rx-mismatch` 20261224-180727 (negative control, 220 mV offset) | stands: the offset decides it |
| All `rx-se` mismatch-section records | stand unaffected: `usb2_fs_rx_se` contains no resistor |
| `rpu-*` | no record ran on a mismatch section |
| All plain-section records | unaffected |

## Out of scope

Changing the PDK pin is a separate decision. Upstream has fixed the centring in v0.4.0, so there is no defect left to report there. The MOS mismatch models were not examined.
