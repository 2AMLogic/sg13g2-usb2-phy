module sg13g2_usb_utmi_phy (RxActive,
    RxError,
    RxValid,
    TxReady,
    TxValid,
    attach_req,
    bus_reset,
    clk_48m,
    rpu_en,
    rst_n,
    rx_diff,
    rx_dm,
    rx_dp,
    suspend_en,
    suspended,
    tx_dm,
    tx_dp,
    tx_en,
    DataIn,
    DataOut,
    LineState);
 output RxActive;
 output RxError;
 output RxValid;
 output TxReady;
 input TxValid;
 input attach_req;
 output bus_reset;
 input clk_48m;
 output rpu_en;
 input rst_n;
 input rx_diff;
 input rx_dm;
 input rx_dp;
 output suspend_en;
 output suspended;
 output tx_dm;
 output tx_dp;
 output tx_en;
 output [7:0] DataIn;
 input [7:0] DataOut;
 output [1:0] LineState;

 wire _0000_;
 wire _0001_;
 wire _0002_;
 wire _0003_;
 wire _0004_;
 wire _0005_;
 wire _0006_;
 wire _0007_;
 wire _0008_;
 wire _0009_;
 wire _0010_;
 wire _0011_;
 wire _0012_;
 wire _0013_;
 wire _0014_;
 wire _0015_;
 wire _0016_;
 wire _0017_;
 wire _0018_;
 wire _0019_;
 wire _0020_;
 wire _0021_;
 wire _0022_;
 wire _0023_;
 wire _0024_;
 wire _0025_;
 wire _0026_;
 wire _0027_;
 wire _0028_;
 wire _0029_;
 wire _0030_;
 wire _0031_;
 wire _0032_;
 wire _0033_;
 wire _0034_;
 wire _0035_;
 wire _0036_;
 wire net151;
 wire _0038_;
 wire _0039_;
 wire net126;
 wire net122;
 wire _0042_;
 wire _0043_;
 wire _0044_;
 wire net152;
 wire _0046_;
 wire _0047_;
 wire _0048_;
 wire _0049_;
 wire _0050_;
 wire _0051_;
 wire _0052_;
 wire _0053_;
 wire _0054_;
 wire _0055_;
 wire _0056_;
 wire _0057_;
 wire _0058_;
 wire _0059_;
 wire _0060_;
 wire _0061_;
 wire _0062_;
 wire _0063_;
 wire _0064_;
 wire _0065_;
 wire _0066_;
 wire _0067_;
 wire _0068_;
 wire _0069_;
 wire _0070_;
 wire _0071_;
 wire _0072_;
 wire _0073_;
 wire _0074_;
 wire _0075_;
 wire _0076_;
 wire _0077_;
 wire _0078_;
 wire _0079_;
 wire _0080_;
 wire _0081_;
 wire _0082_;
 wire _0083_;
 wire _0084_;
 wire _0085_;
 wire _0086_;
 wire _0087_;
 wire _0088_;
 wire _0089_;
 wire _0090_;
 wire _0091_;
 wire _0092_;
 wire _0093_;
 wire _0094_;
 wire _0095_;
 wire _0096_;
 wire _0097_;
 wire _0098_;
 wire _0099_;
 wire _0100_;
 wire _0101_;
 wire _0102_;
 wire _0103_;
 wire _0104_;
 wire _0105_;
 wire _0106_;
 wire _0107_;
 wire _0108_;
 wire _0109_;
 wire _0110_;
 wire _0111_;
 wire _0112_;
 wire _0113_;
 wire _0114_;
 wire _0115_;
 wire _0116_;
 wire _0117_;
 wire _0118_;
 wire _0119_;
 wire _0120_;
 wire _0121_;
 wire _0122_;
 wire _0123_;
 wire _0124_;
 wire _0125_;
 wire _0126_;
 wire _0127_;
 wire _0128_;
 wire _0129_;
 wire _0130_;
 wire _0131_;
 wire _0132_;
 wire _0133_;
 wire _0134_;
 wire _0135_;
 wire _0136_;
 wire _0137_;
 wire _0138_;
 wire _0139_;
 wire _0140_;
 wire _0141_;
 wire _0142_;
 wire _0143_;
 wire _0144_;
 wire _0145_;
 wire _0146_;
 wire _0147_;
 wire _0148_;
 wire _0149_;
 wire _0150_;
 wire _0151_;
 wire _0152_;
 wire _0153_;
 wire _0154_;
 wire _0155_;
 wire _0156_;
 wire _0157_;
 wire _0158_;
 wire _0159_;
 wire _0160_;
 wire _0161_;
 wire _0162_;
 wire _0163_;
 wire _0164_;
 wire _0165_;
 wire _0166_;
 wire _0167_;
 wire _0168_;
 wire _0169_;
 wire _0170_;
 wire _0171_;
 wire _0172_;
 wire _0173_;
 wire _0174_;
 wire _0175_;
 wire _0176_;
 wire _0177_;
 wire _0178_;
 wire _0179_;
 wire _0180_;
 wire _0181_;
 wire _0182_;
 wire _0183_;
 wire _0184_;
 wire _0185_;
 wire _0186_;
 wire _0187_;
 wire _0188_;
 wire _0189_;
 wire _0190_;
 wire _0191_;
 wire _0192_;
 wire _0193_;
 wire _0194_;
 wire _0195_;
 wire _0196_;
 wire _0197_;
 wire _0198_;
 wire _0199_;
 wire _0200_;
 wire _0201_;
 wire _0202_;
 wire _0203_;
 wire _0204_;
 wire _0205_;
 wire _0206_;
 wire _0207_;
 wire _0208_;
 wire _0209_;
 wire _0210_;
 wire _0211_;
 wire _0212_;
 wire _0213_;
 wire _0214_;
 wire _0215_;
 wire _0216_;
 wire _0217_;
 wire _0218_;
 wire _0219_;
 wire _0220_;
 wire _0221_;
 wire _0222_;
 wire _0223_;
 wire _0224_;
 wire _0225_;
 wire _0226_;
 wire _0227_;
 wire _0228_;
 wire _0229_;
 wire _0230_;
 wire _0231_;
 wire _0232_;
 wire _0233_;
 wire _0234_;
 wire _0235_;
 wire _0236_;
 wire _0237_;
 wire _0238_;
 wire _0239_;
 wire _0240_;
 wire _0241_;
 wire _0242_;
 wire _0243_;
 wire _0244_;
 wire _0245_;
 wire _0246_;
 wire _0247_;
 wire _0248_;
 wire _0249_;
 wire _0250_;
 wire _0251_;
 wire _0252_;
 wire _0253_;
 wire _0254_;
 wire _0255_;
 wire _0256_;
 wire _0257_;
 wire _0258_;
 wire _0259_;
 wire _0260_;
 wire _0261_;
 wire _0262_;
 wire _0263_;
 wire _0264_;
 wire _0265_;
 wire _0266_;
 wire _0267_;
 wire _0268_;
 wire _0269_;
 wire _0270_;
 wire _0271_;
 wire _0272_;
 wire _0273_;
 wire _0274_;
 wire _0275_;
 wire _0276_;
 wire _0277_;
 wire _0278_;
 wire _0279_;
 wire _0280_;
 wire _0281_;
 wire _0282_;
 wire _0283_;
 wire _0284_;
 wire _0285_;
 wire _0286_;
 wire _0287_;
 wire _0288_;
 wire _0289_;
 wire _0290_;
 wire _0291_;
 wire _0292_;
 wire _0293_;
 wire _0294_;
 wire _0295_;
 wire _0296_;
 wire _0297_;
 wire _0298_;
 wire _0299_;
 wire _0300_;
 wire _0301_;
 wire _0302_;
 wire _0303_;
 wire _0304_;
 wire _0305_;
 wire _0306_;
 wire _0307_;
 wire _0308_;
 wire _0309_;
 wire _0310_;
 wire _0311_;
 wire _0312_;
 wire _0313_;
 wire _0314_;
 wire _0315_;
 wire _0316_;
 wire _0317_;
 wire _0318_;
 wire _0319_;
 wire _0320_;
 wire _0321_;
 wire _0322_;
 wire _0323_;
 wire _0324_;
 wire _0325_;
 wire _0326_;
 wire _0327_;
 wire _0328_;
 wire _0329_;
 wire _0330_;
 wire _0331_;
 wire _0332_;
 wire _0333_;
 wire _0334_;
 wire _0335_;
 wire _0336_;
 wire _0337_;
 wire _0338_;
 wire _0339_;
 wire _0340_;
 wire _0341_;
 wire _0342_;
 wire _0343_;
 wire _0344_;
 wire _0345_;
 wire _0346_;
 wire _0347_;
 wire _0348_;
 wire _0349_;
 wire _0350_;
 wire _0351_;
 wire _0352_;
 wire _0353_;
 wire _0354_;
 wire _0355_;
 wire _0356_;
 wire _0357_;
 wire _0358_;
 wire _0359_;
 wire _0360_;
 wire _0361_;
 wire _0362_;
 wire _0363_;
 wire _0364_;
 wire _0365_;
 wire _0366_;
 wire _0367_;
 wire _0368_;
 wire _0369_;
 wire _0370_;
 wire _0371_;
 wire _0372_;
 wire _0373_;
 wire _0374_;
 wire _0375_;
 wire _0376_;
 wire _0377_;
 wire _0378_;
 wire _0379_;
 wire _0380_;
 wire _0381_;
 wire _0382_;
 wire _0383_;
 wire _0384_;
 wire _0385_;
 wire _0386_;
 wire _0387_;
 wire _0388_;
 wire _0389_;
 wire _0390_;
 wire _0391_;
 wire _0392_;
 wire _0393_;
 wire _0394_;
 wire _0395_;
 wire _0396_;
 wire _0397_;
 wire _0398_;
 wire _0399_;
 wire _0400_;
 wire _0401_;
 wire _0402_;
 wire _0403_;
 wire _0404_;
 wire _0405_;
 wire _0406_;
 wire _0407_;
 wire _0408_;
 wire _0409_;
 wire _0410_;
 wire _0411_;
 wire _0412_;
 wire _0413_;
 wire _0414_;
 wire _0415_;
 wire _0416_;
 wire _0417_;
 wire _0418_;
 wire _0419_;
 wire _0420_;
 wire _0421_;
 wire _0422_;
 wire _0423_;
 wire _0424_;
 wire _0425_;
 wire _0426_;
 wire _0427_;
 wire _0428_;
 wire _0429_;
 wire _0430_;
 wire _0431_;
 wire _0432_;
 wire _0433_;
 wire _0434_;
 wire _0435_;
 wire _0436_;
 wire _0437_;
 wire _0438_;
 wire _0439_;
 wire _0440_;
 wire _0441_;
 wire _0442_;
 wire _0443_;
 wire _0444_;
 wire _0445_;
 wire _0446_;
 wire _0447_;
 wire _0448_;
 wire _0449_;
 wire _0450_;
 wire _0451_;
 wire _0452_;
 wire _0453_;
 wire _0454_;
 wire _0455_;
 wire _0456_;
 wire _0457_;
 wire _0458_;
 wire _0459_;
 wire _0460_;
 wire _0461_;
 wire _0462_;
 wire _0463_;
 wire _0464_;
 wire _0465_;
 wire _0466_;
 wire _0467_;
 wire _0468_;
 wire _0469_;
 wire _0470_;
 wire _0471_;
 wire _0472_;
 wire _0473_;
 wire _0474_;
 wire _0475_;
 wire _0476_;
 wire _0477_;
 wire _0478_;
 wire _0479_;
 wire _0480_;
 wire _0481_;
 wire _0482_;
 wire _0483_;
 wire _0484_;
 wire _0485_;
 wire _0486_;
 wire _0487_;
 wire _0488_;
 wire _0489_;
 wire _0490_;
 wire _0491_;
 wire _0492_;
 wire _0493_;
 wire _0494_;
 wire _0495_;
 wire _0496_;
 wire _0497_;
 wire _0498_;
 wire _0499_;
 wire _0500_;
 wire _0501_;
 wire _0502_;
 wire _0503_;
 wire _0504_;
 wire _0505_;
 wire _0506_;
 wire _0507_;
 wire _0508_;
 wire _0509_;
 wire _0510_;
 wire _0511_;
 wire _0512_;
 wire _0513_;
 wire _0514_;
 wire _0515_;
 wire _0516_;
 wire _0517_;
 wire _0518_;
 wire _0519_;
 wire _0520_;
 wire _0521_;
 wire _0522_;
 wire _0523_;
 wire _0524_;
 wire _0525_;
 wire _0526_;
 wire _0527_;
 wire _0528_;
 wire _0529_;
 wire _0530_;
 wire _0531_;
 wire _0532_;
 wire _0533_;
 wire _0534_;
 wire _0535_;
 wire _0536_;
 wire _0537_;
 wire _0538_;
 wire _0539_;
 wire _0540_;
 wire _0541_;
 wire _0542_;
 wire _0543_;
 wire _0544_;
 wire _0545_;
 wire _0546_;
 wire _0547_;
 wire _0548_;
 wire _0549_;
 wire _0550_;
 wire _0551_;
 wire _0552_;
 wire _0553_;
 wire _0554_;
 wire _0555_;
 wire _0556_;
 wire _0557_;
 wire _0558_;
 wire _0559_;
 wire _0560_;
 wire _0561_;
 wire _0562_;
 wire _0565_;
 wire _0566_;
 wire bit_strobe;
 wire bit_valid;
 wire data_bit;
 wire data_strobe;
 wire dm_in;
 wire dm_sync;
 wire dp_sync;
 wire out_bit;
 wire rst_n_48m;
 wire rx_active;
 wire rx_active_prev;
 wire stuff_err;
 wire \u_bit_sync.capture_due ;
 wire \u_bit_sync.dm_f1 ;
 wire \u_bit_sync.dm_f2 ;
 wire \u_bit_sync.dm_r1 ;
 wire \u_bit_sync.dm_r2_d ;
 wire \u_bit_sync.run_active ;
 wire \u_tx_serializer.end_pending ;
 wire \u_tx_serializer.framer_txvalid ;
 wire \u_tx_serializer.out_of_reset ;
 wire \u_tx_serializer.u_framer.first_byte ;
 wire net111;
 wire net115;
 wire net112;
 wire net156;
 wire net113;
 wire net120;
 wire net124;
 wire clknet_4_3_0_clk_48m;
 wire net114;
 wire net117;
 wire net118;
 wire net155;
 wire clknet_4_5_0_clk_48m;
 wire clknet_4_2_0_clk_48m;
 wire clknet_4_1_0_clk_48m;
 wire net119;
 wire net123;
 wire net121;
 wire net150;
 wire net154;
 wire net153;
 wire net149;
 wire net127;
 wire net130;
 wire net129;
 wire net128;
 wire net142;
 wire net131;
 wire net132;
 wire net133;
 wire net141;
 wire net135;
 wire net134;
 wire net140;
 wire net137;
 wire net136;
 wire net139;
 wire net138;
 wire clknet_5_14__leaf_clk_48m;
 wire clknet_5_2__leaf_clk_48m;
 wire net148;
 wire net143;
 wire net144;
 wire net146;
 wire net145;
 wire net147;
 wire clknet_5_13__leaf_clk_48m;
 wire clknet_5_5__leaf_clk_48m;
 wire clknet_5_4__leaf_clk_48m;
 wire clknet_5_3__leaf_clk_48m;
 wire clknet_5_11__leaf_clk_48m;
 wire clknet_5_8__leaf_clk_48m;
 wire clknet_5_7__leaf_clk_48m;
 wire clknet_5_6__leaf_clk_48m;
 wire clknet_5_9__leaf_clk_48m;
 wire clknet_5_10__leaf_clk_48m;
 wire clknet_5_12__leaf_clk_48m;
 wire net107;
 wire net109;
 wire net116;
 wire net125;
 wire net108;
 wire net110;
 wire clknet_0_clk_48m;
 wire net158;
 wire net157;
 wire net159;
 wire clknet_4_0_0_clk_48m;
 wire clknet_4_4_0_clk_48m;
 wire clknet_5_1__leaf_clk_48m;
 wire clknet_5_0__leaf_clk_48m;
 wire clknet_4_15_0_clk_48m;
 wire clknet_4_14_0_clk_48m;
 wire clknet_4_10_0_clk_48m;
 wire clknet_4_9_0_clk_48m;
 wire clknet_4_7_0_clk_48m;
 wire clknet_4_6_0_clk_48m;
 wire clknet_4_8_0_clk_48m;
 wire clknet_4_11_0_clk_48m;
 wire clknet_4_12_0_clk_48m;
 wire clknet_4_13_0_clk_48m;
 wire clknet_5_15__leaf_clk_48m;
 wire clknet_5_16__leaf_clk_48m;
 wire clknet_5_17__leaf_clk_48m;
 wire clknet_5_18__leaf_clk_48m;
 wire clknet_5_19__leaf_clk_48m;
 wire clknet_5_20__leaf_clk_48m;
 wire clknet_5_21__leaf_clk_48m;
 wire clknet_5_22__leaf_clk_48m;
 wire clknet_5_23__leaf_clk_48m;
 wire clknet_5_24__leaf_clk_48m;
 wire clknet_5_25__leaf_clk_48m;
 wire clknet_5_26__leaf_clk_48m;
 wire clknet_5_27__leaf_clk_48m;
 wire clknet_5_28__leaf_clk_48m;
 wire clknet_5_29__leaf_clk_48m;
 wire clknet_5_30__leaf_clk_48m;
 wire clknet_5_31__leaf_clk_48m;
 wire [0:0] _0563_;
 wire [4:0] _0564_;
 wire [4:0] anchor_index;
 wire [0:0] attach_sync;
 wire [17:0] idle_cycles;
 wire [0:0] rst_sync;
 wire [0:0] se_meta;
 wire [1:0] se_sample_valid;
 wire [0:0] se_sync;
 wire [2:0] \u_bit_destuffer.ones_run ;
 wire [0:0] \u_bit_sync.anchor_line ;
 wire [4:0] \u_bit_sync.edge_idx ;
 wire [0:0] \u_bit_sync.schedule_line ;
 wire [31:0] \u_rx_framer.active_cycles ;
 wire [2:0] \u_rx_framer.bit_count ;
 wire [7:0] \u_rx_framer.byte_shreg ;
 wire [19:0] \u_rx_framer.se0_run ;
 wire [1:0] \u_tx_serializer.div_cnt ;
 wire [7:0] \u_tx_serializer.hold_byte ;
 wire [2:0] \u_tx_serializer.u_framer.bit_idx ;
 wire [7:0] \u_tx_serializer.u_framer.byte_reg ;
 wire [7:0] \u_tx_serializer.u_framer.state ;
 wire [2:0] \u_tx_serializer.u_stuffer.run ;

 sg13g2_inv_1 _0567_ (.Y(_0047_),
    .A(rx_dp));
 sg13g2_inv_1 _0568_ (.Y(_0186_),
    .A(_0021_));
 sg13g2_inv_1 _0569_ (.Y(_0563_[0]),
    .A(\u_bit_sync.edge_idx [0]));
 sg13g2_inv_1 _0570_ (.Y(_0187_),
    .A(\u_bit_sync.edge_idx [2]));
 sg13g2_inv_1 _0571_ (.Y(_0188_),
    .A(idle_cycles[7]));
 sg13g2_inv_1 _0572_ (.Y(_0189_),
    .A(idle_cycles[8]));
 sg13g2_inv_1 _0573_ (.Y(_0190_),
    .A(idle_cycles[9]));
 sg13g2_inv_1 _0574_ (.Y(_0191_),
    .A(\u_tx_serializer.u_framer.state [4]));
 sg13g2_inv_1 _0575_ (.Y(_0192_),
    .A(suspend_en));
 sg13g2_inv_1 _0576_ (.Y(_0193_),
    .A(\u_tx_serializer.out_of_reset ));
 sg13g2_inv_1 _0577_ (.Y(_0194_),
    .A(\u_tx_serializer.end_pending ));
 sg13g2_inv_1 _0578_ (.Y(_0195_),
    .A(\u_rx_framer.active_cycles [1]));
 sg13g2_inv_1 _0579_ (.Y(_0196_),
    .A(\u_rx_framer.active_cycles [8]));
 sg13g2_inv_1 _0580_ (.Y(_0197_),
    .A(\u_rx_framer.active_cycles [11]));
 sg13g2_inv_1 _0581_ (.Y(_0198_),
    .A(\u_rx_framer.active_cycles [16]));
 sg13g2_inv_1 _0582_ (.Y(_0199_),
    .A(\u_rx_framer.active_cycles [30]));
 sg13g2_inv_1 _0583_ (.Y(_0200_),
    .A(\u_tx_serializer.u_framer.bit_idx [1]));
 sg13g2_inv_1 _0584_ (.Y(_0012_),
    .A(\u_tx_serializer.div_cnt [0]));
 sg13g2_inv_1 _0585_ (.Y(_0201_),
    .A(\u_tx_serializer.u_stuffer.run [1]));
 sg13g2_inv_1 _0586_ (.Y(_0202_),
    .A(\u_tx_serializer.u_stuffer.run [2]));
 sg13g2_inv_1 _0587_ (.Y(_0203_),
    .A(\u_rx_framer.se0_run [4]));
 sg13g2_inv_1 _0588_ (.Y(_0204_),
    .A(\u_rx_framer.se0_run [15]));
 sg13g2_inv_1 _0589_ (.Y(_0205_),
    .A(\u_rx_framer.se0_run [16]));
 sg13g2_inv_1 _0590_ (.Y(_0206_),
    .A(\u_rx_framer.se0_run [17]));
 sg13g2_inv_1 _0591_ (.Y(_0207_),
    .A(\u_rx_framer.se0_run [19]));
 sg13g2_inv_1 _0592_ (.Y(_0208_),
    .A(idle_cycles[17]));
 sg13g2_inv_1 _0593_ (.Y(_0209_),
    .A(RxError));
 sg13g2_inv_1 _0594_ (.Y(_0210_),
    .A(rx_dm));
 sg13g2_inv_1 _0595_ (.Y(_0036_),
    .A(clknet_5_15__leaf_clk_48m));
 sg13g2_inv_1 _0596_ (.Y(dp_sync),
    .A(_0024_));
 sg13g2_nand2_1 _0597_ (.Y(_0211_),
    .A(rx_dp),
    .B(rx_dm));
 sg13g2_a21oi_1 _0598_ (.A1(_0047_),
    .A2(_0210_),
    .Y(_0212_),
    .B1(suspend_en));
 sg13g2_o21ai_1 _0599_ (.B1(rx_dp),
    .Y(_0213_),
    .A1(suspend_en),
    .A2(rx_dm));
 sg13g2_nand3_1 _0600_ (.B(_0211_),
    .C(_0212_),
    .A(rx_diff),
    .Y(_0214_));
 sg13g2_and2_1 _0601_ (.A(_0213_),
    .B(_0214_),
    .X(_0044_));
 sg13g2_and2_1 _0602_ (.A(\u_tx_serializer.div_cnt [1]),
    .B(\u_tx_serializer.div_cnt [0]),
    .X(_0215_));
 sg13g2_nand2_1 _0603_ (.Y(_0216_),
    .A(\u_tx_serializer.div_cnt [1]),
    .B(\u_tx_serializer.div_cnt [0]));
 sg13g2_a21oi_1 _0604_ (.A1(\u_tx_serializer.framer_txvalid ),
    .A2(_0215_),
    .Y(_0217_),
    .B1(_0028_));
 sg13g2_a21oi_1 _0605_ (.A1(\u_tx_serializer.u_framer.state [7]),
    .A2(_0215_),
    .Y(_0043_),
    .B1(_0217_));
 sg13g2_nand2b_1 _0606_ (.Y(_0218_),
    .B(_0030_),
    .A_N(\u_bit_sync.dm_r2_d ));
 sg13g2_nor2_1 _0607_ (.A(dm_sync),
    .B(_0025_),
    .Y(_0219_));
 sg13g2_a21oi_1 _0608_ (.A1(_0218_),
    .A2(_0219_),
    .Y(_0039_),
    .B1(dp_sync));
 sg13g2_nand2_1 _0609_ (.Y(_0220_),
    .A(\u_bit_sync.edge_idx [0]),
    .B(\u_bit_sync.edge_idx [1]));
 sg13g2_xor2_1 _0610_ (.B(\u_bit_sync.edge_idx [1]),
    .A(\u_bit_sync.edge_idx [0]),
    .X(_0564_[1]));
 sg13g2_nand3_1 _0611_ (.B(\u_bit_sync.edge_idx [1]),
    .C(\u_bit_sync.edge_idx [2]),
    .A(\u_bit_sync.edge_idx [0]),
    .Y(_0221_));
 sg13g2_xnor2_1 _0612_ (.Y(_0564_[2]),
    .A(\u_bit_sync.edge_idx [2]),
    .B(_0220_));
 sg13g2_or2_1 _0613_ (.X(_0222_),
    .B(\u_tx_serializer.u_framer.state [4]),
    .A(\u_tx_serializer.u_framer.state [2]));
 sg13g2_or3_1 _0614_ (.A(\u_tx_serializer.u_framer.state [6]),
    .B(\u_tx_serializer.u_framer.state [1]),
    .C(_0222_),
    .X(_0223_));
 sg13g2_or4_1 _0615_ (.A(\u_tx_serializer.u_framer.state [5]),
    .B(\u_tx_serializer.u_framer.state [3]),
    .C(\u_tx_serializer.u_framer.state [7]),
    .D(_0223_),
    .X(_0224_));
 sg13g2_nor2_1 _0616_ (.A(se_sync[0]),
    .B(_0026_),
    .Y(_0225_));
 sg13g2_nor3_1 _0617_ (.A(se_sync[0]),
    .B(suspend_en),
    .C(_0026_),
    .Y(_0226_));
 sg13g2_a21oi_1 _0618_ (.A1(se_sample_valid[1]),
    .A2(_0226_),
    .Y(_0227_),
    .B1(_0224_));
 sg13g2_nor4_1 _0619_ (.A(_0193_),
    .B(\u_tx_serializer.framer_txvalid ),
    .C(\u_tx_serializer.end_pending ),
    .D(_0227_),
    .Y(TxReady));
 sg13g2_nand3_1 _0620_ (.B(_0024_),
    .C(_0218_),
    .A(\u_bit_sync.anchor_line [0]),
    .Y(_0228_));
 sg13g2_nand2b_1 _0621_ (.Y(\u_bit_sync.schedule_line [0]),
    .B(_0228_),
    .A_N(dm_sync));
 sg13g2_nand4_1 _0622_ (.B(\u_bit_sync.edge_idx [1]),
    .C(\u_bit_sync.edge_idx [2]),
    .A(\u_bit_sync.edge_idx [0]),
    .Y(_0229_),
    .D(\u_bit_sync.edge_idx [3]));
 sg13g2_xnor2_1 _0623_ (.Y(_0564_[4]),
    .A(\u_bit_sync.edge_idx [4]),
    .B(_0229_));
 sg13g2_xnor2_1 _0624_ (.Y(_0564_[3]),
    .A(\u_bit_sync.edge_idx [3]),
    .B(_0221_));
 sg13g2_mux2_1 _0625_ (.A0(\u_tx_serializer.u_framer.state [5]),
    .A1(\u_tx_serializer.u_framer.state [3]),
    .S(_0216_),
    .X(_0002_));
 sg13g2_and2_1 _0626_ (.A(\u_tx_serializer.u_framer.bit_idx [0]),
    .B(\u_tx_serializer.u_framer.bit_idx [1]),
    .X(_0230_));
 sg13g2_nand2_1 _0627_ (.Y(_0231_),
    .A(\u_tx_serializer.u_framer.bit_idx [2]),
    .B(_0230_));
 sg13g2_nand3_1 _0628_ (.B(\u_tx_serializer.u_framer.bit_idx [2]),
    .C(_0230_),
    .A(\u_tx_serializer.u_framer.state [4]),
    .Y(_0232_));
 sg13g2_nand2b_1 _0629_ (.Y(_0233_),
    .B(\u_tx_serializer.u_stuffer.run [1]),
    .A_N(\u_tx_serializer.u_stuffer.run [0]));
 sg13g2_nand2_1 _0630_ (.Y(_0234_),
    .A(\u_tx_serializer.u_framer.state [2]),
    .B(_0215_));
 sg13g2_nor2_1 _0631_ (.A(\u_tx_serializer.u_framer.bit_idx [0]),
    .B(\u_tx_serializer.u_framer.bit_idx [1]),
    .Y(_0235_));
 sg13g2_nand3b_1 _0632_ (.B(\u_tx_serializer.u_framer.first_byte ),
    .C(_0235_),
    .Y(_0236_),
    .A_N(\u_tx_serializer.u_framer.bit_idx [2]));
 sg13g2_nor2_1 _0633_ (.A(_0234_),
    .B(_0236_),
    .Y(_0237_));
 sg13g2_nor2_1 _0634_ (.A(_0202_),
    .B(_0237_),
    .Y(_0238_));
 sg13g2_nor3_1 _0635_ (.A(_0202_),
    .B(_0233_),
    .C(_0237_),
    .Y(_0239_));
 sg13g2_nand2_1 _0636_ (.Y(_0240_),
    .A(\u_tx_serializer.u_framer.state [2]),
    .B(_0239_));
 sg13g2_a21o_1 _0637_ (.A2(_0240_),
    .A1(_0232_),
    .B1(_0216_),
    .X(_0241_));
 sg13g2_nand2_1 _0638_ (.Y(_0242_),
    .A(_0215_),
    .B(_0239_));
 sg13g2_nor2_1 _0639_ (.A(_0216_),
    .B(_0231_),
    .Y(_0243_));
 sg13g2_nand3b_1 _0640_ (.B(\u_tx_serializer.u_framer.state [2]),
    .C(_0242_),
    .Y(_0244_),
    .A_N(_0243_));
 sg13g2_nand3_1 _0641_ (.B(\u_tx_serializer.framer_txvalid ),
    .C(_0243_),
    .A(\u_tx_serializer.u_framer.state [2]),
    .Y(_0245_));
 sg13g2_nand3_1 _0642_ (.B(_0244_),
    .C(_0245_),
    .A(_0241_),
    .Y(_0001_));
 sg13g2_nor2b_1 _0643_ (.A(\u_tx_serializer.u_framer.bit_idx [1]),
    .B_N(\u_tx_serializer.u_framer.bit_idx [0]),
    .Y(_0246_));
 sg13g2_nor2_1 _0644_ (.A(\u_tx_serializer.u_framer.bit_idx [0]),
    .B(_0200_),
    .Y(_0247_));
 sg13g2_a22oi_1 _0645_ (.Y(_0248_),
    .B1(_0247_),
    .B2(\u_tx_serializer.u_framer.byte_reg [6]),
    .A2(_0235_),
    .A1(\u_tx_serializer.u_framer.byte_reg [4]));
 sg13g2_a22oi_1 _0646_ (.Y(_0249_),
    .B1(_0246_),
    .B2(\u_tx_serializer.u_framer.byte_reg [5]),
    .A2(_0230_),
    .A1(\u_tx_serializer.u_framer.byte_reg [7]));
 sg13g2_and2_1 _0647_ (.A(\u_tx_serializer.u_framer.bit_idx [2]),
    .B(_0248_),
    .X(_0250_));
 sg13g2_a21oi_1 _0648_ (.A1(\u_tx_serializer.u_framer.byte_reg [1]),
    .A2(_0246_),
    .Y(_0251_),
    .B1(\u_tx_serializer.u_framer.bit_idx [2]));
 sg13g2_and2_1 _0649_ (.A(\u_tx_serializer.u_framer.byte_reg [2]),
    .B(_0247_),
    .X(_0252_));
 sg13g2_a221oi_1 _0650_ (.B2(\u_tx_serializer.u_framer.byte_reg [0]),
    .C1(_0252_),
    .B1(_0235_),
    .A1(\u_tx_serializer.u_framer.byte_reg [3]),
    .Y(_0253_),
    .A2(_0230_));
 sg13g2_a221oi_1 _0651_ (.B2(_0253_),
    .C1(\u_tx_serializer.u_framer.state [6]),
    .B1(_0251_),
    .A1(_0249_),
    .Y(_0254_),
    .A2(_0250_));
 sg13g2_nor2b_1 _0652_ (.A(\u_tx_serializer.u_stuffer.run [1]),
    .B_N(\u_tx_serializer.u_stuffer.run [0]),
    .Y(_0255_));
 sg13g2_nand3_1 _0653_ (.B(_0254_),
    .C(_0255_),
    .A(_0238_),
    .Y(_0256_));
 sg13g2_nor4_1 _0654_ (.A(\u_tx_serializer.framer_txvalid ),
    .B(_0231_),
    .C(_0234_),
    .D(_0239_),
    .Y(_0257_));
 sg13g2_nand2_1 _0655_ (.Y(_0258_),
    .A(_0256_),
    .B(_0257_));
 sg13g2_nand2_1 _0656_ (.Y(_0259_),
    .A(\u_tx_serializer.u_framer.state [1]),
    .B(_0216_));
 sg13g2_nand2_1 _0657_ (.Y(_0260_),
    .A(\u_tx_serializer.u_framer.state [6]),
    .B(_0215_));
 sg13g2_nand3_1 _0658_ (.B(_0259_),
    .C(_0260_),
    .A(_0258_),
    .Y(_0000_));
 sg13g2_mux2_1 _0659_ (.A0(\u_tx_serializer.u_framer.state [1]),
    .A1(\u_tx_serializer.u_framer.state [5]),
    .S(_0216_),
    .X(_0004_));
 sg13g2_nor4_1 _0660_ (.A(\u_tx_serializer.framer_txvalid ),
    .B(_0231_),
    .C(_0234_),
    .D(_0256_),
    .Y(_0261_));
 sg13g2_a21o_1 _0661_ (.A2(_0216_),
    .A1(\u_tx_serializer.u_framer.state [6]),
    .B1(_0261_),
    .X(_0005_));
 sg13g2_and2_1 _0662_ (.A(\u_rx_framer.active_cycles [1]),
    .B(\u_rx_framer.active_cycles [0]),
    .X(_0262_));
 sg13g2_a21o_1 _0663_ (.A2(\u_rx_framer.active_cycles [0]),
    .A1(\u_rx_framer.active_cycles [1]),
    .B1(\u_rx_framer.active_cycles [2]),
    .X(_0263_));
 sg13g2_a21oi_1 _0664_ (.A1(\u_rx_framer.active_cycles [3]),
    .A2(_0263_),
    .Y(_0264_),
    .B1(\u_rx_framer.active_cycles [4]));
 sg13g2_nand2_1 _0665_ (.Y(_0265_),
    .A(\u_rx_framer.active_cycles [5]),
    .B(\u_rx_framer.active_cycles [6]));
 sg13g2_nor3_1 _0666_ (.A(\u_rx_framer.active_cycles [7]),
    .B(\u_rx_framer.active_cycles [8]),
    .C(\u_rx_framer.active_cycles [9]),
    .Y(_0266_));
 sg13g2_o21ai_1 _0667_ (.B1(_0266_),
    .Y(_0267_),
    .A1(_0264_),
    .A2(_0265_));
 sg13g2_or2_1 _0668_ (.X(_0268_),
    .B(\u_rx_framer.active_cycles [14]),
    .A(\u_rx_framer.active_cycles [13]));
 sg13g2_nor3_1 _0669_ (.A(\u_rx_framer.active_cycles [11]),
    .B(\u_rx_framer.active_cycles [12]),
    .C(\u_rx_framer.active_cycles [15]),
    .Y(_0269_));
 sg13g2_a21oi_1 _0670_ (.A1(\u_rx_framer.active_cycles [10]),
    .A2(_0267_),
    .Y(_0270_),
    .B1(_0268_));
 sg13g2_a21oi_1 _0671_ (.A1(_0269_),
    .A2(_0270_),
    .Y(_0271_),
    .B1(_0198_));
 sg13g2_nor4_1 _0672_ (.A(\u_rx_framer.active_cycles [17]),
    .B(\u_rx_framer.active_cycles [18]),
    .C(\u_rx_framer.active_cycles [19]),
    .D(\u_rx_framer.active_cycles [20]),
    .Y(_0272_));
 sg13g2_nor4_1 _0673_ (.A(\u_rx_framer.active_cycles [21]),
    .B(\u_rx_framer.active_cycles [22]),
    .C(\u_rx_framer.active_cycles [23]),
    .D(\u_rx_framer.active_cycles [24]),
    .Y(_0273_));
 sg13g2_nor4_1 _0674_ (.A(\u_rx_framer.active_cycles [29]),
    .B(\u_rx_framer.active_cycles [30]),
    .C(stuff_err),
    .D(\u_rx_framer.active_cycles [31]),
    .Y(_0274_));
 sg13g2_nor4_1 _0675_ (.A(\u_rx_framer.active_cycles [25]),
    .B(\u_rx_framer.active_cycles [26]),
    .C(\u_rx_framer.active_cycles [27]),
    .D(\u_rx_framer.active_cycles [28]),
    .Y(_0275_));
 sg13g2_nand4_1 _0676_ (.B(_0273_),
    .C(_0274_),
    .A(_0272_),
    .Y(_0276_),
    .D(_0275_));
 sg13g2_o21ai_1 _0677_ (.B1(net150),
    .Y(_0277_),
    .A1(_0271_),
    .A2(_0276_));
 sg13g2_nor4_1 _0678_ (.A(\u_rx_framer.se0_run [13]),
    .B(\u_rx_framer.se0_run [14]),
    .C(\u_rx_framer.se0_run [15]),
    .D(\u_rx_framer.se0_run [16]),
    .Y(_0278_));
 sg13g2_nor4_1 _0679_ (.A(\u_rx_framer.se0_run [8]),
    .B(\u_rx_framer.se0_run [9]),
    .C(\u_rx_framer.se0_run [10]),
    .D(\u_rx_framer.se0_run [12]),
    .Y(_0279_));
 sg13g2_nand2_1 _0680_ (.Y(_0280_),
    .A(_0278_),
    .B(_0279_));
 sg13g2_nor4_1 _0681_ (.A(\u_rx_framer.se0_run [17]),
    .B(\u_rx_framer.se0_run [18]),
    .C(\u_rx_framer.se0_run [19]),
    .D(_0280_),
    .Y(_0281_));
 sg13g2_a21oi_1 _0682_ (.A1(\u_rx_framer.se0_run [1]),
    .A2(\u_rx_framer.se0_run [0]),
    .Y(_0282_),
    .B1(\u_rx_framer.se0_run [2]));
 sg13g2_nor2_1 _0683_ (.A(\u_rx_framer.se0_run [7]),
    .B(\u_rx_framer.se0_run [11]),
    .Y(_0283_));
 sg13g2_nor4_1 _0684_ (.A(\u_rx_framer.se0_run [3]),
    .B(\u_rx_framer.se0_run [4]),
    .C(\u_rx_framer.se0_run [5]),
    .D(\u_rx_framer.se0_run [6]),
    .Y(_0284_));
 sg13g2_nand4_1 _0685_ (.B(_0282_),
    .C(_0283_),
    .A(_0281_),
    .Y(_0285_),
    .D(_0284_));
 sg13g2_nor2_1 _0686_ (.A(dm_sync),
    .B(_0024_),
    .Y(_0286_));
 sg13g2_nand3_1 _0687_ (.B(_0285_),
    .C(_0286_),
    .A(net149),
    .Y(_0287_));
 sg13g2_nand2_1 _0688_ (.Y(_0288_),
    .A(_0277_),
    .B(_0287_));
 sg13g2_nand3_1 _0689_ (.B(\u_rx_framer.bit_count [1]),
    .C(\u_rx_framer.bit_count [2]),
    .A(\u_rx_framer.bit_count [0]),
    .Y(_0289_));
 sg13g2_nand2_1 _0690_ (.Y(_0290_),
    .A(net149),
    .B(bit_valid));
 sg13g2_nor3_1 _0691_ (.A(bus_reset),
    .B(_0289_),
    .C(_0290_),
    .Y(_0291_));
 sg13g2_nor2b_1 _0692_ (.A(_0288_),
    .B_N(_0291_),
    .Y(_0008_));
 sg13g2_xor2_1 _0693_ (.B(\u_tx_serializer.div_cnt [0]),
    .A(\u_tx_serializer.div_cnt [1]),
    .X(_0013_));
 sg13g2_mux2_1 _0694_ (.A0(\u_tx_serializer.u_framer.state [3]),
    .A1(\u_tx_serializer.u_framer.state [7]),
    .S(_0216_),
    .X(_0006_));
 sg13g2_nand2_1 _0695_ (.Y(_0292_),
    .A(_0032_),
    .B(_0223_));
 sg13g2_nor2_1 _0696_ (.A(\u_tx_serializer.u_framer.state [7]),
    .B(_0292_),
    .Y(_0293_));
 sg13g2_nor4_1 _0697_ (.A(\u_tx_serializer.u_framer.state [5]),
    .B(\u_tx_serializer.u_framer.state [3]),
    .C(\u_tx_serializer.u_framer.state [7]),
    .D(_0292_),
    .Y(tx_dm));
 sg13g2_nor3_1 _0698_ (.A(\u_tx_serializer.u_framer.state [5]),
    .B(\u_tx_serializer.u_framer.state [3]),
    .C(_0293_),
    .Y(tx_dp));
 sg13g2_nand2_1 _0699_ (.Y(_0294_),
    .A(\u_bit_destuffer.ones_run [2]),
    .B(\u_bit_destuffer.ones_run [1]));
 sg13g2_nand4_1 _0700_ (.B(net149),
    .C(\u_bit_destuffer.ones_run [2]),
    .A(_0021_),
    .Y(_0295_),
    .D(\u_bit_destuffer.ones_run [1]));
 sg13g2_and2_1 _0701_ (.A(data_strobe),
    .B(_0295_),
    .X(_0007_));
 sg13g2_and2_1 _0702_ (.A(net149),
    .B(data_bit),
    .X(_0296_));
 sg13g2_nand2_1 _0703_ (.Y(_0297_),
    .A(data_strobe),
    .B(_0296_));
 sg13g2_nor3_1 _0704_ (.A(_0186_),
    .B(_0294_),
    .C(_0297_),
    .Y(_0010_));
 sg13g2_nand4_1 _0705_ (.B(\u_rx_framer.se0_run [4]),
    .C(\u_rx_framer.se0_run [5]),
    .A(\u_rx_framer.se0_run [3]),
    .Y(_0298_),
    .D(\u_rx_framer.se0_run [6]));
 sg13g2_nand3_1 _0706_ (.B(_0283_),
    .C(_0298_),
    .A(_0281_),
    .Y(_0009_));
 sg13g2_nor2b_1 _0707_ (.A(_0020_),
    .B_N(bit_strobe),
    .Y(_0011_));
 sg13g2_nand3b_1 _0708_ (.B(_0215_),
    .C(\u_tx_serializer.framer_txvalid ),
    .Y(_0299_),
    .A_N(_0028_));
 sg13g2_o21ai_1 _0709_ (.B1(_0299_),
    .Y(_0003_),
    .A1(_0191_),
    .A2(_0243_));
 sg13g2_xor2_1 _0710_ (.B(\u_bit_sync.schedule_line [0]),
    .A(\u_bit_sync.dm_f2 ),
    .X(_0300_));
 sg13g2_nor2b_1 _0711_ (.A(dm_sync),
    .B_N(_0024_),
    .Y(_0301_));
 sg13g2_nand2b_1 _0712_ (.Y(_0302_),
    .B(_0024_),
    .A_N(dm_sync));
 sg13g2_xnor2_1 _0713_ (.Y(_0303_),
    .A(dm_sync),
    .B(\u_bit_sync.anchor_line [0]));
 sg13g2_xnor2_1 _0714_ (.Y(_0304_),
    .A(_0024_),
    .B(_0025_));
 sg13g2_a22oi_1 _0715_ (.Y(_0305_),
    .B1(_0303_),
    .B2(_0304_),
    .A2(_0301_),
    .A1(_0218_));
 sg13g2_xnor2_1 _0716_ (.Y(_0306_),
    .A(\u_bit_sync.edge_idx [0]),
    .B(_0301_));
 sg13g2_mux2_1 _0717_ (.A0(anchor_index[0]),
    .A1(_0306_),
    .S(_0305_),
    .X(_0077_));
 sg13g2_and2_1 _0718_ (.A(_0563_[0]),
    .B(_0077_),
    .X(_0307_));
 sg13g2_a21o_1 _0719_ (.A2(_0302_),
    .A1(\u_bit_sync.edge_idx [0]),
    .B1(\u_bit_sync.edge_idx [1]),
    .X(_0308_));
 sg13g2_nand2b_1 _0720_ (.Y(_0309_),
    .B(_0302_),
    .A_N(_0220_));
 sg13g2_nor2_1 _0721_ (.A(anchor_index[1]),
    .B(_0305_),
    .Y(_0310_));
 sg13g2_and3_1 _0722_ (.X(_0311_),
    .A(_0305_),
    .B(_0308_),
    .C(_0309_));
 sg13g2_nor2_1 _0723_ (.A(_0310_),
    .B(_0311_),
    .Y(_0076_));
 sg13g2_nor3_1 _0724_ (.A(\u_bit_sync.edge_idx [1]),
    .B(_0310_),
    .C(_0311_),
    .Y(_0312_));
 sg13g2_o21ai_1 _0725_ (.B1(\u_bit_sync.edge_idx [1]),
    .Y(_0313_),
    .A1(_0310_),
    .A2(_0311_));
 sg13g2_nand2b_1 _0726_ (.Y(_0314_),
    .B(_0313_),
    .A_N(_0312_));
 sg13g2_xnor2_1 _0727_ (.Y(_0315_),
    .A(_0307_),
    .B(_0314_));
 sg13g2_xnor2_1 _0728_ (.Y(_0316_),
    .A(\u_bit_sync.edge_idx [0]),
    .B(_0077_));
 sg13g2_xnor2_1 _0729_ (.Y(_0317_),
    .A(_0027_),
    .B(_0039_));
 sg13g2_nor2_1 _0730_ (.A(\u_bit_sync.run_active ),
    .B(net118),
    .Y(_0318_));
 sg13g2_nand3b_1 _0731_ (.B(_0317_),
    .C(_0316_),
    .Y(_0319_),
    .A_N(_0318_));
 sg13g2_nor3_1 _0732_ (.A(_0300_),
    .B(_0315_),
    .C(_0319_),
    .Y(\u_bit_sync.capture_due ));
 sg13g2_and2_1 _0733_ (.A(_0192_),
    .B(_0224_),
    .X(tx_en));
 sg13g2_a21o_1 _0734_ (.A2(RxError),
    .A1(rx_active_prev),
    .B1(rx_active),
    .X(RxActive));
 sg13g2_o21ai_1 _0735_ (.B1(_0214_),
    .Y(_0320_),
    .A1(rx_dm),
    .A2(_0212_));
 sg13g2_inv_1 _0736_ (.Y(dm_in),
    .A(_0320_));
 sg13g2_nand2b_1 _0737_ (.Y(_0321_),
    .B(bit_valid),
    .A_N(net149));
 sg13g2_nand3b_1 _0738_ (.B(bit_valid),
    .C(_0018_),
    .Y(_0322_),
    .A_N(rx_active));
 sg13g2_nand4_1 _0739_ (.B(out_bit),
    .C(_0017_),
    .A(_0019_),
    .Y(_0323_),
    .D(_0014_));
 sg13g2_nand3_1 _0740_ (.B(_0016_),
    .C(_0015_),
    .A(_0033_),
    .Y(_0324_));
 sg13g2_nor3_1 _0741_ (.A(_0322_),
    .B(_0323_),
    .C(_0324_),
    .Y(_0325_));
 sg13g2_or3_1 _0742_ (.A(_0322_),
    .B(_0323_),
    .C(_0324_),
    .X(_0326_));
 sg13g2_nand4_1 _0743_ (.B(out_bit),
    .C(_0016_),
    .A(_0019_),
    .Y(_0327_),
    .D(_0014_));
 sg13g2_nand3_1 _0744_ (.B(_0017_),
    .C(_0015_),
    .A(_0033_),
    .Y(_0328_));
 sg13g2_nor3_1 _0745_ (.A(_0322_),
    .B(_0327_),
    .C(_0328_),
    .Y(_0329_));
 sg13g2_nand3b_1 _0746_ (.B(\u_rx_framer.active_cycles [2]),
    .C(net116),
    .Y(_0330_),
    .A_N(net150));
 sg13g2_and2_1 _0747_ (.A(\u_rx_framer.active_cycles [2]),
    .B(_0262_),
    .X(_0331_));
 sg13g2_nand2_1 _0748_ (.Y(_0332_),
    .A(net150),
    .B(_0263_));
 sg13g2_o21ai_1 _0749_ (.B1(_0330_),
    .Y(_0048_),
    .A1(_0331_),
    .A2(_0332_));
 sg13g2_o21ai_1 _0750_ (.B1(\u_rx_framer.active_cycles [0]),
    .Y(_0333_),
    .A1(net150),
    .A2(_0325_));
 sg13g2_a221oi_1 _0751_ (.B2(_0195_),
    .C1(net117),
    .B1(_0333_),
    .A1(net150),
    .Y(_0049_),
    .A2(_0262_));
 sg13g2_o21ai_1 _0752_ (.B1(_0333_),
    .Y(_0334_),
    .A1(net150),
    .A2(\u_rx_framer.active_cycles [0]));
 sg13g2_inv_1 _0753_ (.Y(_0050_),
    .A(_0334_));
 sg13g2_a22oi_1 _0754_ (.Y(_0335_),
    .B1(_0290_),
    .B2(_0326_),
    .A2(bus_reset),
    .A1(net149));
 sg13g2_nand3_1 _0755_ (.B(_0287_),
    .C(_0335_),
    .A(_0277_),
    .Y(_0336_));
 sg13g2_and2_1 _0756_ (.A(\u_rx_framer.byte_shreg [6]),
    .B(net112),
    .X(_0337_));
 sg13g2_nor2_1 _0757_ (.A(_0325_),
    .B(_0336_),
    .Y(_0338_));
 sg13g2_a21o_1 _0758_ (.A2(net107),
    .A1(\u_rx_framer.byte_shreg [7]),
    .B1(_0337_),
    .X(_0051_));
 sg13g2_nor2_1 _0759_ (.A(\u_tx_serializer.u_framer.state [2]),
    .B(_0299_),
    .Y(_0339_));
 sg13g2_nor2_1 _0760_ (.A(_0239_),
    .B(_0245_),
    .Y(_0340_));
 sg13g2_nor2_1 _0761_ (.A(_0339_),
    .B(_0340_),
    .Y(_0341_));
 sg13g2_mux2_1 _0762_ (.A0(\u_tx_serializer.hold_byte [6]),
    .A1(\u_tx_serializer.u_framer.byte_reg [6]),
    .S(_0341_),
    .X(_0052_));
 sg13g2_mux2_1 _0763_ (.A0(\u_tx_serializer.hold_byte [5]),
    .A1(\u_tx_serializer.u_framer.byte_reg [5]),
    .S(_0341_),
    .X(_0053_));
 sg13g2_mux2_1 _0764_ (.A0(\u_tx_serializer.hold_byte [4]),
    .A1(\u_tx_serializer.u_framer.byte_reg [4]),
    .S(_0341_),
    .X(_0054_));
 sg13g2_mux2_1 _0765_ (.A0(\u_tx_serializer.hold_byte [3]),
    .A1(\u_tx_serializer.u_framer.byte_reg [3]),
    .S(_0341_),
    .X(_0055_));
 sg13g2_mux2_1 _0766_ (.A0(\u_tx_serializer.hold_byte [2]),
    .A1(\u_tx_serializer.u_framer.byte_reg [2]),
    .S(_0341_),
    .X(_0056_));
 sg13g2_mux2_1 _0767_ (.A0(\u_tx_serializer.hold_byte [1]),
    .A1(\u_tx_serializer.u_framer.byte_reg [1]),
    .S(_0341_),
    .X(_0057_));
 sg13g2_mux2_1 _0768_ (.A0(\u_tx_serializer.hold_byte [0]),
    .A1(\u_tx_serializer.u_framer.byte_reg [0]),
    .S(_0341_),
    .X(_0058_));
 sg13g2_and2_1 _0769_ (.A(\u_rx_framer.byte_shreg [5]),
    .B(net112),
    .X(_0342_));
 sg13g2_a21o_1 _0770_ (.A2(net107),
    .A1(\u_rx_framer.byte_shreg [6]),
    .B1(_0342_),
    .X(_0059_));
 sg13g2_and2_1 _0771_ (.A(\u_rx_framer.byte_shreg [4]),
    .B(net112),
    .X(_0343_));
 sg13g2_a21o_1 _0772_ (.A2(net107),
    .A1(\u_rx_framer.byte_shreg [5]),
    .B1(_0343_),
    .X(_0060_));
 sg13g2_and2_1 _0773_ (.A(\u_rx_framer.byte_shreg [3]),
    .B(net112),
    .X(_0344_));
 sg13g2_a21o_1 _0774_ (.A2(net107),
    .A1(\u_rx_framer.byte_shreg [4]),
    .B1(_0344_),
    .X(_0061_));
 sg13g2_and2_1 _0775_ (.A(\u_rx_framer.byte_shreg [2]),
    .B(net112),
    .X(_0345_));
 sg13g2_a21o_1 _0776_ (.A2(net107),
    .A1(\u_rx_framer.byte_shreg [3]),
    .B1(_0345_),
    .X(_0062_));
 sg13g2_and2_1 _0777_ (.A(\u_rx_framer.byte_shreg [1]),
    .B(net112),
    .X(_0346_));
 sg13g2_a21o_1 _0778_ (.A2(net107),
    .A1(\u_rx_framer.byte_shreg [2]),
    .B1(_0346_),
    .X(_0063_));
 sg13g2_and2_1 _0779_ (.A(\u_rx_framer.bit_count [1]),
    .B(_0336_),
    .X(_0347_));
 sg13g2_xor2_1 _0780_ (.B(\u_rx_framer.bit_count [1]),
    .A(\u_rx_framer.bit_count [0]),
    .X(_0348_));
 sg13g2_a21o_1 _0781_ (.A2(_0348_),
    .A1(_0338_),
    .B1(_0347_),
    .X(_0064_));
 sg13g2_mux2_1 _0782_ (.A0(net107),
    .A1(net112),
    .S(\u_rx_framer.bit_count [0]),
    .X(_0065_));
 sg13g2_mux2_1 _0783_ (.A0(\u_tx_serializer.hold_byte [7]),
    .A1(\u_tx_serializer.u_framer.byte_reg [7]),
    .S(_0341_),
    .X(_0066_));
 sg13g2_nand4_1 _0784_ (.B(_0287_),
    .C(_0291_),
    .A(_0277_),
    .Y(_0349_),
    .D(_0326_));
 sg13g2_mux2_1 _0785_ (.A0(out_bit),
    .A1(DataIn[7]),
    .S(_0349_),
    .X(_0067_));
 sg13g2_mux2_1 _0786_ (.A0(_0015_),
    .A1(_0014_),
    .S(_0321_),
    .X(_0068_));
 sg13g2_mux2_1 _0787_ (.A0(_0016_),
    .A1(_0015_),
    .S(_0321_),
    .X(_0069_));
 sg13g2_mux2_1 _0788_ (.A0(_0017_),
    .A1(_0016_),
    .S(_0321_),
    .X(_0070_));
 sg13g2_nand2_1 _0789_ (.Y(_0350_),
    .A(_0017_),
    .B(_0321_));
 sg13g2_nand2_1 _0790_ (.Y(_0071_),
    .A(_0322_),
    .B(_0350_));
 sg13g2_nand2_1 _0791_ (.Y(_0351_),
    .A(_0234_),
    .B(_0260_));
 sg13g2_nor2_1 _0792_ (.A(_0237_),
    .B(_0255_),
    .Y(_0352_));
 sg13g2_o21ai_1 _0793_ (.B1(_0352_),
    .Y(_0353_),
    .A1(\u_tx_serializer.u_stuffer.run [2]),
    .A2(_0233_));
 sg13g2_nand3_1 _0794_ (.B(_0351_),
    .C(_0353_),
    .A(_0254_),
    .Y(_0354_));
 sg13g2_o21ai_1 _0795_ (.B1(_0354_),
    .Y(_0072_),
    .A1(_0201_),
    .A2(_0351_));
 sg13g2_nand2b_1 _0796_ (.Y(_0355_),
    .B(_0254_),
    .A_N(_0239_));
 sg13g2_nor2_1 _0797_ (.A(_0237_),
    .B(_0355_),
    .Y(_0356_));
 sg13g2_a21oi_1 _0798_ (.A1(_0351_),
    .A2(_0356_),
    .Y(_0357_),
    .B1(\u_tx_serializer.u_stuffer.run [0]));
 sg13g2_a21oi_1 _0799_ (.A1(\u_tx_serializer.u_stuffer.run [0]),
    .A2(_0351_),
    .Y(_0073_),
    .B1(_0357_));
 sg13g2_nor2_1 _0800_ (.A(\u_bit_sync.edge_idx [2]),
    .B(_0308_),
    .Y(_0358_));
 sg13g2_nor3_1 _0801_ (.A(\u_bit_sync.edge_idx [2]),
    .B(\u_bit_sync.edge_idx [3]),
    .C(_0308_),
    .Y(_0359_));
 sg13g2_xor2_1 _0802_ (.B(_0358_),
    .A(\u_bit_sync.edge_idx [3]),
    .X(_0360_));
 sg13g2_nor2b_1 _0803_ (.A(net118),
    .B_N(anchor_index[3]),
    .Y(_0361_));
 sg13g2_a21oi_1 _0804_ (.A1(net118),
    .A2(_0360_),
    .Y(_0362_),
    .B1(_0361_));
 sg13g2_inv_1 _0805_ (.Y(_0074_),
    .A(_0362_));
 sg13g2_xnor2_1 _0806_ (.Y(_0363_),
    .A(_0187_),
    .B(_0308_));
 sg13g2_nor2_1 _0807_ (.A(anchor_index[2]),
    .B(net118),
    .Y(_0364_));
 sg13g2_a21oi_1 _0808_ (.A1(net118),
    .A2(_0363_),
    .Y(_0075_),
    .B1(_0364_));
 sg13g2_mux2_1 _0809_ (.A0(_0019_),
    .A1(_0018_),
    .S(_0321_),
    .X(_0078_));
 sg13g2_nand2_1 _0810_ (.Y(_0365_),
    .A(_0019_),
    .B(_0321_));
 sg13g2_o21ai_1 _0811_ (.B1(_0365_),
    .Y(_0079_),
    .A1(out_bit),
    .A2(_0321_));
 sg13g2_and2_1 _0812_ (.A(idle_cycles[0]),
    .B(idle_cycles[1]),
    .X(_0366_));
 sg13g2_and4_1 _0813_ (.A(idle_cycles[0]),
    .B(idle_cycles[1]),
    .C(idle_cycles[2]),
    .D(idle_cycles[3]),
    .X(_0367_));
 sg13g2_nand3_1 _0814_ (.B(idle_cycles[5]),
    .C(_0367_),
    .A(idle_cycles[4]),
    .Y(_0368_));
 sg13g2_nand4_1 _0815_ (.B(idle_cycles[5]),
    .C(idle_cycles[6]),
    .A(idle_cycles[4]),
    .Y(_0369_),
    .D(_0367_));
 sg13g2_nor2_1 _0816_ (.A(_0188_),
    .B(_0369_),
    .Y(_0370_));
 sg13g2_nor3_1 _0817_ (.A(_0188_),
    .B(_0189_),
    .C(_0369_),
    .Y(_0371_));
 sg13g2_nor4_1 _0818_ (.A(_0188_),
    .B(_0189_),
    .C(_0190_),
    .D(_0369_),
    .Y(_0372_));
 sg13g2_and2_1 _0819_ (.A(idle_cycles[10]),
    .B(_0372_),
    .X(_0373_));
 sg13g2_and3_1 _0820_ (.X(_0374_),
    .A(idle_cycles[10]),
    .B(idle_cycles[11]),
    .C(_0372_));
 sg13g2_and2_1 _0821_ (.A(idle_cycles[12]),
    .B(_0374_),
    .X(_0375_));
 sg13g2_nand2_1 _0822_ (.Y(_0376_),
    .A(idle_cycles[12]),
    .B(idle_cycles[13]));
 sg13g2_and3_1 _0823_ (.X(_0377_),
    .A(idle_cycles[12]),
    .B(idle_cycles[13]),
    .C(_0374_));
 sg13g2_and2_1 _0824_ (.A(idle_cycles[14]),
    .B(_0377_),
    .X(_0378_));
 sg13g2_and2_1 _0825_ (.A(idle_cycles[15]),
    .B(_0378_),
    .X(_0379_));
 sg13g2_and2_1 _0826_ (.A(idle_cycles[16]),
    .B(_0379_),
    .X(_0380_));
 sg13g2_nand3_1 _0827_ (.B(idle_cycles[16]),
    .C(_0378_),
    .A(idle_cycles[15]),
    .Y(_0381_));
 sg13g2_nor2_1 _0828_ (.A(idle_cycles[16]),
    .B(_0379_),
    .Y(_0382_));
 sg13g2_nand2_1 _0829_ (.Y(_0383_),
    .A(TxValid),
    .B(TxReady));
 sg13g2_nor2_1 _0830_ (.A(\u_tx_serializer.framer_txvalid ),
    .B(_0224_),
    .Y(_0384_));
 sg13g2_nand3_1 _0831_ (.B(_0383_),
    .C(_0384_),
    .A(_0225_),
    .Y(_0385_));
 sg13g2_nor3_1 _0832_ (.A(_0380_),
    .B(_0382_),
    .C(_0385_),
    .Y(_0080_));
 sg13g2_nor2_1 _0833_ (.A(idle_cycles[15]),
    .B(_0378_),
    .Y(_0386_));
 sg13g2_nor3_1 _0834_ (.A(_0379_),
    .B(_0385_),
    .C(_0386_),
    .Y(_0081_));
 sg13g2_nor2_1 _0835_ (.A(idle_cycles[14]),
    .B(_0377_),
    .Y(_0387_));
 sg13g2_nor3_1 _0836_ (.A(_0378_),
    .B(net111),
    .C(_0387_),
    .Y(_0082_));
 sg13g2_nor2_1 _0837_ (.A(idle_cycles[13]),
    .B(_0375_),
    .Y(_0388_));
 sg13g2_nor3_1 _0838_ (.A(_0377_),
    .B(net111),
    .C(_0388_),
    .Y(_0083_));
 sg13g2_nor2_1 _0839_ (.A(idle_cycles[12]),
    .B(_0374_),
    .Y(_0389_));
 sg13g2_nor3_1 _0840_ (.A(_0375_),
    .B(net111),
    .C(_0389_),
    .Y(_0084_));
 sg13g2_nor2_1 _0841_ (.A(idle_cycles[11]),
    .B(_0373_),
    .Y(_0390_));
 sg13g2_nor3_1 _0842_ (.A(_0374_),
    .B(net111),
    .C(_0390_),
    .Y(_0085_));
 sg13g2_nor2_1 _0843_ (.A(idle_cycles[10]),
    .B(_0372_),
    .Y(_0391_));
 sg13g2_nor3_1 _0844_ (.A(_0373_),
    .B(net111),
    .C(_0391_),
    .Y(_0086_));
 sg13g2_nor2_1 _0845_ (.A(idle_cycles[9]),
    .B(_0371_),
    .Y(_0392_));
 sg13g2_nor3_1 _0846_ (.A(_0372_),
    .B(net111),
    .C(_0392_),
    .Y(_0087_));
 sg13g2_xor2_1 _0847_ (.B(\u_bit_sync.dm_f2 ),
    .A(_0027_),
    .X(_0393_));
 sg13g2_mux2_1 _0848_ (.A0(_0020_),
    .A1(_0393_),
    .S(\u_bit_sync.capture_due ),
    .X(_0088_));
 sg13g2_nor2_1 _0849_ (.A(idle_cycles[8]),
    .B(_0370_),
    .Y(_0394_));
 sg13g2_nor3_1 _0850_ (.A(_0371_),
    .B(net111),
    .C(_0394_),
    .Y(_0089_));
 sg13g2_and2_1 _0851_ (.A(_0188_),
    .B(_0369_),
    .X(_0395_));
 sg13g2_nor3_1 _0852_ (.A(_0370_),
    .B(net111),
    .C(_0395_),
    .Y(_0090_));
 sg13g2_nor2b_1 _0853_ (.A(data_strobe),
    .B_N(net149),
    .Y(_0396_));
 sg13g2_nor2_1 _0854_ (.A(_0021_),
    .B(_0396_),
    .Y(_0397_));
 sg13g2_a21oi_1 _0855_ (.A1(_0294_),
    .A2(_0296_),
    .Y(_0398_),
    .B1(_0396_));
 sg13g2_xnor2_1 _0856_ (.Y(_0399_),
    .A(\u_bit_destuffer.ones_run [1]),
    .B(_0397_));
 sg13g2_nor2_1 _0857_ (.A(_0398_),
    .B(_0399_),
    .Y(_0091_));
 sg13g2_nand4_1 _0858_ (.B(data_bit),
    .C(data_strobe),
    .A(_0021_),
    .Y(_0400_),
    .D(_0294_));
 sg13g2_o21ai_1 _0859_ (.B1(net149),
    .Y(_0401_),
    .A1(_0021_),
    .A2(data_strobe));
 sg13g2_nor2b_1 _0860_ (.A(_0401_),
    .B_N(_0400_),
    .Y(_0092_));
 sg13g2_xor2_1 _0861_ (.B(_0368_),
    .A(idle_cycles[6]),
    .X(_0402_));
 sg13g2_nor2_1 _0862_ (.A(net110),
    .B(_0402_),
    .Y(_0093_));
 sg13g2_a21o_1 _0863_ (.A2(_0367_),
    .A1(idle_cycles[4]),
    .B1(idle_cycles[5]),
    .X(_0403_));
 sg13g2_nand2_1 _0864_ (.Y(_0404_),
    .A(_0368_),
    .B(_0403_));
 sg13g2_nor2_1 _0865_ (.A(net110),
    .B(_0404_),
    .Y(_0094_));
 sg13g2_nand3_1 _0866_ (.B(_0215_),
    .C(_0222_),
    .A(_0028_),
    .Y(_0405_));
 sg13g2_a22oi_1 _0867_ (.Y(_0406_),
    .B1(_0299_),
    .B2(_0405_),
    .A2(_0239_),
    .A1(\u_tx_serializer.u_framer.state [2]));
 sg13g2_nand2_1 _0868_ (.Y(_0407_),
    .A(_0222_),
    .B(_0406_));
 sg13g2_or3_1 _0869_ (.A(_0230_),
    .B(_0235_),
    .C(_0407_),
    .X(_0408_));
 sg13g2_o21ai_1 _0870_ (.B1(_0408_),
    .Y(_0095_),
    .A1(_0200_),
    .A2(_0406_));
 sg13g2_nand3_1 _0871_ (.B(_0222_),
    .C(_0406_),
    .A(\u_tx_serializer.u_framer.bit_idx [0]),
    .Y(_0409_));
 sg13g2_o21ai_1 _0872_ (.B1(_0409_),
    .Y(_0410_),
    .A1(\u_tx_serializer.u_framer.bit_idx [0]),
    .A2(_0406_));
 sg13g2_inv_1 _0873_ (.Y(_0096_),
    .A(_0410_));
 sg13g2_xnor2_1 _0874_ (.Y(_0411_),
    .A(idle_cycles[4]),
    .B(_0367_));
 sg13g2_nor2_1 _0875_ (.A(net110),
    .B(_0411_),
    .Y(_0097_));
 sg13g2_nor2_1 _0876_ (.A(idle_cycles[0]),
    .B(idle_cycles[1]),
    .Y(_0412_));
 sg13g2_nor4_1 _0877_ (.A(idle_cycles[2]),
    .B(idle_cycles[3]),
    .C(idle_cycles[4]),
    .D(idle_cycles[5]),
    .Y(_0413_));
 sg13g2_nor4_1 _0878_ (.A(idle_cycles[14]),
    .B(idle_cycles[15]),
    .C(idle_cycles[16]),
    .D(_0208_),
    .Y(_0414_));
 sg13g2_or4_1 _0879_ (.A(idle_cycles[6]),
    .B(_0188_),
    .C(idle_cycles[8]),
    .D(_0190_),
    .X(_0415_));
 sg13g2_nor4_1 _0880_ (.A(idle_cycles[10]),
    .B(idle_cycles[11]),
    .C(_0376_),
    .D(_0415_),
    .Y(_0416_));
 sg13g2_nand4_1 _0881_ (.B(_0413_),
    .C(_0414_),
    .A(_0412_),
    .Y(_0417_),
    .D(_0416_));
 sg13g2_a21oi_1 _0882_ (.A1(_0192_),
    .A2(_0417_),
    .Y(_0098_),
    .B1(_0385_));
 sg13g2_a21oi_1 _0883_ (.A1(_0230_),
    .A2(_0406_),
    .Y(_0418_),
    .B1(\u_tx_serializer.u_framer.bit_idx [2]));
 sg13g2_nand2_1 _0884_ (.Y(_0419_),
    .A(_0222_),
    .B(_0231_));
 sg13g2_a21oi_1 _0885_ (.A1(_0406_),
    .A2(_0419_),
    .Y(_0099_),
    .B1(_0418_));
 sg13g2_a21oi_1 _0886_ (.A1(idle_cycles[2]),
    .A2(_0366_),
    .Y(_0420_),
    .B1(idle_cycles[3]));
 sg13g2_nor3_1 _0887_ (.A(_0367_),
    .B(net110),
    .C(_0420_),
    .Y(_0100_));
 sg13g2_xnor2_1 _0888_ (.Y(_0421_),
    .A(idle_cycles[2]),
    .B(_0366_));
 sg13g2_nor2_1 _0889_ (.A(net110),
    .B(_0421_),
    .Y(_0101_));
 sg13g2_mux2_1 _0890_ (.A0(\u_rx_framer.byte_shreg [7]),
    .A1(DataIn[6]),
    .S(_0349_),
    .X(_0102_));
 sg13g2_mux2_1 _0891_ (.A0(\u_rx_framer.byte_shreg [6]),
    .A1(DataIn[5]),
    .S(_0349_),
    .X(_0103_));
 sg13g2_mux2_1 _0892_ (.A0(\u_rx_framer.byte_shreg [5]),
    .A1(DataIn[4]),
    .S(_0349_),
    .X(_0104_));
 sg13g2_mux2_1 _0893_ (.A0(_0023_),
    .A1(_0027_),
    .S(\u_bit_sync.capture_due ),
    .X(_0105_));
 sg13g2_mux2_1 _0894_ (.A0(\u_rx_framer.byte_shreg [4]),
    .A1(DataIn[3]),
    .S(_0349_),
    .X(_0106_));
 sg13g2_mux2_1 _0895_ (.A0(\u_rx_framer.byte_shreg [3]),
    .A1(DataIn[2]),
    .S(_0349_),
    .X(_0107_));
 sg13g2_mux2_1 _0896_ (.A0(\u_rx_framer.byte_shreg [2]),
    .A1(DataIn[1]),
    .S(_0349_),
    .X(_0108_));
 sg13g2_mux2_1 _0897_ (.A0(\u_rx_framer.byte_shreg [1]),
    .A1(DataIn[0]),
    .S(_0349_),
    .X(_0109_));
 sg13g2_nor3_1 _0898_ (.A(_0366_),
    .B(net110),
    .C(_0412_),
    .Y(_0110_));
 sg13g2_nand2b_1 _0899_ (.Y(_0422_),
    .B(_0417_),
    .A_N(idle_cycles[0]));
 sg13g2_nor2_1 _0900_ (.A(net110),
    .B(_0422_),
    .Y(_0111_));
 sg13g2_a21oi_1 _0901_ (.A1(_0194_),
    .A2(TxValid),
    .Y(_0112_),
    .B1(_0384_));
 sg13g2_nand3_1 _0902_ (.B(\u_rx_framer.se0_run [0]),
    .C(\u_rx_framer.se0_run [2]),
    .A(\u_rx_framer.se0_run [1]),
    .Y(_0423_));
 sg13g2_nand4_1 _0903_ (.B(\u_rx_framer.se0_run [0]),
    .C(\u_rx_framer.se0_run [2]),
    .A(\u_rx_framer.se0_run [1]),
    .Y(_0424_),
    .D(\u_rx_framer.se0_run [3]));
 sg13g2_nor2_1 _0904_ (.A(_0203_),
    .B(_0424_),
    .Y(_0425_));
 sg13g2_nor2_1 _0905_ (.A(_0298_),
    .B(_0423_),
    .Y(_0426_));
 sg13g2_nand3_1 _0906_ (.B(\u_rx_framer.se0_run [8]),
    .C(_0426_),
    .A(\u_rx_framer.se0_run [7]),
    .Y(_0427_));
 sg13g2_and4_1 _0907_ (.A(\u_rx_framer.se0_run [7]),
    .B(\u_rx_framer.se0_run [8]),
    .C(\u_rx_framer.se0_run [9]),
    .D(_0426_),
    .X(_0428_));
 sg13g2_nand3_1 _0908_ (.B(\u_rx_framer.se0_run [11]),
    .C(_0428_),
    .A(\u_rx_framer.se0_run [10]),
    .Y(_0429_));
 sg13g2_and4_1 _0909_ (.A(\u_rx_framer.se0_run [10]),
    .B(\u_rx_framer.se0_run [11]),
    .C(\u_rx_framer.se0_run [12]),
    .D(_0428_),
    .X(_0430_));
 sg13g2_nand3_1 _0910_ (.B(\u_rx_framer.se0_run [14]),
    .C(_0430_),
    .A(\u_rx_framer.se0_run [13]),
    .Y(_0431_));
 sg13g2_nor2_1 _0911_ (.A(_0204_),
    .B(_0431_),
    .Y(_0432_));
 sg13g2_nor4_1 _0912_ (.A(_0204_),
    .B(_0205_),
    .C(_0206_),
    .D(_0431_),
    .Y(_0433_));
 sg13g2_nand2_1 _0913_ (.Y(_0434_),
    .A(\u_rx_framer.se0_run [18]),
    .B(_0433_));
 sg13g2_nor2_1 _0914_ (.A(\u_rx_framer.se0_run [18]),
    .B(_0433_),
    .Y(_0435_));
 sg13g2_o21ai_1 _0915_ (.B1(_0301_),
    .Y(_0436_),
    .A1(\u_rx_framer.se0_run [19]),
    .A2(_0434_));
 sg13g2_nor2_1 _0916_ (.A(_0435_),
    .B(_0436_),
    .Y(_0113_));
 sg13g2_mux2_1 _0917_ (.A0(DataOut[6]),
    .A1(\u_tx_serializer.hold_byte [6]),
    .S(net113),
    .X(_0114_));
 sg13g2_mux2_1 _0918_ (.A0(DataOut[5]),
    .A1(\u_tx_serializer.hold_byte [5]),
    .S(net113),
    .X(_0115_));
 sg13g2_a21oi_1 _0919_ (.A1(\u_bit_destuffer.ones_run [1]),
    .A2(_0397_),
    .Y(_0437_),
    .B1(\u_bit_destuffer.ones_run [2]));
 sg13g2_nor2_1 _0920_ (.A(_0398_),
    .B(_0437_),
    .Y(_0116_));
 sg13g2_mux2_1 _0921_ (.A0(DataOut[4]),
    .A1(\u_tx_serializer.hold_byte [4]),
    .S(net113),
    .X(_0117_));
 sg13g2_mux2_1 _0922_ (.A0(DataOut[3]),
    .A1(\u_tx_serializer.hold_byte [3]),
    .S(_0383_),
    .X(_0118_));
 sg13g2_mux2_1 _0923_ (.A0(DataOut[2]),
    .A1(\u_tx_serializer.hold_byte [2]),
    .S(net113),
    .X(_0119_));
 sg13g2_o21ai_1 _0924_ (.B1(\u_tx_serializer.u_framer.first_byte ),
    .Y(_0438_),
    .A1(_0239_),
    .A2(_0245_));
 sg13g2_nand2b_1 _0925_ (.Y(_0120_),
    .B(_0438_),
    .A_N(_0339_));
 sg13g2_xnor2_1 _0926_ (.Y(_0439_),
    .A(\u_bit_sync.edge_idx [4]),
    .B(_0359_));
 sg13g2_nor2_1 _0927_ (.A(anchor_index[4]),
    .B(net118),
    .Y(_0440_));
 sg13g2_a21oi_1 _0928_ (.A1(net118),
    .A2(_0439_),
    .Y(_0121_),
    .B1(_0440_));
 sg13g2_nand3_1 _0929_ (.B(\u_tx_serializer.u_stuffer.run [0]),
    .C(\u_tx_serializer.u_stuffer.run [2]),
    .A(\u_tx_serializer.u_stuffer.run [1]),
    .Y(_0441_));
 sg13g2_nand2_1 _0930_ (.Y(_0442_),
    .A(_0356_),
    .B(_0441_));
 sg13g2_nand3_1 _0931_ (.B(\u_tx_serializer.u_stuffer.run [0]),
    .C(_0351_),
    .A(\u_tx_serializer.u_stuffer.run [1]),
    .Y(_0443_));
 sg13g2_a22oi_1 _0932_ (.Y(_0122_),
    .B1(_0443_),
    .B2(_0202_),
    .A2(_0442_),
    .A1(_0351_));
 sg13g2_mux2_1 _0933_ (.A0(DataOut[1]),
    .A1(\u_tx_serializer.hold_byte [1]),
    .S(_0383_),
    .X(_0123_));
 sg13g2_nand2b_1 _0934_ (.Y(_0444_),
    .B(rx_active),
    .A_N(bus_reset));
 sg13g2_o21ai_1 _0935_ (.B1(_0326_),
    .Y(_0124_),
    .A1(_0288_),
    .A2(_0444_));
 sg13g2_mux2_1 _0936_ (.A0(DataOut[0]),
    .A1(\u_tx_serializer.hold_byte [0]),
    .S(net113),
    .X(_0125_));
 sg13g2_nand3_1 _0937_ (.B(\u_rx_framer.se0_run [19]),
    .C(_0433_),
    .A(\u_rx_framer.se0_run [18]),
    .Y(_0445_));
 sg13g2_a21oi_1 _0938_ (.A1(\u_rx_framer.se0_run [16]),
    .A2(_0432_),
    .Y(_0446_),
    .B1(\u_rx_framer.se0_run [17]));
 sg13g2_or2_1 _0939_ (.X(_0447_),
    .B(_0446_),
    .A(_0433_));
 sg13g2_a21oi_1 _0940_ (.A1(_0445_),
    .A2(_0447_),
    .Y(_0126_),
    .B1(_0302_));
 sg13g2_xnor2_1 _0941_ (.Y(_0448_),
    .A(\u_rx_framer.se0_run [16]),
    .B(_0432_));
 sg13g2_a21oi_1 _0942_ (.A1(_0445_),
    .A2(_0448_),
    .Y(_0127_),
    .B1(_0302_));
 sg13g2_xnor2_1 _0943_ (.Y(_0449_),
    .A(_0204_),
    .B(_0431_));
 sg13g2_a21oi_1 _0944_ (.A1(_0445_),
    .A2(_0449_),
    .Y(_0128_),
    .B1(net120));
 sg13g2_a21o_1 _0945_ (.A2(_0430_),
    .A1(\u_rx_framer.se0_run [13]),
    .B1(\u_rx_framer.se0_run [14]),
    .X(_0450_));
 sg13g2_nand2_1 _0946_ (.Y(_0451_),
    .A(_0431_),
    .B(_0450_));
 sg13g2_a21oi_1 _0947_ (.A1(_0445_),
    .A2(_0451_),
    .Y(_0129_),
    .B1(net120));
 sg13g2_xnor2_1 _0948_ (.Y(_0452_),
    .A(\u_rx_framer.se0_run [13]),
    .B(_0430_));
 sg13g2_a21oi_1 _0949_ (.A1(_0445_),
    .A2(_0452_),
    .Y(_0130_),
    .B1(net120));
 sg13g2_and2_1 _0950_ (.A(\u_rx_framer.bit_count [2]),
    .B(_0336_),
    .X(_0453_));
 sg13g2_a21o_1 _0951_ (.A2(\u_rx_framer.bit_count [1]),
    .A1(\u_rx_framer.bit_count [0]),
    .B1(\u_rx_framer.bit_count [2]),
    .X(_0454_));
 sg13g2_and2_1 _0952_ (.A(_0289_),
    .B(_0454_),
    .X(_0455_));
 sg13g2_a21o_1 _0953_ (.A2(_0455_),
    .A1(_0338_),
    .B1(_0453_),
    .X(_0131_));
 sg13g2_xor2_1 _0954_ (.B(_0429_),
    .A(\u_rx_framer.se0_run [12]),
    .X(_0456_));
 sg13g2_a21oi_1 _0955_ (.A1(net109),
    .A2(_0456_),
    .Y(_0132_),
    .B1(net120));
 sg13g2_mux2_1 _0956_ (.A0(out_bit),
    .A1(data_bit),
    .S(_0007_),
    .X(_0133_));
 sg13g2_a21o_1 _0957_ (.A2(_0428_),
    .A1(\u_rx_framer.se0_run [10]),
    .B1(\u_rx_framer.se0_run [11]),
    .X(_0457_));
 sg13g2_nand2_1 _0958_ (.Y(_0458_),
    .A(_0429_),
    .B(_0457_));
 sg13g2_a21oi_1 _0959_ (.A1(net109),
    .A2(_0458_),
    .Y(_0134_),
    .B1(net120));
 sg13g2_xnor2_1 _0960_ (.Y(_0459_),
    .A(\u_rx_framer.se0_run [10]),
    .B(_0428_));
 sg13g2_a21oi_1 _0961_ (.A1(net109),
    .A2(_0459_),
    .Y(_0135_),
    .B1(net120));
 sg13g2_xor2_1 _0962_ (.B(_0427_),
    .A(\u_rx_framer.se0_run [9]),
    .X(_0460_));
 sg13g2_a21oi_1 _0963_ (.A1(net109),
    .A2(_0460_),
    .Y(_0136_),
    .B1(net120));
 sg13g2_a21o_1 _0964_ (.A2(_0426_),
    .A1(\u_rx_framer.se0_run [7]),
    .B1(\u_rx_framer.se0_run [8]),
    .X(_0461_));
 sg13g2_nand2_1 _0965_ (.Y(_0462_),
    .A(_0427_),
    .B(_0461_));
 sg13g2_a21oi_1 _0966_ (.A1(net109),
    .A2(_0462_),
    .Y(_0137_),
    .B1(net120));
 sg13g2_xnor2_1 _0967_ (.Y(_0463_),
    .A(\u_rx_framer.se0_run [7]),
    .B(_0426_));
 sg13g2_a21oi_1 _0968_ (.A1(net109),
    .A2(_0463_),
    .Y(_0138_),
    .B1(net119));
 sg13g2_and2_1 _0969_ (.A(\u_rx_framer.byte_shreg [7]),
    .B(net112),
    .X(_0464_));
 sg13g2_a21o_1 _0970_ (.A2(net107),
    .A1(out_bit),
    .B1(_0464_),
    .X(_0139_));
 sg13g2_nor2_1 _0971_ (.A(\u_bit_sync.edge_idx [3]),
    .B(_0362_),
    .Y(_0465_));
 sg13g2_nor2_1 _0972_ (.A(_0187_),
    .B(_0075_),
    .Y(_0466_));
 sg13g2_o21ai_1 _0973_ (.B1(_0313_),
    .Y(_0467_),
    .A1(_0307_),
    .A2(_0312_));
 sg13g2_xnor2_1 _0974_ (.Y(_0468_),
    .A(\u_bit_sync.edge_idx [2]),
    .B(_0075_));
 sg13g2_and2_1 _0975_ (.A(_0467_),
    .B(_0468_),
    .X(_0469_));
 sg13g2_a21oi_1 _0976_ (.A1(_0467_),
    .A2(_0468_),
    .Y(_0470_),
    .B1(_0466_));
 sg13g2_a221oi_1 _0977_ (.B2(_0468_),
    .C1(_0466_),
    .B1(_0467_),
    .A1(\u_bit_sync.edge_idx [3]),
    .Y(_0471_),
    .A2(_0362_));
 sg13g2_xor2_1 _0978_ (.B(_0121_),
    .A(\u_bit_sync.edge_idx [4]),
    .X(_0472_));
 sg13g2_or3_1 _0979_ (.A(_0465_),
    .B(_0471_),
    .C(_0472_),
    .X(_0473_));
 sg13g2_o21ai_1 _0980_ (.B1(_0472_),
    .Y(_0474_),
    .A1(_0465_),
    .A2(_0471_));
 sg13g2_xor2_1 _0981_ (.B(_0362_),
    .A(\u_bit_sync.edge_idx [3]),
    .X(_0475_));
 sg13g2_nor2_1 _0982_ (.A(_0467_),
    .B(_0468_),
    .Y(_0476_));
 sg13g2_nor4_1 _0983_ (.A(_0315_),
    .B(_0316_),
    .C(_0469_),
    .D(_0476_),
    .Y(_0477_));
 sg13g2_xnor2_1 _0984_ (.Y(_0478_),
    .A(_0470_),
    .B(_0475_));
 sg13g2_and3_1 _0985_ (.X(_0479_),
    .A(_0473_),
    .B(_0477_),
    .C(_0478_));
 sg13g2_a21oi_1 _0986_ (.A1(_0474_),
    .A2(_0479_),
    .Y(_0140_),
    .B1(_0318_));
 sg13g2_xor2_1 _0987_ (.B(_0023_),
    .A(_0031_),
    .X(_0480_));
 sg13g2_nor2_1 _0988_ (.A(data_bit),
    .B(_0011_),
    .Y(_0481_));
 sg13g2_a21oi_1 _0989_ (.A1(_0011_),
    .A2(_0480_),
    .Y(_0141_),
    .B1(_0481_));
 sg13g2_a21oi_1 _0990_ (.A1(\u_rx_framer.se0_run [5]),
    .A2(_0425_),
    .Y(_0482_),
    .B1(\u_rx_framer.se0_run [6]));
 sg13g2_or2_1 _0991_ (.X(_0483_),
    .B(_0482_),
    .A(_0426_));
 sg13g2_a21oi_1 _0992_ (.A1(net108),
    .A2(_0483_),
    .Y(_0142_),
    .B1(net119));
 sg13g2_xnor2_1 _0993_ (.Y(_0484_),
    .A(\u_rx_framer.se0_run [5]),
    .B(_0425_));
 sg13g2_a21oi_1 _0994_ (.A1(net108),
    .A2(_0484_),
    .Y(_0143_),
    .B1(net119));
 sg13g2_xnor2_1 _0995_ (.Y(_0485_),
    .A(_0203_),
    .B(_0424_));
 sg13g2_a21oi_1 _0996_ (.A1(net108),
    .A2(_0485_),
    .Y(_0144_),
    .B1(net119));
 sg13g2_mux2_1 _0997_ (.A0(DataOut[7]),
    .A1(\u_tx_serializer.hold_byte [7]),
    .S(net113),
    .X(_0145_));
 sg13g2_xor2_1 _0998_ (.B(_0423_),
    .A(\u_rx_framer.se0_run [3]),
    .X(_0486_));
 sg13g2_a21oi_1 _0999_ (.A1(net108),
    .A2(_0486_),
    .Y(_0146_),
    .B1(net119));
 sg13g2_nand2b_1 _1000_ (.Y(_0487_),
    .B(_0423_),
    .A_N(_0282_));
 sg13g2_a21oi_1 _1001_ (.A1(net108),
    .A2(_0487_),
    .Y(_0147_),
    .B1(net119));
 sg13g2_xnor2_1 _1002_ (.Y(_0488_),
    .A(\u_rx_framer.se0_run [1]),
    .B(\u_rx_framer.se0_run [0]));
 sg13g2_a21oi_1 _1003_ (.A1(net108),
    .A2(_0488_),
    .Y(_0148_),
    .B1(net119));
 sg13g2_a21oi_1 _1004_ (.A1(\u_rx_framer.se0_run [0]),
    .A2(net108),
    .Y(_0149_),
    .B1(net119));
 sg13g2_nand2_1 _1005_ (.Y(_0489_),
    .A(\u_rx_framer.active_cycles [30]),
    .B(_0326_));
 sg13g2_nand3_1 _1006_ (.B(\u_rx_framer.active_cycles [4]),
    .C(\u_rx_framer.active_cycles [5]),
    .A(\u_rx_framer.active_cycles [3]),
    .Y(_0490_));
 sg13g2_nand4_1 _1007_ (.B(\u_rx_framer.active_cycles [20]),
    .C(\u_rx_framer.active_cycles [21]),
    .A(\u_rx_framer.active_cycles [19]),
    .Y(_0491_),
    .D(\u_rx_framer.active_cycles [22]));
 sg13g2_inv_1 _1008_ (.Y(_0492_),
    .A(_0491_));
 sg13g2_and4_1 _1009_ (.A(\u_rx_framer.active_cycles [15]),
    .B(\u_rx_framer.active_cycles [16]),
    .C(\u_rx_framer.active_cycles [17]),
    .D(\u_rx_framer.active_cycles [18]),
    .X(_0493_));
 sg13g2_and2_1 _1010_ (.A(\u_rx_framer.active_cycles [24]),
    .B(\u_rx_framer.active_cycles [25]),
    .X(_0494_));
 sg13g2_and2_1 _1011_ (.A(\u_rx_framer.active_cycles [9]),
    .B(\u_rx_framer.active_cycles [10]),
    .X(_0495_));
 sg13g2_nand2_1 _1012_ (.Y(_0496_),
    .A(\u_rx_framer.active_cycles [6]),
    .B(\u_rx_framer.active_cycles [7]));
 sg13g2_nor3_1 _1013_ (.A(_0196_),
    .B(_0197_),
    .C(_0496_),
    .Y(_0497_));
 sg13g2_and4_1 _1014_ (.A(_0492_),
    .B(_0493_),
    .C(_0495_),
    .D(_0497_),
    .X(_0498_));
 sg13g2_nand3_1 _1015_ (.B(\u_rx_framer.active_cycles [29]),
    .C(_0494_),
    .A(\u_rx_framer.active_cycles [27]),
    .Y(_0499_));
 sg13g2_nand3_1 _1016_ (.B(\u_rx_framer.active_cycles [26]),
    .C(\u_rx_framer.active_cycles [28]),
    .A(\u_rx_framer.active_cycles [23]),
    .Y(_0500_));
 sg13g2_nand4_1 _1017_ (.B(\u_rx_framer.active_cycles [13]),
    .C(\u_rx_framer.active_cycles [14]),
    .A(\u_rx_framer.active_cycles [12]),
    .Y(_0501_),
    .D(_0331_));
 sg13g2_nor4_1 _1018_ (.A(_0490_),
    .B(_0499_),
    .C(_0500_),
    .D(_0501_),
    .Y(_0502_));
 sg13g2_nand3_1 _1019_ (.B(_0498_),
    .C(_0502_),
    .A(net150),
    .Y(_0503_));
 sg13g2_nor2_1 _1020_ (.A(_0199_),
    .B(_0503_),
    .Y(_0504_));
 sg13g2_a21oi_1 _1021_ (.A1(_0489_),
    .A2(_0503_),
    .Y(_0150_),
    .B1(_0504_));
 sg13g2_and2_1 _1022_ (.A(net150),
    .B(_0331_),
    .X(_0505_));
 sg13g2_nand4_1 _1023_ (.B(\u_rx_framer.active_cycles [1]),
    .C(\u_rx_framer.active_cycles [0]),
    .A(rx_active),
    .Y(_0506_),
    .D(\u_rx_framer.active_cycles [2]));
 sg13g2_nor2_1 _1024_ (.A(_0490_),
    .B(_0506_),
    .Y(_0507_));
 sg13g2_nor4_1 _1025_ (.A(_0196_),
    .B(_0490_),
    .C(_0496_),
    .D(_0506_),
    .Y(_0508_));
 sg13g2_and2_1 _1026_ (.A(_0495_),
    .B(_0508_),
    .X(_0509_));
 sg13g2_and4_1 _1027_ (.A(\u_rx_framer.active_cycles [11]),
    .B(\u_rx_framer.active_cycles [12]),
    .C(_0495_),
    .D(_0508_),
    .X(_0510_));
 sg13g2_and2_1 _1028_ (.A(\u_rx_framer.active_cycles [13]),
    .B(_0510_),
    .X(_0511_));
 sg13g2_and2_1 _1029_ (.A(\u_rx_framer.active_cycles [14]),
    .B(_0511_),
    .X(_0512_));
 sg13g2_and4_1 _1030_ (.A(\u_rx_framer.active_cycles [13]),
    .B(\u_rx_framer.active_cycles [14]),
    .C(_0493_),
    .D(_0510_),
    .X(_0513_));
 sg13g2_and2_1 _1031_ (.A(_0492_),
    .B(_0513_),
    .X(_0514_));
 sg13g2_and2_1 _1032_ (.A(\u_rx_framer.active_cycles [23]),
    .B(_0514_),
    .X(_0515_));
 sg13g2_and4_1 _1033_ (.A(\u_rx_framer.active_cycles [23]),
    .B(_0492_),
    .C(_0494_),
    .D(_0513_),
    .X(_0516_));
 sg13g2_and2_1 _1034_ (.A(\u_rx_framer.active_cycles [26]),
    .B(_0516_),
    .X(_0517_));
 sg13g2_and2_1 _1035_ (.A(\u_rx_framer.active_cycles [27]),
    .B(_0517_),
    .X(_0518_));
 sg13g2_and2_1 _1036_ (.A(\u_rx_framer.active_cycles [6]),
    .B(_0507_),
    .X(_0519_));
 sg13g2_a21oi_1 _1037_ (.A1(\u_rx_framer.active_cycles [28]),
    .A2(_0518_),
    .Y(_0520_),
    .B1(\u_rx_framer.active_cycles [29]));
 sg13g2_and3_1 _1038_ (.X(_0521_),
    .A(\u_rx_framer.active_cycles [28]),
    .B(\u_rx_framer.active_cycles [29]),
    .C(_0518_));
 sg13g2_nor3_1 _1039_ (.A(_0329_),
    .B(_0520_),
    .C(_0521_),
    .Y(_0151_));
 sg13g2_o21ai_1 _1040_ (.B1(net114),
    .Y(_0522_),
    .A1(\u_rx_framer.active_cycles [28]),
    .A2(_0518_));
 sg13g2_a21oi_1 _1041_ (.A1(\u_rx_framer.active_cycles [28]),
    .A2(_0518_),
    .Y(_0152_),
    .B1(_0522_));
 sg13g2_o21ai_1 _1042_ (.B1(net114),
    .Y(_0523_),
    .A1(\u_rx_framer.active_cycles [27]),
    .A2(_0517_));
 sg13g2_nor2_1 _1043_ (.A(_0518_),
    .B(_0523_),
    .Y(_0153_));
 sg13g2_o21ai_1 _1044_ (.B1(net114),
    .Y(_0524_),
    .A1(\u_rx_framer.active_cycles [26]),
    .A2(_0516_));
 sg13g2_nor2_1 _1045_ (.A(_0517_),
    .B(_0524_),
    .Y(_0154_));
 sg13g2_a21oi_1 _1046_ (.A1(\u_rx_framer.active_cycles [24]),
    .A2(_0515_),
    .Y(_0525_),
    .B1(\u_rx_framer.active_cycles [25]));
 sg13g2_nor3_1 _1047_ (.A(net117),
    .B(_0516_),
    .C(_0525_),
    .Y(_0155_));
 sg13g2_o21ai_1 _1048_ (.B1(net114),
    .Y(_0526_),
    .A1(\u_rx_framer.active_cycles [24]),
    .A2(_0515_));
 sg13g2_a21oi_1 _1049_ (.A1(\u_rx_framer.active_cycles [24]),
    .A2(_0515_),
    .Y(_0156_),
    .B1(_0526_));
 sg13g2_o21ai_1 _1050_ (.B1(net114),
    .Y(_0527_),
    .A1(\u_rx_framer.active_cycles [23]),
    .A2(_0514_));
 sg13g2_nor2_1 _1051_ (.A(_0515_),
    .B(_0527_),
    .Y(_0157_));
 sg13g2_and2_1 _1052_ (.A(\u_rx_framer.active_cycles [19]),
    .B(_0513_),
    .X(_0528_));
 sg13g2_and3_1 _1053_ (.X(_0529_),
    .A(\u_rx_framer.active_cycles [20]),
    .B(\u_rx_framer.active_cycles [21]),
    .C(_0528_));
 sg13g2_o21ai_1 _1054_ (.B1(net114),
    .Y(_0530_),
    .A1(\u_rx_framer.active_cycles [22]),
    .A2(_0529_));
 sg13g2_nor2_1 _1055_ (.A(_0514_),
    .B(_0530_),
    .Y(_0158_));
 sg13g2_o21ai_1 _1056_ (.B1(_0277_),
    .Y(_0159_),
    .A1(_0209_),
    .A2(_0325_));
 sg13g2_a21oi_1 _1057_ (.A1(\u_rx_framer.active_cycles [20]),
    .A2(_0528_),
    .Y(_0531_),
    .B1(\u_rx_framer.active_cycles [21]));
 sg13g2_nor3_1 _1058_ (.A(net117),
    .B(_0529_),
    .C(_0531_),
    .Y(_0160_));
 sg13g2_mux2_1 _1059_ (.A0(_0031_),
    .A1(_0023_),
    .S(_0011_),
    .X(_0161_));
 sg13g2_o21ai_1 _1060_ (.B1(net114),
    .Y(_0532_),
    .A1(\u_rx_framer.active_cycles [20]),
    .A2(_0528_));
 sg13g2_a21oi_1 _1061_ (.A1(\u_rx_framer.active_cycles [20]),
    .A2(_0528_),
    .Y(_0162_),
    .B1(_0532_));
 sg13g2_o21ai_1 _1062_ (.B1(net114),
    .Y(_0533_),
    .A1(\u_rx_framer.active_cycles [19]),
    .A2(_0513_));
 sg13g2_nor2_1 _1063_ (.A(_0528_),
    .B(_0533_),
    .Y(_0163_));
 sg13g2_and2_1 _1064_ (.A(\u_rx_framer.active_cycles [15]),
    .B(_0512_),
    .X(_0534_));
 sg13g2_and3_1 _1065_ (.X(_0535_),
    .A(\u_rx_framer.active_cycles [16]),
    .B(\u_rx_framer.active_cycles [17]),
    .C(_0534_));
 sg13g2_o21ai_1 _1066_ (.B1(net115),
    .Y(_0536_),
    .A1(\u_rx_framer.active_cycles [18]),
    .A2(_0535_));
 sg13g2_nor2_1 _1067_ (.A(_0513_),
    .B(_0536_),
    .Y(_0164_));
 sg13g2_a21oi_1 _1068_ (.A1(\u_rx_framer.active_cycles [16]),
    .A2(_0534_),
    .Y(_0537_),
    .B1(\u_rx_framer.active_cycles [17]));
 sg13g2_nor3_1 _1069_ (.A(net117),
    .B(_0535_),
    .C(_0537_),
    .Y(_0165_));
 sg13g2_o21ai_1 _1070_ (.B1(net115),
    .Y(_0538_),
    .A1(\u_rx_framer.active_cycles [16]),
    .A2(_0534_));
 sg13g2_a21oi_1 _1071_ (.A1(\u_rx_framer.active_cycles [16]),
    .A2(_0534_),
    .Y(_0166_),
    .B1(_0538_));
 sg13g2_o21ai_1 _1072_ (.B1(net115),
    .Y(_0539_),
    .A1(\u_rx_framer.active_cycles [15]),
    .A2(_0512_));
 sg13g2_nor2_1 _1073_ (.A(_0534_),
    .B(_0539_),
    .Y(_0167_));
 sg13g2_o21ai_1 _1074_ (.B1(net115),
    .Y(_0540_),
    .A1(\u_rx_framer.active_cycles [14]),
    .A2(_0511_));
 sg13g2_nor2_1 _1075_ (.A(_0512_),
    .B(_0540_),
    .Y(_0168_));
 sg13g2_o21ai_1 _1076_ (.B1(net115),
    .Y(_0541_),
    .A1(\u_rx_framer.active_cycles [13]),
    .A2(_0510_));
 sg13g2_nor2_1 _1077_ (.A(_0511_),
    .B(_0541_),
    .Y(_0169_));
 sg13g2_a21oi_1 _1078_ (.A1(\u_rx_framer.active_cycles [11]),
    .A2(_0509_),
    .Y(_0542_),
    .B1(\u_rx_framer.active_cycles [12]));
 sg13g2_nor3_1 _1079_ (.A(net117),
    .B(_0510_),
    .C(_0542_),
    .Y(_0170_));
 sg13g2_nand2_1 _1080_ (.Y(_0543_),
    .A(\u_tx_serializer.framer_txvalid ),
    .B(_0299_));
 sg13g2_o21ai_1 _1081_ (.B1(_0383_),
    .Y(_0171_),
    .A1(_0340_),
    .A2(_0543_));
 sg13g2_a21oi_1 _1082_ (.A1(\u_rx_framer.active_cycles [31]),
    .A2(_0504_),
    .Y(_0544_),
    .B1(_0329_));
 sg13g2_o21ai_1 _1083_ (.B1(_0544_),
    .Y(_0545_),
    .A1(\u_rx_framer.active_cycles [31]),
    .A2(_0504_));
 sg13g2_inv_1 _1084_ (.Y(_0172_),
    .A(_0545_));
 sg13g2_o21ai_1 _1085_ (.B1(net116),
    .Y(_0546_),
    .A1(\u_rx_framer.active_cycles [11]),
    .A2(_0509_));
 sg13g2_a21oi_1 _1086_ (.A1(\u_rx_framer.active_cycles [11]),
    .A2(_0509_),
    .Y(_0173_),
    .B1(_0546_));
 sg13g2_and2_1 _1087_ (.A(\u_rx_framer.active_cycles [9]),
    .B(_0508_),
    .X(_0547_));
 sg13g2_o21ai_1 _1088_ (.B1(net116),
    .Y(_0548_),
    .A1(\u_rx_framer.active_cycles [10]),
    .A2(_0547_));
 sg13g2_nor2_1 _1089_ (.A(_0509_),
    .B(_0548_),
    .Y(_0174_));
 sg13g2_o21ai_1 _1090_ (.B1(net116),
    .Y(_0549_),
    .A1(\u_rx_framer.active_cycles [9]),
    .A2(_0508_));
 sg13g2_nor2_1 _1091_ (.A(_0547_),
    .B(_0549_),
    .Y(_0175_));
 sg13g2_a21oi_1 _1092_ (.A1(_0207_),
    .A2(_0434_),
    .Y(_0176_),
    .B1(_0302_));
 sg13g2_nor2_1 _1093_ (.A(\u_tx_serializer.u_framer.state [4]),
    .B(_0355_),
    .Y(_0550_));
 sg13g2_o21ai_1 _1094_ (.B1(_0215_),
    .Y(_0551_),
    .A1(\u_tx_serializer.u_framer.state [6]),
    .A2(_0222_));
 sg13g2_nand2b_1 _1095_ (.Y(_0552_),
    .B(_0232_),
    .A_N(_0551_));
 sg13g2_o21ai_1 _1096_ (.B1(_0032_),
    .Y(_0553_),
    .A1(_0550_),
    .A2(_0552_));
 sg13g2_or3_1 _1097_ (.A(_0032_),
    .B(_0550_),
    .C(_0552_),
    .X(_0554_));
 sg13g2_nand3_1 _1098_ (.B(_0553_),
    .C(_0554_),
    .A(_0299_),
    .Y(_0177_));
 sg13g2_xnor2_1 _1099_ (.Y(_0555_),
    .A(_0208_),
    .B(_0381_));
 sg13g2_nor2_1 _1100_ (.A(_0385_),
    .B(_0555_),
    .Y(_0178_));
 sg13g2_mux2_1 _1101_ (.A0(_0014_),
    .A1(_0033_),
    .S(_0321_),
    .X(_0179_));
 sg13g2_a21oi_1 _1102_ (.A1(\u_rx_framer.active_cycles [7]),
    .A2(_0519_),
    .Y(_0556_),
    .B1(\u_rx_framer.active_cycles [8]));
 sg13g2_nor3_1 _1103_ (.A(net117),
    .B(_0508_),
    .C(_0556_),
    .Y(_0180_));
 sg13g2_o21ai_1 _1104_ (.B1(net116),
    .Y(_0557_),
    .A1(\u_rx_framer.active_cycles [7]),
    .A2(_0519_));
 sg13g2_a21oi_1 _1105_ (.A1(\u_rx_framer.active_cycles [7]),
    .A2(_0519_),
    .Y(_0181_),
    .B1(_0557_));
 sg13g2_nor2_1 _1106_ (.A(\u_rx_framer.active_cycles [6]),
    .B(_0507_),
    .Y(_0558_));
 sg13g2_nor3_1 _1107_ (.A(net117),
    .B(_0519_),
    .C(_0558_),
    .Y(_0182_));
 sg13g2_and2_1 _1108_ (.A(\u_rx_framer.active_cycles [3]),
    .B(_0505_),
    .X(_0559_));
 sg13g2_a21oi_1 _1109_ (.A1(\u_rx_framer.active_cycles [4]),
    .A2(_0559_),
    .Y(_0560_),
    .B1(\u_rx_framer.active_cycles [5]));
 sg13g2_nor3_1 _1110_ (.A(net117),
    .B(_0507_),
    .C(_0560_),
    .Y(_0183_));
 sg13g2_o21ai_1 _1111_ (.B1(net116),
    .Y(_0561_),
    .A1(\u_rx_framer.active_cycles [4]),
    .A2(_0559_));
 sg13g2_a21oi_1 _1112_ (.A1(\u_rx_framer.active_cycles [4]),
    .A2(_0559_),
    .Y(_0184_),
    .B1(_0561_));
 sg13g2_o21ai_1 _1113_ (.B1(net116),
    .Y(_0562_),
    .A1(\u_rx_framer.active_cycles [3]),
    .A2(_0505_));
 sg13g2_nor2_1 _1114_ (.A(_0559_),
    .B(_0562_),
    .Y(_0185_));
 sg13g2_and2_1 _1119_ (.A(_0213_),
    .B(_0214_),
    .X(_0035_));
 sg13g2_inv_1 _1120_ (.Y(_0038_),
    .A(clknet_5_14__leaf_clk_48m));
 sg13g2_inv_1 _1121_ (.Y(_0042_),
    .A(clknet_5_9__leaf_clk_48m));
 sg13g2_inv_1 _1122_ (.Y(_0046_),
    .A(clknet_5_11__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1123_ (.RESET_B(net122),
    .D(_0058_),
    .Q(\u_tx_serializer.u_framer.byte_reg [0]),
    .CLK(clknet_5_30__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1124_ (.RESET_B(net123),
    .D(_0057_),
    .Q(\u_tx_serializer.u_framer.byte_reg [1]),
    .CLK(clknet_5_25__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1125_ (.RESET_B(net126),
    .D(_0056_),
    .Q(\u_tx_serializer.u_framer.byte_reg [2]),
    .CLK(clknet_5_30__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1126_ (.RESET_B(net123),
    .D(_0055_),
    .Q(\u_tx_serializer.u_framer.byte_reg [3]),
    .CLK(clknet_5_28__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1127_ (.RESET_B(net122),
    .D(_0054_),
    .Q(\u_tx_serializer.u_framer.byte_reg [4]),
    .CLK(clknet_5_30__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1128_ (.RESET_B(net122),
    .D(_0053_),
    .Q(\u_tx_serializer.u_framer.byte_reg [5]),
    .CLK(clknet_5_30__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1129_ (.RESET_B(net126),
    .D(_0052_),
    .Q(\u_tx_serializer.u_framer.byte_reg [6]),
    .CLK(clknet_5_30__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1130_ (.RESET_B(net126),
    .D(_0066_),
    .Q(\u_tx_serializer.u_framer.byte_reg [7]),
    .CLK(clknet_5_28__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1131_ (.RESET_B(net147),
    .D(_0088_),
    .Q(_0020_),
    .CLK(clknet_5_12__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1132_ (.RESET_B(net123),
    .D(_0112_),
    .Q(\u_tx_serializer.end_pending ),
    .CLK(clknet_5_24__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1133_ (.RESET_B(net134),
    .D(_0141_),
    .Q(data_bit),
    .CLK(clknet_5_2__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1134_ (.RESET_B(net121),
    .D(_0125_),
    .Q(\u_tx_serializer.hold_byte [0]),
    .CLK(clknet_5_27__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1135_ (.RESET_B(net123),
    .D(_0123_),
    .Q(\u_tx_serializer.hold_byte [1]),
    .CLK(clknet_5_24__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1136_ (.RESET_B(net121),
    .D(_0119_),
    .Q(\u_tx_serializer.hold_byte [2]),
    .CLK(clknet_5_27__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1137_ (.RESET_B(net123),
    .D(_0118_),
    .Q(\u_tx_serializer.hold_byte [3]),
    .CLK(clknet_5_25__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1138_ (.RESET_B(net121),
    .D(_0117_),
    .Q(\u_tx_serializer.hold_byte [4]),
    .CLK(clknet_5_27__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1139_ (.RESET_B(net121),
    .D(_0115_),
    .Q(\u_tx_serializer.hold_byte [5]),
    .CLK(clknet_5_26__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1140_ (.RESET_B(net121),
    .D(_0114_),
    .Q(\u_tx_serializer.hold_byte [6]),
    .CLK(clknet_5_27__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1141_ (.RESET_B(net121),
    .D(_0145_),
    .Q(\u_tx_serializer.hold_byte [7]),
    .CLK(clknet_5_27__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1142_ (.RESET_B(net125),
    .D(_0171_),
    .Q(\u_tx_serializer.framer_txvalid ),
    .CLK(clknet_5_25__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1143_ (.RESET_B(net143),
    .D(_0109_),
    .Q(DataIn[0]),
    .CLK(clknet_5_12__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1144_ (.RESET_B(net143),
    .D(_0108_),
    .Q(DataIn[1]),
    .CLK(clknet_5_12__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1145_ (.RESET_B(net131),
    .D(_0107_),
    .Q(DataIn[2]),
    .CLK(clknet_5_13__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1146_ (.RESET_B(net131),
    .D(_0106_),
    .Q(DataIn[3]),
    .CLK(clknet_5_13__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1147_ (.RESET_B(net131),
    .D(_0104_),
    .Q(DataIn[4]),
    .CLK(clknet_5_13__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1148_ (.RESET_B(net131),
    .D(_0103_),
    .Q(DataIn[5]),
    .CLK(clknet_5_24__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1149_ (.RESET_B(net131),
    .D(_0102_),
    .Q(DataIn[6]),
    .CLK(clknet_5_24__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1150_ (.RESET_B(net130),
    .D(_0067_),
    .Q(DataIn[7]),
    .CLK(clknet_5_24__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1151_ (.RESET_B(rst_n_48m),
    .D(_0098_),
    .Q(suspend_en),
    .CLK(clknet_5_15__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1152_ (.RESET_B(net122),
    .D(_0096_),
    .Q(\u_tx_serializer.u_framer.bit_idx [0]),
    .CLK(clknet_5_30__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1153_ (.RESET_B(net122),
    .D(_0095_),
    .Q(\u_tx_serializer.u_framer.bit_idx [1]),
    .CLK(clknet_5_29__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1154_ (.RESET_B(net125),
    .D(_0099_),
    .Q(\u_tx_serializer.u_framer.bit_idx [2]),
    .CLK(clknet_5_28__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1155_ (.RESET_B(net147),
    .D(_0105_),
    .Q(_0023_),
    .CLK(clknet_5_12__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1156_ (.RESET_B(net142),
    .D(_0092_),
    .Q(_0021_),
    .CLK(clknet_5_3__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1157_ (.RESET_B(net136),
    .D(_0091_),
    .Q(\u_bit_destuffer.ones_run [1]),
    .CLK(clknet_5_7__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1158_ (.RESET_B(net142),
    .D(_0116_),
    .Q(\u_bit_destuffer.ones_run [2]),
    .CLK(clknet_5_1__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1159_ (.RESET_B(net124),
    .D(_0120_),
    .Q(\u_tx_serializer.u_framer.first_byte ),
    .CLK(clknet_5_28__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1160_ (.RESET_B(net146),
    .D(_0077_),
    .Q(anchor_index[0]),
    .CLK(clknet_5_9__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1161_ (.RESET_B(net146),
    .D(_0076_),
    .Q(anchor_index[1]),
    .CLK(clknet_5_8__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1162_ (.RESET_B(net144),
    .D(_0075_),
    .Q(anchor_index[2]),
    .CLK(clknet_5_10__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1163_ (.RESET_B(net144),
    .D(_0074_),
    .Q(anchor_index[3]),
    .CLK(clknet_5_10__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1164_ (.RESET_B(net144),
    .D(_0121_),
    .Q(anchor_index[4]),
    .CLK(clknet_5_10__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1165_ (.RESET_B(net124),
    .D(_0073_),
    .Q(\u_tx_serializer.u_stuffer.run [0]),
    .CLK(clknet_5_29__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1166_ (.RESET_B(net124),
    .D(_0072_),
    .Q(\u_tx_serializer.u_stuffer.run [1]),
    .CLK(clknet_5_29__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1167_ (.RESET_B(net124),
    .D(_0122_),
    .Q(\u_tx_serializer.u_stuffer.run [2]),
    .CLK(clknet_5_23__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1168_ (.RESET_B(net127),
    .D(_0124_),
    .Q(rx_active),
    .CLK(clknet_5_19__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1169_ (.RESET_B(net135),
    .D(_0065_),
    .Q(\u_rx_framer.bit_count [0]),
    .CLK(clknet_5_6__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1170_ (.RESET_B(net135),
    .D(_0064_),
    .Q(\u_rx_framer.bit_count [1]),
    .CLK(clknet_5_6__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1171_ (.RESET_B(net135),
    .D(_0131_),
    .Q(\u_rx_framer.bit_count [2]),
    .CLK(clknet_5_18__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1172_ (.RESET_B(net142),
    .D(_0133_),
    .Q(out_bit),
    .CLK(clknet_5_6__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1173_ (.RESET_B(net134),
    .D(_0063_),
    .Q(\u_rx_framer.byte_shreg [1]),
    .CLK(clknet_5_3__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1174_ (.RESET_B(net134),
    .D(_0062_),
    .Q(\u_rx_framer.byte_shreg [2]),
    .CLK(clknet_5_2__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1175_ (.RESET_B(net143),
    .D(_0061_),
    .Q(\u_rx_framer.byte_shreg [3]),
    .CLK(clknet_5_3__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1176_ (.RESET_B(net134),
    .D(_0060_),
    .Q(\u_rx_framer.byte_shreg [4]),
    .CLK(clknet_5_6__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1177_ (.RESET_B(net134),
    .D(_0059_),
    .Q(\u_rx_framer.byte_shreg [5]),
    .CLK(clknet_5_6__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1178_ (.RESET_B(net135),
    .D(_0051_),
    .Q(\u_rx_framer.byte_shreg [6]),
    .CLK(clknet_5_24__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1179_ (.RESET_B(net135),
    .D(_0139_),
    .Q(\u_rx_framer.byte_shreg [7]),
    .CLK(clknet_5_13__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1180_ (.RESET_B(net146),
    .D(_0140_),
    .Q(\u_bit_sync.run_active ),
    .CLK(clknet_5_9__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1181_ (.RESET_B(net127),
    .D(_0159_),
    .Q(RxError),
    .CLK(clknet_5_25__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1182_ (.RESET_B(net147),
    .D(_0161_),
    .Q(_0031_),
    .CLK(clknet_5_12__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1183_ (.RESET_B(net127),
    .D(_0050_),
    .Q(\u_rx_framer.active_cycles [0]),
    .CLK(clknet_5_19__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1184_ (.RESET_B(net130),
    .D(_0049_),
    .Q(\u_rx_framer.active_cycles [1]),
    .CLK(clknet_5_19__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1185_ (.RESET_B(net130),
    .D(_0048_),
    .Q(\u_rx_framer.active_cycles [2]),
    .CLK(clknet_5_18__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1186_ (.RESET_B(net130),
    .D(_0185_),
    .Q(\u_rx_framer.active_cycles [3]),
    .CLK(clknet_5_22__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1187_ (.RESET_B(net130),
    .D(_0184_),
    .Q(\u_rx_framer.active_cycles [4]),
    .CLK(clknet_5_22__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1188_ (.RESET_B(net129),
    .D(_0183_),
    .Q(\u_rx_framer.active_cycles [5]),
    .CLK(clknet_5_22__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1189_ (.RESET_B(net129),
    .D(_0182_),
    .Q(\u_rx_framer.active_cycles [6]),
    .CLK(clknet_5_22__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1190_ (.RESET_B(net129),
    .D(_0181_),
    .Q(\u_rx_framer.active_cycles [7]),
    .CLK(clknet_5_23__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1191_ (.RESET_B(net129),
    .D(_0180_),
    .Q(\u_rx_framer.active_cycles [8]),
    .CLK(clknet_5_23__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1192_ (.RESET_B(net129),
    .D(_0175_),
    .Q(\u_rx_framer.active_cycles [9]),
    .CLK(clknet_5_23__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1193_ (.RESET_B(net129),
    .D(_0174_),
    .Q(\u_rx_framer.active_cycles [10]),
    .CLK(clknet_5_21__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1194_ (.RESET_B(net129),
    .D(_0173_),
    .Q(\u_rx_framer.active_cycles [11]),
    .CLK(clknet_5_23__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1195_ (.RESET_B(net129),
    .D(_0170_),
    .Q(\u_rx_framer.active_cycles [12]),
    .CLK(clknet_5_21__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1196_ (.RESET_B(net128),
    .D(_0169_),
    .Q(\u_rx_framer.active_cycles [13]),
    .CLK(clknet_5_20__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1197_ (.RESET_B(net128),
    .D(_0168_),
    .Q(\u_rx_framer.active_cycles [14]),
    .CLK(clknet_5_20__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1198_ (.RESET_B(net128),
    .D(_0167_),
    .Q(\u_rx_framer.active_cycles [15]),
    .CLK(clknet_5_21__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1199_ (.RESET_B(net128),
    .D(_0166_),
    .Q(\u_rx_framer.active_cycles [16]),
    .CLK(clknet_5_21__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1200_ (.RESET_B(net128),
    .D(_0165_),
    .Q(\u_rx_framer.active_cycles [17]),
    .CLK(clknet_5_21__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1201_ (.RESET_B(net128),
    .D(_0164_),
    .Q(\u_rx_framer.active_cycles [18]),
    .CLK(clknet_5_20__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1202_ (.RESET_B(net140),
    .D(_0163_),
    .Q(\u_rx_framer.active_cycles [19]),
    .CLK(clknet_5_21__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1203_ (.RESET_B(net140),
    .D(_0162_),
    .Q(\u_rx_framer.active_cycles [20]),
    .CLK(clknet_5_20__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1204_ (.RESET_B(net140),
    .D(_0160_),
    .Q(\u_rx_framer.active_cycles [21]),
    .CLK(clknet_5_20__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1205_ (.RESET_B(net140),
    .D(_0158_),
    .Q(\u_rx_framer.active_cycles [22]),
    .CLK(clknet_5_17__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1206_ (.RESET_B(net140),
    .D(_0157_),
    .Q(\u_rx_framer.active_cycles [23]),
    .CLK(clknet_5_17__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1207_ (.RESET_B(net140),
    .D(_0156_),
    .Q(\u_rx_framer.active_cycles [24]),
    .CLK(clknet_5_17__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1208_ (.RESET_B(net140),
    .D(_0155_),
    .Q(\u_rx_framer.active_cycles [25]),
    .CLK(clknet_5_17__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1209_ (.RESET_B(net140),
    .D(_0154_),
    .Q(\u_rx_framer.active_cycles [26]),
    .CLK(clknet_5_17__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1210_ (.RESET_B(net141),
    .D(_0153_),
    .Q(\u_rx_framer.active_cycles [27]),
    .CLK(clknet_5_17__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1211_ (.RESET_B(net141),
    .D(_0152_),
    .Q(\u_rx_framer.active_cycles [28]),
    .CLK(clknet_5_16__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1212_ (.RESET_B(net141),
    .D(_0151_),
    .Q(\u_rx_framer.active_cycles [29]),
    .CLK(clknet_5_19__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1213_ (.RESET_B(net141),
    .D(_0150_),
    .Q(\u_rx_framer.active_cycles [30]),
    .CLK(clknet_5_20__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1214_ (.RESET_B(net141),
    .D(_0172_),
    .Q(\u_rx_framer.active_cycles [31]),
    .CLK(clknet_5_19__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1215_ (.RESET_B(net132),
    .D(_0149_),
    .Q(\u_rx_framer.se0_run [0]),
    .CLK(clknet_5_0__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1216_ (.RESET_B(net132),
    .D(_0148_),
    .Q(\u_rx_framer.se0_run [1]),
    .CLK(clknet_5_2__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1217_ (.RESET_B(net132),
    .D(_0147_),
    .Q(\u_rx_framer.se0_run [2]),
    .CLK(clknet_5_2__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1218_ (.RESET_B(net132),
    .D(_0146_),
    .Q(\u_rx_framer.se0_run [3]),
    .CLK(clknet_5_1__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1219_ (.RESET_B(net132),
    .D(_0144_),
    .Q(\u_rx_framer.se0_run [4]),
    .CLK(clknet_5_1__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1220_ (.RESET_B(net132),
    .D(_0143_),
    .Q(\u_rx_framer.se0_run [5]),
    .CLK(clknet_5_1__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1221_ (.RESET_B(net132),
    .D(_0142_),
    .Q(\u_rx_framer.se0_run [6]),
    .CLK(clknet_5_1__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1222_ (.RESET_B(net133),
    .D(_0138_),
    .Q(\u_rx_framer.se0_run [7]),
    .CLK(clknet_5_0__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1223_ (.RESET_B(net133),
    .D(_0137_),
    .Q(\u_rx_framer.se0_run [8]),
    .CLK(clknet_5_0__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1224_ (.RESET_B(net133),
    .D(_0136_),
    .Q(\u_rx_framer.se0_run [9]),
    .CLK(clknet_5_0__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1225_ (.RESET_B(net133),
    .D(_0135_),
    .Q(\u_rx_framer.se0_run [10]),
    .CLK(clknet_5_2__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1226_ (.RESET_B(net133),
    .D(_0134_),
    .Q(\u_rx_framer.se0_run [11]),
    .CLK(clknet_5_0__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1227_ (.RESET_B(net133),
    .D(_0132_),
    .Q(\u_rx_framer.se0_run [12]),
    .CLK(clknet_5_0__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1228_ (.RESET_B(net145),
    .D(_0130_),
    .Q(\u_rx_framer.se0_run [13]),
    .CLK(clknet_5_8__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1229_ (.RESET_B(net145),
    .D(_0129_),
    .Q(\u_rx_framer.se0_run [14]),
    .CLK(clknet_5_8__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1230_ (.RESET_B(net145),
    .D(_0128_),
    .Q(\u_rx_framer.se0_run [15]),
    .CLK(clknet_5_8__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1231_ (.RESET_B(net145),
    .D(_0127_),
    .Q(\u_rx_framer.se0_run [16]),
    .CLK(clknet_5_8__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1232_ (.RESET_B(net145),
    .D(_0126_),
    .Q(\u_rx_framer.se0_run [17]),
    .CLK(clknet_5_2__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1233_ (.RESET_B(net145),
    .D(_0113_),
    .Q(\u_rx_framer.se0_run [18]),
    .CLK(clknet_5_9__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1234_ (.RESET_B(net145),
    .D(_0176_),
    .Q(\u_rx_framer.se0_run [19]),
    .CLK(clknet_5_9__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1235_ (.RESET_B(net125),
    .D(_0177_),
    .Q(_0032_),
    .CLK(clknet_5_29__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1236_ (.RESET_B(net136),
    .D(_0111_),
    .Q(idle_cycles[0]),
    .CLK(clknet_5_7__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1237_ (.RESET_B(net136),
    .D(_0110_),
    .Q(idle_cycles[1]),
    .CLK(clknet_5_5__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1238_ (.RESET_B(net136),
    .D(_0101_),
    .Q(idle_cycles[2]),
    .CLK(clknet_5_4__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1239_ (.RESET_B(net136),
    .D(_0100_),
    .Q(idle_cycles[3]),
    .CLK(clknet_5_5__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1240_ (.RESET_B(net136),
    .D(_0097_),
    .Q(idle_cycles[4]),
    .CLK(clknet_5_4__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1241_ (.RESET_B(net136),
    .D(_0094_),
    .Q(idle_cycles[5]),
    .CLK(clknet_5_4__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1242_ (.RESET_B(net136),
    .D(_0093_),
    .Q(idle_cycles[6]),
    .CLK(clknet_5_1__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1243_ (.RESET_B(net137),
    .D(_0090_),
    .Q(idle_cycles[7]),
    .CLK(clknet_5_4__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1244_ (.RESET_B(net137),
    .D(_0089_),
    .Q(idle_cycles[8]),
    .CLK(clknet_5_4__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1245_ (.RESET_B(net137),
    .D(_0087_),
    .Q(idle_cycles[9]),
    .CLK(clknet_5_4__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1246_ (.RESET_B(net137),
    .D(_0086_),
    .Q(idle_cycles[10]),
    .CLK(clknet_5_5__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1247_ (.RESET_B(net137),
    .D(_0085_),
    .Q(idle_cycles[11]),
    .CLK(clknet_5_5__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1248_ (.RESET_B(net137),
    .D(_0084_),
    .Q(idle_cycles[12]),
    .CLK(clknet_5_5__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1249_ (.RESET_B(net137),
    .D(_0083_),
    .Q(idle_cycles[13]),
    .CLK(clknet_5_5__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1250_ (.RESET_B(net138),
    .D(_0082_),
    .Q(idle_cycles[14]),
    .CLK(clknet_5_16__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1251_ (.RESET_B(net138),
    .D(_0081_),
    .Q(idle_cycles[15]),
    .CLK(clknet_5_16__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1252_ (.RESET_B(net138),
    .D(_0080_),
    .Q(idle_cycles[16]),
    .CLK(clknet_5_16__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1253_ (.RESET_B(net138),
    .D(_0178_),
    .Q(idle_cycles[17]),
    .CLK(clknet_5_16__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1254_ (.RESET_B(net139),
    .D(_0079_),
    .Q(_0019_),
    .CLK(clknet_5_7__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1255_ (.RESET_B(net139),
    .D(_0078_),
    .Q(_0018_),
    .CLK(clknet_5_7__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1256_ (.RESET_B(net139),
    .D(_0071_),
    .Q(_0017_),
    .CLK(clknet_5_16__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1257_ (.RESET_B(net139),
    .D(_0070_),
    .Q(_0016_),
    .CLK(clknet_5_18__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1258_ (.RESET_B(net139),
    .D(_0069_),
    .Q(_0015_),
    .CLK(clknet_5_18__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1259_ (.RESET_B(net139),
    .D(_0068_),
    .Q(_0014_),
    .CLK(clknet_5_18__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1260_ (.RESET_B(net139),
    .D(_0179_),
    .Q(_0033_),
    .CLK(clknet_5_18__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1261_ (.RESET_B(net125),
    .D(_0043_),
    .Q(_0028_),
    .CLK(clknet_5_31__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1262_ (.RESET_B(net125),
    .D(_0000_),
    .Q(\u_tx_serializer.u_framer.state [1]),
    .CLK(clknet_5_31__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1263_ (.RESET_B(net124),
    .D(_0001_),
    .Q(\u_tx_serializer.u_framer.state [2]),
    .CLK(clknet_5_28__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1264_ (.RESET_B(net122),
    .D(_0002_),
    .Q(\u_tx_serializer.u_framer.state [3]),
    .CLK(clknet_5_31__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1265_ (.RESET_B(net124),
    .D(_0003_),
    .Q(\u_tx_serializer.u_framer.state [4]),
    .CLK(clknet_5_28__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1266_ (.RESET_B(net122),
    .D(_0004_),
    .Q(\u_tx_serializer.u_framer.state [5]),
    .CLK(clknet_5_31__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1267_ (.RESET_B(net125),
    .D(_0005_),
    .Q(\u_tx_serializer.u_framer.state [6]),
    .CLK(clknet_5_29__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1268_ (.RESET_B(net122),
    .D(_0006_),
    .Q(\u_tx_serializer.u_framer.state [7]),
    .CLK(clknet_5_31__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1269_ (.RESET_B(net124),
    .D(_0012_),
    .Q(\u_tx_serializer.div_cnt [0]),
    .CLK(clknet_5_22__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1270_ (.RESET_B(net124),
    .D(_0013_),
    .Q(\u_tx_serializer.div_cnt [1]),
    .CLK(clknet_5_22__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1271_ (.RESET_B(net134),
    .D(_0009_),
    .Q(bus_reset),
    .CLK(clknet_5_3__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1272_ (.RESET_B(net127),
    .D(_0008_),
    .Q(RxValid),
    .CLK(clknet_5_25__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1273_ (.RESET_B(net138),
    .D(_0007_),
    .Q(bit_valid),
    .CLK(clknet_5_6__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1274_ (.RESET_B(net139),
    .D(_0010_),
    .Q(stuff_err),
    .CLK(clknet_5_7__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1275_ (.RESET_B(net133),
    .D(_0011_),
    .Q(data_strobe),
    .CLK(clknet_5_3__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1276_ (.RESET_B(net148),
    .D(_0044_),
    .Q(_0029_),
    .CLK(clknet_5_14__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1277_ (.RESET_B(net148),
    .D(net155),
    .Q(_0024_),
    .CLK(clknet_5_14__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1278_ (.RESET_B(net147),
    .D(_0024_),
    .Q(_0030_),
    .CLK(clknet_5_11__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1279_ (.RESET_B(net148),
    .D(dm_in),
    .Q(\u_bit_sync.dm_r1 ),
    .CLK(clknet_5_12__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1280_ (.RESET_B(net148),
    .D(net156),
    .Q(dm_sync),
    .CLK(clknet_5_15__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1281_ (.RESET_B(net144),
    .D(dm_sync),
    .Q(\u_bit_sync.dm_r2_d ),
    .CLK(clknet_5_11__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1282_ (.RESET_B(net148),
    .D(_0035_),
    .Q(_0022_),
    .CLK(_0036_));
 sg13g2_dfrbpq_1 _1283_ (.RESET_B(net146),
    .D(net159),
    .Q(_0027_),
    .CLK(_0042_));
 sg13g2_dfrbpq_1 _1284_ (.RESET_B(net148),
    .D(dm_in),
    .Q(\u_bit_sync.dm_f1 ),
    .CLK(_0038_));
 sg13g2_dfrbpq_1 _1285_ (.RESET_B(net147),
    .D(net158),
    .Q(\u_bit_sync.dm_f2 ),
    .CLK(_0046_));
 sg13g2_dfrbpq_1 _1286_ (.RESET_B(net146),
    .D(_0563_[0]),
    .Q(\u_bit_sync.edge_idx [0]),
    .CLK(clknet_5_9__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1287_ (.RESET_B(net146),
    .D(_0564_[1]),
    .Q(\u_bit_sync.edge_idx [1]),
    .CLK(clknet_5_10__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1288_ (.RESET_B(net146),
    .D(_0564_[2]),
    .Q(\u_bit_sync.edge_idx [2]),
    .CLK(clknet_5_8__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1289_ (.RESET_B(net144),
    .D(_0564_[3]),
    .Q(\u_bit_sync.edge_idx [3]),
    .CLK(clknet_5_10__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1290_ (.RESET_B(net144),
    .D(_0564_[4]),
    .Q(\u_bit_sync.edge_idx [4]),
    .CLK(clknet_5_10__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1291_ (.RESET_B(net144),
    .D(\u_bit_sync.schedule_line [0]),
    .Q(\u_bit_sync.anchor_line [0]),
    .CLK(clknet_5_11__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1292_ (.RESET_B(net144),
    .D(_0039_),
    .Q(_0025_),
    .CLK(clknet_5_11__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1293_ (.RESET_B(net147),
    .D(\u_bit_sync.capture_due ),
    .Q(bit_strobe),
    .CLK(clknet_5_14__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1294_ (.RESET_B(net121),
    .D(attach_req),
    .Q(attach_sync[0]),
    .CLK(clknet_5_26__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1295_ (.RESET_B(net121),
    .D(net154),
    .Q(rpu_en),
    .CLK(clknet_5_26__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1296_ (.RESET_B(rst_n_48m),
    .D(rx_dm),
    .Q(se_meta[0]),
    .CLK(clknet_5_15__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1297_ (.RESET_B(rst_n_48m),
    .D(_0047_),
    .Q(_0034_),
    .CLK(clknet_5_15__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1298_ (.RESET_B(net126),
    .D(net153),
    .Q(se_sync[0]),
    .CLK(clknet_5_26__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1299_ (.RESET_B(net126),
    .D(net152),
    .Q(_0026_),
    .CLK(clknet_5_26__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1300_ (.RESET_B(net123),
    .D(_0566_),
    .Q(\u_tx_serializer.out_of_reset ),
    .CLK(clknet_5_13__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1301_ (.RESET_B(net123),
    .D(net157),
    .Q(se_sample_valid[1]),
    .CLK(clknet_5_26__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1302_ (.RESET_B(net127),
    .D(rx_active),
    .Q(rx_active_prev),
    .CLK(clknet_5_25__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1303_ (.RESET_B(rst_n),
    .D(_0565_),
    .Q(rst_sync[0]),
    .CLK(clknet_5_14__leaf_clk_48m));
 sg13g2_dfrbpq_1 _1304_ (.RESET_B(rst_n),
    .D(net151),
    .Q(rst_n_48m),
    .CLK(clknet_5_14__leaf_clk_48m));
 sg13g2_tiehi _1305_ (.L_HI(_0565_));
 sg13g2_tiehi _1306_ (.L_HI(_0566_));
 sg13g2_buf_16 clkbuf_0_clk_48m (.X(clknet_0_clk_48m),
    .A(clk_48m));
 sg13g2_buf_16 clkbuf_4_0_0_clk_48m (.X(clknet_4_0_0_clk_48m),
    .A(clknet_0_clk_48m));
 sg13g2_buf_16 clkbuf_4_10_0_clk_48m (.X(clknet_4_10_0_clk_48m),
    .A(clknet_0_clk_48m));
 sg13g2_buf_16 clkbuf_4_11_0_clk_48m (.X(clknet_4_11_0_clk_48m),
    .A(clknet_0_clk_48m));
 sg13g2_buf_16 clkbuf_4_12_0_clk_48m (.X(clknet_4_12_0_clk_48m),
    .A(clknet_0_clk_48m));
 sg13g2_buf_16 clkbuf_4_13_0_clk_48m (.X(clknet_4_13_0_clk_48m),
    .A(clknet_0_clk_48m));
 sg13g2_buf_16 clkbuf_4_14_0_clk_48m (.X(clknet_4_14_0_clk_48m),
    .A(clknet_0_clk_48m));
 sg13g2_buf_16 clkbuf_4_15_0_clk_48m (.X(clknet_4_15_0_clk_48m),
    .A(clknet_0_clk_48m));
 sg13g2_buf_16 clkbuf_4_1_0_clk_48m (.X(clknet_4_1_0_clk_48m),
    .A(clknet_0_clk_48m));
 sg13g2_buf_16 clkbuf_4_2_0_clk_48m (.X(clknet_4_2_0_clk_48m),
    .A(clknet_0_clk_48m));
 sg13g2_buf_16 clkbuf_4_3_0_clk_48m (.X(clknet_4_3_0_clk_48m),
    .A(clknet_0_clk_48m));
 sg13g2_buf_16 clkbuf_4_4_0_clk_48m (.X(clknet_4_4_0_clk_48m),
    .A(clknet_0_clk_48m));
 sg13g2_buf_16 clkbuf_4_5_0_clk_48m (.X(clknet_4_5_0_clk_48m),
    .A(clknet_0_clk_48m));
 sg13g2_buf_16 clkbuf_4_6_0_clk_48m (.X(clknet_4_6_0_clk_48m),
    .A(clknet_0_clk_48m));
 sg13g2_buf_16 clkbuf_4_7_0_clk_48m (.X(clknet_4_7_0_clk_48m),
    .A(clknet_0_clk_48m));
 sg13g2_buf_16 clkbuf_4_8_0_clk_48m (.X(clknet_4_8_0_clk_48m),
    .A(clknet_0_clk_48m));
 sg13g2_buf_16 clkbuf_4_9_0_clk_48m (.X(clknet_4_9_0_clk_48m),
    .A(clknet_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_0__f_clk_48m (.X(clknet_5_0__leaf_clk_48m),
    .A(clknet_4_0_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_10__f_clk_48m (.X(clknet_5_10__leaf_clk_48m),
    .A(clknet_4_5_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_11__f_clk_48m (.X(clknet_5_11__leaf_clk_48m),
    .A(clknet_4_5_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_12__f_clk_48m (.X(clknet_5_12__leaf_clk_48m),
    .A(clknet_4_6_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_13__f_clk_48m (.X(clknet_5_13__leaf_clk_48m),
    .A(clknet_4_6_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_14__f_clk_48m (.X(clknet_5_14__leaf_clk_48m),
    .A(clknet_4_7_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_15__f_clk_48m (.X(clknet_5_15__leaf_clk_48m),
    .A(clknet_4_7_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_16__f_clk_48m (.X(clknet_5_16__leaf_clk_48m),
    .A(clknet_4_8_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_17__f_clk_48m (.X(clknet_5_17__leaf_clk_48m),
    .A(clknet_4_8_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_18__f_clk_48m (.X(clknet_5_18__leaf_clk_48m),
    .A(clknet_4_9_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_19__f_clk_48m (.X(clknet_5_19__leaf_clk_48m),
    .A(clknet_4_9_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_1__f_clk_48m (.X(clknet_5_1__leaf_clk_48m),
    .A(clknet_4_0_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_20__f_clk_48m (.X(clknet_5_20__leaf_clk_48m),
    .A(clknet_4_10_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_21__f_clk_48m (.X(clknet_5_21__leaf_clk_48m),
    .A(clknet_4_10_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_22__f_clk_48m (.X(clknet_5_22__leaf_clk_48m),
    .A(clknet_4_11_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_23__f_clk_48m (.X(clknet_5_23__leaf_clk_48m),
    .A(clknet_4_11_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_24__f_clk_48m (.X(clknet_5_24__leaf_clk_48m),
    .A(clknet_4_12_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_25__f_clk_48m (.X(clknet_5_25__leaf_clk_48m),
    .A(clknet_4_12_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_26__f_clk_48m (.X(clknet_5_26__leaf_clk_48m),
    .A(clknet_4_13_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_27__f_clk_48m (.X(clknet_5_27__leaf_clk_48m),
    .A(clknet_4_13_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_28__f_clk_48m (.X(clknet_5_28__leaf_clk_48m),
    .A(clknet_4_14_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_29__f_clk_48m (.X(clknet_5_29__leaf_clk_48m),
    .A(clknet_4_14_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_2__f_clk_48m (.X(clknet_5_2__leaf_clk_48m),
    .A(clknet_4_1_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_30__f_clk_48m (.X(clknet_5_30__leaf_clk_48m),
    .A(clknet_4_15_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_31__f_clk_48m (.X(clknet_5_31__leaf_clk_48m),
    .A(clknet_4_15_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_3__f_clk_48m (.X(clknet_5_3__leaf_clk_48m),
    .A(clknet_4_1_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_4__f_clk_48m (.X(clknet_5_4__leaf_clk_48m),
    .A(clknet_4_2_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_5__f_clk_48m (.X(clknet_5_5__leaf_clk_48m),
    .A(clknet_4_2_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_6__f_clk_48m (.X(clknet_5_6__leaf_clk_48m),
    .A(clknet_4_3_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_7__f_clk_48m (.X(clknet_5_7__leaf_clk_48m),
    .A(clknet_4_3_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_8__f_clk_48m (.X(clknet_5_8__leaf_clk_48m),
    .A(clknet_4_4_0_clk_48m));
 sg13g2_buf_16 clkbuf_5_9__f_clk_48m (.X(clknet_5_9__leaf_clk_48m),
    .A(clknet_4_4_0_clk_48m));
 sg13g2_inv_1 clkload0 (.A(clknet_5_3__leaf_clk_48m));
 sg13g2_inv_1 clkload1 (.A(clknet_5_7__leaf_clk_48m));
 sg13g2_inv_1 clkload10 (.A(clknet_5_31__leaf_clk_48m));
 sg13g2_inv_1 clkload2 (.A(clknet_5_8__leaf_clk_48m));
 sg13g2_inv_1 clkload3 (.A(clknet_5_11__leaf_clk_48m));
 sg13g2_inv_1 clkload4 (.A(clknet_5_13__leaf_clk_48m));
 sg13g2_inv_1 clkload5 (.A(clknet_5_15__leaf_clk_48m));
 sg13g2_inv_1 clkload6 (.A(clknet_5_19__leaf_clk_48m));
 sg13g2_inv_1 clkload7 (.A(clknet_5_23__leaf_clk_48m));
 sg13g2_inv_1 clkload8 (.A(clknet_5_27__leaf_clk_48m));
 sg13g2_inv_1 clkload9 (.A(clknet_5_29__leaf_clk_48m));
 sg13g2_dlygate4sd3_1 hold151 (.A(rst_sync[0]),
    .X(net151));
 sg13g2_dlygate4sd3_1 hold152 (.A(_0034_),
    .X(net152));
 sg13g2_dlygate4sd3_1 hold153 (.A(se_meta[0]),
    .X(net153));
 sg13g2_dlygate4sd3_1 hold154 (.A(attach_sync[0]),
    .X(net154));
 sg13g2_dlygate4sd3_1 hold155 (.A(_0029_),
    .X(net155));
 sg13g2_dlygate4sd3_1 hold156 (.A(\u_bit_sync.dm_r1 ),
    .X(net156));
 sg13g2_dlygate4sd3_1 hold157 (.A(\u_tx_serializer.out_of_reset ),
    .X(net157));
 sg13g2_dlygate4sd3_1 hold158 (.A(\u_bit_sync.dm_f1 ),
    .X(net158));
 sg13g2_dlygate4sd3_1 hold159 (.A(_0022_),
    .X(net159));
 sg13g2_buf_1 place107 (.A(_0338_),
    .X(net107));
 sg13g2_buf_1 place108 (.A(net109),
    .X(net108));
 sg13g2_buf_1 place109 (.A(_0445_),
    .X(net109));
 sg13g2_buf_1 place110 (.A(_0385_),
    .X(net110));
 sg13g2_buf_1 place111 (.A(_0385_),
    .X(net111));
 sg13g2_buf_1 place112 (.A(_0336_),
    .X(net112));
 sg13g2_buf_1 place113 (.A(_0383_),
    .X(net113));
 sg13g2_buf_1 place114 (.A(_0326_),
    .X(net114));
 sg13g2_buf_1 place115 (.A(net116),
    .X(net115));
 sg13g2_buf_1 place116 (.A(_0326_),
    .X(net116));
 sg13g2_buf_1 place117 (.A(_0325_),
    .X(net117));
 sg13g2_buf_1 place118 (.A(_0305_),
    .X(net118));
 sg13g2_buf_1 place119 (.A(_0302_),
    .X(net119));
 sg13g2_buf_1 place120 (.A(_0302_),
    .X(net120));
 sg13g2_buf_1 place121 (.A(net126),
    .X(net121));
 sg13g2_buf_1 place122 (.A(net126),
    .X(net122));
 sg13g2_buf_1 place123 (.A(net125),
    .X(net123));
 sg13g2_buf_1 place124 (.A(net125),
    .X(net124));
 sg13g2_buf_1 place125 (.A(net126),
    .X(net125));
 sg13g2_buf_1 place126 (.A(rst_n_48m),
    .X(net126));
 sg13g2_buf_1 place127 (.A(net130),
    .X(net127));
 sg13g2_buf_1 place128 (.A(net130),
    .X(net128));
 sg13g2_buf_1 place129 (.A(net130),
    .X(net129));
 sg13g2_buf_1 place130 (.A(net131),
    .X(net130));
 sg13g2_buf_1 place131 (.A(net143),
    .X(net131));
 sg13g2_buf_1 place132 (.A(net133),
    .X(net132));
 sg13g2_buf_1 place133 (.A(net134),
    .X(net133));
 sg13g2_buf_1 place134 (.A(net142),
    .X(net134));
 sg13g2_buf_1 place135 (.A(net142),
    .X(net135));
 sg13g2_buf_1 place136 (.A(net142),
    .X(net136));
 sg13g2_buf_1 place137 (.A(net138),
    .X(net137));
 sg13g2_buf_1 place138 (.A(net142),
    .X(net138));
 sg13g2_buf_1 place139 (.A(net141),
    .X(net139));
 sg13g2_buf_1 place140 (.A(net141),
    .X(net140));
 sg13g2_buf_1 place141 (.A(net142),
    .X(net141));
 sg13g2_buf_1 place142 (.A(net143),
    .X(net142));
 sg13g2_buf_1 place143 (.A(net148),
    .X(net143));
 sg13g2_buf_1 place144 (.A(net147),
    .X(net144));
 sg13g2_buf_1 place145 (.A(net146),
    .X(net145));
 sg13g2_buf_1 place146 (.A(net147),
    .X(net146));
 sg13g2_buf_1 place147 (.A(net148),
    .X(net147));
 sg13g2_buf_1 place148 (.A(rst_n_48m),
    .X(net148));
 sg13g2_buf_1 place149 (.A(rx_active),
    .X(net149));
 sg13g2_buf_1 place150 (.A(rx_active),
    .X(net150));
 assign LineState[1] = dm_sync;
 assign LineState[0] = dp_sync;
 assign suspended = suspend_en;
endmodule
