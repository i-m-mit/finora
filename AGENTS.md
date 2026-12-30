# Finora engineering rules
Read [progress](PROGRESS.md), [roadmap](IMPLEMENTATION_PLAN.md) and the relevant design notes before edits. Keep phases independently runnable. Record what you actually verified, known gaps and the next task. Do not publish or commit private material.

- Build for one person on a Mac. No remote processing, telemetry, CDN, external fonts at runtime or secrets in logs. All financial endpoints require an unlocked session. Validate the host, origin and CSRF proof on writes. Fail closed if encryption or Keychain is unavailable.
- Keep API schemas, storage and domain decisions separate. TypeScript strict mode; validate input again in Python. Use migrations for schema changes, with a consistent encrypted snapshot before upgrades. Never modify a released migration.
- Store INR as signed integer paise, use Decimal for exact intermediate maths, strings over JSON and tabular Indian formatting. Dates are local business dates; technical timestamps are UTC. Derive reporting period from recognition date, never upload time.
- Keep originals and revisions. Separate observations, economic events, balanced postings and tax facts. Never infer taxable income from credits, tax eligibility from a category or duplicates from date and amount alone. Reversals preserve evidence. Every displayed amount must drill down to sources.
- Enable tax rules only with period-specific official evidence and independent tests. Mark missing or unsupported facts explicitly. Never claim support for a layout without representative fixtures.
- Use synthetic fixtures only. Do not touch the user's live profile in tests. Check empty, locked, error and narrow layouts. Run lint, type checks, relevant tests and production build before handoff. Update docs with behavior changes.
