# rx-se — single-ended receivers: RX-SE, SE0, wake, idle current, power-up

Circuit: `design/usb2_fs_rx_se.spice` at the schematic level. Rows graded:
RX-SE (trip voltages inside the 0.8 V / 2.0 V window, valid output levels at
those inputs, both low at SE0); the single-ended part of IF-CTRL / BUS-SUSP
(resume K and reset SE0 reach `rx_dp` / `rx_dm` in suspend) and PWR-SUSP
(no static bias current). IF-RX is the interface these outputs serve.

## Fixture and stimulus

The receiver under ideal pad sources, with the 15 kΩ host pull-downs and the
1.5 kΩ D+ pull-up on its own sense source. Each pad is swept 0 to 3.6 V and
back in 0.02 V steps with the other pad held at 0 V and at VDD33: eight DC
ramps. Every ramp is preceded by a 500 ns transient at its start level, because a
regenerative circuit also has a mid-rail DC solution that an operating-point
solve can land on. The same instance is then held in idle J for 2 µs and
driven through resume K (2 µs), idle J (2.6 µs), reset SE0 (3.2 µs) and idle
J (3.81 µs): the pads sit at the levels the bus gives them, J at 15/16.5 of
VDD33 through the pull-up and the host pull-down, K at VDD33. A second
instance on ramped rails carries the same bus bias for the power-up record,
in its own transient: VDD rises at 0.1–0.5 µs, VDD33 at 0.6–1.0 µs, so
0.5–0.6 µs is VDD at its rail with VDD33 still at zero (the partial-rail
condition), and the transient ends at 1.4 µs, before the first wake edge, so
the wake instance sits in idle J throughout it and every wake edge is
integrated once. Every analysis uses gear integration; the trapezoidal rule
rings on the regenerative node at the resume edge. During each 10 ns pad
transition and the following 2 ns, zero-current pulse sources place solver
breakpoints 50 ps apart. Between edges the wake step can grow to 2 ns.
`wake.txt` retains the native samples for the pad-to-output delay measurements.
The power-up transient caps its step at 0.05 ns and is resampled at 1 ns.
The measurements behind these choices are under
[Timestep collapses](#timestep-collapses-73).

## Metrics

| Metric | Definition |
|---|---|
| `vt_<pad>_rise_<o>`, `vt_<pad>_fall_<o>` | pad voltage where `rx_<pad>` crosses half of VDD on the rising / falling ramp, with the other pad low (`o0`) or at VDD33 (`o1`); 0.8–2.0 V |
| `hyst_<pad>_<o>` | rising minus falling trip voltage; reported, not gated (the spec sets no minimum) |
| `rxlo_<pad>_0v8_<dir>_<o>` | `rx` at a 0.8 V pad on either ramp direction, as a fraction of VDD; at most 0.3 |
| `rxhi_<pad>_2v0_<dir>_<o>` | `rx` at a 2.0 V pad on either ramp direction, fraction of VDD; at least 0.7 |
| `rxse0_*_frac`, `rxse1_*_frac` | both outputs with both pads at 0 V (SE0: at most 0.3) and with both pads high (SE1: reported) |
| `wake_<state>_<pad>_frac` | settled `rx` in each state of the wake sequence, fraction of VDD |
| `td_<state>_<pad>` | pad mid-swing to `rx` half-rail delay, ns; reported |
| `i33_<state>`, `ivdd_<state>` | magnitude of the median receiver current on VDD33 and VDD over the settled window of each state; ceiling 50 µA, the whole-PHY PWR-SUSP budget (no share is allocated to this leaf) |
| `ipu_<state>` | external D+ pull-up branch current at each state; reported separately and excluded from the budget |
| `seq_partial_*_frac` | `rx` while VDD is at its rail and VDD33 is still at zero (the documented state: both high, SE1) |
| `seq_<pad>_final_frac` | `rx` after both rails settle (idle J: `rx_dp` high, `rx_dm` low) |

A failed or missing measurement is a failing verdict: a ramp whose output
never crosses, crosses twice, or does not move fails the unit.

## Mismatch

`campaign.json` lists the populations, all on this bench's own fixture:

| Population | PVT selection | Seeds |
|---|---|---|
| `nominal` | TT, 25 °C, 3.3 V | 10001–10400 |
| `binding` | smallest relative clearance to any RX-SE limit on the completed 45-point grid (`--binding-grid`) | 20001–20400 |
| `one-draw`, `second-draw` | the binding corner, mismatch enabled | 20001, 20002 |
| `parameter-check` | the binding corner, mismatch disabled (`mm_en = 0`) | 1 |

The gate is the RX-SE / wake / current limit set, unchanged. The negative
control (`campaign.negative-control.json`, `--scale 0.25`) shrinks the input
NMOS to a quarter to push the rising trip voltage above the 2.0 V ceiling.
Its record must read `fail`. The parameter check compares the
mismatch-disabled unit with the grid's unit of the same corner, temperature
and supply, and requires the two enabled draws to differ:

```sh
python3 -m sg13g2.campaign run rx-se
python3 -m sg13g2.campaign run rx-se --supplies 3.0,3.6 --lv-rails 3.0:1.32,3.6:1.08 --subset-reason "opposing rail extremes, additional to the 45-point grid"
python3 -m sg13g2.campaign mismatch rx-se --config rx-se/campaign.json --label nominal
python3 -m sg13g2.campaign mismatch rx-se --config rx-se/campaign.json --label binding --binding-grid rx-se/corners/<grid-id>
python3 -m sg13g2.campaign mismatch rx-se --config rx-se/campaign.negative-control.json --scale 0.25
python3 -m sg13g2.rx_parameter_check rx-se/corners/<grid-id>/<pvt-unit> rx-se/corners/<check-id>/<check-unit> \
    --draws rx-se/corners/<one-draw-id>/<unit> rx-se/corners/<second-draw-id>/<unit>
```

The receiver thresholds depend on no resistor, so the resistor corners do not
apply to this bench. The two enabled draws must come from single-seed runs:
a population above 100 points keeps no waveforms.

Replay: `python3 -m sg13g2.campaign run rx-se` from `sim/`. Records:
`records/`.

## Timestep collapses (#73)

Before the power-up fix in `a44f251`, the deck ran that transient as
`tran 4n 11.4u 10u 4n`.
That transient restarts at 0 s, so it integrated the wake edges a second time
at a 4 ns cap and then crossed the ramped VDD33 of the second instance at
33 mV per step. ngspice 47 stopped it with `Timestep too small; timestep =
5e-21` on a first-stage node: at `ss_125c_3.30v` (1.6 ns after the SE0-to-J
breakpoint, `xdut.xch_p.a`), at the opposing-rail `tt_125c_3.60v` (at the
resume edge, `xdut.xch_p.a`) and at nominal seeds 10173, 10325 (wake edges,
`xdut.xch_p.a` and `.st`) and 10244 (inside the VDD33 ramp, `xduts.xch_p.a`).
It is a bench and simulator problem, not a receiver problem: every unit that
completed is inside every limit, and the wake transient integrates the same
edges in all 475 units of those records.

What happens, from single-unit probes at `ss_125c_3.30v` on the local backend
(ngspice 47p1, one thread):

- After the breakpoint at 3.81 µs the step doubles: 0.4, 0.8, 1.6, then
  3.2 ns. The 3.2 ns step starts at a 0.84 V pad with `xdut.xch_p.a` at
  3.27 V, still in its pad-low state, and ends at 1.8 V, where the 2 ns
  transient has `a` at 1.83 V and `st` at 0.16 V: mid-flip. The Newton
  iteration does not converge there.
- Every retry fails as well. ngspice cuts the step by eight for each
  failure, so the first retry is 0.4 ns, a 0.12 V move of the pad from the
  last accepted point, which converges trivially when it starts from that
  point. It does not converge because ngspice 47 restarts the iteration from
  the failed attempt's last iterate. The upstream fix, commit `8c9d6cb7a6` on
  ngspice master (after 47), is titled "Upon a rejected time point resort to
  the last accepted CKTrhs" and states that a device without a state-based
  predictor "would poison every retry, down to 'timestep too small'". The
  PSP models of this deck are loaded through OSDI, not built-in semiconductors.
- `itl4=200` leaves the failure at the same time and node, so the iteration
  limit is not the cause.
- With the cap at 2 ns the same point completes: the error control takes
  0.07–0.6 ns steps through the flip (`a` falls from 1.83 V to 0.23 V in
  0.6 ns), and at FF / −40 °C it takes steps down to 0.02 ns.

So a step at or below the flip's own time scale moves the solution a fraction
of the flip per point, and a longer one that lands across the flip starts the
iteration at a vanished equilibrium. The bench now integrates each wake edge
once, in the wake transient, and gives the power-up record its own 1.4 µs
transient with a 0.05 ns cap from its start: the second instance's first
stage comes up from zero through the region where its trip points cross the
pad level, so any seed can meet the same crossing there. Two unit-less shape
sources carry that transient's rail schedule (the netlist's shapes rest at
zero, so the second instance is unpowered in every other analysis), and the
waveform is resampled at 1 ns. No limit, spec row or receiver device changed.
At `tt_25c_3.30v`, 65 of the 68 measurements in the new grid's `metrics.csv`
equal the earlier grid's exactly. The other three come from the power-up
record and differ numerically: `seq_pad_p_partial` −0.4674 → −0.4722 µV,
`seq_pad_m_partial` −5.1452 → −5.1978 µV, and `seq_m_final_frac` in its ninth
significant digit (5.1601 × 10⁻⁸ both). The verdict at that point is a pass in
both grids.

On the `a44f251` fleet run the power-up transient completed in all 800
population seeds. At SF / 125 °C / 3.6 V the wake transient still stopped in
six binding seeds. Replaying seed 20030 with the original fixture reproduced
`Timestep too small` on `xdut.xch_p.a` at 2.00426 µs. An earlier probe with a
uniform 0.05 ns wake cap completed all six and wrote 88,030 rows per unit.

The revised fixture uses a finite pulse train at each of the four slews. Its
60 periods of 200 ps place breakpoints through the first-stage flip while
leaving long settled intervals cheap to integrate. The following single-deck
diagnostic replays used the archived binding decks and DUT, the revised
`tb_rx_se.spice`, IHP-Open-PDK 0.3.0 and ngspice 47 with one thread.
The per-seed measurements are in the [replay CSV](records/20261226-130217-917ce04.wake-replays.csv).

| Seed | Edge where the archived trace stopped | Archived wake rows | Revised wake rows |
|---|---|---:|---:|
| 20030 | J → K | 1,013 | 7,014 |
| 20133 | J → K | 1,013 | 7,017 |
| 20220 | J → K | 1,013 | 7,017 |
| 20329 | J → K | 1,013 | 7,017 |
| 20141 | K → J | 1,345 | 7,015 |
| 20356 | K → J | 1,345 | 7,017 |

Each wake trace reached 4.4 µs. Each deck yielded all 68 measurements and
passed every electrical limit. During the slews the largest observed step
was 26.5 ps. During idle J it reached 2 ns. The local runs took 14–16 s per
deck. To repeat an individual probe, take its deck from the [binding
archive](corners/20261226-110700-a44f251/points.tar.gz), expand `$PDK_ROOT`
in the copied model paths, and place the archived DUT and the revised
`tb_rx_se.spice` beside it. The [nominal replay fixture](corners/20261226-130217-917ce04/_batch/frozen)
contains both the revised fragment and its manifest. Run `ngspice -b`
on the deck, read its outputs with `sg13g2.benches.extract_rx_se` and
grade the metrics with `evaluate(campaign.load(frozen_dir).checks, metrics)`,
where `frozen_dir` is that fixture directory.

**Fleet evidence on the revised fixture (#73).** The eight `a44f251` records
under [Recorded results](#recorded-results) are superseded by eight records
taken from `73ac5cf`, the merged fixture, on the same fleet. All 45 grid
points, all 30 opposing-rail points and all 400 nominal and 400 binding
seeds complete inside every limit; the negative control fails as required;
the parameter check passes at the binding corner the new grid selects,
SF / 125 °C / 3.6 V again. The six seeds above complete in the fleet's
binding population, and their 408 measurements agree with the local
replays to within a relative difference of 4 × 10⁻⁸. A fleet unit took
14.9–17.1 s against the 900 s timeout, so the longer wake trace costs about
2 s per unit. Seven launches were refused by the fleet's shared vCPU
budget (`batch_no_capacity`, after the 600 s wait) before being admitted
on a later attempt; no grid was run locally.

## Recorded results

The [nominal record on the revised wake fixture](records/20261226-130217-917ce04.md)
supersedes `20261224-162205-9059168`. At TT / 25 °C / 3.3 V the thresholds
are 1.55 V rising and 1.37 V falling on both pads. All limits pass. The six
pad-to-output delays span 0.978–1.491 ns. The largest change from the TT
unit of the `a44f251` grid is the D+ fall into SE0, 0.679 to 1.020 ns.
As a separate numerical check, the same nominal deck with the earlier
fragment and a uniform 0.05 ns wake cap produced 88,030 rows. Each of its
six delays agreed with the revised fixture within 0.017 ns.
Compared with the earlier grid's TT unit, the native wake trace grew from
2,297 to 7,015 rows and its gzip file from 85,943 to 360,319 bytes. The new
local unit took 16.2 s in the simulator.

Recorded on this host (single units, `--backend local`): the nominal point,
the mismatch-disabled unit and two enabled seeds at TT / 25 °C / 3.3 V, all
on IHP-Open-PDK 0.3.0 and ngspice 47.

- [Nominal, 20261224-162205-9059168](records/20261224-162205-9059168.md):
  **pass**. On both pads and with the other pad low or high, the rising trip
  voltage is 1.55 V and the falling trip voltage 1.37 V (hysteresis 0.18 V).
  The output is a valid low at 0.8 V and a valid high at 2.0 V on both ramp
  directions, and both outputs are low at SE0. Resume K and reset SE0 reach
  `rx_dp` / `rx_dm` within 0.7–1.0 ns of the pad mid-swing. The receiver
  draws 0.1–0.5 nA on either rail at J, K and SE0, far inside the 50 µA
  whole-PHY budget and the 15 µA stretch; the external D+ pull-up branch
  carries 200 µA at J and 2.2 mA at K and SE0 and is excluded. With VDD at
  its rail and VDD33 at zero both outputs are high (SE1), and both rails
  settled in idle J give (`rx_dp`, `rx_dm`) = (1, 0).
- [Parameter check, 20261224-162210-9059168](records/20261224-162210-9059168.md)
  with [its comparison](records/20261224-162210-9059168.parameter-check.txt):
  the mismatch sections with mismatch disabled reproduce the nominal unit's
  every graded metric, and the enabled seeds [20001](records/20261224-162215-9059168.md)
  and [20002](records/20261224-162219-9059168.md) (both **pass**) move the
  first-stage transfer curve by 0.122 V and the rising trip to 1.57 V. This
  check is at the nominal corner; the binding-corner check waits for the grid.
- Superseded records, all kept: `20261224-160030-e0479fb`,
  `20261224-160035-e0479fb`, `20261224-160040-e0479fb`,
  `20261224-160045-e0479fb` and the earlier nominal
  [20261224-145156-648e9c5](records/20261224-145156-648e9c5.md) (taken before
  the ramps also recorded the first-stage output). Their Stimulus text gives a
  0.01 V step, a 1.5 µs conditioning time and a 100–1000 ns rail schedule; the
  decks they ran used 0.02 V, 500 ns and 10.1–11 µs. Their electrical results
  stand.

Recorded on the batch fleet on 2026-12-26 (IHP-Open-PDK 0.3.0; ngspice 47 and
klt 0.10.0 on an `m6i.4xlarge` Spot runner; submitted from `65b451c` with the
commands above and `--wait-for-capacity 600`, after several launches were
refused for the fleet's shared vCPU budget):

- [45-point grid, 20261226-070932-65b451c](records/20261226-070932-65b451c.md):
  **error**. All 45 points ran; 44 complete inside every RX-SE, wake, SE0 and
  current limit, and `ss_125c_3.30v` does not complete. Over the 44 completed
  points the rising trip voltage is 1.35–1.79 V and the falling trip voltage
  1.15–1.65 V (both lowest at FS / −40 °C / 3.0 V and highest at SF / 125 °C /
  3.6 V), hysteresis is 0.14–0.26 V, the output is a valid low at 0.8 V (at
  most 2.1 × 10⁻⁵ of VDD) and a valid high at 2.0 V (at least 0.999994),
  the wake-sequence edges reach `rx_dp` / `rx_dm` 0.38–2.06 ns after the pad
  mid-swing, and both rails settled in idle J give (1, 0). The largest
  receiver current is 92 nA on VDD33 and 64 nA on VDD (FF / 125 °C / 3.6 V)
  against the 50 µA budget. The smallest clearance to an RX-SE limit is the
  rising trip at SF / 125 °C / 3.6 V: 1.79 V, 0.21 V under the 2.0 V ceiling
  (then SF / 25 °C / 3.6 V at 0.23 V and SF / −40 °C / 3.6 V at 0.25 V). No
  limit group fails at a completed point.
- At `ss_125c_3.30v`, the standalone wake transient saves `wake.txt` through
  its programmed end at 4.4 µs. The deck then starts the power-up transient
  (`tran 4n 11.4u 10u 4n`), which keeps the wake instance in the circuit,
  limits the step to 4 ns and starts saving samples at 10 µs. ngspice reports
  `Timestep too small` at 3.8128 µs on `xdut.xch_p.a` and exits 1. The second
  transient saves zero rows, leaving `seq.txt` missing and all 68 measurements
  unavailable. The same error and time reproduce locally
  (`python3 -m sg13g2.campaign run rx-se --backend local --no-write --corners ss --temps 125 --supplies 3.3`).
  SS / 125 °C at 3.0 V and 3.6 V complete. Tracked in #73.
- [Opposing rail extremes, 20261226-075741-65b451c](records/20261226-075741-65b451c.md):
  30 points, (3.0 V, 1.32 V) and (3.6 V, 1.08 V) at every corner and
  temperature, listed separately from the grid: **error**. 29 complete inside
  every limit. At `tt_125c_3.60v`, `wake.txt` reaches 4.4 µs and the second
  transient (`tran 4n 11.4u 10u 4n`) aborts on `xdut.xch_p.a` at 2.00394 µs
  near the wake instance's resume edge. It saves zero power-up rows and
  leaves `seq.txt` missing. The same error and time reproduce locally
  (`--corners tt --temps 125 --supplies 3.6 --lv-rail 1.08`, `--no-write`).
  Tracked in #73. Over the 29 completed points the rising trip is 1.35–1.79 V
  and the falling trip 1.13–1.65 V, hysteresis 0.10–0.24 V, the outputs are
  valid at 0.8 V and 2.0 V, and the receiver current is at most 92 nA on
  VDD33 and 64 nA on VDD. The least RX-SE clearance is again the rising trip
  at SF / 125 °C / 3.6 V, 0.21 V under the ceiling, and the lowest falling
  trip is 1.13 V at FS / −40 °C / 3.0 V, 0.33 V above the 0.8 V floor: no
  opposing-rail point has a smaller RX-SE margin than the grid's least.
- [Nominal population, 20261226-072227-65b451c](records/20261226-072227-65b451c.md):
  400 seeds 10001–10400 at TT / 25 °C / 3.3 V / 1.2 V on the `mos_tt_mismatch`
  and `res_typ_mismatch` sections: **error**. 397 seeds complete inside every
  limit and 3 fail in the simulator, so the 400/400 gate is not met. Rising
  trip 1.53–1.59 V, falling trip 1.35–1.41 V, hysteresis 0.16–0.20 V, D+ / D−
  trip offset at most 0.04 V, delays 0.38–1.53 ns, receiver current at most
  0.32 nA. All three failing seeds complete the standalone wake transient
  and report `Timestep too small` in the second transient. Seeds 10173
  (3.2050 µs on `xdut.xch_p.a`) and 10325 (2.6049 µs on `xdut.xch_p.st`)
  stop before the output start and leave `seq.txt` missing. Seed 10244
  produces `seq.txt` but stops at 10.706 µs on `xduts.xch_p.a`, before the
  extractor's 11.3–11.4 µs settled window. Each deck differs from its passing
  neighbours only in the seed. Tracked in #73.
- [Negative control, 20261226-074443-65b451c](records/20261226-074443-65b451c.md):
  8 seeds 30001–30008 at TT / 25 °C / 3.3 V with `n_scale` 0.25: **fail**, as
  required. Rising trips across both pads span 1.99–2.03 V. Trips above the
  2.0 V ceiling span 2.01–2.03 V and occur on D+ at all eight seeds and on
  D− at six. D− trips at 1.99 V on seeds 30001 and 30008. At each failing
  pad, the output on the rising ramp at 2.0 V is 4.5 × 10⁻⁸ to
  6.3 × 10⁻⁸ of VDD against the 0.7 floor. Those two limit groups account for
  all 56 violations. The worst rising trip is 0.03 V over its ceiling and
  the worst output is approximately 0.7 below its floor.

The four fleet records above are **superseded** by the next four, taken on
the corrected power-up transient: each of their incomplete units stopped in
that transient (#73). At `tt_25c_3.30v` 65 of the 68 measurements are exactly
equal between the two grids; the three power-up readings that differ
(`seq_pad_p_partial` and `seq_pad_m_partial`, by about 5 and 53 nV, and
`seq_m_final_frac`, in its ninth significant digit) leave that point's verdict
a pass. The extractor picks the power-up windows from the transient recorded
in each unit's deck, so the retained waveforms of both schedules replay.

Recorded on the batch fleet on 2026-12-26 from `a44f251` (IHP-Open-PDK 0.3.0;
ngspice 47 and klt 0.10.0 on an `m6i.4xlarge` Spot runner; the commands
above with `--wait-for-capacity 600`):

- [45-point grid, 20261226-102322-a44f251](records/20261226-102322-a44f251.md):
  **pass**. All 45 points complete inside every RX-SE, wake, SE0 and current
  limit. The rising trip voltage is 1.35–1.79 V and the falling trip voltage
  1.15–1.65 V (both lowest at FS / −40 °C / 3.0 V and highest at SF / 125 °C /
  3.6 V), hysteresis is 0.14–0.26 V, the output is a valid low at 0.8 V (at
  most 2.1 × 10⁻⁵ of VDD) and a valid high at 2.0 V (at least 0.999994),
  the wake-sequence edges reach `rx_dp` / `rx_dm` 0.38–2.06 ns after the pad
  mid-swing, and both rails settled in idle J give (1, 0). The largest
  receiver current is 92 nA on VDD33 and 64 nA on VDD (FF / 125 °C / 3.6 V)
  against the 50 µA budget. The smallest clearance to an RX-SE limit is the
  rising trip at SF / 125 °C / 3.6 V: 1.79 V, 0.21 V under the 2.0 V ceiling
  (then SF / 25 °C / 3.6 V at 0.23 V and SF / −40 °C / 3.6 V at 0.25 V).
  `ss_125c_3.30v`, the point the earlier grid lost, trips at 1.61 V rising
  and 1.43 V falling and brings the return to J to `rx_dp` in 1.78 ns.
- [Opposing rail extremes, 20261226-102323-a44f251](records/20261226-102323-a44f251.md):
  (3.0 V, 1.32 V) and (3.6 V, 1.08 V) at every corner and temperature, 30
  points listed separately from the grid: **pass**, 30 of 30. The rising
  trip is 1.35–1.79 V and the falling trip 1.13–1.65 V, hysteresis
  0.10–0.24 V, the outputs are valid at 0.8 V and 2.0 V, and the receiver
  current is at most 92 nA on VDD33 and 64 nA on VDD. The least RX-SE
  clearance is again the rising trip at SF / 125 °C / 3.6 V, 0.21 V under
  the ceiling, and the lowest falling trip is 1.13 V at FS / −40 °C / 3.0 V,
  0.33 V above the 0.8 V floor: no opposing-rail point has a smaller RX-SE
  margin than the grid's least. `tt_125c_3.60v`, the point the earlier record
  lost, completes with trips of 1.73 V and 1.59 V.
- [Negative control, 20261226-102321-a44f251](records/20261226-102321-a44f251.md):
  8 seeds 30001–30008 at TT / 25 °C / 3.3 V with `n_scale` 0.25: **fail**, as
  required, 8 of 8 seeds complete. Rising trips above the 2.0 V ceiling span
  2.01–2.03 V and occur on D+ at all eight seeds and on D− at six; at each
  failing pad the output on the rising ramp at 2.0 V is 4.5 × 10⁻⁸ to
  6.3 × 10⁻⁸ of VDD against the 0.7 floor. Those two limit groups account
  for all 56 violations.
- [Nominal population, 20261226-105000-a44f251](records/20261226-105000-a44f251.md):
  400 seeds 10001–10400 at TT / 25 °C / 3.3 V / 1.2 V on the `mos_tt_mismatch`
  and `res_typ_mismatch` sections: **pass**, 400 of 400 seeds complete inside
  every limit. Rising trip 1.53–1.59 V, falling trip 1.35–1.41 V, hysteresis
  0.16–0.20 V, D+ / D− trip offset at most 0.04 V, delays 0.38–1.53 ns and
  receiver current at most 0.32 nA. Seeds 10173, 10244 and 10325, which
  stopped the earlier deck, complete and pass (trips 1.55–1.57 V rising,
  1.37–1.39 V falling).

**Binding corner: SF / 125 °C / 3.6 V** (VDD 1.32 V), derived by
`resolve_bindings` from the grid above over the RX-SE limits: the D− rising
trip with the other pad low, 1.79 V against the 2.0 V ceiling, a relative
margin of 0.105. The next two points are SF / 25 °C / 3.6 V (0.115) and
SF / −40 °C / 3.6 V (0.125).

- [Parameter check, 20261226-103618-a44f251](records/20261226-103618-a44f251.md)
  with [its comparison](records/20261226-103618-a44f251.parameter-check.txt):
  the `sf` corner's mismatch sections with mismatch disabled reproduce the
  grid point's every compared metric, **pass**. The enabled draws
  [20001](records/20261226-110254-a44f251.md) and
  [20002](records/20261226-103619-a44f251.md) (both **pass**) move the
  first-stage transfer curve by 1.535 V: seed 20001 lifts the D+ rising trip
  to 1.81 V and seed 20002 the D− rising trip to 1.81 V, against 1.79 V for
  both pads at the grid point.
- [Binding population, 20261226-110700-a44f251](records/20261226-110700-a44f251.md):
  400 seeds 20001–20400 at SF / 125 °C / 3.6 V / 1.32 V on the `sf` corner's
  mismatch sections: **error**, 394 of 400 seeds complete inside every limit
  (rising trip 1.75–1.81 V, falling trip 1.61–1.67 V, hysteresis 0.14–0.16 V,
  receiver current at most 68 nA) and 6 seeds stop in the simulator, so the
  400 of 400 gate is not met. Seeds 20030, 20133, 20220 and 20329 stop the
  wake transient at the J-to-K edge (2.0 µs), with 1013 rows of `wake.txt`,
  and seeds 20141 and 20356 at the K-to-J edge (2.6 µs), with 1345 rows. In
  all six the eight ramps and the power-up transient complete, and the
  harness fails the seed on the missing wake measurements. This record
  used a 2 ns wake cap through the transitions. For the revised fixture's
  six diagnostic replays and the fleet records that supersede this one,
  see [Timestep collapses](#timestep-collapses-73).

The eight fleet records above are **superseded** by the next eight, taken on
the revised wake fixture: its four pad slews carry 50 ps solver breakpoints,
so no unit stops in the wake transient. The graded readings are unchanged.
Over the 45 grid points every measurement outside the six wake delays equals
the earlier grid's exactly (2272 of 2790) or differs by at most 9.3 × 10⁻¹⁷;
over the 400 nominal seeds that bound is 1.5 × 10⁻¹⁶ and over the 394 seeds
the earlier binding population completed, 7.6 × 10⁻¹⁶. The wake delays are
the only readings that moved, because the breakpoints sample the output
crossing where the 2 ns cap interpolated it: on the grid they now span
0.58–2.10 ns (earlier 0.38–2.06 ns), and the D+ fall into SE0 at
SF / 125 °C / 3.6 V, which read −0.02 ns in the earlier opposing-rail
record, reads 0.61 ns.

Recorded on the batch fleet on 2026-12-26 from `73ac5cf` (IHP-Open-PDK
0.3.0; ngspice 47 and klt 0.10.0 on an `m6i.4xlarge` Spot runner; the
commands above with `--wait-for-capacity 600`, each record superseding the
`a44f251` record of its kind). Seven launches, the negative control five
times and the binding population and parameter check once each, were
refused by the fleet's shared vCPU budget (`batch_no_capacity`, after the
600 s wait) before being admitted on a later attempt; no grid was run
locally:

- [45-point grid, 20261226-135218-73ac5cf](records/20261226-135218-73ac5cf.md):
  **pass**. All 45 points complete inside every RX-SE, wake, SE0 and current
  limit. The rising trip voltage is 1.35–1.79 V and the falling trip voltage
  1.15–1.65 V (both lowest at FS / −40 °C / 3.0 V and highest at SF / 125 °C /
  3.6 V), hysteresis is 0.14–0.26 V, the output is a valid low at 0.8 V (at
  most 2.1 × 10⁻⁵ of VDD) and a valid high at 2.0 V (at least 0.999994),
  the wake-sequence edges reach `rx_dp` / `rx_dm` 0.58–2.10 ns after the pad
  mid-swing, and both rails settled in idle J give (1, 0). The largest
  receiver current is 92 nA on VDD33 and 64 nA on VDD (FF / 125 °C / 3.6 V)
  against the 50 µA budget. The smallest clearance to an RX-SE limit is
  again the rising trip at SF / 125 °C / 3.6 V: 1.79 V, 0.21 V under the
  2.0 V ceiling (then SF / 25 °C / 3.6 V at 0.23 V and SF / −40 °C / 3.6 V
  at 0.25 V). Each unit took 14.9–17.1 s.
- [Opposing rail extremes, 20261226-135432-73ac5cf](records/20261226-135432-73ac5cf.md):
  (3.0 V, 1.32 V) and (3.6 V, 1.08 V) at every corner and temperature, 30
  points listed separately from the grid: **pass**, 30 of 30. The rising
  trip is 1.35–1.79 V and the falling trip 1.13–1.65 V, hysteresis
  0.10–0.24 V, the outputs are valid at 0.8 V and 2.0 V, the delays are
  0.59–1.99 ns, and the receiver current is at most 92 nA on VDD33 and
  64 nA on VDD. The least RX-SE clearance is again the rising trip at
  SF / 125 °C / 3.6 V, 0.21 V under the ceiling, and the lowest falling
  trip is 1.13 V at FS / −40 °C / 3.0 V, 0.33 V above the 0.8 V floor: no
  opposing-rail point has a smaller RX-SE margin than the grid's least.
  `tt_125c_3.60v` completes with trips of 1.73 V and 1.59 V. Each unit took
  15.0–15.8 s.
- [Negative control, 20261226-145118-73ac5cf](records/20261226-145118-73ac5cf.md):
  8 seeds 30001–30008 at TT / 25 °C / 3.3 V with `n_scale` 0.25: **fail**, as
  required, 8 of 8 seeds complete. Rising trips above the 2.0 V ceiling span
  2.01–2.03 V and occur on D+ at all eight seeds and on D− at six; at each
  failing pad the output on the rising ramp at 2.0 V is 4.5 × 10⁻⁸ to
  6.3 × 10⁻⁸ of VDD against the 0.7 floor. Those two limit groups account
  for all 56 violations, the same list as the `a44f251` control. Each unit
  took 15.2–15.8 s.
- [Nominal population, 20261226-135434-73ac5cf](records/20261226-135434-73ac5cf.md):
  400 seeds 10001–10400 at TT / 25 °C / 3.3 V / 1.2 V on the `mos_tt_mismatch`
  and `res_typ_mismatch` sections: **pass**, 400 of 400 seeds complete inside
  every limit. Rising trip 1.53–1.59 V, falling trip 1.35–1.41 V, hysteresis
  0.16–0.20 V, D+ / D− trip offset at most 0.04 V, delays 0.90–1.58 ns and
  receiver current at most 0.32 nA. The job ran 805 s for its 400 units,
  14.9–16.2 s each.

**Binding corner: SF / 125 °C / 3.6 V** (VDD 1.32 V), derived by
`resolve_bindings` from the new grid over the RX-SE limits: the D− rising
trip with the other pad low, 1.79 V against the 2.0 V ceiling, a relative
margin of 0.105. The next two points are SF / 25 °C / 3.6 V (0.115) and
SF / −40 °C / 3.6 V (0.125): the corner the earlier grid selected.

- [Parameter check, 20261226-143402-73ac5cf](records/20261226-143402-73ac5cf.md)
  with [its comparison](records/20261226-143402-73ac5cf.parameter-check.txt):
  the `sf` corner's mismatch sections with mismatch disabled reproduce the
  grid point's every compared metric, **pass**. The comparison text is
  identical to the `a44f251` one, and the disabled unit's four ramp
  waveforms differ from the grid point's by 0 V. The enabled draws
  [20001](records/20261226-135833-73ac5cf.md) and
  [20002](records/20261226-135834-73ac5cf.md) (both **pass**) depart from
  the disabled unit's waveforms by 1.535 V on the D+ ramp and 1.792 V on
  the D− ramp: seed 20001 lifts the D+ rising trip to 1.81 V and seed
  20002 the D− rising trip to 1.81 V, against 1.79 V for both pads at the
  grid point. Each unit took 15.6–16.6 s.
- [Binding population, 20261226-141342-73ac5cf](records/20261226-141342-73ac5cf.md):
  400 seeds 20001–20400 at SF / 125 °C / 3.6 V / 1.32 V on the `sf` corner's
  mismatch sections: **pass**, 400 of 400 seeds complete inside every limit,
  so the 400 of 400 gate is met. Rising trip 1.75–1.81 V, falling trip
  1.61–1.67 V, hysteresis 0.14–0.16 V, delays 0.58–1.89 ns and receiver
  current at most 68 nA. Seeds 20030, 20133, 20220, 20329, 20141 and 20356,
  which stopped the earlier deck at the J-to-K and K-to-J edges, complete:
  seeds 20030 and 20133 lift the D+ rising trip to 1.81 V and seed 20141
  lowers the D− rising trip to 1.77 V, all inside the window. The job ran
  829 s for its 400 units, 15.0–16.4 s each.

**Superseded: "not recorded, the fleet refused every launch".** On
2026-12-24 every launch came back `batch_no_capacity` (0 vCPU in use against
the 224 vCPU shared budget, launch reservations 32 h old, 2am#9936). The
refusal recurred on 2026-12-26 before each run above was admitted. The RX-SE
verdict no longer rests on the nominal point alone: it has the 45 grid points
and the 30 opposing-rail points behind it, and the earlier `error` records
are superseded. The earlier trapezoidal-rule runs on one seed collapsed the
timestep at the resume edge (`gear` carries the nominal unit), which is why
the bench integrates with gear.

## Resistor centring

`design/usb2_fs_rx_se.spice` contains no resistor, so the PDK resistor
mismatch centring ([DR-0006](../../spec/decision-records/DR-0006-resistor-mismatch-centring.md)) does not apply and the records here stand.
