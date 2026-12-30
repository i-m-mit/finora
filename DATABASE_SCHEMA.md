# Schema and integrity
Phase 1 migrations are the executable schema. Use immutable period IDs, inclusive start/end business dates and separate labels for FY/AY and tax year. Keep tax profile and income sources per period, preferences per owner. Audit changes in the same transaction as state updates. Session tokens are not persistent.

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
