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
  Services -. future .-> Ledger[Ledger and reconciliation]
  Ledger --> Facts[Confirmed tax facts]
  Facts --> Rules[Verified tax engine]
  Rules --> Reports
```

See [roadmap](IMPLEMENTATION_PLAN.md) for implementation status. Keep Python domain logic independent of HTTP, with SQLAlchemy for portable persistence and Alembic for upgrades. A future PostgreSQL adapter will require migration and security testing. Private runtime files live outside Git in ~/Library/Application Support/Finora. UI uses local fonts, navy, ivory, gold and emerald, Indian currency formatting and DD/MM/YYYY.
