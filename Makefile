# infraviz — SPEC §11 Phase 0 targets. Run `make help`.
PY        ?= .venv/bin/python
export PYTHONPATH := $(CURDIR)/cli/src
VIEWER    := viewer

.PHONY: perf-ci package package-smoke run e2e no-real-data help setup schema schema-check policy policy-check test test-cli test-viewer lint build verify-models perf ci

help:
	@grep -E '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | awk -F':.*?## ' '{printf "  %-16s %s\n", $$1, $$2}'

setup: ## create .venv and install CLI + viewer dependencies
	python3 -m venv .venv
	$(PY) -m pip install -q --upgrade pip
	$(PY) -m pip install -q -e 'cli[dev]'
	cd $(VIEWER) && pnpm install

schema: ## regenerate JSON Schema, topology and TS types from Pydantic models
	$(PY) tools/gen_schema.py
	cd $(VIEWER) && node scripts/gen-types.mjs

schema-check: ## fail if generated schema/types differ from committed files
	$(PY) tools/gen_schema.py --check
	cd $(VIEWER) && node scripts/gen-types.mjs --check

policy: ## regenerate the wildcard IAM policy from ALLOWLIST
	$(PY) -m infraviz.main policy > policy/infraviz-readonly-policy.json

policy-check:
	@$(PY) -m infraviz.main policy | diff -u policy/infraviz-readonly-policy.json - \
		|| (echo "policy out of date (run 'make policy')"; exit 1)

test: test-cli test-viewer ## run all default tests (no AWS account needed)

test-cli:
	cd cli && ../$(PY) -m pytest -q

test-viewer:
	cd $(VIEWER) && pnpm test

e2e: ## viewer end-to-end checks in Chromium (Playwright)
	cd $(VIEWER) && pnpm exec playwright test

lint: ## ruff, mypy (strict for schema/normalize/analyze), oxlint, prettier
	$(PY) -m ruff check cli tools
	$(PY) -m ruff format --check cli tools
	cd cli && ../$(PY) -m mypy src/infraviz
	cd $(VIEWER) && pnpm lint && pnpm exec prettier --check src scripts e2e

build: ## type-check and build the viewer
	cd $(VIEWER) && pnpm build

run: ## run the CLI from the source tree, e.g. make run ARGS="validate examples/sample-snapshot.json"
	$(PY) -m infraviz.main $(ARGS)

verify-models: ## check ALLOWLIST and paginators against installed botocore models
	$(PY) tools/verify_models.py

package: ## build the viewer into the CLI package and write wheel + sdist to dist/
	cd $(VIEWER) && pnpm build
	rm -rf cli/src/infraviz/_viewer && cp -R $(VIEWER)/dist cli/src/infraviz/_viewer
	rm -rf dist && $(PY) -m pip wheel --no-deps -q -w dist ./cli

package-smoke: package ## install the wheel with pipx into a throwaway home and run `infraviz serve`
	tools/package_smoke.sh

perf: ## measure S/M/L locally (SPEC §10.5); results go to docs/PERF.md by hand
	mkdir -p $(VIEWER)/perf-fixtures
	$(PY) tools/perf.py --sizes S M L --json $(VIEWER)/perf-fixtures/cli.json
	for s in S M L; do $(PY) tools/gen_synthetic.py --size $$s --seed 1 --mode snapshot --out $(VIEWER)/perf-fixtures/synthetic-$$s.json; done
	cd $(VIEWER) && PERF_SIZES="S M L" PERF_LOG=perf-fixtures/viewer.log pnpm exec playwright test e2e/perf.spec.ts

perf-ci: ## size S only; fails when a measurement exceeds twice its target
	mkdir -p $(VIEWER)/perf-fixtures
	$(PY) tools/perf.py --sizes S --check-x 2
	$(PY) tools/gen_synthetic.py --size S --seed 1 --mode snapshot --out $(VIEWER)/perf-fixtures/synthetic-S.json
	cd $(VIEWER) && PERF_SIZES=S PERF_FACTOR=2 pnpm exec playwright test e2e/perf.spec.ts

no-real-data: ## fail if tracked files contain non-fixture AWS account IDs or access keys
	$(PY) tools/check_no_real_data.py

ci: no-real-data schema-check policy-check verify-models lint test build e2e perf-ci package-smoke ## everything CI runs
