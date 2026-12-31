# Document ingestion
## Generic statement reader · generic-2
Use UTF-8 CSV (optional BOM; delimiter detection for comma, tab, semicolon or pipe) or a values-only, unprotected XLSX with one standard sheet at xl/worksheets/sheet1.xml. Date cells support 1900-system whole-day Excel serials or numeric text dates in the selected order, including ISO dates. Use plain numeric values for money, at most two fractional digits. Signed charges are negative unless inverted. Alternatively map a debit/credit indicator or distinct positive debit and credit columns. Card statement balances use positive debt.

Limits: 4 MB input, 5,000 nonblank records after a header in rows 1–100, 5,100 physical rows, 80 columns, 2,000 characters per cell. XLSX: 200 ZIP entries, 16 MB expanded, 8 MB resolved cell text. Formulas, spreadsheet errors, 1904 date mode, macros and external link parts are unsupported. No workbook code or external links are executed.

Inspect columns, map transaction date, description and money, optionally add reference, value date and running balance. Set newest-first for reverse order. Optional statement opening and closing must be supplied together. When available, opening is compared to recorded activity before the first day (including that day's opening entry); running and closing amounts must reconcile. Missing balances remain unverified. Files containing only part of the first day's activity may need review. All nonblank records must pass; remove extraneous footers before selecting the file.

Preview is read-only. Edit cells and recheck before confirming. Confirmation reparses the original and checks the preview fingerprint, all balances and the original-byte digest again in one transaction. Save the column mapping per account and header signature if desired. Amounts from imported rows affect positions, but all rows start as Unclassified, never as assumed income. Review the proposed matches before confirming. Original bytes and per-row evidence survive corrections and reversals.

## Local statement extraction
[Reader](backend/app/finance/worker.py) and [layouts](backend/app/finance/layouts.py) support PDF (including password-protected PDF), PNG and JPEG up to 12 MB. PDFium reads at most 50 pages with dimensions up to 3,000 points and 120,000 characters per page. Embedded text is preferred. Local English Tesseract reads image-only pages and single images up to 16 megapixels. Force OCR for mixed pages with an incomplete text layer. OCR uses the minimum word confidence per line. A direct text or spreadsheet confidence of 100 indicates direct extraction, **not** financial correctness. Check all PDF/image pages against the source before acknowledging. Neither password nor a decrypted copy is stored.

Tested generic header patterns (one transaction per line):
- Date Description Amount, optionally followed by Balance.
- Date Description Debit Credit Balance, with a hyphen for the unused side.
- Date Description Amount Dr/Cr for credit cards.
- Pipe-delimited columns beginning with Date, Transaction date or Txn date. Map other columns including value date and reference as for spreadsheets. A continuation beginning with three dots and a space can extend the preceding Description. Unrecognised lines within a table enter review; unreadable pages fail rather than silently disappearing.

The parser recognises labelled bank, issuer, holder, account type, account or card suffix, statement period, opening/closing balances, employer and card statement fields. It proposes numeric day-first/ISO statement dates and checks detected suffixes against the account. Explicit card descriptions can suggest purchase, payment, fee, tax, EMI component, cashback, refund or reversal. These suggestions never automatically classify the ledger. JSON is for vault storage and text preview only.

## Confirmation, overlap and withdrawal
One SHA-256 identifies an original even if renamed. Validate all pages and rows, explicitly exclude unwanted rows, choose matches and recheck. Exclusions are kept as evidence and make the batch partial. Running comparisons restart after excluded rows; full balance and coverage claims are withheld. Missing balances remain unverified. The preview fingerprint covers decisions, corrected rows, candidates and statement overlaps. Confirmation reparses and rechecks against the current ledger before writing.

[Overlap](backend/app/finance/overlap.py) compares same-account, same-day, signed amounts against active entries. Unique matching descriptions with corroborating reference or running balance and no conflict are proposed as links; the preview allows a separate record instead. The preceding row provides additional context. Date and amount alone require a decision. Each event can be used only once in a batch. Changed dates, amounts and descriptions can defeat matching: review rather than treating this as cross-account reconciliation.

Only complete active imports with declared date ranges count toward daily coverage. The calendar reports missing and overlapping days by month from account opening within the year, including future months. It does not infer coverage from first/last transactions. Undo retains evidence and reverses only orphaned imported events. Reprocess after undo for a new revision; uploading another version alone never changes the ledger.

## Awaiting representative fixtures
No bank-specific layout is certified. HDFC, ICICI, SBI, Axis, Kotak Mahindra and IDFC FIRST need representative sanitised statement fixtures. Use the generic layouts or mapped spreadsheet fallback. Arbitrary complex PDF tables, handwriting, other languages, payroll, tax certificates and government reports have no dedicated extraction support here.
