# tx-powerup — released state while VDD33 ramps with VDD absent

The interface section of `spec/target-spec.md` gives the analog macro "a
high-impedance default during power-up". `tx-off` ramps both rails together
with the pads forced by ideal sources, so it cannot see a driver that turns
on while the 1.2 V rail is still down. This bench does.

VDD stays at 0 V while VDD33 rises from zero to the grid voltage in 1 µs,
1 ms and 100 ms. Each pad carries 15 kΩ and 50 pF to ground. Every ramp
runs twice from its own DC operating point with a 1.5 kΩ pull-up to a
fixed 3.3 V source, first on D+ and then on D−. A released pad follows its
load to 3.0 V or 0 V. Through the entire transient the pulled-up pad must
stay at or above 2.8 V and the other pad at or below 0.3 V. This gives
each pad an opposing load for either a stuck sink or a stuck source.

The grid covers five MOS corners, three temperatures and three VDD33
values. The reverse supply order (VDD first with the host pull-up present)
and device mismatch remain untested.

From `sim/`, run the grid with `python3 -m sg13g2.campaign run tx-powerup`.
To replay the stuck-driver negative control at TT / 25 °C / 3.3 V, run the
command below. It connects D− to ground through 33 Ω once VDD33 rises
past 0.85 V. The expected exit status is 1 with three `pad_m_min_*`
violations, one per ramp.

```sh
python3 - <<'PYCONTROL'
from sg13g2.campaign import run

raise SystemExit(run(
    "tx-powerup", backend="local", corner_names=["tt"], temps=[25], supplies=[3.3],
    point_params={"tt_25c_3.30v": {"stuck_dm_low": 1}},
    subset_reason="Nominal D- stuck-low negative control with both pull-up orientations.",
))
PYCONTROL
```

## Both pull-up orientations at TT / 25 °C / 3.3 V

The intact DUT passed all twelve pad checks. With either pad pulled up,
its minimum was 3.000 V (rounded to 1 mV) and the other pad peaked at
18.3 mV or less. With the stuck-low path enabled, the six checks with
the pull-up on D+ still passed. With the pull-up on D−, its minimum was
70.9 mV, 66.2 mV and 70.8 mV on the 1 µs, 1 ms and 100 ms ramps.
These are single-point runs. The two-orientation fleet grid is pending.
[Intact DUT](records/20261229-063009-b8e6aeb.md) ·
[Stuck-low control](records/20261229-063028-b8e6aeb.md)

## Earlier records with the pull-up on D+ only

| Record | DUT | Result |
|---|---|---|
| [`20261228-205650-d7a5cee`](records/20261228-205650-d7a5cee.md) | `688824b8`, with the supply detector | **pass**, 45/45: D− at most 63 mV, D+ at least 2.9997 V |
| [`20261228-204117-a634505`](records/20261228-204117-a634505.md) | `86a9716a`, the netlist before this change | **error**: fails at SF / 125 °C on the 100 ms ramp (D− 2.00 V at 3.0 V, 2.76 V at 3.3 V); the 3.6 V point did not converge |
| [`20261228-203823-ce7e1a0`](records/20261228-203823-ce7e1a0.md) | `ac0019ab`, `XNC` gate buffer without the detector | **error**: D− up to 3.59 V, failing at 36, 35 and 23 points on the three ramps; one point did not converge |

The last two records reproduce the earlier enable-latch defect with the
D+ pull-up fitted.
