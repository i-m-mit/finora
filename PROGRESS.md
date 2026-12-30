# Progress · 30 December 2026
**Phase 1 — secure foundation verified.** Phase 2 has not started. The application is available at [127.0.0.1:3100](http://127.0.0.1:3100/). Run `make start` from the root when stopped. See the [README](README.md) for setup and recovery.

## Completed and verified
- Preserved the existing Git checkout. Created all twelve planning and operating documents before application implementation.
- Installed Node 24.24.0 via NVM and uv-managed Python 3.13.15; locked dependencies. Tested npm ci, uv sync --locked and a production static build. SQLCipher 4.22.0 works through the native Apple Silicon wheel.
- Encrypted Alembic revision 0001 executed against temporary synthetic profiles, including a real macOS Keychain exercise. Fresh personal installations run it only after a password is chosen. No test profile, secret or sample balance was seeded in the user's installation.
- Password setup, unlock, rotation, throttling, manual and idle locking, same-origin request protection, masked saved PAN, profile updates and audit snapshots. Single individual; separate residence and income choices for FY 2025–26 and Tax Year 2026–27.
- Responsive three-step onboarding, empty overview, year switch, sidebar, settings, privacy and theme. Accounts and document steps join onboarding with those features. No invented financial totals or disabled navigation destinations.
- Offline backup and restore proof: encrypted portable snapshot, rejection of corrupt/wrong-passphrase archives, non-overwriting restore into a separate test workspace with a new password and independent key store.

## Verification
- `make setup`, `make doctor`, `make lint`, `make typecheck`, `make build` passed. Ruff, ESLint, mypy and TypeScript clean. Frontend production dependency audit reported zero vulnerabilities at check time.
- `make test-keychain`: 8/8 Pytest passed, including the optional native Keychain test. `make test` repeats 7 backend tests with native test skipped by design, plus 2/2 Vitest passed.
- `make e2e`: 2/2 Chromium scenarios passed. Covered 320, 375, 390, 820, 834, 1280 and 1440 px widths; input errors, source selection, year isolation, preferences after reload, password change, wrong password, manual and simulated idle lock, server outage and retry. Main flow checked that requests stayed local. Fixed clipped year text and a Tailwind collision hiding the sidebar control.
- Started via VS Code Start Finora task. The original server was confirmed live in the integrated browser: onboarding rendered, local fonts loaded, no horizontal overflow at 860 px, health OK and protected profile returned 401.
- Startup fix: reserve the loopback socket before acquiring the workspace lock. A repeat start checks public health and the Finora page, prints the URL and exits 0. Unhealthy or unrelated listeners still fail. Verified two repeat starts against the running instance and a fresh start with the isolated browser server. Lint, type checks, isolated production build, 10 backend tests, 2 frontend tests and 2 browser scenarios passed. The opt-in native Keychain test was skipped for this fix.

## Decisions and limitations
One production origin serves the Next.js static export and FastAPI because port 3000 was already occupied. SQLCipher uses rollback journals and short-lived connections. Backup is CLI-only and covers Phase 1 data. A physical second Mac, independent security audit and Safari/Firefox have not been tested. npm reports ESLint peer range warnings in Next's lint plugins. Starlette warns about its HTTPX test client. These warnings did not prevent clean lint and tests.

## Next
Phase 2: design and migrate the account and ledger schema; first test a balanced opening entry, reversible manual posting and period boundaries. Then build account management, splits, generic CSV/XLSX preview, import idempotency, source-linked summaries and backup UI. [Phases 3–8](IMPLEMENTATION_PLAN.md) remain pending. No bank layouts, tax rules or filing guidance are validated.
