# Progress · 31 December 2026
**Phase 5 — employment implemented and verified for generic labelled inputs.** Running locally at [finora.localhost:3100](http://finora.localhost:3100/). See [using Employment](README.md#employment-and-salary-reconciliation), the [roadmap](IMPLEMENTATION_PLAN.md) and [test guide](TESTING.md).

## Phase 5 delivery · 31 December 2026
- Encrypted 0005 adds job revisions, payroll evidence, components, withdrawals and reversible credit links. Employment supports multiple jobs, labelled document extraction or manual transcription, monthly and YTD review, correction history, missing completed months, component trends and employer/annual breakdowns.
- Reconciliation compares components, net pay, earlier employer amounts, salary and non-salary certificates, quarterly TDS, employer-specific government evidence and proof totals. Mismatches show separate amounts, explanations and linked sources. Personal print/PDF output identifies the year and scope; no official forms or tax results are generated.
- A confirmed bank settlement replaces the existing classification rather than adding a second credit. Income follows the payslip date and gross amount, cash follows the actual payment. Unlink restores original postings. Certificates, proofs, YTD and government figures are not extra income.

## Phase 5 verification
- Installed dependencies were sufficient. Doctor, Ruff, ESLint, strict mypy and TypeScript, and the static production build passed. Editor diagnostics were unavailable. Verified 0004 → 0005 and the encrypted pre-upgrade snapshot on disposable profiles; portable restore reproduced the active match and original file.
- **73 backend tests passed** with native disposable Keychain coverage (72 plus one opt-in skip normally), **2 Vitest tests passed**. Focused subsets: 16 salary, 8 certificates, 6 accounting reconciliation and 26 financial invariants. Checked ₹1,00,000 gross with ₹85,000 cash, cross-year settlement, prior pay, TDS differences, multiple receipts, encrypted and scanned PDFs, spreadsheet column order, conflicting values and duplicate evidence.
- **6 Chromium workflows passed** with synthetic data. Checked 320, 375 and 1280 px layouts, empty states, invalid dates and amounts, CSV review, multiple jobs, linked source dialogs, corrections, withdrawals, both periods, dark mode, privacy, lock and printable PDF output. Fixed Escape closing both nested evidence dialogs. No real financial documents or live profile used.

- Updated the managed local release via `make update`; `make status` confirmed the agent running at login. Reloaded the named URL in the browser at 860 px: no horizontal overflow, health 200, employment 401 without an unlocked session. Setup remained unconfigured.

## Phase 5 limits and next work
Generic labelled inputs and English OCR require review, not certified employer layouts. One active payslip per job/month and one exact positive bank credit per link. Split payments, adjustments spanning several slips and structured government feeds are not automated. Annual salary certificates can be combined or separate parts, not both. Use one non-salary certificate per job/quarter and one government summary per job/year for each of salary and non-salary. Only confirmed monthly values contribute to salary totals; missing coverage is explicit. Manual receipts are user-identified. No tax eligibility, liability or filing support. Earlier accounting and recovery limits still apply.

**Next: Phase 6 — Tax MVP.** Verify each period’s official evidence and independent boundary cases before enabling any calculation, eligibility, credits or regime comparison. See the [tax register](TAX_RULES.md).

## Local access and background updates · 31 December 2026
- Installed and started the per-user macOS login agent. The local resolver already maps finora.localhost to loopback. No hosts-file change, public DNS or network exposure. Both the named and numeric address work, with exact same-origin checks. See [commands](README.md#background-service-and-updates).
- Verified stop, restart, real checkout update, status, repeat foreground launch, plist validation and the managed PID listening only on 127.0.0.1:3100. Reloaded the named URL after updating: health and session bootstrap 200, protected rules 401 while locked. No live profile created or unlocked.
- Lint, strict types and production builds passed. 49 backend tests passed with disposable Keychain coverage (48 plus one skipped in normal mode), 2 Vitest and 5 Chromium workflows passed. Accounting ran via the named host; tests cover invalid hosts, mixed origins, rollback and mobile layouts. Login registration was verified without logging out or rebooting. Updates are manual, not scheduled.

## Phase 4 delivery
- Encrypted migration 0004 adds rule revisions, flags and reversible matches. New imports show proposed and automatic decisions before confirmation. Ambiguous rules, payment cues and unknown credits stay in review unless explicitly resolved. Editable merchant, reference, keyword and exact rules, prior corrections, recurring approvals, filterable queue and bulk classification work locally.
- Confirm or unlink transfers, card payments, refunds, reimbursements, reversals and EMI conversions. Inspect both sources and decision history. Unlink restores original splits and treatment with compensating postings. Inconsistent edits and withdrawals of the last linked source are rejected.
- Separate loan/EMI principal from interest and fees. Expenditure, allocations and dashboard drill-down now read expense lines, not whole mixed payments. Investment purchases and redemptions remain asset movements. No tax facts are inferred.

## Phase 4 verification · 31 December 2026
- Doctor, Ruff, ESLint, strict mypy, TypeScript and production build passed. Editor diagnostics were unavailable. No new dependencies. Applied 0004 in disposable encrypted profiles, verified the 0003 upgrade snapshot, restart and portable backup restore including a live match and a custom rule.
- Native Keychain suite: **43 passed**. Normal suite: 42 passed, one opt-in Keychain test skipped. Vitest: **2 passed**. Reconciliation: 6 passed; financial invariants: 26 passed. All seven Phase 2/3 targets passed again. Focused suites are subsets, not additional unique tests.
- Confirmed a ₹1,00,000 own transfer across years adds no income or spending, a ₹50,000 card purchase plus repayment costs ₹50,000 once, and a ₹5,000 expense less a ₹2,000 refund contributes ₹3,000. Checked repeated credits, stale decisions, overlap, legitimate repeats, charge limits, mixed allocations and import rollback.
- **5 Chromium workflows passed** against both staged and final production exports. Fixed category submission and narrow review controls, then checked empty, mixed-selection and invalid-charge errors, rule edits, source drill, matching, unlink history, privacy and lock. Inspected 320, 375 and 1280 px review layouts. Restarted the local app and verified repeat startup, setup at 1152 px without overflow, health 200 and locked rules 401. Synthetic data only; no live profile created or unlocked.

## Phase 4 limitations
Scores are deterministic hints, not probabilities. Confirm each link; transfer and payment legs must be equal and opposite. Multiple payments may settle a bill. Returns apply in remaining split order. EMI conversion expects a full card credit; instalments and charges are entered from evidence, not automatically scheduled. No market valuation, gain calculation or tax assessment. Generic document layouts and English OCR only; institution-specific fixtures, second-Mac recovery, other browser engines and independent security review remain outstanding. The Starlette test-client deprecation warning remains.

## Phase 3 record

## Phase 3 delivery
- Revision 0003 adds versioned encrypted originals, rename and recoverable deletion history, extraction revisions, row evidence and reversible imports. The migration indexes legacy batches without copying their original bytes. Default backup and restore include the vault.
- Import centre now has Statement, Document vault and Coverage views. Search or filter versions, preview pages with zoom, download originals, inspect links and corrections, undo or reprocess. Removal is not permanent erasure and never silently reverses postings.
- Sandboxed per-request PDFium, Tesseract and spreadsheet readers; ephemeral PDF password handling, bank and card table layouts, direct and OCR evidence, explicit review and partial-import decisions. Confirmation revalidates against the current ledger. Overlaps can share an event, ambiguous choices require review, and withdrawals preserve manual and still-supported records.
- Per-account coverage tracks declared complete statement intervals, not upload dates or guesses from transaction activity.

## Phase 3 verification
- Installed runtime and fixture dependencies and Tesseract 5.5.6. Locked sync, doctor, Ruff, ESLint, strict mypy, TypeScript and production build passed. Editor diagnostics were unavailable; the standalone checkers completed.
- Native Keychain run: 32 backend tests passed. Normal run: 31 passed, one opt-in Keychain test skipped, two Vitest tests passed. All three Phase 3 targets passed: vault 3, parsers 4, import integrity 3. All Phase 2 targets passed again. These are subsets, not extra counts.
- Verified old encrypted batch upgrade and restore, malformed files, wrong passwords, real scanned-PDF OCR, review gating, duplicate files, stale previews, one-to-one matches, legitimate identical purchases, partial imports, coverage gaps, preserving manual/shared activity and reprocessing. Fixture data only.
- Four Chromium workflows passed on the production build, including narrow layouts, error and lock states, PDF preview and download, coverage, version replacement, removal/restoration and unchanged ledger totals after overlapping evidence. Fixed duplicate source labels, improved mobile tab contrast and added zoom after preview inspection. The local server was restarted and repeat startup returned successfully. Shared browser: 860 px, no overflow, health 200, unauthenticated vault 401. No personal profile was created or unlocked.

### Limits at the Phase 3 handoff
English OCR and generic layouts only. Institution-specific bank and card layouts await representative sanitised fixtures. Check OCR and ambiguous matches manually; changed transaction dates or amounts can escape overlap detection. Missing or partial statement intervals do not prove coverage. Deletion retains audit evidence. Physical second-Mac recovery, Safari/Firefox and an independent security audit remain unverified. Starlette still warns about its test client.

## Phase 2 record

## Phase 2 delivery
- Encrypted migration 0002, including an encrypted snapshot before upgrading from 0001. Simulated an interrupted upgrade, retried successfully and checked that the first snapshot was preserved. The live installation was not seeded or unlocked. Migration runs on setup, unlock or restore.
- Bank and card management, archival, opening positions, card statement metadata, balanced postings, exact paise, positive splits, custom category labels, optimistic edits, reasoned reversals, original evidence and searchable reversed history.
- Generic CSV and single-sheet XLSX mapping with optional remembered columns, row corrections, balance checks, period assignment, preview-only validation, exact-byte duplicate rejection, atomic confirmation and encrypted originals. Imported movements begin unclassified.
- Search, filters, sorting and pagination. Dashboard metrics, monthly activity, category allocation, prior-year positions, recent activity and drill-down to source cells and posting history. Settings backup download and first-run restore alongside offline recovery.

## Phase 2 verification
- Installed and locked the XML reader and spreadsheet test dependencies. `make doctor`, `make lint`, `make typecheck`, `make build` passed (Node 24.24.0, Python 3.13.15, SQLCipher 4.22.0). Ruff, ESLint, mypy, TypeScript and the static production export succeeded.
- `make test-keychain`: 22 backend tests passed including the disposable native Keychain exercise. `make test`: 21 passed with that opt-in test skipped, plus 2 Vitest tests passed. The focused targets passed: ledger 4, imports 5, dashboard 2, backup 1. These are overlapping subsets, not additional unique tests.
- `make e2e`: 3 Chromium scenarios passed against disposable synthetic workspaces and the final production export. Tested split errors and edits, corrected import preview, duplicate rejection, search, dashboard drill, privacy, backup download, fresh restore, source history and reversal, plus Phase 1 regressions. Checked 320–1440 px layouts. Fixed narrow date controls and verified mobile navigation.
- Rebuilt and restarted the Start Finora task. The shared browser rendered first-time setup and restore without overflow at 1152 px. Health returned 200; the locked transaction endpoint returned 401. No personal financial records were used for verification.

### Limits at the Phase 2 handoff
Only the [documented generic formats](DOCUMENT_PARSING.md) are supported. Opening date and amount are fixed after creation. Exact files are blocked, not different files containing overlapping transactions. Coverage, card settlement and transfer matching are not automatic. Classification is manual and totals are not tax calculations. Web backup/restore limits are 63 MB database / 64 MB archive; use offline recovery for larger files. No second physical Mac, Safari/Firefox or independent security audit was tested. Starlette emits a test-client deprecation warning.


## Phase 1 record · 30 December 2026

### Completed and verified
- Preserved the existing Git checkout. Created all twelve planning and operating documents before application implementation.
- Installed Node 24.24.0 via NVM and uv-managed Python 3.13.15; locked dependencies. Tested npm ci, uv sync --locked and a production static build. SQLCipher 4.22.0 works through the native Apple Silicon wheel.
- Encrypted Alembic revision 0001 executed against temporary synthetic profiles, including a real macOS Keychain exercise. Fresh personal installations run it only after a password is chosen. No test profile, secret or sample balance was seeded in the user's installation.
- Password setup, unlock, rotation, throttling, manual and idle locking, same-origin request protection, masked saved PAN, profile updates and audit snapshots. Single individual; separate residence and income choices for FY 2025–26 and Tax Year 2026–27.
- Responsive three-step onboarding, empty overview, year switch, sidebar, settings, privacy and theme. Accounts and document steps join onboarding with those features. No invented financial totals or disabled navigation destinations.
- Offline backup and restore proof: encrypted portable snapshot, rejection of corrupt/wrong-passphrase archives, non-overwriting restore into a separate test workspace with a new password and independent key store.

### Verification
- `make setup`, `make doctor`, `make lint`, `make typecheck`, `make build` passed. Ruff, ESLint, mypy and TypeScript clean. Frontend production dependency audit reported zero vulnerabilities at check time.
- `make test-keychain`: 8/8 Pytest passed, including the optional native Keychain test. `make test` repeats 7 backend tests with native test skipped by design, plus 2/2 Vitest passed.
- `make e2e`: 2/2 Chromium scenarios passed. Covered 320, 375, 390, 820, 834, 1280 and 1440 px widths; input errors, source selection, year isolation, preferences after reload, password change, wrong password, manual and simulated idle lock, server outage and retry. Main flow checked that requests stayed local. Fixed clipped year text and a Tailwind collision hiding the sidebar control.
- Started via VS Code Start Finora task. The original server was confirmed live in the integrated browser: onboarding rendered, local fonts loaded, no horizontal overflow at 860 px, health OK and protected profile returned 401.
- Startup fix: reserve the loopback socket before acquiring the workspace lock. A repeat start checks public health and the Finora page, prints the URL and exits 0. Unhealthy or unrelated listeners still fail. Verified two repeat starts against the running instance and a fresh start with the isolated browser server. Lint, type checks, isolated production build, 10 backend tests, 2 frontend tests and 2 browser scenarios passed. The opt-in native Keychain test was skipped for this fix.

### Decisions and limitations
One production origin serves the Next.js static export and FastAPI because port 3000 was already occupied. SQLCipher uses rollback journals and short-lived connections. Backup was CLI-only in Phase 1. A physical second Mac, independent security audit and Safari/Firefox have not been tested. npm reports ESLint peer range warnings in Next's lint plugins. Starlette warns about its HTTPX test client. These warnings did not prevent clean lint and tests.
