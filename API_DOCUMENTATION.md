# API v1

Loopback only. Use http://finora.localhost:3100 or http://127.0.0.1:3100 consistently; the request Origin must match its Host. Authenticated JSON under /api/v1. No financial values in URLs or logs. See [security](SECURITY.md).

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
| POST /ledger | Same filters plus query, month (YYYY-MM), treatment, metric, reversed_only, matched_only, sort, page and size (1–100). Returns rows, count and total over all matching pages. |
| GET /rules · POST /rules | List latest revisions or append one. Send pattern, mode (Merchant, Contains, Exact, Reference), direction (Debit or Credit), treatment, category, automatic and enabled. Include rule and version to edit. |
| POST /review | Ledger filters; use metric Review for the queue or matched_only for linked transactions. Rows include pending status, match ID if linked and optional suggestion with confidence and reason. |
| POST /review/flag | event, version (current journal ID), flagged boolean. Unclassified movements always remain pending. |
| POST /review/classify | items (1–100 event/version pairs), treatment, category and optional remember for one exact description. Atomic; excludes splits and linked movements. |
| POST /matches/candidates | event, version, optional search and page. Active links plus ranked compatible counterparts across both years, ten per page. |
| POST /matches | first and second event/version pairs, kind (Transfer, Card payment, Reversal, Refund, Reimbursement, EMI conversion), confirm=true. Returns link ID. |
| POST /matches/{id}/unlink | confirm=true and reason. Restores changed treatments, allocations and review flags through new journal revisions. |
| POST /imports | Account, filename, base64 data and one-based header. Omit mapping to inspect; supply zero-based column mapping and optional corrections keyed by source row and column to preview; repeat with confirm token to post. Optional remember flag. |
| GET /documents · POST /documents | List version metadata and runs, or validate and store filename, base64 data, title, category, YYYY-MM month, optional account/institution/employer and PDF password. Supply document ID to append a version. |
| PUT /documents/{document} | Action rename with title, delete with confirm, or restore. Affects the logical document, not postings. |
| POST /preview | Stored version, optional page (1–50) and PDF password. Returns rendered PNG data URL or bounded text. |
| GET /versions/{version}/download | Integrity-checked original bytes as an attachment. |
| GET /coverage/{year} | Per-account months, missing and overlapping day counts. |
| GET /imports/{batch} | Extraction metadata and per-row evidence, decisions and linked event IDs. |
| POST /imports/{batch}/undo | Reason and confirm=true. Returns number of reversals. |
| POST /backup | Unlocked session, password and recovery passphrase. Returns encrypted application/octet-stream. |
| POST /restore | Empty installation only. Base64 archive data, recovery passphrase and new password. Unlock separately after restore. |

For POST /imports, a stored version replaces filename and data. Optional password and force_ocr control the reader. start and end declare coverage. Set reviewed after checking PDF/image rows. decisions maps source row numbers to an existing event ID, "new" or "exclude". Resubmit for a fresh preview after changes. A missing token blocks posting. Receipt counts are new, linked and excluded separately. Transaction history includes all supporting sources and withdrawals.

Money inputs are decimal rupee strings; computed amounts in responses are integer paise strings. Raw evidence preserves original units. Expenditure, card debt and investment drill-downs show signed account movements but total them in the dashboard convention. Review counts unclassified or flagged records once. Loan repayment and EMI instalment use a single split for the total and optional nonnegative interest and fees in INR; the remainder is principal. Only expense lines contribute to Expenditure. Reversal, Reimbursement and EMI conversion require a confirmed match. History includes match and unlink decisions for either event. Dates are ISO business dates. See [statement constraints](DOCUMENT_PARSING.md).

Errors: 401 locked or incorrect password, 403 host/origin/CSRF, 409 existing or stale profile, 413 request size, 415 content type, 422 validation, 429 throttling, 503 protected storage unavailable. Errors do not echo profile input or secrets.

## Employment (same authenticated /api/v1 boundary)
| Route | Contract |
|---|---|
| GET /employment/{year} | UTC generation timestamp, jobs, monthly gaps, active records, checks, totals, withdrawals, allowed fields and identity labels. Comparisons carry both source lists and a signed left-minus-right difference in paise, or null for missing operands. |
| POST /employers | name, starts, optional ends, tan and employee_id. Pass employer and current revision id to edit. Returns employer and id. |
| POST /pay/read | Vault version, optional password and force_ocr. Returns suggested kind, day, identity, decimal **rupee** input strings, warnings and source lines. Does not confirm or post. |
| POST /pay | employer, employer_revision, period, day, kind, values (decimal rupee strings), reviewed=true. Optional identity, prior employer IDs, source (read request), note and replaces. Manual records require a note. Returns id. |
| GET /pay/{id} | Pinned job, confirmed values in paise, original extraction, identity, file reference and revision history pointers, even after withdrawal. |
| POST /pay/{id}/withdraw | confirm=true and reason. Cannot withdraw an actively matched slip. |
| GET /pay/{id}/credits | Eligible bank credits across years, event and journal IDs, exact flag, day distance, employer name hint and bank-minus-net difference. |
| POST /pay-links | slip, event, version (journal ID), confirm=true. A current exact credit can be used only once. |
| POST /pay-links/{id}/unlink | confirm=true and reason. Restores pre-link treatment and allocations. |

Ledger rows include slip, pay_period and reporting_day. Transaction history includes pay_links and unlink reasons. See [the schema](backend/app/finance/pay_schema.py) for input limits and field names. Originals use the existing vault download endpoint.
