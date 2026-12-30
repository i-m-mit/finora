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

## Phase 1 commands
- make doctor: runtime and SQLCipher version.
- make lint typecheck: Ruff, ESLint, strict mypy and TypeScript.
- make test: Pytest with an in-memory Keychain substitute, temporary encrypted files and Vitest.
- make test-keychain: run all backend tests including a temporary macOS Keychain item, removed in a finally block.
- make build: Next.js static production export.
- scripts/node.sh npx playwright install chromium: browser install on a fresh machine.
- make e2e: after building, start a separate temporary process at 127.0.0.1:3101. Playwright checks empty onboarding, validation, responsive layouts, editing, password rotation, lock, unlock, auto-lock and connection errors. No production profile or Keychain is used by the browser tests.
