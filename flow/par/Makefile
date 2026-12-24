# Place and route the SG13G2 48 MHz UTMI digital partition with a real power
# grid, then time it at the three signoff corners, compare it and check its
# supplies. Replay from the repository root:
#
#   make -C flow/par record         route, STA (signoff, half-cycle bound, sensitivity),
#                                   LVS and ERC from the committed netlist
#   make -C flow/par check          read the reports under flow/par/reports against
#                                   the gates recorded in flow/README.md
#   make -C flow/par selftest       the negative controls of flow/README.md
#   make -C flow/par netlist-check  re-synthesize rtl/ and compare with the committed netlist
#
# Every target first checks the klt install against layout/toolchain.json.
# KLT names the klt command; it may be several words, for example a pinned
# `uvx --from git+https://github.com/2AMLogic/klayout-tools@<sha> klt`.
# DECK names the curated extraction deck and PDK_ROOT the PDK install root.

KLT   ?= klt
DECK  ?= sg13g2
# The first of the three install roots flow/synth/Makefile probes that holds
# the ihp-sg13g2 variant, taken as the root klt resolves under.
PDK_ROOT ?= $(patsubst %/ihp-sg13g2,%,$(firstword $(wildcard /usr/share/pdk/ihp-sg13g2 /usr/local/share/pdk/ihp-sg13g2 $(HOME)/share/pdk/ihp-sg13g2)))
ifeq ($(PDK_ROOT),)
unexport PDK_ROOT
else
export PDK_ROOT
endif

TOP      := sg13g2_usb_utmi_phy
NETLIST  := netlist/$(TOP).v
BUILD    ?= $(abspath ../build/par)
ROUTE    := route
REPORTS  := reports
GDS      := $(ROUTE)/$(TOP).gds
GATE     := $(ROUTE)/$(TOP).gate.spice
PIN      := python3 $(abspath ../../layout/toolchain_pin.py)

PAR      := $(REPORTS)/par.json
STA      := $(REPORTS)/sta.json
STA_HALF := $(REPORTS)/sta-halfcycle.json
STA_UNC  := $(REPORTS)/sta-unc025.json
EXTRACT  := $(REPORTS)/extract.json
LVS      := $(REPORTS)/lvs.json
ERC      := $(REPORTS)/erc.json

.DEFAULT_GOAL := record
.DELETE_ON_ERROR:

.PHONY: record check selftest toolchain netlist-check route sta sta-halfcycle sta-uncertainty extract lvs erc clean-route clean

record: $(PAR) $(STA) $(STA_HALF) $(STA_UNC) $(EXTRACT) $(LVS) $(ERC)
route: $(PAR)
sta: $(STA)
sta-halfcycle: $(STA_HALF)
sta-uncertainty: $(STA_UNC)
extract: $(EXTRACT)
lvs: $(LVS)
erc: $(ERC)

toolchain:
	@$(PIN)

# P&R refuses a populated outputs.dir, so a re-run replaces the whole
# directory: the record is regenerated from the committed netlist and request.
$(PAR): request-par.json $(NETLIST) | toolchain
	rm -rf $(ROUTE)
	@mkdir -p $(ROUTE) $(REPORTS)
	$(KLT) place-and-route request-par.json --format json > $@

$(STA): request-sta.json $(PAR) | toolchain
	$(KLT) sta --format json request-sta.json > $@

$(STA_HALF): request-sta-halfcycle.json $(PAR) | toolchain
	$(KLT) sta --format json request-sta-halfcycle.json > $@

# Sensitivity run: the signoff analysis at a 0.25 ns setup uncertainty.
$(STA_UNC): request-sta-unc025.json $(PAR) | toolchain
	$(KLT) sta --format json request-sta-unc025.json > $@

$(EXTRACT): $(PAR) | toolchain
	$(KLT) extract $(GDS) --deck $(DECK) --abstract-cells 'sg13g2_*' --def-net-names \
	    -o $(GATE) --format json > $@

$(LVS): request-lvs.json $(EXTRACT) | toolchain
	$(KLT) lvs request-lvs.json --format json > $@

# --findings-only skips the antenna half, which place-and-route already
# reports, so the exit code is 4 (nothing graded) on a clean block and 3 on a
# connectivity finding. Both keep the report; `check` reads it.
$(ERC): erc-spec.json $(PAR) | toolchain
	-@$(KLT) erc $(GDS) erc-spec.json --top $(TOP) --findings-only --compact \
	    -o $@ --format json > /dev/null; rc=$$?; \
	if [ $$rc -ne 0 ] && [ $$rc -ne 3 ] && [ $$rc -ne 4 ]; then rm -f $@; exit $$rc; fi

check:
	python3 check_record.py --summary $(REPORTS)/summary.json

# `make check` judges reports the controls produced with the same gate
# functions, so a control passes only when its own gate fails.
selftest: toolchain
	python3 selftest.py --klt "$(KLT)" --pdk-root "$(PDK_ROOT)" --build "$(BUILD)"

netlist-check:
	$(MAKE) -C ../synth check
	cmp ../build/synth/netlist.v $(NETLIST)
	@sha256sum $(NETLIST)

clean-route:
	rm -rf $(ROUTE)

clean: clean-route
	rm -rf $(REPORTS)
