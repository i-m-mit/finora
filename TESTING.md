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
- make e2e: after building, start temporary loopback processes on ports 3101–3103. Playwright checks empty onboarding, validation, responsive layouts, editing, password rotation, lock, unlock, auto-lock and connection errors. No production profile or Keychain is used by the browser tests.

## Ledger regression
- `make test-ledger test-imports test-dashboard test-backup` runs focused subsets of [the finance tests](backend/tests/test_finance.py). Some tests exercise more than one area. Includes a failed migration and retry, immutable encrypted snapshot, reversals, card repayment, transfers, split allocations, monthly and period filters, duplicate and malformed files, generated XLSX, corrections, restart and restore.
- [Finance browser test](frontend/tests/finance.spec.ts) uses synthetic bank/card data, invalid then corrected splits and statement balances, search and source history, narrow layouts, privacy, encrypted download, restore to an empty second profile, reversal and history inspection. Requests are monitored for non-local destinations. Production data and browser credentials are not test fixtures.
- Build before running browser tests. Never replace static assets beneath a running server: restart after a rebuild so the script hash policy matches. The test server alone can point to a separate static export via `FINORA_TEST_BUILD`.
