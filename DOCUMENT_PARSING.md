# Document ingestion — planned
No supported financial layouts yet. Start with reusable CSV/XLSX mapping (dates, debit/credit or signed amounts, references, balances). HDFC, ICICI, SBI, Axis, Kotak Mahindra and IDFC FIRST PDF layouts await representative sanitised fixtures. Collect card, payslip, certificate, challan and government samples separately.

Validate magic, size, page count and decompression bounds. Hash originals, detect exact duplicates, encrypt, identify layout and period. Keep PDF passwords ephemeral. Extract text/tables before isolated local OCR. Preserve original text, page/row, batch, parser version, confidence and edits. Validate opening + credits − debits = closing and running balances; use liability rules for cards. Preview and confirm atomically. Explicit subsets only for partial imports. Reprocessing versions the results. Undo reverses contributions without erasing other evidence.

Match overlaps one-to-one by account, references, direction, narration, balances and neighbouring rows. Ambiguity enters review. Do not discard identical legitimate purchases. Several sources may support one financial event.
