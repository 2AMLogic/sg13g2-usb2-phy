v {xschem version=3.4.7 file_version=1.3
usb2_fs_tx_slewstage -- one line of the output stage
d / db are the HV-level data phases, en the HV-level enable, nen its
complement, vbp / vbn the ramp-current biases. gn = db & en (low side on),
gp = ~(d & en) (pmos on when gp = 0), so with en = 0 every gate rests at its
off rail whatever d holds. NPD (gate nen) holds the stack midpoint nmid at
vss while the TX is released, so the released pad never sees more than its
own voltage across NC.
High side: XPD in its own n-well wp, which the XWP / XWV divider (through
XWVX, on while enabled) holds at 0.96 of VDD33 in drive and XWPX ties to the
pad-referenced rail mx while released. mx = max(VDD33, pad) is built from the
crossed passes MX2 (gate enp: on while enabled), MX2B (gate on the pad) and
MX1 (gate on VDD33), and is the pull-up rail of GPP, so with a released pad
above VDD33 the XPD gate and well follow the pad. enp / enx are the enable
and its complement copied into the pad domain by MP / MN and MP2 / MN2.
Each output device is turned on by a gate that ramps linearly at
I_bias / C_gate (a current-limited inverter: the ON edge ramps, the OFF edge is
a plain switch), and the opposite device of the line is released only after
that ramp has started (XN3C / XNB6 on the high side, the XRA3 / XNA3C delay on
the low side). XNB5 sets where the two edges of a differential transition cross.
Sizing and the stress argument: design/README.md.
}
G {}
K {}
V {}
S {}
E {}
C {iopin.sym} -600 0 0 0 {name=p1 lab=pad}
C {ipin.sym} -600 190 0 0 {name=p2 lab=d}
C {ipin.sym} -600 380 0 0 {name=p3 lab=db}
C {ipin.sym} -600 570 0 0 {name=p4 lab=en}
C {ipin.sym} -600 760 0 0 {name=p5 lab=vbp}
C {ipin.sym} -600 950 0 0 {name=p6 lab=vbn}
C {iopin.sym} -600 1140 0 0 {name=p7 lab=vdd33}
C {iopin.sym} -600 1330 0 0 {name=p8 lab=vss}
C {ipin.sym} -600 1520 0 0 {name=p9 lab=nen}
C {title-3.sym} -600 -300 0 0 {name=t1 author="" rev=1.0 lock=false}
C {sg13g2_pr/sg13_hv_nmos.sym} 0 0 0 0 {name=ND model=sg13_hv_nmos w=360u l=0.45u ng=36 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 20 -30 0 0 {name=l1 lab=nmid}
C {lab_pin.sym} -20 0 0 0 {name=l2 lab=gn}
C {lab_pin.sym} 20 30 0 0 {name=l3 lab=vss}
C {lab_pin.sym} 20 0 0 0 {name=l4 lab=vss}
C {sg13g2_pr/sg13_hv_nmos.sym} 360 0 0 0 {name=NC model=sg13_hv_nmos w=360u l=0.45u ng=36 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 380 -30 0 0 {name=l5 lab=pad}
C {lab_pin.sym} 340 0 0 0 {name=l6 lab=enc}
C {lab_pin.sym} 380 30 0 0 {name=l7 lab=nmid}
C {lab_pin.sym} 380 0 0 0 {name=l8 lab=vss}
C {sg13g2_pr/sg13_hv_pmos.sym} 720 0 0 0 {name=PD model=sg13_hv_pmos w=630u l=0.45u ng=63 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 740 30 0 0 {name=l9 lab=pad}
C {lab_pin.sym} 700 0 0 0 {name=l10 lab=gp}
C {lab_pin.sym} 740 -30 0 0 {name=l11 lab=vdd33}
C {lab_pin.sym} 740 0 0 0 {name=l12 lab=wp}
C {sg13g2_pr/rhigh.sym} 1080 0 0 0 {name=WP model=rhigh w=0.93u l=3076u m=1 spiceprefix=X body=vss mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @body @model w=@w l=@l m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 1080 -30 0 0 {name=l13 lab=wp}
C {lab_pin.sym} 1080 30 0 0 {name=l14 lab=pad}
C {sg13g2_pr/rhigh.sym} 0 190 0 0 {name=WV model=rhigh w=0.93u l=127u m=1 spiceprefix=X body=vss mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @body @model w=@w l=@l m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 0 160 0 0 {name=l15 lab=wp}
C {lab_pin.sym} 0 220 0 0 {name=l16 lab=wvx}
C {sg13g2_pr/sg13_hv_pmos.sym} 360 190 0 0 {name=NA1 model=sg13_hv_pmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 380 220 0 0 {name=l17 lab=n1}
C {lab_pin.sym} 340 190 0 0 {name=l18 lab=db}
C {lab_pin.sym} 380 160 0 0 {name=l19 lab=vdd33}
C {lab_pin.sym} 380 190 0 0 {name=l20 lab=vdd33}
C {sg13g2_pr/sg13_hv_pmos.sym} 720 190 0 0 {name=NA2 model=sg13_hv_pmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 740 220 0 0 {name=l21 lab=n1}
C {lab_pin.sym} 700 190 0 0 {name=l22 lab=en}
C {lab_pin.sym} 740 160 0 0 {name=l23 lab=vdd33}
C {lab_pin.sym} 740 190 0 0 {name=l24 lab=vdd33}
C {sg13g2_pr/sg13_hv_nmos.sym} 1080 190 0 0 {name=NA3 model=sg13_hv_nmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 1100 160 0 0 {name=l25 lab=n1}
C {lab_pin.sym} 1060 190 0 0 {name=l26 lab=db}
C {lab_pin.sym} 1100 220 0 0 {name=l27 lab=na}
C {lab_pin.sym} 1100 190 0 0 {name=l28 lab=vss}
C {sg13g2_pr/sg13_hv_nmos.sym} 0 380 0 0 {name=NA4 model=sg13_hv_nmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 20 350 0 0 {name=l29 lab=na}
C {lab_pin.sym} -20 380 0 0 {name=l30 lab=en}
C {lab_pin.sym} 20 410 0 0 {name=l31 lab=vss}
C {lab_pin.sym} 20 380 0 0 {name=l32 lab=vss}
C {sg13g2_pr/sg13_hv_pmos.sym} 360 380 0 0 {name=GNB model=sg13_hv_pmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 380 410 0 0 {name=l33 lab=vdd33}
C {lab_pin.sym} 340 380 0 0 {name=l34 lab=vbp}
C {lab_pin.sym} 380 350 0 0 {name=l35 lab=gnb}
C {lab_pin.sym} 380 380 0 0 {name=l36 lab=vdd33}
C {sg13g2_pr/sg13_hv_pmos.sym} 720 380 0 0 {name=NA5 model=sg13_hv_pmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 740 410 0 0 {name=l37 lab=na2}
C {lab_pin.sym} 700 380 0 0 {name=l38 lab=n1}
C {lab_pin.sym} 740 350 0 0 {name=l39 lab=vdd33}
C {lab_pin.sym} 740 380 0 0 {name=l40 lab=vdd33}
C {sg13g2_pr/sg13_hv_nmos.sym} 1080 380 0 0 {name=NA6 model=sg13_hv_nmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 1100 350 0 0 {name=l41 lab=na2}
C {lab_pin.sym} 1060 380 0 0 {name=l42 lab=n1}
C {lab_pin.sym} 1100 410 0 0 {name=l43 lab=vss}
C {lab_pin.sym} 1100 380 0 0 {name=l44 lab=vss}
C {sg13g2_pr/sg13_hv_pmos.sym} 0 570 0 0 {name=NA7 model=sg13_hv_pmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 20 600 0 0 {name=l45 lab=nrx}
C {lab_pin.sym} -20 570 0 0 {name=l46 lab=na2}
C {lab_pin.sym} 20 540 0 0 {name=l47 lab=vdd33}
C {lab_pin.sym} 20 570 0 0 {name=l48 lab=vdd33}
C {sg13g2_pr/rppd.sym} 360 570 0 0 {name=RA3 model=rppd w=0.93u l=100u m=1 spiceprefix=X body=vss mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @body @model w=@w l=@l m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 360 540 0 0 {name=l49 lab=na3}
C {lab_pin.sym} 360 600 0 0 {name=l50 lab=nrx}
C {sg13g2_pr/sg13_hv_nmos.sym} 720 570 0 0 {name=NA3C model=sg13_hv_nmos w=600u l=0.45u ng=60 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 740 540 0 0 {name=l51 lab=na3}
C {lab_pin.sym} 700 570 0 0 {name=l52 lab=vss}
C {lab_pin.sym} 740 600 0 0 {name=l53 lab=vss}
C {lab_pin.sym} 740 570 0 0 {name=l54 lab=vss}
C {sg13g2_pr/sg13_hv_nmos.sym} 1080 570 0 0 {name=NA8 model=sg13_hv_nmos w=6u l=0.45u ng=3 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 1100 540 0 0 {name=l55 lab=na3}
C {lab_pin.sym} 1060 570 0 0 {name=l56 lab=na2}
C {lab_pin.sym} 1100 600 0 0 {name=l57 lab=vss}
C {lab_pin.sym} 1100 570 0 0 {name=l58 lab=vss}
C {sg13g2_pr/sg13_hv_pmos.sym} 0 760 0 0 {name=GNS model=sg13_hv_pmos w=6u l=0.45u ng=3 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 20 790 0 0 {name=l59 lab=gnb}
C {lab_pin.sym} -20 760 0 0 {name=l60 lab=na3}
C {lab_pin.sym} 20 730 0 0 {name=l61 lab=gn}
C {lab_pin.sym} 20 760 0 0 {name=l62 lab=vdd33}
C {sg13g2_pr/sg13_hv_nmos.sym} 360 760 0 0 {name=GND model=sg13_hv_nmos w=6u l=0.45u ng=3 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 380 730 0 0 {name=l63 lab=gn}
C {lab_pin.sym} 340 760 0 0 {name=l64 lab=na3}
C {lab_pin.sym} 380 790 0 0 {name=l65 lab=vss}
C {lab_pin.sym} 380 760 0 0 {name=l66 lab=vss}
C {sg13g2_pr/sg13_hv_pmos.sym} 720 760 0 0 {name=NB1 model=sg13_hv_pmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 740 790 0 0 {name=l67 lab=n2}
C {lab_pin.sym} 700 760 0 0 {name=l68 lab=d}
C {lab_pin.sym} 740 730 0 0 {name=l69 lab=vdd33}
C {lab_pin.sym} 740 760 0 0 {name=l70 lab=vdd33}
C {sg13g2_pr/sg13_hv_pmos.sym} 1080 760 0 0 {name=NB2 model=sg13_hv_pmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 1100 790 0 0 {name=l71 lab=n2}
C {lab_pin.sym} 1060 760 0 0 {name=l72 lab=en}
C {lab_pin.sym} 1100 730 0 0 {name=l73 lab=vdd33}
C {lab_pin.sym} 1100 760 0 0 {name=l74 lab=vdd33}
C {sg13g2_pr/sg13_hv_nmos.sym} 0 950 0 0 {name=NB3 model=sg13_hv_nmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 20 920 0 0 {name=l75 lab=n2}
C {lab_pin.sym} -20 950 0 0 {name=l76 lab=d}
C {lab_pin.sym} 20 980 0 0 {name=l77 lab=nb}
C {lab_pin.sym} 20 950 0 0 {name=l78 lab=vss}
C {sg13g2_pr/sg13_hv_nmos.sym} 360 950 0 0 {name=NB4 model=sg13_hv_nmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 380 920 0 0 {name=l79 lab=nb}
C {lab_pin.sym} 340 950 0 0 {name=l80 lab=en}
C {lab_pin.sym} 380 980 0 0 {name=l81 lab=vss}
C {lab_pin.sym} 380 950 0 0 {name=l82 lab=vss}
C {sg13g2_pr/sg13_hv_pmos.sym} 720 950 0 0 {name=NB5 model=sg13_hv_pmos w=1.02u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 740 980 0 0 {name=l83 lab=n3}
C {lab_pin.sym} 700 950 0 0 {name=l84 lab=n2}
C {lab_pin.sym} 740 920 0 0 {name=l85 lab=vdd33}
C {lab_pin.sym} 740 950 0 0 {name=l86 lab=vdd33}
C {sg13g2_pr/sg13_hv_nmos.sym} 1080 950 0 0 {name=NB6 model=sg13_hv_nmos w=0.5u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 1100 920 0 0 {name=l87 lab=n3}
C {lab_pin.sym} 1060 950 0 0 {name=l88 lab=n2}
C {lab_pin.sym} 1100 980 0 0 {name=l89 lab=vss}
C {lab_pin.sym} 1100 950 0 0 {name=l90 lab=vss}
C {sg13g2_pr/sg13_hv_nmos.sym} 0 1140 0 0 {name=N3C model=sg13_hv_nmos w=1200u l=0.45u ng=120 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 20 1110 0 0 {name=l91 lab=n3}
C {lab_pin.sym} -20 1140 0 0 {name=l92 lab=vss}
C {lab_pin.sym} 20 1170 0 0 {name=l93 lab=vss}
C {lab_pin.sym} 20 1140 0 0 {name=l94 lab=vss}
C {sg13g2_pr/sg13_hv_nmos.sym} 360 1140 0 0 {name=GPB model=sg13_hv_nmos w=5.42u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 380 1110 0 0 {name=l95 lab=gpb}
C {lab_pin.sym} 340 1140 0 0 {name=l96 lab=vbn}
C {lab_pin.sym} 380 1170 0 0 {name=l97 lab=vss}
C {lab_pin.sym} 380 1140 0 0 {name=l98 lab=vss}
C {sg13g2_pr/sg13_hv_nmos.sym} 720 1140 0 0 {name=GPS model=sg13_hv_nmos w=6u l=0.45u ng=3 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 740 1110 0 0 {name=l99 lab=gp}
C {lab_pin.sym} 700 1140 0 0 {name=l100 lab=n3}
C {lab_pin.sym} 740 1170 0 0 {name=l101 lab=gpb}
C {lab_pin.sym} 740 1140 0 0 {name=l102 lab=vss}
C {sg13g2_pr/sg13_hv_pmos.sym} 1080 1140 0 0 {name=GPP model=sg13_hv_pmos w=6u l=0.45u ng=3 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 1100 1170 0 0 {name=l103 lab=gp}
C {lab_pin.sym} 1060 1140 0 0 {name=l104 lab=n3}
C {lab_pin.sym} 1100 1110 0 0 {name=l105 lab=mx}
C {lab_pin.sym} 1100 1140 0 0 {name=l106 lab=mx}
C {sg13g2_pr/sg13_hv_pmos.sym} 0 1330 0 0 {name=WVX model=sg13_hv_pmos w=24u l=0.45u ng=12 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 20 1360 0 0 {name=l107 lab=wvx}
C {lab_pin.sym} -20 1330 0 0 {name=l108 lab=enp}
C {lab_pin.sym} 20 1300 0 0 {name=l109 lab=vdd33}
C {lab_pin.sym} 20 1330 0 0 {name=l110 lab=mx}
C {sg13g2_pr/sg13_hv_pmos.sym} 360 1330 0 0 {name=MP model=sg13_hv_pmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 380 1360 0 0 {name=l111 lab=enp}
C {lab_pin.sym} 340 1330 0 0 {name=l112 lab=en}
C {lab_pin.sym} 380 1300 0 0 {name=l113 lab=mx}
C {lab_pin.sym} 380 1330 0 0 {name=l114 lab=mx}
C {sg13g2_pr/sg13_hv_nmos.sym} 720 1330 0 0 {name=MN model=sg13_hv_nmos w=4u l=0.45u ng=2 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 740 1300 0 0 {name=l115 lab=enp}
C {lab_pin.sym} 700 1330 0 0 {name=l116 lab=en}
C {lab_pin.sym} 740 1360 0 0 {name=l117 lab=vss}
C {lab_pin.sym} 740 1330 0 0 {name=l118 lab=vss}
C {sg13g2_pr/sg13_hv_pmos.sym} 1080 1330 0 0 {name=MP2 model=sg13_hv_pmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 1100 1360 0 0 {name=l119 lab=enx}
C {lab_pin.sym} 1060 1330 0 0 {name=l120 lab=enp}
C {lab_pin.sym} 1100 1300 0 0 {name=l121 lab=mx}
C {lab_pin.sym} 1100 1330 0 0 {name=l122 lab=mx}
C {sg13g2_pr/sg13_hv_nmos.sym} 0 1520 0 0 {name=MN2 model=sg13_hv_nmos w=4u l=0.45u ng=2 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 20 1490 0 0 {name=l123 lab=enx}
C {lab_pin.sym} -20 1520 0 0 {name=l124 lab=enp}
C {lab_pin.sym} 20 1550 0 0 {name=l125 lab=vss}
C {lab_pin.sym} 20 1520 0 0 {name=l126 lab=vss}
C {sg13g2_pr/sg13_hv_pmos.sym} 360 1520 0 0 {name=MX1 model=sg13_hv_pmos w=24u l=0.45u ng=12 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 380 1550 0 0 {name=l127 lab=mx}
C {lab_pin.sym} 340 1520 0 0 {name=l128 lab=vdd33}
C {lab_pin.sym} 380 1490 0 0 {name=l129 lab=pad}
C {lab_pin.sym} 380 1520 0 0 {name=l130 lab=mx}
C {sg13g2_pr/sg13_hv_pmos.sym} 720 1520 0 0 {name=MX2 model=sg13_hv_pmos w=36u l=0.45u ng=18 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 740 1550 0 0 {name=l131 lab=mx}
C {lab_pin.sym} 700 1520 0 0 {name=l132 lab=enp}
C {lab_pin.sym} 740 1490 0 0 {name=l133 lab=vdd33}
C {lab_pin.sym} 740 1520 0 0 {name=l134 lab=mx}
C {sg13g2_pr/sg13_hv_pmos.sym} 1080 1520 0 0 {name=MX2B model=sg13_hv_pmos w=36u l=0.45u ng=18 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 1100 1550 0 0 {name=l135 lab=mx}
C {lab_pin.sym} 1060 1520 0 0 {name=l136 lab=pad}
C {lab_pin.sym} 1100 1490 0 0 {name=l137 lab=vdd33}
C {lab_pin.sym} 1100 1520 0 0 {name=l138 lab=mx}
C {sg13g2_pr/sg13_hv_pmos.sym} 0 1710 0 0 {name=WPX model=sg13_hv_pmos w=24u l=0.45u ng=12 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 20 1740 0 0 {name=l139 lab=wp}
C {lab_pin.sym} -20 1710 0 0 {name=l140 lab=enx}
C {lab_pin.sym} 20 1680 0 0 {name=l141 lab=mx}
C {lab_pin.sym} 20 1710 0 0 {name=l142 lab=wp}
C {sg13g2_pr/sg13_hv_nmos.sym} 360 1710 0 0 {name=NPD model=sg13_hv_nmos w=12u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 380 1680 0 0 {name=l143 lab=nmid}
C {lab_pin.sym} 340 1710 0 0 {name=l144 lab=nen}
C {lab_pin.sym} 380 1740 0 0 {name=l145 lab=vss}
C {lab_pin.sym} 380 1710 0 0 {name=l146 lab=vss}
C {sg13g2_pr/sg13_hv_pmos.sym} 720 1710 0 0 {name=CBP model=sg13_hv_pmos w=96u l=0.45u ng=48 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 740 1680 0 0 {name=l147 lab=vdd33}
C {lab_pin.sym} 700 1710 0 0 {name=l148 lab=nen}
C {lab_pin.sym} 740 1740 0 0 {name=l149 lab=enc}
C {lab_pin.sym} 740 1710 0 0 {name=l150 lab=vdd33}
C {sg13g2_pr/sg13_hv_nmos.sym} 1080 1710 0 0 {name=CBN model=sg13_hv_nmos w=48u l=0.45u ng=24 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 1100 1680 0 0 {name=l151 lab=enc}
C {lab_pin.sym} 1060 1710 0 0 {name=l152 lab=nen}
C {lab_pin.sym} 1100 1740 0 0 {name=l153 lab=vss}
C {lab_pin.sym} 1100 1710 0 0 {name=l154 lab=vss}
