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
//
// Line qualification (IF-RX: the differential bit carries the data level and
// the two single-ended bits qualify SE0 and SE1). Each edge domain selects
// the single-ended pair only once it has agreed on SE0 or SE1 for two
// consecutive samples of its own; until then, and whenever the pair shows
// J or K, the line is the differential level. While the two single-ended
// receivers switch at different instants the pair reads SE0 or SE1 for the
// skew between them; a skew shorter than one reference period reaches at
// most one sample of a domain and never reaches the line. `prefer_se`
// forces the single-ended pair, for suspend, when the differential receiver
// is off. A differential level that is undefined during SE0 is shown on
// the line for at most the one unconfirmed sample.
`default_nettype none

module usb_bit_sync #(
    parameter integer OVERSAMPLE_RATIO = 4,
    parameter integer MAX_RUN_BITS     = 8
) (
    input  wire       clk,
    input  wire       rst_n,

    // Raw receiver outputs, asynchronous.
    input  wire       dp,         // single-ended D+
    input  wire       dm,         // single-ended D-
    input  wire       diff,       // differential data level (D+ > D-)
    input  wire       prefer_se,  // select the single-ended pair unconditionally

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
    reg diff_r1, diff_r2;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            dp_r1   <= 1'b1;
            dp_r2   <= 1'b1;
            dp_r2_d <= 1'b1;
            dm_r1   <= 1'b0;
            dm_r2   <= 1'b0;
            dm_r2_d <= 1'b0;
            diff_r1 <= 1'b1;
            diff_r2 <= 1'b1;
        end else begin
            dp_r1   <= dp;
            dp_r2   <= dp_r1;
            dp_r2_d <= dp_r2;
            dm_r1   <= dm;
            dm_r2   <= dm_r1;
            dm_r2_d <= dm_r2;
            diff_r1 <= diff;
            diff_r2 <= diff_r1;
        end
    end

    // The single-ended pair is selected after two agreeing rising samples.
    wire use_se_r = prefer_se || ((dp_r2 == dm_r2) && (dp_r2_d == dm_r2_d));
    wire [1:0] rising_line = use_se_r ? {dp_r2, dm_r2} : {diff_r2, ~diff_r2};

    assign dp_sync = rising_line[1];
    assign dm_sync = rising_line[0];

    // ---- falling-edge input synchronizer ----
    reg dp_f1, dp_f2, dp_f2_d;
    reg dm_f1, dm_f2, dm_f2_d;
    reg diff_f1, diff_f2;

    always @(negedge clk or negedge rst_n) begin
        if (!rst_n) begin
            dp_f1   <= 1'b1;
            dp_f2   <= 1'b1;
            dp_f2_d <= 1'b1;
            dm_f1   <= 1'b0;
            dm_f2   <= 1'b0;
            dm_f2_d <= 1'b0;
            diff_f1 <= 1'b1;
            diff_f2 <= 1'b1;
        end else begin
            dp_f1   <= dp;
            dp_f2   <= dp_f1;
            dp_f2_d <= dp_f2;
            dm_f1   <= dm;
            dm_f2   <= dm_f1;
            dm_f2_d <= dm_f2;
            diff_f1 <= diff;
            diff_f2 <= diff_f1;
        end
    end

    wire use_se_f = prefer_se || ((dp_f2 == dm_f2) && (dp_f2_d == dm_f2_d));
    wire [1:0] falling_line = use_se_f ? {dp_f2, dm_f2} : {diff_f2, ~diff_f2};

    // ---- rising-edge index, anchor and capture schedule ----
    reg [4:0] edge_idx;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) edge_idx <= 5'd0;
        else        edge_idx <= edge_idx + 5'd1;
    end

    reg [4:0] anchor;
    reg       run_active;
    reg [1:0] anchor_line;

    // The line reaches SE0 only after two agreeing samples, so a transient
    // SE0 during a J/K crossover that hits one rising sample never does. The
    // second-sample confirmation and the retained R1 are kept as before.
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
                             (falling_line == schedule_line) &&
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
                bit_level     <= falling_line[1];
                bit_is_jk     <= falling_line[1] ^ falling_line[0];
                sample_dp     <= falling_line[1];
                sample_dm     <= falling_line[0];
                capture_index <= edge_idx - 5'd2;
            end
        end
    end

endmodule

`default_nettype wire
