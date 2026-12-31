# API v1

Single loopback origin. Authenticated JSON under /api/v1. No financial values in URLs or logs. See [security](SECURITY.md).

## Implemented routes
GET /health returns a non-sensitive status. All routes below are relative to /api/v1. GET /session returns configured, unlocked and csrf. Supply that token as X-Finora-CSRF and the exact Origin on JSON writes. An HttpOnly session cookie is required except for session bootstrap, setup, empty-installation restore and unlock. Refresh after a server restart.

| Method and path | Contract |
|---|---|
| POST /setup | First run only: profile and password. Migrates encrypted DB and starts a session. |
| POST /unlock | Password; validates Keychain and wrapped key, migrates if necessary, rotates session. |
| GET /profile | Current profile, with panSuffix instead of PAN. Does not extend the idle deadline. |
| PUT /profile | Name, optional DOB in ISO format, optional PAN (blank preserves), period, residency, sources, minutes, theme, private. Rejects stale period. |
| POST /year | period: FY_2025_26 or TY_2026_27. Returns the selected profile. |
| POST /activity | Empty object; renew idle deadline on user input only. |
| POST /password | password and replacement. Rewraps key and rotates session. |
| POST /lock | Empty object; invalidates active credentials. |
| POST /accounts · PUT /accounts/{id} | Bank or Card, name, institution, suffix, opened, opening, type and card details. Send current version for edits. Archive rather than delete. |
| POST /transactions · PUT /transactions/{event} | Account, business day, description, treatment, signed INR amount, positive category splits, UUID request_id and optional notes/reference. Supply current journal id as version for corrections. |
| POST /transactions/{event}/reverse | Current version and reason. Keeps evidence. |
| GET /transactions/{event} | Original evidence, optional import metadata and all posting revisions with signed lines. |
| POST /dashboard | Period plus optional account, start, end, category. Returns positions, totals, monthly activity, spending and available categories. |
| POST /ledger | Same filters plus query, month (YYYY-MM), treatment, metric, reversed_only, sort, page and size (1–100). Returns rows, count and total over all matching pages. |
| POST /imports | Account, filename, base64 data and one-based header. Omit mapping to inspect; supply zero-based column mapping and optional corrections keyed by source row and column to preview; repeat with confirm token to post. Optional remember flag. |
| POST /backup | Unlocked session, password and recovery passphrase. Returns encrypted application/octet-stream. |
| POST /restore | Empty installation only. Base64 archive data, recovery passphrase and new password. Unlock separately after restore. |

Money inputs are decimal rupee strings; computed amounts in responses are integer paise strings. Raw evidence preserves original units. Expenditure, card debt and investment drill-downs show signed account movements but total them in the dashboard convention. Review counts unclassified records. Dates are ISO business dates. See [statement constraints](DOCUMENT_PARSING.md).

Errors: 401 locked or incorrect password, 403 host/origin/CSRF, 409 existing or stale profile, 413 request size, 415 content type, 422 validation, 429 throttling, 503 protected storage unavailable. Errors do not echo profile input or secrets.
