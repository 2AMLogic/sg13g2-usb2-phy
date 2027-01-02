# tx-mismatch — seeded mismatch Monte Carlo of the TX rows

Same circuit, stimulus, fixture and limits as `tx-line-drive/`, on the
corner-matched mismatch sections (`mos_*_mismatch` for both MOS families,
`res_*_mismatch`), one ngspice process per seed with `setseed <seed>` +
`reset` ahead of the analysis. `campaign.json` lists the populations:

| Population | PVT selection | Seeds |
|---|---|---|
| `nominal` | TT, 25 °C, 3.3 V | 10001–10400 |
| `binding-dc` | smallest voltage margin across both loads, states and pads | 20001–20400 |
| `binding-z` | smallest relative impedance or normalized I–V envelope margin | 20401–20800 |
| `binding-edge-upper` | tightest upper edge limit | 20801–21200 |
| `binding-edge-lower` | tightest lower edge limit | 21201–21600 |
| `parameter-check` | SS, 125 °C, 3.0 V, mismatch disabled | 1–2 |

The stimulus is one file: `testbench/tb_line_drive.spice` is a
repository-relative symlink to `../../tx-line-drive/testbench/tb_line_drive.spice`,
so this bench cannot drift from the `tx-line-drive` fixture. The manifest is
the other half of that: `testbench/tb.json` `extends`
`../../tx-line-drive/testbench/tb.json` and states only this bench's name,
description, claim and seeding note, so the analyses, measures, limits and
fixture notes are the line-drive manifest's own and a change there reaches
this bench without an edit here. The harness reads the fragment's bytes and
captures the merged manifest, so a run's frozen copy and staged deck
directory hold ordinary, self-contained files and nothing sent to the fleet
depends on the link or on the source manifest.

Grid `20261220-040132-1c2a9a2` measured the two rise/fall ratio extrema
at 1.26130 and 0.869437. Its mixed DC loads prevent binding TX-DC or TX-Z.
Supply a completed 45-point line-drive bundle with `--binding-grid` to
resolve all four bindings before launch. Selection checks the fixture,
DUT, original point IDs and completion status. For TX-EDGE it divides the
distance to each limit by that limit. TX-Z uses relative distance from the
28 Ω and 44 Ω limits and fractional current clearance to Fig. 7-4.
Zero reversal and zero envelope excess satisfy their respective limits, so
the other margins determine the binding corner among passing points.
Positive reversal or envelope excess contributes a negative margin. Each
population record identifies its source grid and limiting measurement.

On the `86a9716a` grid (`tx-line-drive/corners/20261228-160649-081697c`,
re-resolved with `resolve_bindings` after the `XNPD` change and the same
four corners as on `436e59d3`, `20261228-122405-d153ac8`) the four bindings
resolve to:

| Population | Point | Limiting measurement | Relative margin |
|---|---|---|---:|
| `binding-dc` | FF / −40 °C / 3.6 V | `voh_m` against 3.6 V | 0.0079 |
| `binding-z` | SS / 125 °C / 3.0 V | `iv_hi_m_excess` against the Fig. 7-4 envelope | 0.066 |
| `binding-edge-upper` | SS / −40 °C / 3.6 V | `rf_ratio_p_max` against 1.1111 | 0.024 |
| `binding-edge-lower` | FF / 125 °C / 3.6 V | `rf_ratio_p_min` against 0.900 | 0.026 |

`campaign.json` carries these points and their source so a run without
`--binding-grid` selects the same corners; the earlier selections (SS /
−40 °C / 3.0 V and FS / 125 °C / 3.0 V from `1c2a9a2`) are stale. The
[re-centred TX-Z parameter check and two enabled draws](../tx-param-check/README.md#tx-z-binding-point-on-dut-86a9716a)
pass on this DUT at `binding-z`'s SS / 125 °C / 3.0 V point.
[Issue #4](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/4) owns the
rest of the binding-point work: the 400-seed runs of all four `binding-*`
populations, and the parameter check with enabled draws at `binding-dc`,
`binding-edge-upper` and `binding-edge-lower`, each at that population's
own corner from the table above.
The `nominal` rerun (TT / 25 °C / 3.3 V, seeds 10001–10400) is recorded as
[20270102-193812-ebbe6b8](records/20270102-193812-ebbe6b8.md) under
[Issue #64](https://github.com/2AMLogic/sg13g2-usb2-phy/issues/64), which
excludes the `binding-*` populations.

The gate is the TX-DC / TX-Z / TX-EDGE limit set, unchanged: a trial passes
only if every limit holds, and the record's summary gives the extrema and
spread of every metric. The parameter check runs the binding corner's
mismatch sections with mismatch disabled and must reproduce that corner's
PVT values. The negative control is the same campaign with `--scale 1.6`
(the series termination scaled past the 44 Ω limit (1.6×)); its record must read
`fail`:

```sh
python3 -m sg13g2.campaign mismatch tx-mismatch --config tx-mismatch/campaign.json --label nominal
python3 -m sg13g2.campaign mismatch tx-mismatch --config tx-mismatch/campaign.json --label binding-dc --binding-grid tx-line-drive/corners/<corrected-grid-id>
python3 -m sg13g2.campaign mismatch tx-mismatch --config tx-mismatch/campaign.negative-control.json --scale 1.6
```

The corrected single-seed negative control measures 47.00–47.83 Ω. All four
slope checks and all four normalized envelope checks fail. Both the recorded
and disposable commands exit 1. [Negative control record](records/20261220-045328-6df87bb.md)

For a population of several hundred points the per-point decks and logs
are archived in `corners/<record-id>/points.tar.gz` rather than committed
file by file, and waveforms are not retained (they replay from the deck
and its seed).

## Resistor centring

The PDK's mismatch resistors draw their counts around one standard
deviation. [DR-0006](../../spec/decision-records/DR-0006-resistor-mismatch-centring.md) re-centres them on every deck composed from that change on.

**The records here up to 20261220-045328 ran the model as shipped**
(resistors one standard deviation high in rsh, w and l).
[20270102-193812-ebbe6b8](records/20270102-193812-ebbe6b8.md) re-takes the
`nominal` population (TT / 25 °C / 3.3 V, seeds 10001–10400) on the fleet
with the counts re-centred on the ten resistor instances of DUT `86a9716a`,
and supersedes `20261220-040517-1c2a9a2` with its reconciliation.

**400 of 400 seeds pass every TX-DC, TX-Z and TX-EDGE limit** with no
simulator errors. D+/D− crossover voltages span 1.49–1.84 V, within the
1.3–2.0 V TX-EDGE window. Rise/fall ratios span 0.9335–1.0600 against limits
of 0.9000–1.1111, with no reversal at any seed. The four line impedances
span 34.3–35.9 Ω against limits of 28–44 Ω. The Fig. 7-4 envelope excess
ranges from −0.220 to −0.177, inside the envelope throughout.

This is **not a like-for-like re-run**, and its supersede reason says so.
The superseded record ran DUT `588f3f32` on the earlier line-drive fixture
(`d3aa89d8`); the current fixture is `c357b537` (the per-pad load controls,
the `vdd_lv_ovr` rail override and the ramp-bias `.nodeset` came later), and
the design changed several times in between. The difference from that
record's 371 passes, 28 limit failures and 1 simulator error therefore
cannot be attributed to the centring alone. The negative controls
`20261220-035148` and `-045328` stand: a 1.6× termination decides
their verdict.
