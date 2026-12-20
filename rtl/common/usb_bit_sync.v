// usb_bit_sync.v -- input synchronization plus the transition-tracking bit
// synchronizer, with falling-edge capture.
//
// DIVERGED COPY (workspace REUSE.md). The master is 2AMLogic/sky130-usb2-phy
// rtl/usb_bit_sync.v at ef284b24ec15caae163c05d7c2505a583d0b526c, whose three
// clocked blocks all use `posedge clk_144` at OVERSAMPLE_RATIO = 12. The
// SG13G2 target specification (IF-CLK, FS-CDR) needs the half-cycle capture
// schedule below; the analytical budget rules out the rising-edge ratio-4
// schedule. No upstream revision provides it. The decision record is
// spec/decision-records/DR-0002-falling-edge-sampler-divergence.md.
//
// Schedule (spec/target-spec.md, "4x sampling architecture"):
//   R0            first rising edge that captures the observed line transition
//   R1 = R0 + 1   rising edge at which the synchronized transition is seen
//   bit j, 0..6   the falling-edge sample after rising edge R0 + 4j + 1
//
// Each edge domain has its own two-flop input synchronizer. Every rising
// edge carries an index. The transition decision records the index of R1 as
// `anchor_index`. A falling-edge sample taken after rising edge c crosses
// its synchronizer and is readable at rising edge c + 2, so the strobe for
// bit j is registered when the running index is 4j + 2 past the anchor.
// `capture_index` reports c, the rising edge whose following falling edge
// supplied the sample. A transition replaces the old schedule, and a
// candidate whose falling-edge level differs from the schedule's line
// state is discarded even before the rising-edge decision arrives.
// After MAX_RUN_BITS captures the schedule stops. Bit stuffing requires
// a transition at least every seven data cells, so the eighth capture
// (bit j = 7) is the cell that carries a stuff-violation to the destuffer;
// a legal stuffed cell re-anchors the schedule instead.
`default_nettype none

module usb_bit_sync #(
    parameter integer OVERSAMPLE_RATIO = 4,
    parameter integer MAX_RUN_BITS     = 8
) (
    input  wire       clk,
    input  wire       rst_n,

    // Raw single-ended line inputs, asynchronous.
    input  wire       dp,
    input  wire       dm,

    // Rising-edge two-flop synchronized line levels, updated every cycle.
    output wire       dp_sync,
    output wire       dm_sync,

    // Recovered bit: one-cycle strobe, the level captured on the falling
    // edge, and whether that sample is a differential J or K state.
    output reg        bit_strobe,
    output reg        bit_level,
    output reg        bit_is_jk,

    // The captured {dp, dm} sample, held until the next strobe.
    output reg        sample_dp,
    output reg        sample_dm,

    // One-cycle pulse on the cycle the rising-edge domain accepts a transition.
    output wire       edge_detect,

    // Rising-edge index of R1 for the current run, and of the falling-edge
    // capture used by the current strobe.
    output wire [4:0] anchor_index,
    output reg  [4:0] capture_index
);

    localparam integer LAST_CAPTURE_OFFSET = OVERSAMPLE_RATIO * (MAX_RUN_BITS - 1) + 2;

    // ---- rising-edge input synchronizer and transition decision ----
    reg dp_r1, dp_r2, dp_r2_d;
    reg dm_r1, dm_r2, dm_r2_d;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            dp_r1   <= 1'b1;
            dp_r2   <= 1'b1;
            dp_r2_d <= 1'b1;
            dm_r1   <= 1'b0;
            dm_r2   <= 1'b0;
            dm_r2_d <= 1'b0;
        end else begin
            dp_r1   <= dp;
            dp_r2   <= dp_r1;
            dp_r2_d <= dp_r2;
            dm_r1   <= dm;
            dm_r2   <= dm_r1;
            dm_r2_d <= dm_r2;
        end
    end

    assign dp_sync = dp_r2;
    assign dm_sync = dm_r2;

    // ---- falling-edge input synchronizer ----
    reg dp_f1, dp_f2;
    reg dm_f1, dm_f2;

    always @(negedge clk or negedge rst_n) begin
        if (!rst_n) begin
            dp_f1 <= 1'b1;
            dp_f2 <= 1'b1;
            dm_f1 <= 1'b0;
            dm_f2 <= 1'b0;
        end else begin
            dp_f1 <= dp;
            dp_f2 <= dp_f1;
            dm_f1 <= dm;
            dm_f2 <= dm_f1;
        end
    end

    // ---- rising-edge index, anchor and capture schedule ----
    reg [4:0] edge_idx;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) edge_idx <= 5'd0;
        else        edge_idx <= edge_idx + 5'd1;
    end

    reg [4:0] anchor;
    reg       run_active;
    reg [1:0] anchor_line;

    // A transient SE0 during a J/K crossover can hit one rising edge.
    // Confirm SE0 on a second sample, retaining R1 from the first sample.
    wire [1:0] rising_line = {dp_r2, dm_r2};
    wire       rising_se0 = (rising_line == 2'b00);
    assign edge_detect = (rising_line != anchor_line) &&
                         (!rising_se0 || {dp_r2_d, dm_r2_d} == 2'b00);

    wire [4:0] schedule_anchor = edge_detect
                                ? edge_idx - (rising_se0 ? 5'd2 : 5'd1)
                                : anchor;
    wire [1:0] schedule_line = edge_detect ? rising_line : anchor_line;
    wire [4:0] offset = edge_idx - schedule_anchor;
    // A qualified SE0 can re-anchor on the same cycle as its first strobe.
    // For J/K, this also rejects a new cell seen by the falling path before
    // the rising path has re-anchored.
    wire       capture_due = (run_active || edge_detect) &&
                             ({dp_f2, dm_f2} == schedule_line) &&
                             (offset >= 2) && (offset <= LAST_CAPTURE_OFFSET)
                             && (((offset - 2) % OVERSAMPLE_RATIO) == 0);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            anchor      <= 5'd0;
            run_active  <= 1'b0;
            anchor_line <= 2'b10;
        end else if (edge_detect) begin
            anchor      <= schedule_anchor;
            run_active  <= 1'b1;
            anchor_line <= rising_line;
        end else if (offset == LAST_CAPTURE_OFFSET + 1) begin
            run_active <= 1'b0;
        end
    end

    assign anchor_index = anchor;

    // ---- strobe: the falling sample after rising edge edge_idx - 2 ----
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            bit_strobe    <= 1'b0;
            bit_level     <= 1'b1;
            bit_is_jk     <= 1'b1;
            sample_dp     <= 1'b1;
            sample_dm     <= 1'b0;
            capture_index <= 5'd0;
        end else begin
            bit_strobe <= capture_due;
            if (capture_due) begin
                bit_level     <= dp_f2;
                bit_is_jk     <= dp_f2 ^ dm_f2;
                sample_dp     <= dp_f2;
                sample_dm     <= dm_f2;
                capture_index <= edge_idx - 5'd2;
            end
        end
    end

endmodule

`default_nettype wire
