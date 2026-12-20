# Nominal 48 MHz Icarus smoke bench for the SG13G2 digital partition.
# Replay from the repository root: make -C verification smoke

IVERILOG ?= iverilog
VVP      ?= vvp

RTL      := $(wildcard ../rtl/common/usb_*.v) $(wildcard ../rtl/sg13g2_*.v)
TB       := tb_sg13g2_usb_utmi_phy_smoke.v
TOP      := tb_sg13g2_usb_utmi_phy_smoke
BUILD    := build

$(BUILD)/smoke.vvp: $(TB) $(RTL)
	mkdir -p $(BUILD)
	$(IVERILOG) -g2012 -Wall -Wno-timescale -o $@ -s $(TOP) $(TB) $(RTL)

.PHONY: smoke
smoke: $(BUILD)/smoke.vvp
	$(VVP) -n $(BUILD)/smoke.vvp

.PHONY: clean
clean:
	rm -rf $(BUILD)
