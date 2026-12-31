# Finora

Your Personal Digital Accountant — local-first accounting and Indian ITR preparation for macOS.

See [progress](PROGRESS.md), [implementation plan](IMPLEMENTATION_PLAN.md), [architecture](ARCHITECTURE.md) and [security](SECURITY.md).

## Run on macOS

Use Node 24 (directly or through NVM), uv, make, macOS with /usr/bin/sandbox-exec and a working login Keychain. Install Tesseract with English language data for offline OCR (`brew install tesseract` if not already installed). From the project root:

    make setup
    make doctor
    make background

Open [Finora on this Mac](http://finora.localhost:3100/) or run `make open`. Bookmark the link. The reserved name resolves locally without a DNS provider, admin access or changes to the system hosts file. If your browser cannot resolve it, use [the numeric address](http://127.0.0.1:3100/). Stick with one address: cookies are host-specific. Both use the same local workspace.

### Background service and updates

Run the following from the project root as your signed-in Mac user, without sudo. The background service runs independently of VS Code and Terminal. It starts at login, not before login, and does not unlock your profile. If macOS disables the agent, check System Settings → General → Login Items & Extensions.

| Command | Effect |
|---|---|
| `make background` | Build and install the current local version as a per-user LaunchAgent and start it. Stop any foreground server first. |
| `make open` | Open the local URL in the default browser. |
| `make status` | Check the managed process, listening socket and HTTP readiness. |
| `make update` | Build a new release from the checkout and replace the installed one after staging. |
| `make stop` | Stop the service until the next login or restart. |
| `make restart` | Start or restart the installed release without rebuilding. |
| `make uninstall` | Remove the managed login job and installed code, not your profile, Keychain item or backups. |

**Updating:** first bring the changes you trust into your local checkout. Finish any active imports, save your work and run `make update`. Reload your browser and unlock again. This includes local edits; it does not pull from Git or schedule unattended updates. Installation and updates may need internet for locked dependencies; normal use does not. A failed build leaves the old release running. A failed startup attempts to restore the previous job. Keep independent encrypted backups before upgrades.

**Foreground development:** run `make stop` if the agent is active, then `make build` and `make start`. Stop with Ctrl+C before rebuilding or switching back to `make restart`. A repeated `make start` reports an existing Finora instance without replacing it. A different listener on the port is not terminated. Check it with `lsof -nP -iTCP:3100 -sTCP:LISTEN`. Only `make update` or `make background` deploys changes to the managed copy.

The first launch asks for an individual profile, optional income sources and a password of at least 12 characters. Security setup creates the first encrypted database and applies migrations. No default password exists. PAN and date of birth can be left blank. The header switches years and saves your last choice. Residency and income sources belong to the selected year; name, date of birth, PAN, appearance and lock interval apply across years. Use Settings to change them. Leaving a saved PAN input empty preserves the current value.

## Using the ledger

For a background upgrade, use `make update`. The first successful unlock takes an encrypted pre-upgrade snapshot and applies the ledger migration. No sample profile or financial records are installed. See [testing](TESTING.md) for isolated tests.

1. Add a **Bank account** or **Credit card**. Use the last four digits and the opening position immediately before the first transaction. Enter card debt as positive. Check the opening date and amount before saving: both are fixed. Manage edits metadata or archives the account without removing history.
2. Under **Transactions**, add a positive amount, direction and accounting treatment. Split amounts must add up exactly. Select or type categories. Open a row to inspect its source and balanced postings, correct it, or reverse it with a reason. Use **Status → Reversed** to find removed entries.
3. For statements, select **Import centre**, the account and header row, then **Read columns**. Check the mapping, preview all rows, resolve errors, recheck and confirm. Identical files are blocked. Inspect proposed links and resolve ambiguous overlaps before confirming. Review unclassified records and set the treatment yourself. See [supported formats and limits](DOCUMENT_PARSING.md).
4. Select a dashboard figure, category or month to inspect its matching ledger. Positions include openings and earlier years; annual flows do not. Card purchases count as expenses when classified, repayments do not. The bank side of a repayment is a cash outflow. Use **Review** to confirm transfers and settlements. Income is not a tax calculation.

## Review and reconciliation

- **Queue** contains unclassified and flagged transactions in the selected year. Select a description or amount to inspect source records, match decisions and postings. Approve a suggestion or choose a different category and treatment. Select several simple debits or credits on one page to classify together. Use **All activity** to find already classified entries, flag them, edit splits or correct them.
- **Rules** lets you create, edit or disable case-insensitive merchant, description and reference rules. Rules apply across accounts and years, not retroactively. The import preview distinguishes automatic decisions from suggestions. The supplied merchant rules cover Swiggy, Zomato, Uber and Netflix debits. Salary and interest credits are suggestions only. To approve repeat activity, check the exact-description option when classifying a single entry. Confidence is a heuristic score, not a probability or tax assessment.
- **Find match** shows possible counterparts from both years. Open each side to check its source, then select the relationship and confirm. For missing suggestions, search by description, reference, account name or transaction #ID. Date and amount alone never trigger a suggestion. **Matched → View match → Unlink match** requires a reason and restores prior postings. Unlink before correcting or reversing a linked movement or undoing its last supporting import. Reactivate archived accounts first.
- Pair equal opposite bank movements for own transfers. Match each bank payment to the equal card credit, not the underlying purchases. A payment can be partial or cover multiple purchases. For a full same-account cancellation choose **Reversal**. For a **Refund** or **Reimbursement**, classify the purchase as Expense first. Successive credits can offset up to the purchase amount; they reduce remaining categories in original order on the credit date.
- For an **EMI conversion**, match the full card conversion credit to the original card expense. The original remains spending. Under **Edit & split** or **Add transaction**, record each **EMI instalment** or **Loan repayment** at its total amount, with interest and fees entered separately. Only charges are spending. Use **Loan received** for bank loan proceeds, not Income. Enter **Investment** purchases and **Redemption** proceeds as asset movements. There are no amortisation schedules, market valuations, realised gains or tax calculations.

## Documents

Use **Import centre → Document vault** to upload, search, filter, preview, download, rename, replace or restore documents. The vault accepts PDF, PNG, JPEG, CSV, XLSX and JSON. Uploading a file alone does not change the ledger. A new version preserves earlier versions and does not supersede their postings automatically. Downloaded originals are outside Finora’s encryption; store them privately.

- **Statement** reads spreadsheets and supported bank or card tables in PDFs and images. Enter a PDF password only for the current operation. For scans with a text header but no readable table, select OCR for all pages. Inspect the extracted text and totals against the original. Correct or explicitly exclude bad rows and recheck the preview. Exclusions make the import partial.
- **Coverage** compares complete, dated statements by account for the selected year. Enter full coverage dates, not the dates of the first and last purchases. Missing or overlapping days are evidence checks, not estimates of spending.
- **Import details** shows source cells, extraction, matches and linked postings. **Undo import** requires a reason and confirmation. It reverses current imported postings, including corrections, only when no other active batch supports them. Manual entries are never reversed by this action. Reactivate archived accounts before reversing. Reprocess the stored version after undo.
- **Delete** removes all versions from the active list after confirmation; it does not erase evidence or alter reports. Use **Deleted items → Restore** to recover them. Use Undo import separately if needed.

## Employment and salary reconciliation

1. Select the reporting year, then **Employment → Add employer**. Record each job separately with its dates, employee ID and TAN if known. **Overview** lists missing completed months, annual amounts by employer and monthly trends for each component. Amounts are based only on the monthly figures you entered; see the breakdown for the number of contributing slips.
2. **Add record** → choose the employer and record type. Use a vault version, select **New document** to store an original, or transcribe manually with a source note. Reading a file saves the original in the vault even if you cancel confirmation. Check the extracted lines, printed identity and dates. Correct the suggested figures, leaving unknowns blank. Enter a day worked in the salary month; for annual or quarterly evidence use a date within the covered period, not the issue or upload date. Check the monthly and YTD columns separately, then confirm.
3. **Records → Compare credits** lists eligible bank credits in both years. Check the account, date, narration and original before confirming a single exact net payment. A match replaces the credit’s classification: gross income belongs to the payslip date, net cash to the bank date. The difference is payroll clearing, not an inferred expense or tax credit. Unmatched slips appear in Employment only; existing bank classifications remain in force until matched. **Unlink credit** restores the previous postings. Reactivate an archived account first.
4. For annual salary evidence use separate Form 16 parts or one combined record, not both. For the later year choose Form 130. Enter reported totals as printed, including earlier pay if consolidated. Select earlier employers and specify the salary and TDS included from those jobs. Only the remainder is compared to the current employer. Non-salary certificates (16A or 131) are tracked separately by quarter. Supply the corresponding salary or non-salary **Government record** totals per employer from your own evidence, and **Deduction proof** for each distinct receipt. Do not reuse the same evidence.
5. **Reconciliation** shows discrepancies, missing evidence and both sides of each comparison. Open a source for the original, extracted lines and confirmed figures. **Correct** replaces a record without deleting its history. **Withdraw** excludes it with a reason; unlink first. **Print report** prints the selected year and employer scope or saves a personal PDF using the system print dialog. Keep exported copies private.

These are [generic labelled layouts](DOCUMENT_PARSING.md#employment-evidence), not certified employer templates or automatic AIS imports. Certificates, proofs and government records never add income. Finora does not issue official forms, decide deduction eligibility or compute tax in this phase.

## Recovery

Keep an independent encrypted backup and its passphrase in separate safe places. While unlocked, open **Settings → Encrypted backup**, re-enter the local password and choose a strong backup passphrase. Save the downloaded archive outside the project and synced folders. On an empty installation choose **Restore a Finora backup** on the first setup screen, select the archive, enter its passphrase and set a new local password. Unlock and check the restored records. This includes the original imported files, not just the visible transactions.

For offline operation or larger workspaces (database over 63 MB or archive over 64 MB), stop the server first (`make stop` for the agent, then `make restart` after recovery). Use an absolute path outside the repository to a new file in an existing directory, for example:

    make backup FILE="$HOME/Finora-backup.finora"

To restore on a Mac with Finora installed **before creating a profile**, stop the server and run:

    make restore FILE="$HOME/Finora-backup.finora"

Enter the backup passphrase and choose a new local password. Restore creates a new Keychain entry. It refuses to replace an existing profile; keep the original installation intact until recovery is verified. See [security and limitations](SECURITY.md).
