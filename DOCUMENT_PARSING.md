# Document ingestion
## Generic statement reader · generic-1
Use UTF-8 CSV (optional BOM; delimiter detection for comma, tab, semicolon or pipe) or a values-only, unprotected XLSX with one standard sheet at xl/worksheets/sheet1.xml. Date cells support 1900-system whole-day Excel serials or numeric text dates in the selected order, including ISO dates. Use plain numeric values for money, at most two fractional digits. Signed charges are negative unless inverted. Alternatively map a debit/credit indicator or distinct positive debit and credit columns. Card statement balances use positive debt.

Limits: 4 MB input, 5,000 nonblank records after a header in rows 1–100, 5,100 physical rows, 80 columns, 2,000 characters per cell. XLSX: 200 ZIP entries, 16 MB expanded, 8 MB resolved cell text. Formulas, spreadsheet errors, 1904 date mode, macros and external link parts are unsupported. No workbook code or external links are executed.

Inspect columns, map transaction date, description and money, optionally add reference, value date and running balance. Set newest-first for reverse order. Optional statement opening and closing must be supplied together. When available, opening is compared to recorded activity before the first day (including that day's opening entry); running and closing amounts must reconcile. Missing balances remain unverified. Files containing only part of the first day's activity may need review. All nonblank records must pass; remove extraneous footers before selecting the file.

Preview is read-only. Edit cells and recheck before confirming. Confirmation reparses the original and checks the preview fingerprint, all balances and the original-byte digest again in one transaction. Save the column mapping per account and header signature if desired. Amounts from imported rows affect positions, but all rows start as Unclassified, never as assumed income. Check for overlapping statements manually. Original bytes and per-row evidence survive corrections and reversals.

## Planned · Phase 3
HDFC, ICICI, SBI, Axis, Kotak Mahindra and IDFC FIRST PDF layouts await representative sanitised fixtures. Collect card, payslip, certificate, challan and government samples separately.

Validate magic, size, page count and decompression bounds. Hash originals, detect exact duplicates, encrypt, identify layout and period. Keep PDF passwords ephemeral. Extract text/tables before isolated local OCR. Preserve original text, page/row, batch, parser version, confidence and edits. Validate opening + credits − debits = closing and running balances; use liability rules for cards. Preview and confirm atomically. Explicit subsets only for partial imports. Reprocessing versions the results. Undo reverses contributions without erasing other evidence.

Match overlaps one-to-one by account, references, direction, narration, balances and neighbouring rows. Ambiguity enters review. Do not discard identical legitimate purchases. Several sources may support one financial event.
