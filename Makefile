TOP_DIR := .
SRC_DIR := $(TOP_DIR)/src
NOTEBOOKS_DIR := $(TOP_DIR)/notebooks
SAMPLES_DIR := $(TOP_DIR)/samples
REQUIREMENTS_FILE := $(TOP_DIR)/requirements.txt

ifeq ($(OS),Windows_NT)
    PYTHON := python
else
    PYTHON := python3
endif

# Tool commands
VENV_DIR := .venv
VENV_ACTIVATE := . $(VENV_DIR)/bin/activate
PIP := $(PYTHON) -m pip
PYTEST := $(PYTHON) -m pytest -v -s
RUFF_CHECK := $(PYTHON) -m ruff check --fix --ignore E501
RUFF_FORMAT := $(PYTHON) -m ruff format
FIND := $(shell which find)
RM := rm -rf

# Default sample file
SAMPLE_INPUT := $(SAMPLES_DIR)/test_data_invalid.xlsx
SAMPLE_OUTPUT := $(SAMPLES_DIR)/output_clean.xlsx

.PHONY: all help install venv clean distclean format check run test

all: install

help:
	$(info )
	$(info Excel Autopilot - AI-powered autonomous data quality detection and cleaning)
	$(info )
	$(info Usage: make [target])
	$(info )
	$(info Targets:)
	$(info   help         - show this help message)
	$(info   install      - create venv and install dependencies)
	$(info   venv         - create virtual environment only)
	$(info   format       - format code with ruff)
	$(info   check        - lint code with ruff)
	$(info   run          - run CLI with sample file)
	$(info   run-notebook - run Databricks notebook)
	$(info   test         - run tests (when available))
	$(info   clean        - remove Python cache files)
	$(info   distclean    - remove venv and all artifacts)
	$(info )
	$(info Environment Variables:)
	$(info   INPUT        - input Excel file (default: $(SAMPLE_INPUT)))
	$(info   OUTPUT       - output Excel file (default: $(SAMPLE_OUTPUT)))
	$(info )
	$(info Examples:)
	$(info   make install)
	$(info   make run)
	$(info   make run INPUT=data.xlsx OUTPUT=clean.xlsx)
	$(info   make format check)
	$(info )
	@true

venv:
	@echo "Creating virtual environment..."
	@$(PYTHON) -m venv $(VENV_DIR)
	@echo "✓ Virtual environment created at $(VENV_DIR)"
	@echo "  Activate with: source $(VENV_DIR)/bin/activate"

install: venv
	@echo "Installing dependencies..."
	@$(VENV_ACTIVATE) && $(PIP) install --upgrade pip
	@$(VENV_ACTIVATE) && $(PIP) install -r $(REQUIREMENTS_FILE)
	@echo "✓ Dependencies installed"
	@echo "  Run 'source $(VENV_DIR)/bin/activate' to activate the environment"

format:
	@echo "Formatting code with ruff..."
	@$(VENV_ACTIVATE) && $(RUFF_FORMAT) $(SRC_DIR) 
	@echo "✓ Code formatted"

check: 
	@echo "Linting code with ruff..."
	@$(VENV_ACTIVATE) && $(RUFF_CHECK) $(SRC_DIR) $(NOTEBOOKS_DIR)
	@echo "✓ Lint check passed"

run:
	@echo "Running Excel Autopilot..."
	@$(VENV_ACTIVATE) && cd $(SRC_DIR) && $(PYTHON) main.py $(or $(INPUT),$(SAMPLE_INPUT)) -o $(or $(OUTPUT),$(SAMPLE_OUTPUT)) -v

run-notebook:
	@echo "Running Databricks notebook..."
	@echo "Note: This should be run from within Databricks"
	@$(VENV_ACTIVATE) && cd $(NOTEBOOKS_DIR) && $(PYTHON) excel_processor.py

test:
	@echo "Running tests..."
	@$(VENV_ACTIVATE) && $(PYTEST) $(TEST_DIR)
	@echo "✓ Tests passed"

clean:
	@echo "Cleaning Python cache files..."
	@$(FIND) $(SRC_DIR) $(NOTEBOOKS_DIR) -name \*.pyc -exec rm -f {} \; 2>/dev/null || true
	@$(FIND) $(SRC_DIR) $(NOTEBOOKS_DIR) -name \*.pyo -exec rm -f {} \; 2>/dev/null || true
	@$(FIND) $(SRC_DIR) $(NOTEBOOKS_DIR) \( -name __pycache__ -a -type d \) -prune -exec rm -rf {} \; 2>/dev/null || true
	@$(RM) $(SRC_DIR)/.ruff_cache 2>/dev/null || true
	@echo "✓ Cache files removed"

distclean: clean
	@echo "Removing virtual environment and artifacts..."
	@$(RM) $(VENV_DIR)
	@$(RM) $(SAMPLES_DIR)/*_backup_*.xlsx
	@$(RM) $(SAMPLES_DIR)/output_*.xlsx
	@$(RM) $(TOP_DIR)/.mypy_cache
	@$(RM) $(TOP_DIR)/.pytest_cache
	@$(RM) $(SRC_DIR)/working
	@echo "✓ All artifacts removed"

# Convenient aliases
lint: check
dev: install format check
