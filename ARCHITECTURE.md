# Architecture
One local modular monolith. Next.js App Router builds a static React client; FastAPI serves it and the API on the same loopback origin as each browser request. This removes a second production server, avoids cross-origin cookies and does not require internet at runtime. No server-side rendering of private records. The browser holds only transient UI state. The Python service owns validation, sessions and financial decisions. Single process, serialised writes, one unlocked user. No Redis or cloud services.

```mermaid
flowchart TD
  Browser -->|loopback| FastAPI
  FastAPI --> Static[Next.js static assets]
  FastAPI --> Session[Session and unlock gate]
  Session --> Keychain
  Session --> Services[Domain services]
  Services --> SQLCipher
  Services --> Vault[Versioned vault]
  Vault --> SQLCipher
  Services -->|pipes| Worker[Isolated reader]
  Worker --> PDFium
  Worker --> Tesseract
  Services --> Ledger[Balanced ledger and projections]
  Services --> Payroll[Employment evidence and checks]
  Payroll --> Vault
  Payroll -->|confirmed settlement| Ledger
  Ledger --> SQLCipher
  Ledger -. future .-> Facts[Confirmed tax facts]
  Facts --> Rules[Verified tax engine]
  Rules --> Reports
```

See [roadmap](IMPLEMENTATION_PLAN.md) for implementation status. Keep Python domain logic independent of HTTP, with SQLAlchemy for portable persistence and Alembic for upgrades. A future PostgreSQL adapter will require migration and security testing. Private runtime files live outside Git in ~/Library/Application Support/Finora. UI uses local fonts, navy, ivory, gold and emerald, Indian currency formatting and DD/MM/YYYY.

## Ledger boundary
The unlocked workspace owns a transient TanStack Query client. No persisted browser cache or external data processor is used. The finance router validates typed requests and serialises each unit of work with the session mutex. Storage is an encrypted SQLAlchemy transaction. Isolated readers return source cells, page evidence and metadata; the import service validates mappings and prepares movements, then calls the same posting service as manual entry after confirmation. See [ingestion](DOCUMENT_PARSING.md).

Reporting uses one projection for both metrics and drill-down. Category filters allocate only matching splits, never the whole mixed transaction. Expenditure is the net of expense lines, including interest and fees less refunds and reimbursements. Investments are purchases, not market value. Cash flow includes unclassified bank movements but not openings, card-side movements or transfers. Positions cover every posting through the end date, including reversals and prior periods; the drill-down shows the equivalent net current entries. Card debt is the negative of its account balance. Totals use arbitrary-precision integer addition; rupee formatting uses BigInt.

## Document boundary
A locked session cannot read vault content. The API authorises, checks identity and obtains immutable source bytes, then releases both database and session locks before extraction. It rechecks authorisation and version availability before processing results. Preview has no posting side effects. Confirmation repeats extraction and validates the preview fingerprint against current candidates and date overlaps inside the write transaction.

New observations can support an existing event without duplicating its posting. The posting owner and later corroborating sources are distinct. Batch undo appends a withdrawal, then reverses only current import-owned events without active evidence. Financial reports still read the ledger, not the vault. See [schema](DATABASE_SCHEMA.md) and [ingestion](DOCUMENT_PARSING.md).

## Accounting boundary
[Classification](backend/app/finance/classification.py) runs after same-account evidence matching and before the preview fingerprint. No arbitrary expressions execute. Normalised exact descriptions outrank other rules, conflicting outcomes require review and payment cues or other account suffixes suppress broad automation. Previous simple corrections for the same account, direction and narration inform suggestions, not new automatic approvals. Preview and confirmation both recompute the decision. No classifier creates tax facts.

[Reconciliation](backend/app/finance/reconciliation.py) is separate from duplicate detection. It ranks opposite movements using account identity, references, narration, amount and date distance. A user may search for a manual counterpart, but only explicit confirmation changes postings. Equal payment legs clear against each other. A return reduces remaining expense allocations; an EMI conversion reclassifies the credit to a liability, preserving the original purchase. The ledger rejects independent reversals of linked events, including import withdrawal. An unlink and its compensating postings commit together. All source events, recognition dates and account amounts survive.

## macOS login service
The [service manager](backend/app/service.py) installs a private release under `~/Library/Application Support/FinoraService` and a LaunchAgent at `~/Library/LaunchAgents/local.finora.server.plist`. It builds the UI in a temporary directory, syncs a locked runtime environment, and copies backend sources and migrations. A per-user lock serialises service changes. The previous release stays available until the new process owns the loopback socket and answers health and application probes. Failure during startup triggers a rollback attempt. The agent starts Python directly, not a shell, build command or Git client. It depends on the installed Python runtime and local OCR tools. The separate encrypted workspace does not move. Profile migrations still run on setup, unlock or restore, not on deployment.

## Employment boundary
[Contracts](backend/app/finance/pay_schema.py), [label extraction](backend/app/finance/pay_reader.py), [confirmed records and settlements](backend/app/finance/employment.py) and [comparisons](backend/app/finance/pay_report.py) are separate. Read suggestions are not facts. Confirmation re-reads the selected immutable version and saves the original extraction separately from reviewed amounts. The report groups active slips by employer and recognition month. It compares cumulative values without adding them to monthly pay, offsets declared prior amounts only in comparisons and retains source IDs for each side. Missing operands are not treated as zeros. Partial annual breakdowns sum recorded fields only. The report is not a tax computation.

Only a confirmed settlement changes the journal. Replace, never supplement, a bank credit with a balanced posting: debit the bank for net, debit payroll clearing for the difference and credit income for gross. Income projections use the active slip's date and income line; account positions, transaction browsing and cash flow retain the actual bank date and net. A correction, import withdrawal or ordinary match cannot independently change a linked credit. Unlinking restores its original allocation with compensating entries. No payroll record creates a tax fact.
