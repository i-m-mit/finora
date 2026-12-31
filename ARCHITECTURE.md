# Architecture
One local modular monolith. Next.js App Router builds a static React client; FastAPI serves it and the API on one loopback origin. This removes a second production server, avoids cross-origin cookies and does not require internet at runtime. No server-side rendering of private records. The browser holds only transient UI state. The Python service owns validation, sessions and financial decisions. Single process, serialised writes, one unlocked user. No Redis or cloud services.

```mermaid
flowchart TD
  Browser -->|loopback| FastAPI
  FastAPI --> Static[Next.js static assets]
  FastAPI --> Session[Session and unlock gate]
  Session --> Keychain
  Session --> Services[Domain services]
  Services --> SQLCipher
  Services -. future .-> Vault[Encrypted vault and local workers]
  Services --> Ledger[Balanced ledger and projections]
  Ledger --> SQLCipher
  Ledger -. future .-> Facts[Confirmed tax facts]
  Facts --> Rules[Verified tax engine]
  Rules --> Reports
```

See [roadmap](IMPLEMENTATION_PLAN.md) for implementation status. Keep Python domain logic independent of HTTP, with SQLAlchemy for portable persistence and Alembic for upgrades. A future PostgreSQL adapter will require migration and security testing. Private runtime files live outside Git in ~/Library/Application Support/Finora. UI uses local fonts, navy, ivory, gold and emerald, Indian currency formatting and DD/MM/YYYY.

## Ledger boundary
The unlocked workspace owns a transient TanStack Query client. No persisted browser cache or external data processor is used. The finance router validates typed requests and serialises each unit of work with the session mutex. Storage is an encrypted SQLAlchemy transaction. The sheet reader only returns source cells; the import service validates mappings and prepares movements, then calls the same posting service as manual entry after confirmation. See [ingestion](DOCUMENT_PARSING.md).

Reporting uses one projection for both metrics and drill-down. Category filters allocate only matching splits, never the whole mixed transaction. Expenditure is expenses less refunds. Investments are purchases, not market value. Cash flow includes unclassified bank movements but not openings, card-side movements or transfers. Positions cover every posting through the end date, including reversals and prior periods; the drill-down shows the equivalent net current entries. Card debt is the negative of its account balance. Totals use arbitrary-precision integer addition; rupee formatting uses BigInt.
