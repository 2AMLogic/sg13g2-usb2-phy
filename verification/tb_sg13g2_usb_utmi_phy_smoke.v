// tb_sg13g2_usb_utmi_phy_smoke.v -- nominal 48 MHz Icarus smoke bench for the
// SG13G2 digital partition (issue #7).
//
// Drives the SG13G2-facing top through UTMI TX and independent RX wire
// packets, then exercises suspend, bus reset and attach. It checks:
//   - TX: SYNC, bit-stuffed NRZI payload and EOP on tx_en/tx_dp/tx_dm with
//     exactly four clk_48m cycles per 12 Mb/s bit, and one byte accepted per
//     rising edge with TxValid and TxReady high.
//   - RX: decoded bytes and packet status for a wire packet whose timing is
//     generated from real delays, independent of clk_48m.
//   - Stuffing count: both wire models open the count on the final SYNC one
//     (FS-CODEC). A packet opening with 0xFF is checked on TX and on an
//     independently driven RX vector as five K cells then four J cells after
//     SYNC, and a final run of six ones is sent with its stuffed zero before
//     EOP and received without it.
//   - Capture schedule: each strobe's sample equals the line at the falling
//     edge after rising edge capture_index, capture_index is 4j past the
//     anchor for j = 0..7, the anchor's R0 is the first rising edge after the
//     wire transition, and every cell of the packet is captured exactly once.
// Includes closely spaced TX offers, an RX phase re-anchor, short EOP and
// transient SE0, TX at suspend entry, and offers held through host resume
// and hardware reset release while the host drives K.
//
// Replay: make -C verification smoke
`timescale 1ns/1ps
`default_nettype none

module tb_sg13g2_usb_utmi_phy_smoke;

    localparam real    CLK_PERIOD_NS = 20.8333333;
    localparam real    BIT_PERIOD_NS = 4.0 * CLK_PERIOD_NS;
    localparam real    TMAX_NS       = 21.136;
    localparam integer MAX_CELLS     = 512;
    localparam integer MAX_CYCLES    = 4096;
    localparam integer TX_N          = 4;
    localparam integer TX_PACKETS    = 8;
    localparam integer RX_N          = 4;

    // wire cells are {dp, dm}; LineState is {D-, D+}
    localparam [1:0] SE0 = 2'b00;
    localparam [1:0] K   = 2'b01;
    localparam [1:0] J   = 2'b10;
    localparam [1:0] LS_J   = 2'b01;
    localparam [1:0] LS_K   = 2'b10;
    localparam [1:0] LS_SE0 = 2'b00;

    reg        clk_48m = 1'b0;
    reg        rst_n = 1'b0;
    reg        TxValid = 1'b0;
    reg  [7:0] DataOut = 8'h00;
    wire       TxReady;
    wire       RxValid;
    wire [7:0] DataIn;
    wire       RxActive;
    wire       RxError;
    wire [1:0] LineState;
    wire       bus_reset;
    wire       suspended;
    reg        disabled_diff = 1'b1;
    reg        rx_dp = 1'b1;
    reg        rx_dm = 1'b0;
    wire       tx_en;
    wire       tx_dp;
    wire       tx_dm;
    wire       rpu_en;
    wire       suspend_en;
    wire       rx_diff = suspend_en ? disabled_diff : rx_dp;
    reg        attach_req = 1'b0;

    sg13g2_usb_utmi_phy dut (
        .clk_48m     (clk_48m),
        .rst_n       (rst_n),
        .TxValid     (TxValid),
        .TxReady     (TxReady),
        .DataOut     (DataOut),
        .RxValid     (RxValid),
        .DataIn      (DataIn),
        .RxActive    (RxActive),
        .RxError     (RxError),
        .LineState   (LineState),
        .bus_reset   (bus_reset),
        .suspended   (suspended),
        .rx_diff     (rx_diff),
        .rx_dp       (rx_dp),
        .rx_dm       (rx_dm),
        .tx_en       (tx_en),
        .tx_dp       (tx_dp),
        .tx_dm       (tx_dm),
        .rpu_en      (rpu_en),
        .suspend_en  (suspend_en),
        .attach_req  (attach_req)
    );

    always #(CLK_PERIOD_NS / 2.0) clk_48m = ~clk_48m;

    // ---- bookkeeping ----
    integer errors = 0;
    integer checks = 0;

    task check(input cond, input [8*96-1:0] label);
        begin
            checks = checks + 1;
            if (cond !== 1'b1) begin
                errors = errors + 1;
                $display("FAIL @ %0.3f ns: %0s", $realtime, label);
            end
        end
    endtask

    // Check every sample of a long interval and report a single result.
    task check_reset_level(input integer cycles, input expected, input [8*96-1:0] label);
        reg matched;
        begin
            matched = 1'b1;
            repeat (cycles) begin
                @(negedge clk_48m);
                matched = matched && (bus_reset === expected);
            end
            check(matched, label);
        end
    endtask

    function [1:0] sync_state(input integer g);
        begin
            sync_state = ((g == 7) || ((g % 2) == 0)) ? K : J;
        end
    endfunction

    reg [7:0] tx_bytes [0:TX_N-1];
    reg [7:0] rx_bytes [0:RX_N-1];

    // ---- rising-edge monitor: index times, strobe association, anchors ----
    real    rise_time [0:31];
    real    fall_time [0:31];
    reg     fall_dp   [0:31];
    reg     fall_dm   [0:31];
    real    t_pos, t_neg;
    real    last_reset_edge;
    reg     fdp_v, fdm_v;
    reg [1:0] rising_sample;
    integer different_edge_samples = 0;
    integer edge_i, cap_i, cell_i, r0_i, k_i, m_i;

    reg  [4:0] prev_anchor = 5'd0;
    reg       prev_edge_detect = 1'b0;
    integer   j_expected = 0;
    integer   strobe_total = 0;

    real    wire_trans_t [0:8191];
    integer wire_trans_n = 0;

    reg     [1:0] seq [0:MAX_CELLS-1];
    integer      seq_n = 0;
    integer      cell_count [0:MAX_CELLS-1];
    real         cell_start [0:MAX_CELLS-1];
    integer      cells_started = 0;
    reg          rx_window_active = 1'b0;
    real         rx_window_start = 0.0;
    real         rx_window_end = 0.0;

    always @(posedge clk_48m) begin
        t_pos = $realtime;
        if (!dut.rst_n_48m) last_reset_edge = t_pos;
        rising_sample = {rx_dp, rx_dm};
        #1;
        edge_i = (dut.u_bit_sync.edge_idx - 5'd1) & 5'd31;
        rise_time[edge_i] = t_pos;
        if (dut.rst_n_48m) begin
            if (prev_edge_detect) begin
                prev_anchor = dut.u_bit_sync.anchor_index;
                r0_i = (prev_anchor - 5'd1) & 5'd31;
                k_i = -1;
                for (m_i = 0; m_i < wire_trans_n; m_i = m_i + 1)
                    if (wire_trans_t[m_i] <= rise_time[r0_i]) k_i = m_i;
                check(k_i >= 0, "anchor has a wire transition at or before R0");
                // A level already present during reset can create an anchor
                // when sampled for the first time after release.
                if (k_i >= 0 && wire_trans_t[k_i] > last_reset_edge)
                    check(rise_time[(r0_i - 1) & 31] < wire_trans_t[k_i],
                          "R0 = anchor_index - 1 is the first rising edge after the wire transition");
                j_expected = 0;
            end
            if (dut.bit_strobe) begin
                cap_i = dut.capture_index;
                check(dut.u_bit_sync.sample_dp == fall_dp[cap_i[4:0]],
                      "strobe level is the falling-edge sample after rising edge capture_index (dp)");
                check(dut.u_bit_sync.sample_dm == fall_dm[cap_i[4:0]],
                      "strobe level is the falling-edge sample after rising edge capture_index (dm)");
                check((((cap_i - prev_anchor) & 31) == ((4 * j_expected) & 31)) && (j_expected < 8),
                      "capture_index is 4j past anchor_index for j = 0..7");
                strobe_total = strobe_total + 1;
                if (rx_window_active && (fall_time[cap_i] >= rx_window_start)
                    && (rx_window_end == 0.0 || fall_time[cap_i] < rx_window_end)) begin
                    cell_i = cells_started - 1;
                    while (cell_i > 0 && fall_time[cap_i] < cell_start[cell_i])
                        cell_i = cell_i - 1;
                    cell_count[cell_i] = cell_count[cell_i] + 1;
                    check({dut.sample_dp, dut.sample_dm} == seq[cell_i],
                          "captured line state matches the transmitted cell");
                end
                j_expected = j_expected + 1;
            end
            prev_edge_detect = dut.u_bit_sync.edge_detect;
        end
    end

    always @(rx_dp or rx_dm) begin
        if (wire_trans_n < 8192) begin
            wire_trans_t[wire_trans_n] = $realtime;
            wire_trans_n = wire_trans_n + 1;
        end
    end

    // ---- falling-edge monitor: capture instants, TX wire, RX status ----
    reg  [1:0] tx_line [0:TX_PACKETS-1][0:MAX_CYCLES-1];
    integer   tx_line_n [0:TX_PACKETS-1];
    integer   tx_starts = 0;
    integer   tx_ends = 0;
    reg       prev_tx_en = 0;
    integer   rx_n = 0;
    reg [7:0]  rx_got [0:RX_N-1];
    reg        rx_error_seen = 1'b0;
    reg        rx_error_after_sop = 1'b0;
    reg        rx_sop_passed = 1'b0;
    reg        rx_waiting_for_fault = 1'b0;
    reg        rx_fault_reported = 1'b0;
    reg        prev_rxactive = 1'b0;
    real       rxactive_rise_t = 0.0;
    real       rxactive_fall_t = 0.0;

    always @(negedge clk_48m) begin
        t_neg = $realtime;
        fdp_v = rx_dp;
        fdm_v = rx_dm;
        #1;
        cap_i = (dut.u_bit_sync.edge_idx - 5'd1) & 5'd31;
        fall_time[cap_i] = t_neg;
        fall_dp[cap_i] = fdp_v;
        fall_dm[cap_i] = fdm_v;
        // A wire transition between reference edges makes the two
        // candidate edge samples different.
        if (rx_window_active && rising_sample != {fdp_v, fdm_v}) begin
            different_edge_samples = different_edge_samples + 1;
            check({dut.u_bit_sync.dp_f1, dut.u_bit_sync.dm_f1} == {fdp_v, fdm_v},
                  "data synchronizer first stage samples at the falling edge");
        end
        if (tx_en) begin
            if (!prev_tx_en) tx_starts = tx_starts + 1;
            if (tx_ends < TX_PACKETS && tx_line_n[tx_ends] < MAX_CYCLES) begin
                tx_line[tx_ends][tx_line_n[tx_ends]] = {tx_dp, tx_dm};
                tx_line_n[tx_ends] = tx_line_n[tx_ends] + 1;
            end
        end else if (prev_tx_en) begin
            tx_ends = tx_ends + 1;
        end
        prev_tx_en = tx_en;
        if (RxValid) begin
            check(RxActive, "RxValid only while RxActive");
            if (rx_n < RX_N) rx_got[rx_n] = DataIn;
            rx_n = rx_n + 1;
        end
        if (RxError) rx_error_seen = 1'b1;
        if (RxActive && !prev_rxactive) begin
            rxactive_rise_t = t_neg;
            rx_sop_passed = 1'b1;
        end
        if (rx_sop_passed && RxError) rx_error_after_sop = 1'b1;
        // Once the faulty cell starts, only this uninterrupted active
        // interval may report its error to the controller.
        if (rx_waiting_for_fault && (RxError || !RxActive)) begin
            rx_fault_reported = RxActive && RxError;
            rx_waiting_for_fault = 1'b0;
        end
        if (!RxActive && prev_rxactive) rxactive_fall_t = t_neg;
        prev_rxactive = RxActive;
    end

    // ---- UTMI TX driver: one byte per rising edge with TxValid and TxReady ----
    integer tx_accept_n = 0;

    always @(posedge clk_48m)
        if (TxValid && TxReady) tx_accept_n = tx_accept_n + 1;

    task tx_offer_byte(input [7:0] data);
        begin
            @(negedge clk_48m);
            #2;
            TxValid = 1'b1;
            DataOut = data;
            @(posedge clk_48m);
            while (TxReady !== 1'b1) @(posedge clk_48m);
        end
    endtask

    task tx_end_packet;
        begin
            @(negedge clk_48m);
            #2;
            TxValid = 1'b0;
        end
    endtask

    task tx_check_packet(input integer packet, input integer byte_count);
        integer g, i, nb, level, ones, bitv, b;
        reg [1:0] s;
        reg [1:0] st [0:MAX_CELLS-1];
        reg [0:TX_N*8+16] bits;
        integer bits_n;
        begin
            check(tx_line_n[packet] % 4 == 0, "TX line driven for a whole number of four-cycle bits");
            nb = tx_line_n[packet] / 4;
            check(nb >= 12, "TX packet has SYNC, payload and EOP");
            if (nb < 12) disable tx_check_packet;
            for (g = 0; g < nb; g = g + 1) begin
                for (i = 1; i < 4; i = i + 1)
                    check(tx_line[packet][4*g + i] == tx_line[packet][4*g], "four reference cycles per TX bit");
                st[g] = tx_line[packet][4*g];
            end
            for (g = 0; g < 8; g = g + 1)
                check(st[g] == sync_state(g), "TX SYNC is KJKJKJKK");
            for (g = 0; g < nb; g = g + 1)
                check(st[g] != 2'b11, "TX never drives SE1");
            check((st[nb-3] == SE0) && (st[nb-2] == SE0) && (st[nb-1] == J), "TX EOP is SE0, SE0, J");
            level = 0;
            // The final SYNC one opens the stuffing count.
            ones = 1;
            bits_n = 0;
            for (g = 8; g < nb - 3; g = g + 1) begin
                s = st[g];
                check((s == J) || (s == K), "TX payload bit is J or K");
                bitv = ((s == J) == (level == 1)) ? 1 : 0;
                level = (s == J) ? 1 : 0;
                if (ones == 6) begin
                    check(bitv == 0, "TX stuff bit is a zero");
                    ones = 0;
                end else begin
                    bits[bits_n] = bitv[0];
                    bits_n = bits_n + 1;
                    ones = (bitv == 1) ? ones + 1 : 0;
                end
            end
            check(ones != 6, "TX emits any pending stuff bit before EOP");
            check(bits_n == byte_count * 8, "TX payload bit count after destuffing");
            for (i = 0; i < byte_count; i = i + 1) begin
                b = 0;
                for (g = 0; g < 8; g = g + 1)
                    if (bits[8*i + g]) b = b | (1 << g);
                check(b == tx_bytes[i], "TX payload byte on the wire, LSB first");
            end
            $display("TX packet %0d: %0d bits on the wire (%0d payload bits before destuff), %0d cycles",
                     packet + 1, nb, nb - 11, tx_line_n[packet]);
        end
    endtask

    // FS-CODEC opens the stuffing count on the final SYNC one. A packet
    // opening with 0xFF holds K for the five cells after SYNC, turns to J
    // at the stuffed zero and holds J for four cells. Checked on the
    // captured cells, independent of the decoder in tx_check_packet.
    task tx_check_leading_ones(input integer packet);
        integer g;
        begin
            for (g = 8; g < 13; g = g + 1)
                check(tx_line[packet][4*g] == K, "TX 0xFF after SYNC holds K for five cells");
            for (g = 13; g < 17; g = g + 1)
                check(tx_line[packet][4*g] == J, "TX 0xFF after SYNC turns to J at the stuffed zero");
        end
    endtask

    // ---- independent RX wire generator ----
    task rx_drive(input [1:0] state, input real ns);
        begin
            rx_dp = state[1];
            rx_dm = state[0];
            #ns;
        end
    endtask

    // Stuff-violation control: replace the first stuffed zero by a one.
    reg     corrupt_stuff = 1'b0;
    integer corrupt_cell = -1;

    task rx_build_packet(input integer n, input bit short_eop);
        integer b, i, bitv, ones, level;
        begin
            seq_n = 0;
            corrupt_cell = -1;
            for (i = 0; i < 8; i = i + 1) begin
                seq[seq_n] = sync_state(i);
                seq_n = seq_n + 1;
            end
            level = 0;
            // The final SYNC one opens the stuffing count.
            ones = 1;
            for (b = 0; b < n; b = b + 1) begin
                for (i = 0; i < 8; i = i + 1) begin
                    bitv = rx_bytes[b][i];
                    if (ones == 6) begin
                        if (corrupt_stuff && corrupt_cell < 0) corrupt_cell = seq_n;
                        else level = (level == 1) ? 0 : 1;
                        seq[seq_n] = (level == 1) ? J : K;
                        seq_n = seq_n + 1;
                        ones = 0;
                    end
                    if (bitv == 0) level = (level == 1) ? 0 : 1;
                    seq[seq_n] = (level == 1) ? J : K;
                    seq_n = seq_n + 1;
                    ones = (bitv == 1) ? ones + 1 : 0;
                end
            end
            // A final run of six ones owes a stuffed zero before EOP.
            if (ones == 6) begin
                level = (level == 1) ? 0 : 1;
                seq[seq_n] = (level == 1) ? J : K;
                seq_n = seq_n + 1;
            end
            seq[seq_n] = SE0; seq_n = seq_n + 1;
            if (!short_eop) begin
                seq[seq_n] = SE0; seq_n = seq_n + 1;
            end
            seq[seq_n] = J;   seq_n = seq_n + 1;
        end
    endtask

    // Drive the prepared `seq` cells from a rising edge plus `phase_frac`
    // of a clock and check `n` received bytes. `recovery` marks the packet
    // after an abort: the inherited framer holds RxError until the next
    // start of packet, so only the packet itself must be free of error.
    task rx_play_packet(input integer n, input real phase_frac, input bit reanchor_case,
                        input bit short_eop, input bit crossover_se0, input bit recovery);
        integer i;
        real cell_ns, t_eop_j, t_done;
        begin
            for (i = 0; i < MAX_CELLS; i = i + 1) cell_count[i] = 0;
            rx_n = 0;
            rx_error_seen = 1'b0;
            rx_error_after_sop = 1'b0;
            rx_sop_passed = 1'b0;
            rxactive_rise_t = 0.0;
            rxactive_fall_t = 0.0;
            @(posedge clk_48m);
            #(CLK_PERIOD_NS * phase_frac);
            wire_trans_n = 0;
            rx_window_start = $realtime;
            rx_window_end = 0.0;
            cells_started = 0;
            rx_window_active = 1'b1;
            for (i = 0; i < seq_n; i = i + 1) begin
                cell_start[i] = $realtime;
                cells_started = i + 1;
                cell_ns = BIT_PERIOD_NS;
                // Move the cell-2 SYNC transition past a rising edge
                // without moving subsequent transitions or the mean rate.
                if (reanchor_case && i == 1) cell_ns = cell_ns + 2.0;
                if (reanchor_case && i == 2) cell_ns = cell_ns - 2.0;
                if (short_eop && seq[i] == SE0) cell_ns = 82.0;
                if (crossover_se0 && i == 13) begin
                    check(seq[i-1] == K && seq[i] == J, "transient ends in J during a K-to-J crossover");
                    check(RxActive, "receiver is active before the crossover");
                    rx_drive(SE0, 14.0);
                    cell_ns = cell_ns - 14.0;
                end
                rx_drive(seq[i], cell_ns);
            end
            rx_window_end = $realtime;
            repeat (40) @(negedge clk_48m);
            #2;
            rx_window_active = 1'b0;
            check(rx_n == n, "RX byte count");
            for (i = 0; i < n; i = i + 1)
                check((i < rx_n) && (rx_got[i] == rx_bytes[i]), "RX payload byte, LSB first");
            if (recovery)
                check(!rx_error_after_sop, "no RxError from SOP on the packet after an abort");
            else
                check(!rx_error_seen, "no RxError on a valid packet");
            for (i = 0; i < seq_n; i = i + 1)
                check(cell_count[i] == 1, "exactly one recovered strobe for every cell of the packet");
            check((rxactive_rise_t > rx_window_start + 7 * BIT_PERIOD_NS) &&
                  (rxactive_rise_t < rx_window_start + 10 * BIT_PERIOD_NS), "RxActive rises after SYNC");
            t_eop_j = cell_start[seq_n - 1];
            // The controller observes the falling-edge monitor's inactive
            // value on the following rising reference edge.
            t_done = rxactive_fall_t + CLK_PERIOD_NS / 2.0;
            check((t_done >= t_eop_j) && (t_done - t_eop_j <= 6.0 * TMAX_NS),
                  "RX completion within 6 Tmax of the EOP SE0-to-J edge");
            $display("RX phase %0.2f, re-anchor=%0b short_eop=%0b transient=%0b: %0d cells, %0d bytes, completion %0.3f ns",
                     phase_frac, reanchor_case, short_eop, crossover_se0, seq_n, rx_n, t_done - t_eop_j);
            #(BIT_PERIOD_NS * 6.0);
        end
    endtask

    task rx_run_packet(input integer n, input real phase_frac, input bit reanchor_case,
                       input bit short_eop, input bit crossover_se0, input bit recovery);
        begin
            rx_build_packet(n, short_eop);
            rx_play_packet(n, phase_frac, reanchor_case, short_eop, crossover_se0, recovery);
        end
    endtask

    // The literal wire vector for a packet opening with 0xFF (FS-CODEC):
    // SYNC, five K cells, four J cells, then 0x00 as eight transitions and
    // EOP. Written out here rather than built, independent of the packet
    // builder, and the same vector tx_check_leading_ones expects from TX.
    task rx_run_leading_ones(input real phase_frac);
        integer g;
        begin
            seq_n = 0;
            for (g = 0; g < 8; g = g + 1) begin
                seq[seq_n] = sync_state(g);
                seq_n = seq_n + 1;
            end
            for (g = 0; g < 5; g = g + 1) begin seq[seq_n] = K; seq_n = seq_n + 1; end
            for (g = 0; g < 4; g = g + 1) begin seq[seq_n] = J; seq_n = seq_n + 1; end
            for (g = 0; g < 8; g = g + 1) begin
                seq[seq_n] = ((g % 2) == 0) ? K : J;
                seq_n = seq_n + 1;
            end
            seq[seq_n] = SE0; seq_n = seq_n + 1;
            seq[seq_n] = SE0; seq_n = seq_n + 1;
            seq[seq_n] = J;   seq_n = seq_n + 1;
            rx_bytes[0] = 8'hFF;
            rx_bytes[1] = 8'h00;
            rx_play_packet(2, phase_frac, 0, 0, 0, 0);
        end
    endtask

    // A seventh consecutive one inside a packet must reach the destuffer
    // as a recovered strobe and raise RxError.
    task rx_run_stuff_violation(input integer n, input real phase_frac);
        integer i;
        begin
            corrupt_stuff = 1'b1;
            rx_build_packet(n, 1'b0);
            corrupt_stuff = 1'b0;
            check(corrupt_cell > 8, "stuff-violation cell lies inside the packet");
            for (i = 0; i < MAX_CELLS; i = i + 1) cell_count[i] = 0;
            rx_n = 0;
            rxactive_rise_t = 0.0;
            rx_fault_reported = 1'b0;
            @(posedge clk_48m);
            #(CLK_PERIOD_NS * phase_frac);
            wire_trans_n = 0;
            rx_window_start = $realtime;
            rx_window_end = 0.0;
            cells_started = 0;
            rx_window_active = 1'b1;
            for (i = 0; i < seq_n; i = i + 1) begin
                cell_start[i] = $realtime;
                cells_started = i + 1;
                if (i == corrupt_cell) begin
                    check(rxactive_rise_t > rx_window_start + 7 * BIT_PERIOD_NS &&
                          rxactive_rise_t < rx_window_start + 10 * BIT_PERIOD_NS &&
                          RxActive && !RxError, "receiver locked on this SYNC and clear before the seventh one");
                    rx_waiting_for_fault = 1'b1;
                end
                rx_drive(seq[i], BIT_PERIOD_NS);
            end
            rx_window_end = $realtime;
            repeat (40) @(negedge clk_48m);
            #2;
            rx_window_active = 1'b0;
            check(cell_count[corrupt_cell] == 1, "the seventh consecutive one is recovered once");
            check(rx_fault_reported, "fresh RxError while active for this seventh one");
            rx_waiting_for_fault = 1'b0;
            $display("RX stuff violation phase %0.2f: cell %0d, RxError=%0b", phase_frac, corrupt_cell, rx_fault_reported);
            #(BIT_PERIOD_NS * 6.0);
        end
    endtask

    real    phase_fracs [0:2];
    integer p, i;
    integer idle_strobes_before;
    integer tx_accept_n_before;

    initial begin
        #22_000_000;
        $fatal(1, "smoke test timed out");
    end

    initial begin
        for (i = 0; i < TX_PACKETS; i = i + 1) tx_line_n[i] = 0;
        tx_bytes[0] = 8'hFF; tx_bytes[1] = 8'hFF; tx_bytes[2] = 8'hFF; tx_bytes[3] = 8'hFC;
        rx_bytes[0] = 8'hFF; rx_bytes[1] = 8'hFF; rx_bytes[2] = 8'hFF; rx_bytes[3] = 8'h03;
        phase_fracs[0] = 0.2; phase_fracs[1] = 0.4; phase_fracs[2] = 0.7;
        for (i = 0; i < MAX_CELLS; i = i + 1) cell_count[i] = 0;

        $display("sg13g2_usb_utmi_phy smoke: clk_48m %0.4f ns, bit %0.4f ns", CLK_PERIOD_NS, BIT_PERIOD_NS);

        repeat (5) @(negedge clk_48m);
        #1;
        check(tx_en == 1'b0, "tx_en low during hardware reset");
        check(rpu_en == 1'b0, "rpu_en low during hardware reset");
        rst_n = 1'b1;
        attach_req = 1'b1;
        repeat (10) @(negedge clk_48m);
        #1;
        check(rpu_en == 1'b1, "rpu_en follows the attach request after reset");
        check(tx_en == 1'b0, "tx_en low when idle");
        check(suspended == 1'b0, "not suspended after reset");
        check(LineState == LS_J, "LineState reports idle J as {D-, D+} = 01");
        check(TxReady == 1'b1, "TxReady high when the byte register is empty");

        for (i = 0; i < TX_N; i = i + 1) tx_offer_byte(tx_bytes[i]);
        tx_end_packet;
        wait (tx_ends == 1);
        tx_check_packet(0, TX_N);
        check(tx_accept_n == TX_N, "one transfer per byte of the multi-byte TX packet");

        tx_offer_byte(8'hD2);
        tx_end_packet;
        // Leave TxValid low for exactly one rising edge before the next PID.
        tx_offer_byte(8'h5A);
        tx_end_packet;
        repeat (200) @(negedge clk_48m);
        #2;
        check(tx_accept_n == TX_N + 2, "one transfer each for ACK and NAK");
        check(tx_starts == 3 && tx_ends == 3,
              "ACK and NAK start and finish as separate wire packets");
        tx_bytes[0] = 8'hD2;
        tx_check_packet(1, 1);
        tx_bytes[0] = 8'h5A;
        tx_check_packet(2, 1);

        // Reset release: a byte offered on the first edge after the external
        // reset releases must not be acknowledged unless it is captured.
        @(negedge clk_48m);
        #2;
        rst_n = 1'b0;
        repeat (3) @(negedge clk_48m);
        #2;
        check(TxReady === 1'b0, "TxReady low while reset is held");
        tx_accept_n_before = tx_accept_n;
        rst_n = 1'b1;
        TxValid = 1'b1;
        DataOut = 8'hD2;
        @(posedge clk_48m);
        while (TxReady !== 1'b1) @(posedge clk_48m);
        tx_end_packet;
        repeat (200) @(negedge clk_48m);
        #2;
        check(tx_accept_n == tx_accept_n_before + 1, "one transfer for the offer held through reset release");
        check(tx_starts == 4 && tx_ends == 4,
              "the offer held through reset release produces one wire packet");
        tx_bytes[0] = 8'hD2;
        tx_check_packet(3, 1);

        for (p = 0; p < 3; p = p + 1) rx_run_packet(RX_N, phase_fracs[p], 0, 0, 0, 0);
        rx_run_packet(RX_N, 0.95, 1, 0, 0, 0);
        for (p = 0; p < 3; p = p + 1) rx_run_packet(RX_N, phase_fracs[p], 0, 1, 0, 0);
        rx_run_packet(RX_N, 0.4, 0, 0, 1, 0);
        // Corrupt a later stuff bit as well as the one just after SYNC.
        rx_bytes[0] = 8'h5A;
        for (p = 0; p < 3; p = p + 1) begin
            rx_run_stuff_violation(RX_N, phase_fracs[p]);
        end
        // The inherited framer holds RxError until the next start of packet
        // and may false-lock on the remainder of the corrupted packet or on
        // the idle J after it. Either way the next clean packet locks on
        // its own SYNC, clears the error and shows recovery.
        rx_drive(SE0, 2.0 * BIT_PERIOD_NS);
        rx_drive(J, 8.0 * BIT_PERIOD_NS);
        rx_run_packet(RX_N, 0.2, 0, 0, 0, 1);
        check(different_edge_samples > 0, "wire stimulus distinguishes rising from falling samples");

        // FS-CODEC opens the stuffing count on the final SYNC one: a first
        // byte of 0xFF is five K cells then four J cells after SYNC, on a
        // wire vector driven literally.
        for (p = 0; p < 3; p = p + 1) rx_run_leading_ones(phase_fracs[p]);
        // A final run of six ones carries its stuffed zero before EOP,
        // and the receiver delivers the two bytes without it.
        rx_bytes[0] = 8'h00; rx_bytes[1] = 8'hFC;
        for (p = 0; p < 3; p = p + 1) rx_run_packet(2, phase_fracs[p], 0, 0, 0, 0);
        // Six K cells after SYNC, the count without the SYNC one, is a
        // seventh consecutive one: RxError, then a clean packet recovers.
        rx_bytes[0] = 8'hFF; rx_bytes[1] = 8'h00;
        for (p = 0; p < 3; p = p + 1) rx_run_stuff_violation(2, phase_fracs[p]);
        rx_drive(SE0, 2.0 * BIT_PERIOD_NS);
        rx_drive(J, 8.0 * BIT_PERIOD_NS);
        rx_run_packet(2, 0.2, 0, 0, 0, 1);
        // The recovery packet cleared the framer's error at its SOP. The
        // control sequences below must raise none.
        check(!RxError, "RxError is low after the recovery packet");
        rx_error_seen = 1'b0;

        // Start a fresh idle interval at the pins. After two synchronizer
        // edges and the full idle count, offer ACK on the suspend-entry edge.
        rx_drive(K, 1_000.0);
        @(negedge clk_48m);
        #2;
        rx_drive(J, 0.0);
        repeat (2 + dut.SUSPEND_DETECT_CYCLES) @(negedge clk_48m);
        #2;
        idle_strobes_before = strobe_total;
        tx_accept_n_before = tx_accept_n;
        DataOut = 8'hD2;
        TxValid = 1'b1;
        @(posedge clk_48m);
        check(!suspended && TxReady, "ACK transfers on the idle timeout edge");
        tx_end_packet;
        check(!suspended && !suspend_en, "accepted ACK keeps the PHY awake on the timeout edge");

        // Check 32 cycles past the next timeout measured from acceptance.
        // The 76-cycle ACK broke the idle interval even with RX held at J.
        repeat (dut.SUSPEND_DETECT_CYCLES + 32) @(negedge clk_48m);
        #2;
        check(tx_accept_n == tx_accept_n_before + 1, "one ACK transfer at the suspend threshold");
        check(tx_starts == 5 && tx_ends == 5, "threshold ACK drives one complete packet");
        tx_bytes[0] = 8'hD2;
        tx_check_packet(4, 1);

        check(!suspended && !suspend_en, "idle timeout restarts after the transmitted packet");
        repeat (136) @(negedge clk_48m);
        #2;
        check(suspended && suspend_en, "suspend after a full idle interval following TX");
        check(rpu_en == 1'b1, "attach retained through suspend");
        check(tx_en == 1'b0, "tx_en low in suspend");
        check(strobe_total == idle_strobes_before, "no recovered strobes while the line is idle");

        // The disabled differential receiver must not leak into LineState:
        // idle J stays 01 while rx_diff is clamped low or unknown.
        disabled_diff = 1'b0;
        repeat (4) @(negedge clk_48m);
        #1;
        check(suspended && LineState === LS_J, "suspended LineState stays J with rx_diff low");
        repeat (1000) begin
            @(negedge clk_48m);
            #1;
            check(LineState === LS_J, "suspended LineState J on every clock, rx_diff low");
        end
        disabled_diff = 1'bx;
        repeat (10) @(negedge clk_48m);
        #1;
        check(suspended && LineState === LS_J, "suspended LineState stays J with rx_diff unknown");
        disabled_diff = 1'b1;
        repeat (4) @(negedge clk_48m);

        // Hold NAK through resume. The disabled receiver clamps to J and
        // tracks the pads immediately when the PHY enables it again.
        tx_accept_n_before = tx_accept_n;
        DataOut = 8'h5A;
        TxValid = 1'b1;
        repeat (36) @(negedge clk_48m);
        #2;
        check(suspended && suspend_en && !TxReady, "held byte stalls in suspend");
        {rx_dp, rx_dm} = K;
        repeat (2) @(negedge clk_48m);
        check(suspended && LineState === LS_K, "retained sensors report K before wake");
        repeat (48) begin
            @(negedge clk_48m);
            check(LineState === LS_K, "held K stays K on every clock during receiver handoff");
        end
        check(suspended == 1'b0, "single-ended resume K leaves suspend");
        check(suspend_en == 1'b0, "suspend_en low after resume");
        rx_drive(K, 1_000.0);
        check(LineState == LS_K, "LineState reports K as 10 after differential bias resumes");
        rx_drive(SE0, 2.0 * BIT_PERIOD_NS);
        check(tx_accept_n == tx_accept_n_before, "held NAK waits for host resume to finish");
        check(tx_starts == 5, "driver stays released through suspend and host resume");
        rx_drive(J, 0.0);
        @(posedge clk_48m);
        while (TxReady !== 1'b1) @(posedge clk_48m);
        tx_end_packet;
        repeat (136) @(negedge clk_48m);
        #2;
        check(tx_accept_n == tx_accept_n_before + 1, "held NAK transfers once on return to J");
        check(tx_starts == 6 && tx_ends == 6, "held NAK drives one complete packet after resume");
        tx_bytes[0] = 8'h5A;
        tx_check_packet(5, 1);
        check(LineState == LS_J, "LineState reports J as 01");
        #3_200_000;
        check(suspend_en == 1'b1, "suspend re-enters after the next idle interval");

        disabled_diff = 1'bx;
        check_reset_level(200, 1'b0, "bus_reset stays low on idle J with disabled receiver unknown");
        #2;
        rx_drive(SE0, 0.0);
        check_reset_level(dut.RESET_DETECT_CYCLES, 1'b0, "no early bus reset through 2.5 us of SE0");
        check(!suspended && !suspend_en, "single-ended SE0 leaves suspend");
        check(LineState === LS_SE0, "LineState reports SE0 as 00");
        repeat (4) begin
            @(negedge clk_48m);
            check(!$isunknown(bus_reset), "bus_reset known across the detection threshold");
        end
        // A 10 ms host reset is 480,000 clocks at the nominal 48 MHz.
        check(bus_reset === 1'b1, "bus_reset asserts after qualified SE0");
        check_reset_level(480_000 - dut.RESET_DETECT_CYCLES - 4, 1'b1,
                          "bus_reset stays asserted for the rest of the 10 ms host reset");
        check(rpu_en == 1'b1, "attach retained through bus reset");
        #2;
        rx_drive(J, 0.0);
        repeat (4) begin
            @(negedge clk_48m);
            check(!$isunknown(bus_reset), "bus_reset known through reset release");
        end
        check(bus_reset === 1'b0 && LineState === LS_J, "bus_reset clears on return to idle J");

        attach_req = 1'b0;
        repeat (4) @(negedge clk_48m);
        #1;
        check(rpu_en == 1'b0, "rpu_en released when the attach request drops");
        check(rx_error_seen == 1'b0, "no RxError during the control sequences");

        // Hold an ACK across hardware reset release with the host already
        // driving K, then let the same offer transfer when the host returns to J.
        rst_n = 1'b0;
        rx_drive(K, 0.0);
        tx_accept_n_before = tx_accept_n;
        DataOut = 8'hD2;
        TxValid = 1'b1;
        repeat (100) @(negedge clk_48m);
        #2;
        check(!TxReady && !tx_en, "TX stays blocked in hardware reset with host K");
        rst_n = 1'b1;
        repeat (160) begin
            @(posedge clk_48m);
            check(!TxReady && !tx_en, "TX stays blocked after reset release with host K");
        end
        @(negedge clk_48m);
        #2;
        check(tx_accept_n == tx_accept_n_before, "no ACK transfer while the host drives K");
        check(tx_starts == 6, "no wire packet while the host drives K after reset");
        rx_drive(J, 0.0);
        @(posedge clk_48m);
        while (TxReady !== 1'b1) @(posedge clk_48m);
        tx_end_packet;
        repeat (136) @(negedge clk_48m);
        #2;
        check(tx_accept_n == tx_accept_n_before + 1, "held ACK transfers once after the host returns to J");
        check(tx_starts == 7 && tx_ends == 7, "held ACK drives one complete packet after reset and host K");
        tx_bytes[0] = 8'hD2;
        tx_check_packet(6, 1);

        // A packet opening with 0xFF: the final SYNC one counts, so the
        // stuffed zero follows five data ones (tx_check_leading_ones).
        tx_bytes[0] = 8'hFF; tx_bytes[1] = 8'h00;
        tx_accept_n_before = tx_accept_n;
        for (i = 0; i < 2; i = i + 1) tx_offer_byte(tx_bytes[i]);
        tx_end_packet;
        wait (tx_ends == 8);
        check(tx_accept_n == tx_accept_n_before + 2, "one transfer per byte of the leading-ones TX packet");
        check(tx_starts == 8 && tx_ends == 8, "the leading-ones packet drives one complete wire packet");
        tx_check_leading_ones(7);
        tx_check_packet(7, 2);

        $display("checks=%0d errors=%0d recovered_strobes=%0d", checks, errors, strobe_total);
        if (errors == 0) $display("PASS: sg13g2_usb_utmi_phy 48 MHz TX/RX smoke");
        else             $fatal(1, "FAIL: sg13g2_usb_utmi_phy 48 MHz TX/RX smoke (%0d errors)", errors);
        $finish;
    end

endmodule

`default_nettype wire
