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
J (3.8 µs): the pads sit at the levels the bus gives them, J at 15/16.5 of
VDD33 through the pull-up and the host pull-down, K at VDD33. A second
instance on ramped rails carries the same bus bias for the power-up record:
VDD rises at 10.1–10.5 µs, VDD33 at 10.6–11 µs, so 10.5–10.6 µs is VDD at its
rail with VDD33 still at zero (the partial-rail condition). Both analyses use
gear integration; the trapezoidal rule rings on the regenerative node at the
resume edge.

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

## Recorded results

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

**Binding-corner items: not recorded.** `resolve_bindings` accepts only a
grid whose 45 points all completed, so the binding corner is not derived
from this grid, and the `binding`, `one-draw`, `second-draw` and
binding-corner `parameter-check` records were not taken. No corner was chosen
by hand. They wait on #73 and a superseding grid record. Over the 44
completed points the smallest RX-SE clearance is at SF / 125 °C / 3.6 V,
where the selection would land on a complete grid unless the missing point
is worse; that is an observation, not a binding corner.

**Superseded: "not recorded, the fleet refused every launch".** On
2026-12-24 every launch came back `batch_no_capacity` (0 vCPU in use against
the 224 vCPU shared budget, launch reservations 32 h old, 2am#9936). The
refusal recurred on 2026-12-26 before each run above was admitted. The
RX-SE verdict no longer rests on the nominal point alone: it now has 44
completed grid points, 29 completed opposing-rail points and 397 completed
nominal seeds behind it, and it is **not passed**, because one grid point,
one opposing-rail point and three seeds fail in the simulator (#73). The
earlier trapezoidal-rule runs on one seed collapsed the timestep at the
resume edge (`gear` carries the nominal unit), which is why the bench
integrates with gear.
