#
# This Makefile automates running tests for the project.
#
PROJECT_BASE ?= $(CURDIR)/..
export VENV=$(PROJECT_BASE)/../.venv

PYTHON=python3
export PYTHON_PATH=$(VENV)/bin/$(PYTHON)


TEST_GROUPS=fit_fields fit_field_enum fit_dependant_field measurements conversions data_message utc_offset

#
# Over all targets
#
all: $(TEST_GROUPS)

clean:
	rm -f *.pyc
	rm -f *.log
	rm -f *.txt
	rm -rf __pycache__

#
# Targets for testing smaller slices of functionality.
#
$(TEST_GROUPS):
	$(PYTHON_PATH) test_$@.py
