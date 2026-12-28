# Nominal 48 MHz Icarus smoke bench and the cocotb regressions (packet
# loopback, RX clock tolerance) for the SG13G2 digital partition.
# Replay from the repository root:
#   make -C verification smoke    Icarus only
#   make -C verification cocotb   cocotb 2.0.1 + Icarus
#   make -C verification          both
# Each cocotb module runs in its own build directory and fails the make on
# any failed test; its results are build/results-<module>.xml.

IVERILOG ?= iverilog
VVP      ?= vvp

RTL      := $(wildcard ../rtl/common/usb_*.v) $(wildcard ../rtl/sg13g2_*.v)
BUILD    := build

.PHONY: all smoke cocotb
all: smoke cocotb

TB       := tb_sg13g2_usb_utmi_phy_smoke.v
TOP      := tb_sg13g2_usb_utmi_phy_smoke

$(BUILD)/smoke.vvp: $(TB) $(RTL)
	mkdir -p $(BUILD)
	$(IVERILOG) -g2012 -Wall -Wno-timescale -o $@ -s $(TOP) $(TB) $(RTL)

smoke: $(BUILD)/smoke.vvp
	$(VVP) -n $(BUILD)/smoke.vvp

# ---- cocotb regressions -----------------------------------------------------
# `cocotb` re-invokes this Makefile once per module with COCOTB_MODULE set, so
# the smoke target never needs cocotb-config and each module gets its own
# simulator build and results file. It asks for cocotb's unconditional `sim`
# goal: a results file alone would be "up to date" after a bench-only edit.
COCOTB_MODULES := test_usb_utmi_phy test_usb_rx_clock_tolerance test_usb_protocol_limits test_usb_rx_skew

cocotb:
	@command -v cocotb-config >/dev/null 2>&1 || { \
		echo "cocotb-config not on PATH: install cocotb 2.0.1 (python3 -m pip install cocotb==2.0.1), see verification/README.md" >&2; exit 1; }
	@status=0; for m in $(COCOTB_MODULES); do \
		echo "== cocotb $$m"; \
		$(MAKE) --no-print-directory -f $(firstword $(MAKEFILE_LIST)) \
			COCOTB_MODULE=$$m sim || status=1; \
	done; exit $$status

ifneq ($(COCOTB_MODULE),)
COCOTB_TOPLEVEL      := sg13g2_usb_utmi_phy
COCOTB_TEST_MODULES  := $(COCOTB_MODULE)
SIM                  := icarus
TOPLEVEL_LANG        := verilog
VERILOG_SOURCES      := $(RTL)
COMPILE_ARGS         += -Wall -Wno-timescale
SIM_BUILD            := $(BUILD)/cocotb-$(COCOTB_MODULE)
COCOTB_RESULTS_FILE  := $(BUILD)/results-$(COCOTB_MODULE).xml
include $(shell cocotb-config --makefiles)/Makefile.sim
endif

clean::
	rm -rf $(BUILD)
