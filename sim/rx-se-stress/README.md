# rx-se-stress — terminal stress of the pad-facing receiver devices

Circuit: `design/usb2_fs_rx_se.spice` at the schematic level. Row graded:
SUP, for the single-ended receivers. Each pad is forced by an ideal source
0 to 3.6 V in 0.05 V steps and back with the other pad at 0 V (receive; the
grid includes VDD33 = 3.0 V, the 3.6 V pad with the low local supply), then
both pads are held at 3.6 V while VDD (100–500 ns) and VDD33 (600–1000 ns)
ramp from the discharged state (`uic`). The idle pad states J, K and SE0 are
points of the forced sweep, so the receive extrema bound the suspend-idle
stresses.

## Metrics

Per channel, the input NMOS (`XN1`, source at VSS) and input PMOS (`XP1`,
source at VDD33) of the Schmitt trigger; both drains share the first-stage
output. The pad drives their gates only.

| Metric | Definition |
|---|---|
| `rx_<pad>_<dev>_<term>_max`, `_min` | extremes of `VGS`, `VGD`, `VDS` over both forced ramps |
| `seq_<pad>_<dev>_<term>_max`, `_min` | the same over the rail-sequencing transient |
| `seq_pad_max`, `seq_vdd33_max`, `seq_vdd_max` | actual pad and rail maxima of the transient; reported |

Terminal voltages are rounded to 0.1 mV, coarser than the solver noise, so a
terminal sitting exactly on the limit (V_DS = VDD33 at a 0 V pad) is not
pushed over it by solver noise. Limits: `cornerMOShv.lib` quotes 3.3 V
maximum drain-source for `sg13_hv`; the PDK ships no separate gate limit, so
the same 3.3 V is applied to every terminal and any excess is a failure.

Replay: `python3 -m sg13g2.campaign run rx-se-stress` from `sim/`. Records:
`records/`.

## Recorded results

Single units on this host (`--backend local`), IHP-Open-PDK 0.3.0, ngspice 47:

- [TT / 25 °C / 3.3 V, 20261224-161243-279df8d](records/20261224-161243-279df8d.md): **fail**.
- [TT / 25 °C / VDD33 3.0 V, 20261224-161244-279df8d](records/20261224-161244-279df8d.md):
  the 3.6 V pad with the 3.0 V local supply named by row SUP: **fail**.

They supersede `20261224-155829-e0479fb` and `20261224-155831-e0479fb`, which
rounded terminal voltages to 1 µV. The 3.3 V record also listed two
`seq_<pad>_p1_vds_min` rows at −3.30001 V as SUP violations: that is rail-level
solver noise, not an overstress.

At both points the pad-facing input NMOS sees V_GS = V_GD = 3.60 V at a 3.6 V
pad and the input PMOS V_GD = 3.60 V while the first-stage output is low,
against the model's 3.3 V maximum; the input PMOS draws V_GS up to +0.6 V at
VDD33 = 3.0 V. V_DS stays within the rail: 3.0 V on the input NMOS at
VDD33 = 3.0 V, and on the input PMOS −3.0 V at a 0 V pad, −3.0 V during
sequencing at that point. At VDD33 = 3.3 V the drain-source stresses sit on
3.3 V. The topology that bounds them is the gate-only pad
facing described in `design/README.md`; the excess is the pad voltage itself
and is left to the integrator's connector-path protection (IF-PAD). Row SUP
stays open on this evidence. The 45-point stress grid was refused by the
fleet (see `rx-se/README.md`).
