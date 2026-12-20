# Reproducible Yosys mapping check for the SG13G2 48 MHz UTMI digital partition.
# Replay from the repository root: make -C flow/synth check
#
# Targets:
#   check      map rtl/ onto sg13g2_stdcell at 48 MHz and write the summary
#   summarize  run only the summary checker on the outputs of the last check
#   selftest   the negative controls of flow/README.md
#   clean      remove the outputs under flow/build/synth

.DEFAULT_GOAL := check

YOSYS    ?= yosys
PYTHON   ?= python3
REPO     := $(abspath ../..)
TOP      := sg13g2_usb_utmi_phy
RTL_ROOT ?= $(REPO)/rtl
# The same two source globs as verification/Makefile, which keeps its bench in
# a variable of its own; nothing under rtl/ is a bench, so there is nothing to
# exclude here. Sorted so the rendered script does not depend on the filesystem.
RTL      := $(sort $(wildcard $(RTL_ROOT)/common/usb_*.v) $(wildcard $(RTL_ROOT)/sg13g2_*.v))
PDK      ?= ihp-sg13g2
DECK     := libs.ref/sg13g2_stdcell/lib/sg13g2_stdcell_typ_1p20V_25C.lib
ifdef PDK_ROOT
LIBERTY  ?= $(PDK_ROOT)/$(PDK)/$(DECK)
else
LIBERTY  ?= $(firstword $(wildcard /usr/share/pdk/$(PDK)/$(DECK) /usr/local/share/pdk/$(PDK)/$(DECK) $(HOME)/share/pdk/$(PDK)/$(DECK)))
endif
LIBRARY  := sg13g2_stdcell
# 48 MHz is a 20.833 ns period. Yosys' abc -D takes picoseconds.
DELAY_PS ?= 20833
BUILD    ?= $(REPO)/flow/build/synth

STAT     ?= $(BUILD)/stat.json
NETLIST  ?= $(BUILD)/netlist.v
SUMMARY  ?= $(BUILD)/summary.json

CHECK_ARGS = --top $(TOP) --liberty $(LIBERTY) --library $(LIBRARY) \
             --delay-ps $(DELAY_PS) --stat $(STAT) --netlist $(NETLIST) \
             --out $(SUMMARY) $(RTL)

.PHONY: check summarize selftest clean

check:
	@test -f "$(LIBERTY)" || { \
	  echo "flow/synth: no Liberty file at $(LIBERTY)" >&2; \
	  echo "flow/synth: point PDK_ROOT at an IHP-Open-PDK install, or LIBERTY at the deck" >&2; \
	  exit 2; }
	@mkdir -p $(BUILD)
	@rm -f $(STAT) $(NETLIST) $(SUMMARY)
	sed -e 's|@RTL@|$(RTL)|g' -e 's|@LIBERTY@|$(LIBERTY)|g' -e 's|@TOP@|$(TOP)|g' \
	    -e 's|@DELAY_PS@|$(DELAY_PS)|g' -e 's|@OUT@|$(BUILD)|g' \
	    synth.ys > $(BUILD)/synth.ys
	$(YOSYS) -q -l $(BUILD)/yosys.log -s $(BUILD)/synth.ys
	$(PYTHON) check_synth.py $(CHECK_ARGS)

summarize:
	$(PYTHON) check_synth.py $(CHECK_ARGS)

selftest: check
	$(PYTHON) selftest.py --make "$(MAKE)" --rtl-root "$(RTL_ROOT)" --top $(TOP) --build "$(BUILD)"

clean:
	rm -f $(BUILD)/synth.ys $(BUILD)/yosys.log $(BUILD)/stat.json $(BUILD)/netlist.v $(BUILD)/summary.json
	rm -rf $(BUILD)/selftest
