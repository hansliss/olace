# Use a release distribution: the gbdk-2020 source clone is not an SDK install.
GBDK_HOME ?= $(abspath ../toolchains/gbdk-4.6.0)
LCC := $(GBDK_HOME)/bin/lcc
PYTHON ?= .venv/bin/python
BUILD := build
CFLAGS := -msm83:gb -debug -Wm-yS -Wm-ynOMEGALACE -Wf--Werror

.PHONY: all color dmg test setup clean
all: $(BUILD)/lace.gb
color: $(BUILD)/lace-color.gbc
dmg: $(BUILD)/lace-dmg.gb

$(BUILD):
	mkdir -p $@

$(BUILD)/lace.gb: lace.c makefile | $(BUILD)
	$(LCC) $(CFLAGS) -Wm-yc -o $@ $<

$(BUILD)/lace-color.gbc: lace.c makefile | $(BUILD)
	$(LCC) $(CFLAGS) -Wm-yC -o $@ $<

$(BUILD)/lace-dmg.gb: lace.c makefile | $(BUILD)
	$(LCC) $(CFLAGS) -DOLACE_DMG_ONLY -o $@ $<

setup:
	python3 tools/setup.py

test: all color dmg
	$(PYTHON) tests/smoke.py

clean:
	rm -rf $(BUILD)
