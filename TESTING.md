# Verification
Use isolated synthetic profiles only. Exercise encrypted migrations, lock, restart, wrong credentials, backup integrity and recovery, host/origin checks, empty and responsive layouts. Unit-test dates and exact money independently of HTTP. Use Pytest, Vitest and Playwright.

## Financial release checklist
1. Own transfer of ₹1,00,000 has no income or expense.
2. ₹50,000 purchase and card payment count once.
3. Same file twice is idempotent.
4. Overlapping statements preserve one instance per transaction.
5. Legitimate identical transactions survive.
6. ₹5,000 less ₹2,000 refund nets ₹3,000.
7. Gross ₹1,00,000 plus net ₹85,000 is not ₹1,85,000.
8. Salary across slips, certificates and AIS counts once.
9. Interest across bank and AIS counts once.
10. TDS mismatches raise review.
11. Missing statement month is detected.
12. Unsupported income blocks complete tax status.
13. Password PDFs leave no secrets.
14. March/April boundary respects recognition date.
15. Corrections preserve history.
16. Each rule package matches official examples.
17. Test thresholds, rebate, relief, rounding and limits.
18. Restore reproduces records.
19. Empty database works.
20. Restart preserves imports.

These are acceptance scenarios, not claims that later phases pass.

## Commands
- make doctor: runtime and SQLCipher version.
- make lint typecheck: Ruff, ESLint, strict mypy and TypeScript.
- make test: Pytest with an in-memory Keychain substitute, temporary encrypted files and Vitest.
- make test-keychain: run all backend tests including a temporary macOS Keychain item, removed in a finally block.
- make build: Next.js static production export.
- scripts/node.sh npx playwright install chromium: browser install on a fresh machine.
- make e2e: after building, start temporary loopback processes on ports 3101–3106. Playwright checks empty onboarding, validation, responsive layouts, editing, password rotation, lock, unlock, auto-lock and connection errors. No production profile or Keychain is used by the browser tests.

## Ledger regression
- `make test-ledger test-imports test-dashboard test-backup` runs focused subsets of [the finance tests](backend/tests/test_finance.py). Some tests exercise more than one area. Includes a failed migration and retry, immutable encrypted snapshot, reversals, card repayment, transfers, split allocations, monthly and period filters, duplicate and malformed files, generated XLSX, corrections, restart and restore.
- [Finance browser test](frontend/tests/finance.spec.ts) uses synthetic bank/card data, invalid then corrected splits and statement balances, search and source history, narrow layouts, privacy, encrypted download, restore to an empty second profile, reversal and history inspection. Requests are monitored for non-local destinations. Production data and browser credentials are not test fixtures.
- Build before running browser tests. Never replace static assets beneath a running server: restart after a rebuild so the script hash policy matches. The test server alone can point to a separate static export via `FINORA_TEST_BUILD`.

## Phase 3 documents
Install local Tesseract including English data (see [setup](README.md)). Use a Mac with sandbox-exec, the project Python environment and the system Arial font used for the generated OCR test. No test depends on customer documents.
- `make test-vault`: generated file versions, content validation, locked access, rename, confirmed deletion/restoration, backup round trip and upgrade of a 0002 batch.
- `make test-parsers`: synthetic encrypted PDF, wrong password, absence of password in stored records, scanned PDF through actual Tesseract, generic bank/card tables, value dates, sign and activity checks, malformed files and account mismatch.
- `make test-import-integrity`: overlap and missing periods, multi-source undo, reprocessing, stale confirmation, ambiguous identical movements, manual evidence and explicit subsets.
- `make build` then `make e2e`: [documents scenario](frontend/tests/documents.spec.ts) prints a synthetic statement in Chromium, uploads, previews, zooms, downloads, renames, posts, inspects coverage, overlaps a CSV, follows the linked event, undoes, reprocesses, versions, deletes and restores. Includes 320/375 px and desktop checks. The earlier scenarios remain regression gates.

## Phase 4 accounting
- `make test-reconciliation`: [review and matching scenarios](backend/tests/test_reconciliation.py) cover merchant and reference rules, conflicts, edits, preview invalidation, learning, recurring approvals, flags, bulk rollback, ambiguous candidates, manual search, stale and reused legs, reasoned unlink, linked import withdrawal and locked access.
- `make test-financial-invariants`: [accounting invariants](backend/tests/test_invariants.py) plus the ledger and document suites. Verify the first six checklist items, cross-year transfers, partial and multi-purchase card settlement, repeated returns with split capacity, EMI conversion, principal and fees, investment flows, filtered totals, 0003 upgrade, restart and encrypted restore.
- [Accounting browser workflow](frontend/tests/accounting.spec.ts) uses a disposable profile on port 3105. Checks empty state, rule creation and edits, import preview, recurring approval, evidence drill, matching and unlinking, loan charge errors, net expenditure, flags, mixed-direction bulk rejection, privacy, lock and narrow views. All scenarios run with `make e2e`.

## Local hostname and login service
[Startup tests](backend/tests/test_start.py) verify the named origin with a disposable profile, cookie isolation, invalid hostname and port rejection, mixed-origin denial and CSRF. Accounting and employment workflows use the named host on ports 3105 and 3106; earlier scenarios cover the numeric address. [Service tests](backend/tests/test_service.py) use temporary directories for job generation, uninstall, successful update, build failure and startup rollback. They never load a system job. For a manual lifecycle check on an unconfigured Mac, use `make background`, `make status`, `make stop`, `make restart` and `make update`; verify the listener remains loopback-only, reload the page and confirm health without entering financial data.

## Phase 5 employment
- `make test-salary`: [salary tests](backend/tests/test_salary.py) cover synthetic employer dates, stale revisions, repeated months, invalid money, monthly versus YTD, missing slips, employer PF, conflicting labels, password PDFs, OCR, reordered XLSX columns, immutable corrections, 0004 upgrade and snapshot, cross-year cash and income, locked routes and encrypted restore with an active settlement. Verify one linked gross amount, net bank movement and no duplicate expense. Validate journal balance and exact restoration after unlink.
- `make test-certificates`: [certificate tests](backend/tests/test_certificates.py) exercise generated PDFs, separate and combined parts, period guards, quarterly and non-salary reporting, identity conflicts, proofs and prior-employer offsets. Compare source IDs and differences, not just totals. The government figures in these tests are confirmed evidence, not a parser for AIS.
- `make build e2e`: [employment scenario](frontend/tests/employment.spec.ts) adds a job, imports labelled CSV, corrects invalid totals, drills through bank and pay history, checks discrepancy sides, print rendering and PDF generation, verifies dashboard gross income, undoes the match, corrects and withdraws evidence, compares earlier pay, switches reporting years and tests privacy and lock. Browser servers use independent temporary directories.
