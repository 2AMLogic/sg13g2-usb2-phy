v {xschem version=3.4.7 file_version=1.3
usb2_fs_tx -- SG13G2 USB 2.0 Full-Speed line driver (issue #4)
Pin map (spec IF-TX / IF-PAD): with tx_en = 1 the pads carry J = (1,0),
K = (0,1) and SE0 = (0,0) in (tx_dp, tx_dm) order; with tx_en = 0 both pads
are released whatever the data pins hold. SE1 = (1,1) is forbidden.
Structure: XLS_* balanced LV-to-HV level shifters (tx_dp, tx_dm, tx_en);
XDRV_* per-line tri-state NAND gates and slew-controlled gate drivers with the
complementary sg13_hv output stage behind the poly series termination XRS_*;
two resistor-referenced current sources (XRBP/XBP, XRBN/XBN) set the ramps.
Instance parameters mm_en (1 draws mismatch, 0 forces the nominal point),
rser_scale and ramp_scale exist for the parameter check and negative controls.
Connectivity is label-driven (a lab_pin on every terminal). The committed
netlist design/usb2_fs_tx.spice is the source of every sim/ record; this sheet
is checked against it by design/netlist.py --check.
}
G {}
K {}
V {}
S {}
E {}
C {iopin.sym} -760 0 0 0 {name=p1 lab=dp}
C {iopin.sym} -760 280 0 0 {name=p2 lab=dm}
C {ipin.sym} -760 560 0 0 {name=p3 lab=tx_dp}
C {ipin.sym} -760 840 0 0 {name=p4 lab=tx_dm}
C {ipin.sym} -760 1120 0 0 {name=p5 lab=tx_en}
C {iopin.sym} -760 1400 0 0 {name=p6 lab=vdd33}
C {iopin.sym} -760 1680 0 0 {name=p7 lab=vdd}
C {iopin.sym} -760 1960 0 0 {name=p8 lab=vss}
C {title-3.sym} -760 -300 0 0 {name=t1 author="" rev=1.0 lock=false}
C {sg13g2_pr/rppd.sym} 0 0 0 0 {name=RBP model=rppd w=0.93u l=\{73u*ramp_scale\} m=1 spiceprefix=X body=vss mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @body @model w=@w l=@l m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 0 -30 0 0 {name=l1 lab=vbp}
C {lab_pin.sym} 0 30 0 0 {name=l2 lab=vss}
C {sg13g2_pr/sg13_hv_pmos.sym} 620 0 0 0 {name=BP model=sg13_hv_pmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 640 30 0 0 {name=l3 lab=vbp}
C {lab_pin.sym} 600 0 0 0 {name=l4 lab=vbp}
C {lab_pin.sym} 640 -30 0 0 {name=l5 lab=vdd33}
C {lab_pin.sym} 640 0 0 0 {name=l6 lab=vdd33}
C {sg13g2_pr/rppd.sym} 0 280 0 0 {name=RBN model=rppd w=0.93u l=\{73u*ramp_scale\} m=1 spiceprefix=X body=vss mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @body @model w=@w l=@l m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 0 250 0 0 {name=l7 lab=vdd33}
C {lab_pin.sym} 0 310 0 0 {name=l8 lab=vbn}
C {sg13g2_pr/sg13_hv_nmos.sym} 620 280 0 0 {name=BN model=sg13_hv_nmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 640 250 0 0 {name=l9 lab=vbn}
C {lab_pin.sym} 600 280 0 0 {name=l10 lab=vbn}
C {lab_pin.sym} 640 310 0 0 {name=l11 lab=vss}
C {lab_pin.sym} 640 280 0 0 {name=l12 lab=vss}
C {usb2_fs_lvlshev.sym} 0 560 0 0 {name=XLS_P mm_en=\{mm_en\}}
C {lab_pin.sym} -120 560 0 0 {name=l13 lab=tx_dp}
C {lab_pin.sym} 120 530 0 0 {name=l14 lab=d_p}
C {lab_pin.sym} 120 590 0 0 {name=l15 lab=db_p}
C {lab_pin.sym} -40 490 0 0 {name=l16 lab=vdd33}
C {lab_pin.sym} 40 490 0 0 {name=l17 lab=vdd}
C {lab_pin.sym} 0 630 0 0 {name=l18 lab=vss}
C {usb2_fs_lvlshev.sym} 620 560 0 0 {name=XLS_M mm_en=\{mm_en\}}
C {lab_pin.sym} 500 560 0 0 {name=l19 lab=tx_dm}
C {lab_pin.sym} 740 530 0 0 {name=l20 lab=d_m}
C {lab_pin.sym} 740 590 0 0 {name=l21 lab=db_m}
C {lab_pin.sym} 580 490 0 0 {name=l22 lab=vdd33}
C {lab_pin.sym} 660 490 0 0 {name=l23 lab=vdd}
C {lab_pin.sym} 620 630 0 0 {name=l24 lab=vss}
C {usb2_fs_lvlshev.sym} 0 840 0 0 {name=XLS_EN mm_en=\{mm_en\}}
C {lab_pin.sym} -120 840 0 0 {name=l25 lab=tx_en}
C {lab_pin.sym} 120 810 0 0 {name=l26 lab=en_h}
C {lab_pin.sym} 120 870 0 0 {name=l27 lab=nen}
C {lab_pin.sym} -40 770 0 0 {name=l28 lab=vdd33}
C {lab_pin.sym} 40 770 0 0 {name=l29 lab=vdd}
C {lab_pin.sym} 0 910 0 0 {name=l30 lab=vss}
C {usb2_fs_tx_slewstage.sym} 620 840 0 0 {name=XDRV_P mm_en=\{mm_en\}}
C {lab_pin.sym} 780 840 0 0 {name=l31 lab=pad_p}
C {lab_pin.sym} 460 780 0 0 {name=l32 lab=d_p}
C {lab_pin.sym} 460 810 0 0 {name=l33 lab=db_p}
C {lab_pin.sym} 460 840 0 0 {name=l34 lab=en_h}
C {lab_pin.sym} 460 870 0 0 {name=l35 lab=vbp}
C {lab_pin.sym} 460 900 0 0 {name=l36 lab=vbn}
C {lab_pin.sym} 620 750 0 0 {name=l37 lab=vdd33}
C {lab_pin.sym} 620 930 0 0 {name=l38 lab=vss}
C {lab_pin.sym} 780 900 0 0 {name=l51 lab=nen}
C {usb2_fs_tx_slewstage.sym} 0 1120 0 0 {name=XDRV_M mm_en=\{mm_en\}}
C {lab_pin.sym} 160 1120 0 0 {name=l39 lab=pad_m}
C {lab_pin.sym} -160 1060 0 0 {name=l40 lab=d_m}
C {lab_pin.sym} -160 1090 0 0 {name=l41 lab=db_m}
C {lab_pin.sym} -160 1120 0 0 {name=l42 lab=en_h}
C {lab_pin.sym} -160 1150 0 0 {name=l43 lab=vbp}
C {lab_pin.sym} -160 1180 0 0 {name=l44 lab=vbn}
C {lab_pin.sym} 0 1030 0 0 {name=l45 lab=vdd33}
C {lab_pin.sym} 0 1210 0 0 {name=l46 lab=vss}
C {lab_pin.sym} 160 1180 0 0 {name=l52 lab=nen}
C {sg13g2_pr/rppd.sym} 620 1120 0 0 {name=RS_P model=rppd w=10.0u l=\{0.77u*rser_scale\} m=1 spiceprefix=X body=vss mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @body @model w=@w l=@l m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 620 1090 0 0 {name=l47 lab=pad_p}
C {lab_pin.sym} 620 1150 0 0 {name=l48 lab=dp}
C {sg13g2_pr/rppd.sym} 0 1400 0 0 {name=RS_M model=rppd w=10.0u l=\{0.77u*rser_scale\} m=1 spiceprefix=X body=vss mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @body @model w=@w l=@l m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 0 1370 0 0 {name=l49 lab=pad_m}
C {lab_pin.sym} 0 1430 0 0 {name=l50 lab=dm}
C {sg13g2_pr/sg13_hv_pmos.sym} 0 1680 0 0 {name=DEP model=sg13_hv_pmos w=0.3u l=10u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 20 1650 0 0 {name=l60 lab=vdd33}
C {lab_pin.sym} -20 1680 0 0 {name=l61 lab=vss}
C {lab_pin.sym} 20 1710 0 0 {name=l62 lab=voff}
C {lab_pin.sym} 20 1680 0 0 {name=l63 lab=vdd33}
C {sg13g2_pr/sg13_hv_nmos.sym} 310 1680 0 0 {name=DEN model=sg13_hv_nmos w=4u l=0.45u ng=2 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 330 1650 0 0 {name=l64 lab=voff}
C {lab_pin.sym} 290 1680 0 0 {name=l65 lab=vdd}
C {lab_pin.sym} 330 1710 0 0 {name=l66 lab=vss}
C {lab_pin.sym} 330 1680 0 0 {name=l67 lab=vss}
C {sg13g2_pr/sg13_hv_nmos.sym} 620 1680 0 0 {name=DPD model=sg13_hv_nmos w=4u l=0.45u ng=2 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 640 1650 0 0 {name=l68 lab=en_h}
C {lab_pin.sym} 600 1680 0 0 {name=l69 lab=voff}
C {lab_pin.sym} 640 1710 0 0 {name=l70 lab=vss}
C {lab_pin.sym} 640 1680 0 0 {name=l71 lab=vss}
