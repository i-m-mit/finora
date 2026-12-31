SHELL := /bin/bash
NODE := scripts/node.sh
PY := .venv/bin/python
.PHONY: setup doctor start build lint typecheck test test-security test-foundation test-keychain e2e format backup restore
setup:
	cd backend && uv sync --locked
	$(NODE) npm ci --no-audit --no-fund
	$(MAKE) build
doctor:
	@PATH="/opt/homebrew/bin:/usr/local/bin:$PATH" tesseract --version | head -1
	$(NODE) node --version
	cd backend && $(PY) -c 'import sys; from sqlcipher3 import dbapi2; from app.storage import system_store; print(sys.version, system_store().__class__.__name__, dbapi2.connect(":memory:").execute("pragma cipher_version").fetchone()[0])'
build:
	$(NODE) npm run build
start:
	@test -f frontend/out/index.html || $(MAKE) build
	cd backend && $(PY) -m app.main
lint:
	cd backend && .venv/bin/ruff check app tests migrations && .venv/bin/ruff format --check app tests migrations
	$(NODE) npm run lint
format:
	cd backend && .venv/bin/ruff format app tests migrations
	$(NODE) npx prettier --write src tests next.config.ts playwright.config.ts *.mjs
typecheck:
	cd backend && .venv/bin/mypy app
	$(NODE) npm run typecheck
test: test-foundation
	$(NODE) npm test
test-foundation test-security:
	cd backend && $(PY) -m pytest -q
test-keychain:
	cd backend && FINORA_TEST_KEYCHAIN=1 $(PY) -m pytest -q
e2e:
	$(NODE) npm run e2e
backup restore:
	@case "$$FILE" in /*) ;; *) echo 'Use FILE=/absolute/path/to/backup.finora'; exit 1 ;; esac
	cd backend && $(PY) -m app.recovery $@ "$$FILE"

.PHONY: test-ledger test-imports test-dashboard test-backup
test-ledger test-imports test-dashboard test-backup:
	cd backend && $(PY) -m pytest -q tests/test_finance.py -k $(@:test-%=%)

.PHONY: test-vault test-parsers test-import-integrity
test-vault test-parsers test-import-integrity:
	cd backend && $(PY) -m pytest -q tests/test_documents.py -k $(subst -,_,$(@:test-%=%))

.PHONY: test-reconciliation test-financial-invariants
test-reconciliation:
	cd backend && $(PY) -m pytest -q tests/test_reconciliation.py
test-financial-invariants:
	cd backend && $(PY) -m pytest -q tests/test_invariants.py tests/test_finance.py tests/test_documents.py

.PHONY: background update status stop restart uninstall open
background update status stop restart uninstall:
	cd backend && $(PY) -m app.service $@

open:
	/usr/bin/open http://finora.localhost:3100/

.PHONY: test-salary test-certificates
test-salary test-certificates:
	cd backend && $(PY) -m pytest -q tests/test_$(@:test-%=%).py
