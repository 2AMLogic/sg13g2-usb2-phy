// sg13g2_usb_tx_serializer.v -- SG13G2 Full-Speed transmit path on clk_48m.
//
// Local integration layer (spec/target-spec.md IF-BYTE, IF-TX, FS-CODEC,
// FS-FRAME). One 12 Mb/s bit is four clk_48m cycles, so the bit strobe is a
// /4 divide of the single 48 MHz reference. Sky130's rtl/usb_tx_serializer.v
// hard-codes a /12 divide of a 144 MHz clock and is not imported; the packet
// framer, bit stuffer and NRZI encoder it wires live in rtl/common/.
// The stuffer counts the final SYNC one as required by FS-CODEC.
//
// UTMI TX handshake: a byte is accepted on the rising edge with TxValid and
// TxReady high and is held in one register until the framer's byte slot.
// TxReady is low while the register is full. After TxValid drops, the
// serializer holds off the next packet until the framer releases the bus.
//
// Bus reset (BUS-RESET): `abort` drops the packet in flight. The byte
// register is cleared and the driver released at once, and the framer,
// seeing its byte stream end, runs through its EOP to IDLE unseen. No byte
// is accepted and the line stays released until the framer is back in IDLE
// and `abort` is low, so the next packet starts from a clean framer and
// codec whatever the controller held on the interface.
`default_nettype none

module sg13g2_usb_tx_serializer (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       start_allowed,
    input  wire       abort,
    output wire       tx_busy,

    input  wire       TxValid,
    output wire       TxReady,
    input  wire [7:0] DataOut,

    output wire       tx_drive_en,
    output wire       tx_oe,
    output wire       tx_dp,
    output wire       tx_dn
);

    localparam integer BIT_DIV = 4;

    reg [1:0] div_cnt;
    wire      bit_stb = (div_cnt == BIT_DIV - 1);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            div_cnt <= 2'd0;
        end else if (bit_stb) begin
            div_cnt <= 2'd0;
        end else begin
            div_cnt <= div_cnt + 2'd1;
        end
    end

    reg       hold_full;
    reg [7:0] hold_byte;
    reg       end_pending;
    reg       aborted;

    wire framer_txvalid = hold_full;
    wire framer_txready;
    wire framer_tx_oe, framer_tx_drive_en, framer_tx_dp, framer_tx_dn;
    wire framer_accept  = bit_stb && framer_txready && framer_txvalid;
    wire abort_hold    = abort || aborted;

    // Ready only once the byte register is out of reset: while rst_n is
    // low the flags below read as empty, but a byte offered then is lost.
    reg out_of_reset;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) out_of_reset <= 1'b0;
        else        out_of_reset <= 1'b1;
    end

    // A new packet waits for idle J and an awake PHY. Once on the wire,
    // its remaining bytes can transfer during any driven line state.
    assign TxReady = out_of_reset && !hold_full && !end_pending && !abort_hold
                     && (start_allowed || framer_tx_oe);
    assign tx_busy = hold_full || framer_tx_oe;

    // The abort is remembered until the framer has finished its tail, so a
    // bus reset shorter than that tail cannot put the remnant on the wire.
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            aborted <= 1'b0;
        end else if (abort) begin
            aborted <= 1'b1;
        end else if (!framer_tx_oe && !hold_full) begin
            aborted <= 1'b0;
        end
    end

    // Drain an accepted byte even if its packet has ended at UTMI. Keep
    // the slot empty afterward so the framer sees the boundary on its
    // next byte request.
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            end_pending <= 1'b0;
        end else if (!hold_full && !framer_tx_oe) begin
            end_pending <= 1'b0;
        end else if (!TxValid) begin
            end_pending <= 1'b1;
        end
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            hold_full <= 1'b0;
            hold_byte <= 8'h00;
        end else if (abort) begin
            hold_full <= 1'b0;
        end else if (TxValid && TxReady) begin
            hold_byte <= DataOut;
            hold_full <= 1'b1;
        end else if (framer_accept) begin
            hold_full <= 1'b0;
        end
    end

    wire nrzi_bit_stb, nrzi_sof, nrzi_bypass, nrzi_bit_in, nrzi_level;
    wire stuff_bit_stb, stuff_sof, stuff_bypass, stuff_bit_in;
    wire stuff_bit_out, stuff_consume, stuff_pending_after;

    usb_tx_framer u_framer (
        .clk      (clk),
        .rst_n    (rst_n),
        .bit_stb  (bit_stb),

        .TxValid  (framer_txvalid),
        .TxReady  (framer_txready),
        .DataOut  (hold_byte),
        .OpMode   (2'b00),

        .nrzi_bit_stb (nrzi_bit_stb),
        .nrzi_sof     (nrzi_sof),
        .nrzi_bypass  (nrzi_bypass),
        .nrzi_bit_in  (nrzi_bit_in),
        .nrzi_level   (nrzi_level),

        .stuff_bit_stb       (stuff_bit_stb),
        .stuff_sof           (stuff_sof),
        .stuff_bypass        (stuff_bypass),
        .stuff_bit_in        (stuff_bit_in),
        .stuff_bit_out       (stuff_bit_out),
        .stuff_consume       (stuff_consume),
        .stuff_pending_after (stuff_pending_after),

        .tx_drive_en (framer_tx_drive_en),
        .tx_oe       (framer_tx_oe),
        .tx_dp       (tx_dp),
        .tx_dn       (tx_dn)
    );

    assign tx_oe       = framer_tx_oe && !abort_hold;
    assign tx_drive_en = framer_tx_drive_en && !abort_hold;

    usb_bit_stuffer #(
        .COUNT_SYNC_ONE (1'b1)
    ) u_stuffer (
        .clk    (clk),
        .rst_n  (rst_n),
        .bit_stb(stuff_bit_stb),
        .bypass (stuff_bypass),
        .sof    (stuff_sof),
        .bit_in (stuff_bit_in),

        .bit_out             (stuff_bit_out),
        .consume             (stuff_consume),
        .stuff_pending_after (stuff_pending_after)
    );

    usb_nrzi_encoder u_nrzi (
        .clk    (clk),
        .rst_n  (rst_n),
        .bit_stb(nrzi_bit_stb),
        .bypass (nrzi_bypass),
        .sof    (nrzi_sof),
        .bit_in (nrzi_bit_in),

        .level_out (nrzi_level)
    );

endmodule

`default_nettype wire
