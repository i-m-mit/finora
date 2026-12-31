# Schema and integrity
Alembic migrations are the executable schema. Use immutable period IDs, inclusive start/end business dates and separate labels for FY/AY and tax year. Keep tax profile and income sources per period, preferences per owner. Audit changes in the same transaction as state updates. Session tokens are not persistent.

## Target relationships (later entities are design only)
```mermaid
erDiagram
 User ||--|| Preferences : sets
 User ||--o{ TaxProfile : maintains
 TaxYear ||--o{ TaxProfile : scopes
 TaxProfile ||--o{ IncomeSource : declares
 User ||--o{ FinancialAccount : owns
 FinancialAccount ||--o{ Transaction : records
 Document ||--|{ DocumentVersion : preserves
 DocumentVersion ||--o{ ImportBatch : processes
 ImportBatch ||--o{ ExtractionRecord : captures
 ExtractionRecord }o--o{ Transaction : supports
 Transaction ||--o{ TransactionSplit : divides
 Transaction }o--o{ FinancialEvent : allocates
 FinancialEvent ||--o{ JournalEntry : posts
 JournalEntry ||--|{ JournalLine : balances
 LedgerAccount ||--o{ JournalLine : receives
 Employer ||--o{ SalarySlip : issues
 SalarySlip ||--o{ SalaryComponent : includes
 TaxCertificate ||--o{ TaxCertificateComponent : details
 GovernmentTaxRecord }o--o{ ReconciliationItem : compares
 TaxFact }o--o{ ExtractionRecord : cites
 TaxRuleVersion ||--o{ TaxCalculation : governs
 TaxCalculation ||--|{ TaxCalculationLine : explains
```

Bank and card subtypes share account identity; statements and balance snapshots are dated. Use explicit join tables for transaction evidence, event allocations and tax fact sources. Index owner/checksum, batch/source locator, account/date, year/date, employer/month and year/review status. Never unique on date/amount. Verify split totals, bounded allocations and balanced debit/credit postings atomically. Keep revisions, rule decisions, exclusions, transfer matches, deductions, payments, review notes, report snapshots and backup manifests. Do not cascade-delete posted activity when evidence is removed.

## Implemented revision 0001
[Migration](backend/migrations/versions/0001_foundation.py) creates periods, singleton person, preferences, tax_profiles, income_sources and audit_log. A period/source composite key prevents repeated selections. Preferences select the active year. Audit snapshots record settings and source changes without the PAN. Password change requests are recorded, not passwords. Alembic receives an already keyed SQLAlchemy connection. Migration runs on setup, unlock or restore, never on an unkeyed production database. Existing revisions are copied as encrypted snapshots before upgrades.

## Implemented revision 0002
[Ledger migration](backend/migrations/versions/0002_ledger.py) adds:
- `accounts`: unique display name, institution, suffix, type, opening date, integer paise in account details, archive flag and optimistic version. Nonzero openings post against opening equity. Metadata changes are audited.
- `batches`: exact original bytes, unique SHA-256, filename, mapping and parser version. `mappings` remembers optional preferences by account and header signature, excluding statement balances.
- `events`: stable identity and original evidence for an opening, manual entry or imported observation. Manual create requests have unique retry IDs. Imported rows use a unique batch + source row, not a date/amount key.
- `journal` and `lines`: each posting has one account line plus one or more counterpart lines. Debit is positive, credit negative. Categories live on counterpart splits. Posting checks zero sum, line count and period. Triggers protect posted entries, lines, batches and events against mutation. Corrections append a full inverse then a replacement in one transaction. A reversal alone removes the old posting from `current_entries`, not from history.

The initial chart uses account subledgers, equity, income, expenses, investments and clearing for review, transfers, card payments and adjustments. There is no tax fact or cross-file reconciliation inferred here. Raw source and audit snapshots preserve input text; derived amounts are exact integer paise.

## Implemented revision 0003
[Documents migration](backend/migrations/versions/0003_documents.py) keeps existing batches, mappings, journals and events intact. Legacy files are referenced in place, one logical document and version per old batch. Legacy coverage is unknown, not inferred from activity.

- `documents` holds the stable identity, account and type. `document_changes` adds rename, deletion and restoration events. The `vault` view projects the latest title and visibility.
- `versions` owns original bytes or a legacy batch pointer, a globally unique SHA-256, filename, document month, institution and employer. The pair (document, number) is unique. New batches use an empty legacy blob and a unique digest:revision run key. Read originals and their checksums through versions.
- `runs` links each batch to a version with a unique revision number, extraction metadata, declared coverage and partial status. `observations` keeps source row, evidence, matches and new/link/exclude decisions. Uniqueness on (batch, event) prevents many-to-one matching within a file. Exclusions have no event.
- `withdrawals` stores one reasoned withdrawal per run. Triggers forbid updates and deletes to these records. Originals and evidence travel inside the same encrypted backup.

## Implemented revision 0004
[Accounting migration](backend/migrations/versions/0004_accounting.py) adds append-only tables. No previous journal or evidence row is rewritten.
- `rule_versions`: greatest ID per rule is current, including disabled rules. Automatic import decisions retain the version and classification in source evidence.
- `review_flags`: latest flag per journal revision, independent of category. Unclassified entries remain in review even without a flag.
- `matches`: debit and credit event IDs plus both pre-match journal IDs. `unlinks` retains one reason and UTC timestamp per undone decision. `active_matches` excludes unlinked decisions. The serialised transaction validates both versions, directions, account types, allocation limits and prior use before posting.
- Loan and EMI principal use liability accounts. Interest and fee lines use the expense ledger. Confirmed reversals offset through clearing. A linked original expense may support multiple partial credits, but a credit cannot be reused.

## Implemented revision 0005
[Employment migration](backend/migrations/versions/0005_employment.py) follows 0004 with the existing encrypted upgrade snapshot; no released migration changed.

- `employers` supplies durable job IDs. `current_employers` selects the latest immutable `employer_revisions` row per job.
- `pay_records` pins the employer revision, business date, period, kind, optional vault version and replaced record. JSON holds printed identity, prior employers, source note and original extraction. `pay_components` holds signed integer paise by record and field, distinguishing monthly and YTD keys. `pay_withdrawals` removes records from `active_pay` without erasing history.
- `pay_links` retains slip, event and both journal revisions. `pay_unlinks` appends reasons. `active_pay_links` exposes the current link and salary reporting date. Application writes are serialised, including overlap, stale revision, original availability and exact payment checks. Update/delete triggers protect historical records. Encrypted recovery includes all seven new tables.
