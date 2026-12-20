# PHY specification

- [SG13G2 Full-Speed target specification](target-spec.md) — proposed pad, UTMI, power and area requirements, with a verification method for each row.
- [DR-0001](decision-records/DR-0001-target-spec.md) — proposed partition, reuse boundary, qualification conditions and decisions for EE and market review.
- [DR-0002](decision-records/DR-0002-falling-edge-sampler-divergence.md) — proposed reuse divergence for the falling-edge bit sampler vendored from `sky130-usb2-phy`; changes no specification row.
- [DR-0003](decision-records/DR-0003-reference-clock-eop-divergence.md) — proposed reuse divergence for EOP qualification at the 48 MHz reference clock.
- [DR-0005](decision-records/DR-0005-sync-stuffing-count-divergence.md) — proposed reuse divergence that opens the stuffing count on the final SYNC one in the vendored bit stuffer and destuffer; changes no specification row.
