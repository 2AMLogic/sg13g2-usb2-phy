# sim

Analog testbenches and append-only ngspice evidence for the SG13G2 blocks
(line driver and single-ended receivers). The generic mechanics live in `harness/` (the sim-harness-core scaffold:
manifests, the PVT grid, deck composition, record minting); the SG13G2 layer
this repository owns lives in `sg13g2/` and is shared by every bench:

| Module | Role |
|---|---|
| `sg13g2/corners.py` | IHP-Open-PDK corner families (`cornerMOSlv.lib`, `cornerMOShv.lib`, `cornerRES.lib`), the corner-matched `*_mismatch` twins, the mandated rail pairs and the OSDI model list. |
| `sg13g2/deck.py` | Deck composition for `klt sim`: three per-family `.lib` lines, `pre_osdi` control lines and `$PDK_ROOT` spelling for the fleet's deck transport. Reuses the harness's reserved-name checks. A manifest names the design it simulates with a top-level `dut` key (absent means the transmitter); the DUT instance parameters and the negative-control parameter follow from that design. |
| `sg13g2/extract.py` | Hermetic waveform extraction (edges, crossover, pad sweeps). |
| `sg13g2/benches.py` | Per-experiment extractors and the point grader (`evaluate(checks, metrics)`), which grades a unit against the `checks` of the manifest a run captured. No limit is kept in Python: the Markdown record, `metrics.csv`, the binding selection and the ATTACH and seed gates all read the same captured `checks`. |
| `sg13g2/rx.py` | RX-DIFF sensitivity extraction (trip points to the 1 mV step, valid-level fractions), propagation delay and the suspend / stress summaries of the printed operating points. |
| `sg13g2/campaign.py` | `run` (one experiment's PVT grid, with an optional LV-rail override, `--lv-rail` or `--lv-rails`, for the opposing rail extremes) and `mismatch` (seeded populations) and `attach` (the ATTACH campaign: calibrate each die, hold its code, grade every point): composes the decks, ships them as one `klt sim` deck-list request, reads the units back and mints the harness record. |
| `sg13g2/rpu.py` | ATTACH verdict mechanics for the switched D+ pull-up: the branch-current envelope over a D+ sweep and the fixed-trim calibration. The campaign grades each die against its grid’s captured checks. Pure functions, unit-tested on synthetic sweeps (`tests/test_rpu.py`). |
| `sg13g2/pdk.py` | `Pdk` subclass that reads the install's `.fetched-version` marker. |
| `sg13g2/parameter_check.py` | The "Mismatch" parameter check: a mismatch-disabled unit must reproduce its PVT unit. TX form compares the line-drive metrics and the `rppd` reference divider; `--rx` compares the RX-DIFF metrics and requires two enabled seeds to differ. The single-ended receivers use `sg13g2/rx_parameter_check.py`. |
| `sg13g2/resistor_probe.py` | The recorded probe of the resistor mismatch centring (`res-centring/`, DR-0006). `deck.py` re-centres the PDK's resistor mismatch counts on every `*_mismatch` deck. |
| `tests/` | Synthetic-trace and synthetic-unit tests of the extractors, the gates, the harness check schema and limit evaluator, deck composition and the campaign (`python3 -m unittest discover -s tests`). |

## Configuration this slice owns

- `pdk.json` — `name` `sg13g2`, variant `ihp-sg13g2`; resolved through
  `SG13G2_PDK_PATH`, `PDK_ROOT`, `pdk.local.json` or `~/share/pdk` (see
  `harness/pdk.py`). `source sim/env.sh` exports `PDK_ROOT`/`PDK` the same
  way the sibling SG13G2 repos do. A local campaign passes the resolved
  installation to the simulator subprocess, including when only
  `SG13G2_PDK_PATH` is set.
- `toolchain.json` — pins PDK release `0.3.0` (the `.fetched-version` a
  fetched IHP-Open-PDK tree carries), ngspice ≥ 46 (the PSP103 / r3_cmc OSDI
  binaries target ABI v0.4) and Python ≥ 3.11. Checked on the submitting
  host before any deck is composed; a batch record names the fleet runner's
  engine in its Environment section.
- `harness/corners.py` — the one PDK-specific edit the scaffold asks for:
  `FAMILIES = ("moslv", "moshv", "res")`, the five MOS corners at
  `mos_tt`…`mos_sf` with `res_typ`, and the block's mandated axes.
- The block layer serves every analog leaf: `sg13g2/deck.py` maps an experiment slug to its DUT's instance parameters and `campaign.dut_path` to its design netlist (`tx-*` → `usb2_fs_tx.spice`, `rx-*` → `usb2_fs_rx.spice`, `rpu-*` → `usb2_fs_rpu.spice`), and `sg13g2/corners.py` registers every MOS section against every resistor section (fifteen dies) for the resistor-dependent rows.

### Rails: the 3.0–3.6 V window versus the generic ±10 %

The harness's one swept supply `vdd_val` is VDD33. Its mandated tolerance is
`1 − 3.0/3.3`, which yields exactly 3.0 / 3.3 / 3.6 V — the USB transceiver
window of row SUP — in place of the scaffold's ±10 % (2.97 / 3.63 V). The
mandated temperatures are −40 / 25 / 125 °C (the scaffold default is 27 °C).
`harness.report.matrix_conformance` therefore judges the 45-point grid
(five MOS sections × three temperatures × three supply pairs) as the full
matrix.

VDD is derived from `vdd_val` in every bench fragment
(`sg13g2.corners.lv_rail_v`); the `rx-*` benches take it from the manifest's
`params.vdd_lv` expression (`rx-diff`, `rx-mismatch`) or from `vdd_lv_ovr`
(`rx-se*`) instead, which is what `--lv-rail` / `--lv-rails` override: the three mandated (VDD33, VDD) pairs are
(3.0, 1.08), (3.3, 1.20) and (3.6, 1.32) V, a linear map that saturates at
the 1.08–1.32 V VDD window edge. Anything outside that grid is a separate
stress record that says so:

| Run | How to declare it | Where it is recorded |
|---|---|---|
| The 45-point grid | the default axes of a bench manifest | the bench's main record |
| Resistor corners (`res_bcs`, `res_wcs`) | `--corners tt_res_bcs,tt_res_wcs,ss_res_wcs,ff_res_bcs` | a separate record, labelled a subset with its reason |
| Opposing rail extremes (3.0 V / 1.32 V, 3.6 V / 1.08 V) | `--supplies 3.0 --lv-rail 1.32` (or `3.6` / `1.08`), or both at once with `--lv-rails 3.0:1.32,3.6:1.08`. The campaign fills the override parameter the manifest declares (`vdd_lv` or `vdd_lv_ovr`) and refuses a bench that declares neither; the `tx-*` manifests declare `vdd_lv_ovr` | a separate record, labelled a subset | `campaign attach` runs both crossings for `rpu-attach`, whose manifest declares `vdd_lv` |
| Literal ±10 % on VDD33 (2.97 / 3.63 V) | a manifest with `supply_tolerance: 0.10` | a separate record, labelled a subset; VDD saturates at its window edge |

## Benches

| Experiment | Rows | Fixture |
|---|---|---|
| `tx-line-drive/` | TX-DC, TX-Z, TX-EDGE, terminal stress in drive | state-dependent DC loads on both pads, isolated source/sink sweeps, differential edges into 50 pF per line |
| `tx-off/` | TX-OFF, terminal stress in disable and sequencing, recovery after the pad stress | terminations removed, each pad forced 0 to 3.6 V, rails ramped with the pads held at 3.6 V, then each pad ramped back to VDD33 and the released driver watched to 3.0 µs |
| `tx-mismatch/` | "Mismatch" for the TX-DC / TX-Z / TX-EDGE rows | the `tx-line-drive` stimulus on corner-matched mismatch sections, one deck per seed |
| `res-centring/` | "Mismatch": resistor draws centred on the corner (DR-0006) | one deck: every design resistor geometry at 0.1 V on `res_typ_mismatch`, against the plain model (`sw_mman = 0`) |
| `rx-diff/` | RX-DIFF, IF-RX / IF-CTRL (suspend), receiver share of PWR-ACT and PWR-SUSP, terminal stress in receive, disable and sequencing | pads driven as mean common mode ± dv/2, `dv` swept through zero both ways at 1 mV over 0.8–2.5 V; endpoint operating points; suspend operating points; per-device stress sweeps; rail sequencing; propagation delay |
| `rx-mismatch/` | "Mismatch" for RX-DIFF | the `rx-diff` stimulus on corner-matched mismatch sections, one deck per seed |
| `rx-se/` | RX-SE, IF-RX, the single-ended part of IF-CTRL / BUS-SUSP / PWR-SUSP | each pad ramped up and down with the other low and high, SE0, resume K and reset SE0, idle rail current, power-up and partial-rail output state (`design/usb2_fs_rx_se.spice`) |
| `rx-se-stress/` | SUP (single-ended receivers) | each pad forced 0 to 3.6 V and back, and both pads at 3.6 V during rail sequencing; terminal stress of the pad-facing devices |
| `rpu-cal/` | ATTACH calibration | the declared condition (25 °C, 3.3 V / 1.2 V, D+ at 0 V), trim code swept 0 → 31, both setting extremes swept in D+ |
| `rpu-attach/` | ATTACH, terminal stress in enabled, disabled and sequencing states, D+ capacitance, control current | enabled D+ sweep 0 V to the rail, disabled D+ sweep 0 to 3.6 V, rail sequencing with a 3.6 V pad, attach into 15 kΩ ∥ 50 pF |

Each has its own README with the stimulus and the metric definitions.

## Running

Grids run on the EDA batch fleet through `klt sim` deck-list requests (the
host rule for this repository's dispatch workers forbids local `ngspice`
grids); a single deck may run on this host for a debug probe.

Batch decks that apply [DR-0006](../spec/decision-records/DR-0006-resistor-mismatch-centring.md)
require the `klt sim` report to carry the executed IHP-Open-PDK 0.3.0
release stamp for every job. A run with a missing or different worker stamp
stops before grading and leaves the report as diagnostics.

For a fresh local installation, with ngspice ≥ 46 on PATH, run both
installers from the [klayout-tools](https://github.com/2AMLogic/klayout-tools)
checkout:

```sh
scripts/fetch-ihp-sg13g2.sh
scripts/fetch-sg13g2-sim-toolchain.sh
export PDK_ROOT="$(pwd)/pdks/ihp-open-pdk"
export PDK=ihp-sg13g2
```

The second script compiles the compact models into OSDI libraries and
verifies that ngspice can load them. Return to this repository in the
same shell to run a local campaign.

```sh
source sim/env.sh
cd sim
python3 -m sg13g2.campaign run tx-line-drive                    # 45-point grid, fleet, writes a record
python3 -m sg13g2.campaign run tx-off
python3 -m sg13g2.campaign attach                                      # ATTACH: calibrate each die, hold the code, 15 dies x 9 points (135) + one record per opposing rail
python3 -m sg13g2.campaign attach --codes-from <cal-record> --supersedes <grid-record>   # re-run the grid from a recorded calibration, replacing a record
python3 -m sg13g2.campaign attach --fixed-code 16 --temps 25 --supplies 3.3 --no-opposing   # negative control: must FAIL
python3 -m sg13g2.campaign mismatch tx-mismatch --config tx-mismatch/campaign.json --label nominal
python3 -m sg13g2.campaign mismatch tx-mismatch --config tx-mismatch/campaign.negative-control.json --scale 1.6   # negative control: must FAIL
python3 -m sg13g2.campaign run rx-diff                                                     # RX-DIFF 45-point grid, fleet
python3 -m sg13g2.campaign run rx-diff --supplies 3.0 --lv-rail 1.32 --subset-reason "opposing rail extreme"   # additional cases
python3 -m sg13g2.campaign mismatch rx-mismatch --config rx-mismatch/campaign.json --binding-grid rx-diff/corners/<grid-record>
python3 -m sg13g2.campaign mismatch rx-mismatch --config rx-mismatch/campaign.negative-control.json --offset-mv 220   # negative control: must FAIL
python3 -m sg13g2.campaign run tx-line-drive --backend local --no-write --corners tt --temps 25 --supplies 3.3   # one deck, this host
python3 -m sg13g2.campaign run rx-se                                                   # 45-point grid, fleet, writes a record
python3 -m sg13g2.campaign run rx-se --supplies 3.0,3.6 --lv-rails 3.0:1.32,3.6:1.08 --subset-reason "..."   # opposing rail extremes
python3 -m sg13g2.campaign mismatch rx-se --config rx-se/campaign.json --label nominal
python3 -m sg13g2.campaign mismatch rx-se --config rx-se/campaign.negative-control.json --scale 0.25   # negative control: must FAIL
python3 -m sg13g2.campaign run rx-se-stress
python3 -m sg13g2.campaign run rx-se --backend local --no-write --corners tt --temps 25 --supplies 3.3   # one deck, this host
python3 -m unittest discover -s tests
```

Recorded and disposable runs use the same electrical limit checks and exit nonzero on a limit violation, simulation error, or duplicate, missing or unexpected simulator result ID. Binding-population selection is documented in `tx-mismatch/README.md` and `rx-se/README.md`; the receiver circuits depend on no resistor, so the resistor corners do not apply to them.
A run whose points fall short of the 45-point grid needs `--subset-reason`.
`--supersedes <record-id>` links a corrected record to the one it replaces.

## Where a run writes and what is committed

Under `sim/<experiment>/`:

| Path | Content |
|---|---|
| `records/<record-id>.md` | the append-only record (grid, environment, limits, per-point results) |
| `netlist-snapshots/<record-id>.spice` | the frozen bench fragment |
| `corners/<record-id>/<corner-id>.spice`, `.log` | the exact deck each point ran and its raw ngspice stdout |
| `corners/<record-id>/<corner-id>/` | the unit's declared waveform files (`wrdata`), gzip-compressed, for runs of up to 100 points |
| `corners/<record-id>/_batch/` | the `klt sim` request, its report envelope and the submission transcript |
| `corners/<record-id>/<dut>.spice` | the design netlist the decks included (`usb2_fs_tx.spice` for `tx-*`, `usb2_fs_rx.spice` for `rx-diff` / `rx-mismatch`, `usb2_fs_rx_se.spice` for `rx-se*`, `usb2_fs_rpu.spice` for `rpu-*`) |
| `_build/` | scratch (git-ignored) |

`_batch/units/` and `_batch/decks/` duplicate the two per-point copies
above and are not committed. A larger population (the 400-seed Monte-Carlo
runs) keeps its per-point decks and logs in `corners/<record-id>/points.tar.gz`
instead of file by file, and does not retain waveforms. The record's Environment section carries the
PDK release, the submitting host's ngspice, the DUT netlist SHA-256 and the
fleet's job identity and engine version.

## Replaying a record

Each record names its deck, log and bundle. To replay one point, copy its
`<corner-id>.spice` next to the design netlist in `corners/<record-id>/` and the
experiment's `netlist-snapshots/<record-id>.spice` renamed to the fragment
name the deck includes, set `PDK_ROOT`, and run `ngspice -b` there, or
re-run the campaign with the same corner, temperature and supply and
`--no-write`. A re-run mints a new record; it never edits an old one.
