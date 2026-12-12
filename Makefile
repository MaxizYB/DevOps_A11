SHELL := /bin/bash
PYTHON ?= python3
export PYTHONPATH := $(CURDIR)/src:$(CURDIR)
export PYTHONDONTWRITEBYTECODE := 1
export A11_ROOT := $(CURDIR)
export A11_ROOT_DIR := $(CURDIR)
A11_IMAGE ?= a11-platform:dev
export A11_IMAGE
COMPOSE_PROJECT_NAME ?= a11-platform
export COMPOSE_PROJECT_NAME
COMPOSE = docker compose $(if $(wildcard .env),--env-file $(CURDIR)/.env,) --project-directory $(CURDIR)/deploy -f deploy/compose.yaml

.PHONY: all doctor build test test-unit test-contract test-integration test-e2e bench ci prepare up down status logs release
all: ci

doctor:
	$(PYTHON) scripts/doctor.py --out work/doctor-$$(date -u +%Y%m%dT%H%M%SZ)/env.json

build:
	@mkdir -p work
	@set -euo pipefail; dirty=true; revision=unknown; \
	 if [[ -e .git ]]; then \
	   revision="$$(git rev-parse HEAD)"; changes="$$(git status --porcelain -- src deploy requirements-dev.lock)"; \
	   if [[ -z "$$changes" ]]; then dirty=false; fi; \
	 elif [[ -f SOURCE_COMMIT ]]; then revision="$$(cat SOURCE_COMMIT)"; fi; \
	 docker build --progress=plain -f deploy/images/toolchain.Dockerfile \
	 $(BUILD_ARGS) --build-arg SOURCE_COMMIT="$$revision" --build-arg SOURCE_DIRTY="$$dirty" \
	 -t "$(A11_IMAGE)" . 2>&1 | tee work/build.log

test:
	$(PYTHON) -m pytest

test-unit:
	$(PYTHON) -m pytest tests/unit

test-contract:
	$(PYTHON) -m pytest tests/contract

test-integration:
	$(PYTHON) -m pytest tests/integration tests/resilience

test-e2e:
	$(PYTHON) -m tests.e2e.acceptance

bench:
	$(PYTHON) -m tests.benchmarks.run

ci:
	$(PYTHON) scripts/ci.py

prepare:
	$(PYTHON) -m a11_devops.dev.prepare --container-paths --dataset-name platform-demo

up:
	@mkdir -p data work
	@$(PYTHON) scripts/check_monitoring_config.py
	$(COMPOSE) --profile monitoring up -d --wait --wait-timeout 120

down:
	$(COMPOSE) --profile monitoring down

status:
	$(COMPOSE) --profile monitoring ps

logs:
	$(COMPOSE) --profile monitoring logs --timestamps --no-color

release:
	$(PYTHON) scripts/release_manifest.py $(RELEASE_ARGS)
