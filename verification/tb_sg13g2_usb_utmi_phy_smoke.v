// tb_sg13g2_usb_utmi_phy_smoke.v -- nominal 48 MHz Icarus smoke bench for the
// SG13G2 digital partition (issue #7).
//
// Drives the SG13G2-facing top sg13g2_usb_utmi_phy through one UTMI TX packet
// and three independent RX wire packets, then exercises suspend, bus reset
// and attach. It checks:
//   - TX: SYNC, bit-stuffed NRZI payload and EOP on tx_en/tx_dp/tx_dm with
//     exactly four clk_48m cycles per 12 Mb/s bit, and one byte accepted per
//     rising edge with TxValid and TxReady high.
//   - RX: decoded bytes and packet status for a wire packet whose timing is
//     generated from real delays, independent of clk_48m.
//   - Capture schedule: each strobe's sample equals the line at the falling
//     edge after rising edge capture_index, capture_index is 4j past the
//     anchor for j = 0..6, the anchor's R0 is the first rising edge after the
//     wire transition, and every cell of the packet is captured exactly once.
// The RX packet start phase is swept over three positions within a bit.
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
    reg        rx_diff = 1'b1;
    reg        rx_dp = 1'b1;
    reg        rx_dm = 1'b0;
    wire       tx_en;
    wire       tx_dp;
    wire       tx_dm;
    wire       rpu_en;
    wire       suspend_en;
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

    wire dp_in_tb = (rx_dp ^ rx_dm) ? rx_diff  : rx_dp;
    wire dm_in_tb = (rx_dp ^ rx_dm) ? ~rx_diff : rx_dm;

    // ---- bookkeeping ----
    integer errors = 0;
    integer checks = 0;

    task check(input cond, input [8*96-1:0] label);
        begin
            checks = checks + 1;
            if (!cond) begin
                errors = errors + 1;
                $display("FAIL @ %0.3f ns: %0s", $realtime, label);
            end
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
    reg     fdp_v, fdm_v;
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
    reg          rx_window_active = 1'b0;
    real         rx_window_start = 0.0;
    real         rx_window_end = 0.0;
    integer      verbose = 0;

    always @(posedge clk_48m) begin
        t_pos = $realtime;
        #1;
        edge_i = (dut.u_bit_sync.edge_idx - 5'd1) & 5'd31;
        rise_time[edge_i] = t_pos;
        if (dut.rst_n_48m) begin
            if (dut.bit_strobe) begin
                cap_i = dut.capture_index;
                check(dut.u_bit_sync.sample_dp == fall_dp[cap_i[4:0]],
                      "strobe level is the falling-edge sample after rising edge capture_index (dp)");
                check(dut.u_bit_sync.sample_dm == fall_dm[cap_i[4:0]],
                      "strobe level is the falling-edge sample after rising edge capture_index (dm)");
                check((((cap_i - prev_anchor) & 31) == ((4 * j_expected) & 31)) && (j_expected < 7),
                      "capture_index is 4j past anchor_index for j = 0..6");
                strobe_total = strobe_total + 1;
                if (rx_window_active && (fall_time[cap_i[4:0]] >= rx_window_start)
                    && (fall_time[cap_i[4:0]] < rx_window_end)) begin
                    cell_i = $floor((fall_time[cap_i[4:0]] - rx_window_start) / BIT_PERIOD_NS);
                    check((cell_i >= 0) && (cell_i < seq_n), "strobe capture falls inside a packet cell");
                    if ((cell_i >= 0) && (cell_i < MAX_CELLS)) begin
                        cell_count[cell_i] = cell_count[cell_i] + 1;
                        if (verbose != 0)
                            $display("  strobe j=%0d anchor=%0d capture=%0d t_capture=%0.3f ns cell=%0d sample dp=%b dm=%b",
                                     j_expected, prev_anchor, cap_i, fall_time[cap_i[4:0]], cell_i,
                                     dut.u_bit_sync.sample_dp, dut.u_bit_sync.sample_dm);
                    end
                end
                j_expected = j_expected + 1;
            end
            if (prev_edge_detect) begin
                prev_anchor = dut.u_bit_sync.anchor_index;
                r0_i = (prev_anchor - 5'd1) & 5'd31;
                k_i = -1;
                for (m_i = 0; m_i < wire_trans_n; m_i = m_i + 1)
                    if (wire_trans_t[m_i] <= rise_time[r0_i]) k_i = m_i;
                check(k_i >= 0, "anchor has a wire transition at or before R0");
                if (k_i >= 0)
                    check(rise_time[(r0_i - 1) & 31] < wire_trans_t[k_i],
                          "R0 = anchor_index - 1 is the first rising edge after the wire transition");
                j_expected = 0;
            end
            prev_edge_detect = dut.u_bit_sync.edge_detect;
        end
    end

    always @(dp_in_tb or dm_in_tb) begin
        if (wire_trans_n < 8192) begin
            wire_trans_t[wire_trans_n] = $realtime;
            wire_trans_n = wire_trans_n + 1;
        end
    end

    // ---- falling-edge monitor: capture instants, TX wire, RX status ----
    reg  [1:0] tx_line [0:MAX_CYCLES-1];
    integer   tx_line_n = 0;
    reg       tx_packet_done = 0;
    integer   rx_n = 0;
    reg [7:0]  rx_got [0:RX_N-1];
    reg        rx_error_seen = 1'b0;
    reg        prev_rxactive = 1'b0;
    real       rxactive_rise_t = 0.0;
    real       rxactive_fall_t = 0.0;

    always @(negedge clk_48m) begin
        t_neg = $realtime;
        fdp_v = dp_in_tb;
        fdm_v = dm_in_tb;
        #1;
        cap_i = (dut.u_bit_sync.edge_idx - 5'd1) & 5'd31;
        fall_time[cap_i] = t_neg;
        fall_dp[cap_i] = fdp_v;
        fall_dm[cap_i] = fdm_v;
        if (tx_en) begin
            if (tx_line_n < MAX_CYCLES) begin
                tx_line[tx_line_n] = {tx_dp, tx_dm};
                tx_line_n = tx_line_n + 1;
            end
        end else if (tx_line_n > 0) begin
            tx_packet_done = 1;
        end
        if (RxValid) begin
            check(RxActive, "RxValid only while RxActive");
            if (rx_n < RX_N) rx_got[rx_n] = DataIn;
            rx_n = rx_n + 1;
        end
        if (RxError) rx_error_seen = 1'b1;
        if (RxActive && !prev_rxactive) rxactive_rise_t = t_neg;
        if (!RxActive && prev_rxactive) rxactive_fall_t = t_neg;
        prev_rxactive = RxActive;
    end

    // ---- UTMI TX driver: one byte per rising edge with TxValid and TxReady ----
    integer tx_accept_n = 0;

    task tx_send_packet;
        integer i;
        begin
            tx_line_n = 0;
            tx_packet_done = 0;
            tx_accept_n = 0;
            @(negedge clk_48m);
            #1;
            TxValid = 1'b1;
            DataOut = tx_bytes[0];
            i = 0;
            while (i < TX_N) begin
                @(negedge clk_48m);
                if (TxValid && TxReady) begin
                    tx_accept_n = tx_accept_n + 1;
                    i = i + 1;
                    #1;
                    if (i < TX_N) DataOut = tx_bytes[i];
                    else TxValid = 1'b0;
                end
            end
        end
    endtask

    task tx_check_packet;
        integer g, i, nb, level, ones, bitv, b;
        reg [1:0] s;
        reg [1:0] st [0:MAX_CELLS-1];
        reg [0:TX_N*8+16] bits;
        integer bits_n;
        begin
            check(tx_line_n % 4 == 0, "TX line driven for a whole number of four-cycle bits");
            nb = tx_line_n / 4;
            check(nb >= 12, "TX packet has SYNC, payload and EOP");
            for (g = 0; g < nb; g = g + 1) begin
                for (i = 1; i < 4; i = i + 1)
                    check(tx_line[4*g + i] == tx_line[4*g], "four reference cycles per TX bit");
                st[g] = tx_line[4*g];
            end
            for (g = 0; g < 8; g = g + 1)
                check(st[g] == sync_state(g), "TX SYNC is KJKJKJKK");
            for (g = 0; g < nb; g = g + 1)
                check(st[g] != 2'b11, "TX never drives SE1");
            check((st[nb-3] == SE0) && (st[nb-2] == SE0) && (st[nb-1] == J), "TX EOP is SE0, SE0, J");
            level = 0;
            ones = 0;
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
            check(bits_n == TX_N * 8, "TX payload bit count after destuffing");
            for (i = 0; i < TX_N; i = i + 1) begin
                b = 0;
                for (g = 0; g < 8; g = g + 1)
                    if (bits[8*i + g]) b = b | (1 << g);
                check(b == tx_bytes[i], "TX payload byte on the wire, LSB first");
            end
            check(tx_accept_n == TX_N, "one TX byte accepted per rising edge with valid and ready");
            $display("TX: %0d bits on the wire (%0d payload bits before destuff), %0d bytes accepted, %0d cycles",
                     nb, nb - 11, tx_accept_n, tx_line_n);
        end
    endtask

    // ---- independent RX wire generator ----
    task rx_drive(input [1:0] state, input real ns);
        begin
            rx_dp = state[1];
            rx_dm = state[0];
            rx_diff = state[1];
            #ns;
        end
    endtask

    task rx_build_packet(input integer n);
        integer b, i, bitv, ones, level;
        begin
            seq_n = 0;
            for (i = 0; i < 8; i = i + 1) begin
                seq[seq_n] = sync_state(i);
                seq_n = seq_n + 1;
            end
            level = 0;
            ones = 0;
            for (b = 0; b < n; b = b + 1) begin
                for (i = 0; i < 8; i = i + 1) begin
                    bitv = rx_bytes[b][i];
                    if (ones == 6) begin
                        level = (level == 1) ? 0 : 1;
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
            seq[seq_n] = SE0; seq_n = seq_n + 1;
            seq[seq_n] = SE0; seq_n = seq_n + 1;
            seq[seq_n] = J;   seq_n = seq_n + 1;
        end
    endtask

    task rx_run_packet(input integer phase_idx, input real phase_frac);
        integer i;
        real t_eop_j, t_done;
        begin
            rx_build_packet(RX_N);
            for (i = 0; i < MAX_CELLS; i = i + 1) cell_count[i] = 0;
            rx_n = 0;
            rx_error_seen = 1'b0;
            @(posedge clk_48m);
            #(CLK_PERIOD_NS * phase_frac);
            wire_trans_n = 0;
            rx_window_start = $realtime;
            rx_window_end = rx_window_start + seq_n * BIT_PERIOD_NS;
            rx_window_active = 1'b1;
            for (i = 0; i < seq_n; i = i + 1) rx_drive(seq[i], BIT_PERIOD_NS);
            check(($realtime - rx_window_end) < 0.01, "wire generator kept the nominal bit period");
            rx_window_active = 1'b0;
            repeat (40) @(negedge clk_48m);
            check(rx_n == RX_N, "RX byte count");
            for (i = 0; i < RX_N; i = i + 1)
                check((i < rx_n) && (rx_got[i] == rx_bytes[i]), "RX payload byte, LSB first");
            check(!rx_error_seen, "no RxError on a valid packet");
            for (i = 0; i < seq_n; i = i + 1)
                check(cell_count[i] == 1, "exactly one recovered strobe for every cell of the packet");
            check((rxactive_rise_t > rx_window_start + 7 * BIT_PERIOD_NS) &&
                  (rxactive_rise_t < rx_window_start + 10 * BIT_PERIOD_NS), "RxActive rises after SYNC");
            t_eop_j = rx_window_end - BIT_PERIOD_NS;
            t_done = rxactive_fall_t + CLK_PERIOD_NS / 2.0;
            check((rxactive_fall_t > rx_window_end - BIT_PERIOD_NS) && (t_done - t_eop_j <= 6.0 * TMAX_NS),
                  "RX completion within 6 Tmax of the EOP SE0-to-J edge");
            $display("RX packet %0d (start phase %0.2f cycles): %0d wire cells, %0d bytes, completion %0.3f ns after the EOP SE0-to-J edge",
                     phase_idx + 1, phase_frac, seq_n, rx_n, t_done - t_eop_j);
            #(BIT_PERIOD_NS * 6.0);
        end
    endtask

    real    phase_fracs [0:2];
    integer p, i;
    integer idle_strobes_before;

    initial begin
        tx_bytes[0] = 8'h12; tx_bytes[1] = 8'hFF; tx_bytes[2] = 8'hFF; tx_bytes[3] = 8'hFC;
        rx_bytes[0] = 8'h5A; rx_bytes[1] = 8'hFF; rx_bytes[2] = 8'hFF; rx_bytes[3] = 8'h03;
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

        tx_send_packet;
        wait (tx_packet_done);
        repeat (20) @(negedge clk_48m);
        tx_check_packet;
        check(TxValid == 1'b0, "TxValid dropped after the last byte");

        for (p = 0; p < 3; p = p + 1) begin
            verbose = (p == 0) ? 1 : 0;
            rx_run_packet(p, phase_fracs[p]);
        end
        verbose = 0;

        repeat (10) @(negedge clk_48m);
        idle_strobes_before = strobe_total;
        #(3_200_000.0);
        #1;
        check(suspended == 1'b1, "suspended after more than 3 ms of idle J");
        check(suspend_en == 1'b1, "suspend_en asserted in suspend");
        check(rpu_en == 1'b1, "attach retained through suspend");
        check(tx_en == 1'b0, "tx_en low in suspend");
        check(strobe_total == idle_strobes_before, "no recovered strobes while the line is idle");
        rx_drive(K, 1_000.0);
        repeat (4) @(negedge clk_48m);
        #1;
        check(suspended == 1'b0, "resume K leaves suspend");
        check(suspend_en == 1'b0, "suspend_en low after resume");
        check(LineState == LS_K, "LineState reports K as 10");
        rx_drive(K, 1_000.0);
        rx_drive(J, 1_000.0);
        repeat (4) @(negedge clk_48m);
        #1;
        check(LineState == LS_J, "LineState reports J as 01");
        rx_drive(J, 1_000.0);

        rx_drive(SE0, 1_000.0);
        repeat (4) @(negedge clk_48m);
        #1;
        check(bus_reset == 1'b0, "no bus reset at 1.0 us of SE0");
        check(LineState == LS_SE0, "LineState reports SE0 as 00");
        rx_drive(SE0, 1_000.0);
        #1;
        check(bus_reset == 1'b0, "no bus reset at 2.0 us of SE0");
        rx_drive(SE0, 1_000.0);
        #1;
        check(bus_reset == 1'b1, "bus_reset after more than 2.5 us of SE0");
        check(rpu_en == 1'b1, "attach retained through bus reset");
        rx_drive(J, 2_000.0);
        #1;
        check(bus_reset == 1'b0, "bus_reset clears when SE0 ends");

        attach_req = 1'b0;
        repeat (4) @(negedge clk_48m);
        #1;
        check(rpu_en == 1'b0, "rpu_en released when the attach request drops");
        check(rx_error_seen == 1'b0, "no RxError during the control sequences");

        $display("checks=%0d errors=%0d recovered_strobes=%0d", checks, errors, strobe_total);
        if (errors == 0) $display("PASS: sg13g2_usb_utmi_phy 48 MHz TX/RX smoke");
        else             $fatal(1, "FAIL: sg13g2_usb_utmi_phy 48 MHz TX/RX smoke (%0d errors)", errors);
        $finish;
    end

endmodule

`default_nettype wire
