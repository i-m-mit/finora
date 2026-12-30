# API v1

Single loopback origin. Authenticated JSON under /api/v1. No financial values in URLs or logs. See [security](SECURITY.md).

## Implemented routes
GET /health returns a non-sensitive status. All routes below are relative to /api/v1. GET /session returns configured, unlocked and csrf. Supply that token as X-Finora-CSRF and the exact Origin on JSON writes. An HttpOnly session cookie is required except for setup and unlock. Refresh after a server restart.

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

Errors: 401 locked or incorrect password, 403 host/origin/CSRF, 409 existing or stale profile, 413 request size, 415 content type, 422 validation, 429 throttling, 503 protected storage unavailable. Errors do not echo profile input or secrets.
