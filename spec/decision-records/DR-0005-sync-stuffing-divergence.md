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
run at the first data bit. This behavior is non-conformant with USB 2.0
§7.1.9, which includes the final SYNC one in the consecutive-ones count.
The pinned GF180 benches also start stuffing at the first data bit (see
[DR-0004](DR-0004-cocotb-bench-adaptation.md#what-diverges)).
SG13G2 counts the final SYNC one, so the first
`0xFF` needs a stuffed zero after the fifth data one. The TX stuffer seeds
the count when consuming the first data bit. The RX destuffer holds a seed
of one while passing SYNC to the framer and uses that count for the first
data bit after lock. A data zero clears either run.

The option defaults to the pinned behavior and is enabled in both SG13G2
integration instances. The default retains the non-conformant upstream
behavior for compatibility with the pin. The upstream hashes remain in
the lock. The shared correction is tracked in
[sky130-usb2-phy#846](https://github.com/2AMLogic/sky130-usb2-phy/issues/846).
This record can retire when a compatible upstream revision provides the
conformant count.

## Verification

`make -C verification smoke` exercises leading ones in both directions.
`make -C verification cocotb` checks the exact wire cells for an initial
`0xFF`, verifies trailing stuffing and abort recovery, and runs the
nominal-DUT-clock offset matrix described in DR-0004.
The general TX expectations and model-generated RX frames share the
`_stuffed_payload()` adaptation, which passes SYNC and payload together
through the unchanged GF180 stuffing function.

USB 2.0 §7.1.9 gives the stuffing rule used by the
[FS-CODEC verification requirement](../target-spec.md#digital-power-and-physical-targets).
SYNC ends in a one, so five data ones from an initial `0xFF` complete the
run of six. The stuffed zero transitions from K to J, then the remaining
three ones hold J. The directed
`test_loopback_leading_ones_counts_final_sync_one` checks those literal
post-SYNC cells (five K, four J), and
`test_rx_leading_ones_counts_final_sync_one` drives that literal vector
with SYNC and EOP and requires exactly one `0xFF` byte, correct packet
status and no error. These literal assertions bypass the shared stuffing
model. See [USB-IF specification and ECNs](https://www.usb.org/document-library/usb-20-specification)
and the [recorded runs](../../verification/README.md#recorded-runs).
