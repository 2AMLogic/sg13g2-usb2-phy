v {xschem version=3.4.7 file_version=1.3
usb2_fs_lvlshev -- balanced (cross-coupled, ratioed) LV-to-HV shifter
a follows in at VDD33 levels, b is its complement; both phases come from
identical halves so the D+ / D- data skew is mismatch only. An sg13_lv inverter
(XLP, XLN) makes the complement of the input, two sg13_hv NMOS pull the two
output nodes down and two cross-coupled sg13_hv PMOS latch them.
}
G {}
K {}
V {}
S {}
E {}
C {ipin.sym} -600 0 0 0 {name=p1 lab=in}
C {opin.sym} -600 190 0 0 {name=p2 lab=a}
C {opin.sym} -600 380 0 0 {name=p3 lab=b}
C {iopin.sym} -600 570 0 0 {name=p4 lab=vdd33}
C {iopin.sym} -600 760 0 0 {name=p5 lab=vdd}
C {iopin.sym} -600 950 0 0 {name=p6 lab=vss}
C {title-3.sym} -600 -300 0 0 {name=t1 author="" rev=1.0 lock=false}
C {sg13g2_pr/sg13_lv_pmos.sym} 0 0 0 0 {name=LP model=sg13_lv_pmos w=1.0u l=0.13u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 20 30 0 0 {name=l1 lab=inb}
C {lab_pin.sym} -20 0 0 0 {name=l2 lab=in}
C {lab_pin.sym} 20 -30 0 0 {name=l3 lab=vdd}
C {lab_pin.sym} 20 0 0 0 {name=l4 lab=vdd}
C {sg13g2_pr/sg13_lv_nmos.sym} 360 0 0 0 {name=LN model=sg13_lv_nmos w=0.5u l=0.13u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 380 -30 0 0 {name=l5 lab=inb}
C {lab_pin.sym} 340 0 0 0 {name=l6 lab=in}
C {lab_pin.sym} 380 30 0 0 {name=l7 lab=vss}
C {lab_pin.sym} 380 0 0 0 {name=l8 lab=vss}
C {sg13g2_pr/sg13_hv_nmos.sym} 720 0 0 0 {name=HN1 model=sg13_hv_nmos w=12u l=0.45u ng=6 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 740 -30 0 0 {name=l9 lab=b}
C {lab_pin.sym} 700 0 0 0 {name=l10 lab=in}
C {lab_pin.sym} 740 30 0 0 {name=l11 lab=vss}
C {lab_pin.sym} 740 0 0 0 {name=l12 lab=vss}
C {sg13g2_pr/sg13_hv_nmos.sym} 0 190 0 0 {name=HN2 model=sg13_hv_nmos w=12u l=0.45u ng=6 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 20 160 0 0 {name=l13 lab=a}
C {lab_pin.sym} -20 190 0 0 {name=l14 lab=inb}
C {lab_pin.sym} 20 220 0 0 {name=l15 lab=vss}
C {lab_pin.sym} 20 190 0 0 {name=l16 lab=vss}
C {sg13g2_pr/sg13_hv_pmos.sym} 360 190 0 0 {name=HP1 model=sg13_hv_pmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 380 220 0 0 {name=l17 lab=a}
C {lab_pin.sym} 340 190 0 0 {name=l18 lab=b}
C {lab_pin.sym} 380 160 0 0 {name=l19 lab=vdd33}
C {lab_pin.sym} 380 190 0 0 {name=l20 lab=vdd33}
C {sg13g2_pr/sg13_hv_pmos.sym} 720 190 0 0 {name=HP2 model=sg13_hv_pmos w=2u l=0.45u ng=1 m=1 spiceprefix=X mm_ok=\{mm_en\} format="@spiceprefix@name @pinlist @model w=@w l=@l ng=@ng m=@m mm_ok=@mm_ok"}
C {lab_pin.sym} 740 220 0 0 {name=l21 lab=b}
C {lab_pin.sym} 700 190 0 0 {name=l22 lab=a}
C {lab_pin.sym} 740 160 0 0 {name=l23 lab=vdd33}
C {lab_pin.sym} 740 190 0 0 {name=l24 lab=vdd33}
