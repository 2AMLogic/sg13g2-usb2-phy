# PHY specification

- [SG13G2 Full-Speed target specification](target-spec.md) — proposed pad, UTMI, power and area requirements, with a verification method for each row.
- [DR-0001](decision-records/DR-0001-target-spec.md) — proposed partition, reuse boundary, qualification conditions and decisions for EE and market review.
- [DR-0002](decision-records/DR-0002-falling-edge-sampler-divergence.md) — proposed reuse divergence for the falling-edge bit sampler vendored from `sky130-usb2-phy`; changes no specification row.
- [DR-0003](decision-records/DR-0003-reference-clock-eop-divergence.md) — proposed reuse divergence for EOP qualification at the 48 MHz reference clock.
- [DR-0004](decision-records/DR-0004-cocotb-bench-adaptation.md) — reuse divergence (RATIFIED on merge) for the cocotb packet and clock-tolerance benches adapted from `gf180-usb2-phy`. This process record changes no specification row.
- [DR-0005](decision-records/DR-0005-sync-stuffing-divergence.md) — reuse divergence (RATIFIED on merge) for counting the final SYNC bit in the Sky130 stuffing modules. This process record changes no specification row.
