# Finora implementation plan
Approved roadmap · 30 December 2026. Single-user, local-first personal accounting and Indian ITR preparation. Each phase ends in a usable product; verify the listed exit conditions before declaring completion. See [architecture](ARCHITECTURE.md), [schema](DATABASE_SCHEMA.md), [security](SECURITY.md), [testing](TESTING.md) and [live status](PROGRESS.md).

Milestone status, 31 December 2026: Phases 0–5 complete with generic layouts and confirmed evidence. Next: Phase 6 (Tax MVP). Institution-specific adapters await representative fixtures. Verification results and outstanding constraints are in [progress](PROGRESS.md).

| Phase | Scope and acceptance | Verification target | Complexity / 5 |
|---|---|---|---|
| 0 Discovery | Inspect workspace, document constraints, trust boundaries, sources and risks. | git status, environment inspection | 2 |
| 1 Secure foundation | Reproducible setup, encrypted migrations, Keychain, local password, automatic lock, audit, year switch, onboarding, settings, responsive shell, honest empty dashboard. Prove restart, wrong-key failure, portable restore and offline use. | make doctor lint typecheck test build; make start; browser smoke test | 4 |
| 2 Ledger | Accounts, cards, manual entries, splits, journal, generic CSV/XLSX mapping, preview, duplicate protection, searchable ledger, dashboard drill-down, encrypted backup UI. Verify totals and restored records. | make test-ledger test-imports test-dashboard test-backup | 5 |
| 3 Documents | Versioned vault, isolated extraction, PDF passwords, OCR, layout adapters, coverage and overlap, reversible imports. Invalid rows cannot silently post. | make test-vault test-parsers test-import-integrity | 5 |
| 4 Accounting MVP | Editable deterministic rules, confidence, review queue, transfers, card settlement, refunds, EMI, loans and investments. Confirm/unlink ambiguous matches. No duplicate economic activity. | make test-reconciliation test-financial-invariants | 5 |
| 5 Employment | Multiple employers, payroll components, monthly/YTD, certificates, net-pay and prior-employer matching. Show both sides of discrepancies. | make test-salary test-certificates | 4 |
| 6 Tax MVP | Verify both periods independently; deductions and proof, supported income, eligibility, regimes, credits, calculation snapshots and explanations. No unqualified incomplete results. | make test-tax-engine test-tax-boundaries | 5 |
| 7 Preparation | Structured government reports, challans, credit reconciliation, resumable ten-step wizard: year, profile, sources, documents, income, deductions, credits, regimes, liability, reports. Critical gaps block completion. | make test-government-imports test-readiness test-e2e-itr | 5 |
| 8 V1 release | Reports, backup UI hardening, data export/deletion, recovery exercises, security review, accessibility, performance, full regression, user guide. | make verify-release | 4 |

Later commands are targets to introduce with their features. Never substitute placeholder success. Collect sanitised samples and official sources independently of foundation work.

## Reports
PDF and Excel: annual summary, monthly cash activity, category expenses, bank ledger, card expenditure, transfers, salary, certificate reconciliation, deductions, tax computation, regime comparison, government reconciliation, unresolved transactions, missing documents and ITR summary. Also a consolidated CA workbook. Use shared queries; include filters, year, timestamp, version, sources, issues and completeness. Neutralise spreadsheet formulas in imported text.

## Boundaries
No portal authentication, OTP, filing, automated verification, AI, cloud sync, bank/email integrations, family profiles, native apps, advanced capital gains, foreign/business taxation, GST, advisory or automated tax planning in V1. Record unsupported sources for review. Future adapters must not bypass consent, evidence or accounting rules.
