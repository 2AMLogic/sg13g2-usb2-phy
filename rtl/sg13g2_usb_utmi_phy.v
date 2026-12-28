// sg13g2_usb_utmi_phy.v -- SG13G2 Full-Speed digital partition.
//
// The SG13G2-facing top (spec/target-spec.md pins and ownership table):
// one clk_48m domain carries the UTMI-style byte interface (IF-BYTE), the
// line-state outputs (IF-STATE), the receiver input qualification (IF-RX),
// the driver controls (IF-TX) and the analog controls (IF-CTRL). This is the
// local integration layer around the vendored PDK-independent modules in
// rtl/common/; it adds the clock and port adapters, the reset synchronizer,
// the attach and suspend controls, and the RX status adapter. Sky130's 144/30 MHz
// integration top and CDC module are not imported.
//
// Receiver qualification (IF-RX): rx_diff carries the data level and the two
// single-ended bits qualify SE0 and SE1, where the differential bit is
// ignored. The three outputs feed the vendored bit synchronizer, which owns
// a two-flop synchronizer on each clock edge and selects the single-ended
// pair only after two agreeing samples on that edge, so a skew between the
// single-ended outputs shorter than one reference period never reaches the
// line as a state.
//
// Packet start is gated here (FS-FRAME, IF-BYTE): no packet starts while
// one is being received, and the next start waits RESPONSE_GUARD_CYCLES
// after reception ends, which keeps an immediate reply at least two
// response bit times past the incoming EOP. Bus reset aborts the packet in
// flight and releases the driver (BUS-RESET).
`default_nettype none

module sg13g2_usb_utmi_phy #(
    parameter integer RESET_DETECT_CYCLES   = 120,      // 2.5 us at 48 MHz
    parameter integer SUSPEND_DETECT_CYCLES = 144_000,  // 3 ms at 48 MHz
    parameter integer MAX_PACKET_CYCLES     = 66_667    // 1.39 ms at 48 MHz
) (
    // IF-CLK
    input  wire       clk_48m,
    input  wire       rst_n,

    // IF-BYTE
    input  wire       TxValid,
    output wire       TxReady,
    input  wire [7:0] DataOut,
    output wire       RxValid,
    output wire [7:0] DataIn,
    output wire       RxActive,
    output wire       RxError,

    // IF-STATE
    output wire [1:0] LineState,
    output wire       bus_reset,
    output wire       suspended,

    // IF-RX
    input  wire       rx_diff,
    input  wire       rx_dp,
    input  wire       rx_dm,

    // IF-TX
    output wire       tx_en,
    output wire       tx_dp,
    output wire       tx_dm,

    // IF-CTRL
    output wire       rpu_en,
    output wire       suspend_en,

    // Integrator's VBUS-qualified attach request.
    input  wire       attach_req
);

    // ---- reset: asynchronous assert, rising-edge-synchronous release ----
    reg [1:0] rst_sync;
    always @(posedge clk_48m or negedge rst_n) begin
        if (!rst_n) rst_sync <= 2'b00;
        else        rst_sync <= {rst_sync[0], 1'b1};
    end
    wire rst_n_48m = rst_sync[1];

    // ---- receiver input qualification (IF-RX) ----
    // The synchronizer selects the differential level while the single-ended
    // pair shows J or K and the pair itself once it has agreed on SE0 or SE1
    // for two samples on either edge, so a skew between rx_dp and rx_dm that
    // is shorter than one reference period never reaches the line as a state.
    // On wake, the pipeline still holds valid pad samples until fresh
    // differential samples arrive. LineState and the framer's SE0 timer share
    // this path.
    reg suspend_latch;

    // ---- bit synchronizer with falling-edge capture ----
    wire        dp_sync, dm_sync;
    wire        bit_strobe, bit_level, bit_is_jk;
    wire        sample_dp, sample_dm;
    wire [4:0]  anchor_index, capture_index;

    // While suspended the differential input follows rx_dp, so that when
    // the single-ended selection is released both chains already agree and
    // the line does not change on the handoff.
    wire diff_in = suspend_latch ? rx_dp : rx_diff;

    usb_bit_sync u_bit_sync (
        .clk           (clk_48m),
        .rst_n         (rst_n_48m),
        .dp            (rx_dp),
        .dm            (rx_dm),
        .diff          (diff_in),
        .prefer_se     (suspend_latch),
        .dp_sync       (dp_sync),
        .dm_sync       (dm_sync),
        .bit_strobe    (bit_strobe),
        .bit_level     (bit_level),
        .bit_is_jk     (bit_is_jk),
        .sample_dp     (sample_dp),
        .sample_dm     (sample_dm),
        .edge_detect   (),
        .anchor_index  (anchor_index),
        .capture_index (capture_index)
    );

    // ---- NRZI decode, destuff, framing ----
    wire data_strobe, data_bit;

    usb_nrzi_decoder u_nrzi_decoder (
        .clk_144     (clk_48m),
        .rst_144_n   (rst_n_48m),
        .bit_strobe  (bit_strobe),
        .bit_level   (bit_level),
        .bit_is_jk   (bit_is_jk),
        .data_strobe (data_strobe),
        .data_bit    (data_bit)
    );

    wire bit_valid, out_bit, stuff_err;
    wire rx_active, rx_error;
    wire bus_reset_detected;

    usb_bit_destuffer #(
        .COUNT_SYNC_ONE (1'b1)
    ) u_bit_destuffer (
        .clk_144     (clk_48m),
        .rst_144_n   (rst_n_48m),
        .enable      (rx_active),
        .data_strobe (data_strobe),
        .data_bit    (data_bit),
        .bit_valid   (bit_valid),
        .out_bit     (out_bit),
        .stuff_err   (stuff_err)
    );

    wire       rx_byte_valid;
    wire [7:0] rx_byte;

    usb_rx_framer #(
        .RESET_DETECT_CYCLES   (RESET_DETECT_CYCLES),
        .MAX_PACKET_CYCLES     (MAX_PACKET_CYCLES)
    ) u_rx_framer (
        .clk_144            (clk_48m),
        .rst_144_n          (rst_n_48m),
        .dp_sync            (dp_sync),
        .dm_sync            (dm_sync),
        .bit_valid          (bit_valid),
        .out_bit            (out_bit),
        .stuff_err          (stuff_err),
        .rx_byte_valid      (rx_byte_valid),
        .rx_byte            (rx_byte),
        .rx_active          (rx_active),
        .rx_error           (rx_error),
        .bus_reset_detected (bus_reset_detected),
        .suspend_detected   ()
    );

    usb_linestate u_linestate (
        .dp_sync    (dp_sync),
        .dm_sync    (dm_sync),
        .line_state (LineState)
    );

    // The framer drops rx_active when it raises rx_error on an abort.
    // Extend the controller-facing active window by one cycle on that edge
    // so the controller can sample the error. Clean EOP timing and internal
    // framing still follow rx_active directly. The same register marks the
    // cycle reception ends for the response guard below.
    reg rx_active_prev;
    always @(posedge clk_48m or negedge rst_n_48m) begin
        if (!rst_n_48m) rx_active_prev <= 1'b0;
        else            rx_active_prev <= rx_active;
    end

    assign RxValid  = rx_byte_valid;
    assign DataIn   = rx_byte;
    assign RxActive = rx_active || (rx_active_prev && rx_error);
    assign RxError  = rx_error;
    assign bus_reset = bus_reset_detected;

    // ---- suspend (IF-CTRL, IF-STATE, BUS-SUSP) ----
    // The retained single-ended receivers detect host resume K or reset SE0
    // even while suspend_en disables the differential receiver bias.
    (* async_reg = "true" *) reg [1:0] se_meta, se_sync;
    reg [1:0] se_sample_valid;
    always @(posedge clk_48m or negedge rst_n_48m) begin
        if (!rst_n_48m) begin
            se_meta <= 2'b10;
            se_sync <= 2'b10;
            se_sample_valid <= 2'b00;
        end else begin
            se_meta <= {rx_dp, rx_dm};
            se_sync <= se_meta;
            se_sample_valid <= {se_sample_valid[0], 1'b1};
        end
    end

    localparam integer IDLE_COUNT_WIDTH = (SUSPEND_DETECT_CYCLES > 0)
                                        ? $clog2(SUSPEND_DETECT_CYCLES + 1) : 1;
    reg [IDLE_COUNT_WIDTH-1:0] idle_cycles;
    wire idle_j = (se_sync == 2'b10);
    wire tx_busy;

    // An accepted transfer wins on the timeout edge. Count a new interval
    // only after the byte register drains and the framer releases the wire.
    always @(posedge clk_48m or negedge rst_n_48m) begin
        if (!rst_n_48m) begin
            idle_cycles   <= 0;
            suspend_latch <= 1'b0;
        end else if (!idle_j || tx_busy || (TxValid && TxReady)) begin
            idle_cycles   <= 0;
            suspend_latch <= 1'b0;
        end else if (idle_cycles == SUSPEND_DETECT_CYCLES[IDLE_COUNT_WIDTH-1:0]) begin
            suspend_latch <= 1'b1;
        end else begin
            idle_cycles <= idle_cycles + 1'b1;
        end
    end

    assign suspend_en = suspend_latch;
    assign suspended  = suspend_latch;

    // ---- attach (IF-CTRL): the integrator's VBUS-qualified request ----
    reg [1:0] attach_sync;
    always @(posedge clk_48m or negedge rst_n_48m) begin
        if (!rst_n_48m) attach_sync <= 2'b00;
        else            attach_sync <= {attach_sync[0], attach_req};
    end

    assign rpu_en = attach_sync[1];

    // ---- response guard (FS-FRAME) ----
    // The wire's EOP SE0->J precedes the cycle rx_active falls by two or
    // three reference periods, and the accepted reply byte needs one more
    // edge before its SYNC launches. Four periods after reception ends put
    // the outgoing SOP at least nine periods, 2.25 bit times, after that
    // edge (the row requires two), and an immediate offer reaches SOP
    // within nine periods of the edge that first samples it (the
    // allocation in "Response turnaround" is ten).
    localparam integer RESPONSE_GUARD_CYCLES = 4;
    // The counter is sized from the value, so changing it cannot truncate it.
    localparam integer GUARD_WIDTH = (RESPONSE_GUARD_CYCLES > 0)
                                   ? $clog2(RESPONSE_GUARD_CYCLES + 1) : 1;
    reg [GUARD_WIDTH-1:0] guard_cnt;
    wire rx_done = rx_active_prev && !rx_active;
    always @(posedge clk_48m or negedge rst_n_48m) begin
        if (!rst_n_48m)            guard_cnt <= 0;
        else if (rx_done)          guard_cnt <= RESPONSE_GUARD_CYCLES[GUARD_WIDTH-1:0];
        else if (guard_cnt != 0)    guard_cnt <= guard_cnt - 1'b1;
    end
    wire guard_over = (guard_cnt == 0) && !rx_active;

    // ---- transmit path ----
    wire framer_tx_drive_en, framer_tx_oe, framer_tx_dp, framer_tx_dn;

    // Wait for a real pad sample to replace the synchronizer's reset J.
    sg13g2_usb_tx_serializer u_tx_serializer (
        .clk           (clk_48m),
        .rst_n         (rst_n_48m),
        .start_allowed (se_sample_valid[1] && idle_j && !suspend_latch && guard_over),
        .abort         (bus_reset_detected),
        .tx_busy       (tx_busy),
        .TxValid       (TxValid),
        .TxReady       (TxReady),
        .DataOut       (DataOut),
        .tx_drive_en   (framer_tx_drive_en),
        .tx_oe         (framer_tx_oe),
        .tx_dp         (framer_tx_dp),
        .tx_dn         (framer_tx_dn)
    );

    assign tx_en = framer_tx_oe & framer_tx_drive_en & ~suspend_latch;
    assign tx_dp = framer_tx_dp;
    assign tx_dm = framer_tx_dn;

endmodule

`default_nettype wire
