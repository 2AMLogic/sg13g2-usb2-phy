# DR-0005 — Count the final SYNC bit in the reused stuffing modules

Status: RATIFIED on merge

**Decision requested.** Add an opt-in SYNC seed to the Sky130 bit stuffer and
destuffer pinned in `reuse.lock.json`. The SG13G2 integration enables it to
implement the existing FS-CODEC requirement. The rest of the stuffing and
destuffing logic continues to use the pinned modules.

This process record changes no specification row or bound. It requires
independent EE review of the carrying PR head, operator ratification, and a
green `2am/ratification` on that head. See the
[repository ratification procedure](../../CLAUDE.md#sg13g2-usb2-phy--agent-instructions).

## Implementation

At the Sky130 revision pinned in `reuse.lock.json`, both modules start a new
run at the first data bit. SG13G2 counts the final SYNC one, so the first
`0xFF` needs a stuffed zero after the fifth data one. The TX stuffer seeds
the count when consuming the first data bit. The RX destuffer holds a seed
of one while passing SYNC to the framer and uses that count for the first
data bit after lock. A data zero clears either run.

The option defaults to the pinned behavior and is enabled in both SG13G2
integration instances. The upstream hashes remain in the lock. This record
can retire when a compatible upstream revision provides this behavior.

## Verification

`make -C verification smoke` exercises leading ones in both directions.
`make -C verification cocotb` checks the exact wire cells for an initial
`0xFF`, decodes an independently driven `0xFF`, and verifies trailing
stuffing, abort recovery and the full clock-offset matrix. See the
[recorded runs](../../verification/README.md#recorded-runs).
