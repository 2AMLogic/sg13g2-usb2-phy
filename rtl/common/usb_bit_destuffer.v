// usb_bit_destuffer.v -- bit destuffing (issue #13, block 3b), mirroring
// the TX path's stuffer. USB 2.0 Spec Rev 2.0 section 7.1.9: a '0' is
// inserted after every six consecutive '1's before NRZI encoding: this
// module removes it. A **seventh** consecutive '1' (i.e. a '1' where the
// mandatory stuffed '0' was required) is a bit-stuff violation and pulses
// `stuff_err` -- consumed by usb_rx_framer.v to assert `RxError` and abort
// the packet, rather than silently forwarding a corrupted byte stream (the
// acceptance criterion this module exists to satisfy). Mirrors
// verification/usbfs/stuffing.py's `destuff()`.
//
// While `enable` is low, decoded bits pass through for the framer to
// search for SYNC. The counter holds its initial value throughout the
// search, so idle bits never accumulate. The default initial value is
// zero. SG13G2 enables COUNT_SYNC_ONE to include the last SYNC bit per
// FS-CODEC. The first enabled strobe then processes the first data bit.
//
// Domain: 144 MHz recovery clock.
`default_nettype none

module usb_bit_destuffer #(
    parameter COUNT_SYNC_ONE = 1'b0
) (
    input  wire clk_144,
    input  wire rst_144_n,

    input  wire enable,      // usb_rx_framer.v's rx_active (SOP..EOP)

    input  wire data_strobe,
    input  wire data_bit,

    output reg  bit_valid,   // pulses for a genuine (non-stuffed) data bit
    output reg  out_bit,
    output reg  stuff_err    // pulses on a bit-stuff violation
);

    localparam [2:0] INITIAL_RUN = COUNT_SYNC_ONE ? 3'd1 : 3'd0;
    reg [2:0] ones_run;

    always @(posedge clk_144 or negedge rst_144_n) begin
        if (!rst_144_n) begin
            ones_run  <= INITIAL_RUN;
            bit_valid <= 1'b0;
            out_bit   <= 1'b0;
            stuff_err <= 1'b0;
        end else begin
            bit_valid <= 1'b0;
            stuff_err <= 1'b0;
            if (!enable) begin
                // Pass SYNC through and seed the run for the next packet.
                ones_run <= INITIAL_RUN;
                if (data_strobe) begin
                    bit_valid <= 1'b1;
                    out_bit   <= data_bit;
                end
            end else if (data_strobe) begin
                if (ones_run == 3'd6) begin
                    // A stuffed 0 was mandatory here.
                    if (data_bit == 1'b1) begin
                        stuff_err <= 1'b1;  // violation: 7th consecutive 1
                        ones_run  <= 3'd0;
                    end else begin
                        ones_run  <= 3'd0;  // stuff bit consumed, not forwarded
                    end
                end else begin
                    bit_valid <= 1'b1;
                    out_bit   <= data_bit;
                    ones_run  <= (data_bit == 1'b1) ? (ones_run + 3'd1) : 3'd0;
                end
            end
        end
    end

endmodule

`default_nettype wire
