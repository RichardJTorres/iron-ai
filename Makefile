SHELL := /bin/bash
VENV  := .venv
PY    := $(VENV)/bin/python
PIP   := $(VENV)/bin/pip

.PHONY: help
help:
	@echo ""
	@echo "  Iron AI"
	@echo ""
	@echo "  make install   Install Python and Node dependencies"
	@echo "  make dev       Run API + frontend together  (Ctrl+C stops both)"
	@echo "  make api       Run the FastAPI server only  (localhost:8000)"
	@echo "  make web       Run the Vite frontend only   (localhost:5173)"
	@echo "  make test      Run the Python + frontend test suites"
	@echo ""

.PHONY: install
install: $(VENV)/bin/activate web/node_modules

$(VENV)/bin/activate:
	python3 -m venv $(VENV)
	$(PIP) install --quiet --upgrade pip
	$(PIP) install -e ".[dev]"
	$(VENV)/bin/pre-commit install

$(VENV)/bin/iron-ai-web: pyproject.toml $(VENV)/bin/activate
	$(PIP) install -e .

web/node_modules: web/package.json
	cd web && npm install --silent

.PHONY: dev
dev: _check_env $(VENV)/bin/iron-ai-web web/node_modules
	@echo "Starting API on :8000 and frontend on :5173 — press Ctrl+C to stop both"
	@trap 'kill 0' INT; \
	 $(VENV)/bin/iron-ai-web & \
	 (cd web && npm run dev) & \
	 wait

.PHONY: api
api: _check_env $(VENV)/bin/iron-ai-web
	$(VENV)/bin/iron-ai-web

.PHONY: web
web: web/node_modules
	cd web && npm run dev

.PHONY: test
test: $(VENV)/bin/activate web/node_modules
	$(PY) -m pytest tests/ -v
	cd web && npm test

.PHONY: _check_env
_check_env:
	@if [ ! -f .env ]; then \
	  echo ""; \
	  echo "  No .env file found."; \
	  echo "  Run: cp .env.example .env  then fill in your HEVY and LLM credentials."; \
	  echo ""; \
	  exit 1; \
	fi
