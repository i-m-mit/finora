"""Generic statement layouts. Unknown lines become review rows, never silent skips."""

import re
from typing import Any

from app.finance.schemas import Problem
from app.finance.sheets import check_row

DAY = r"\d{1,4}[./-]\d{1,2}[./-]\d{2,4}"
CASH = r"[+-]?(?:₹\s*)?[\d,]+(?:\.\d{1,2})?"
LABELS = {
    "bank": "institution",
    "bank name": "institution",
    "issuer": "institution",
    "account holder": "holder",
    "account type": "account_type",
    "account number": "suffix",
    "card number": "suffix",
    "opening balance": "opening",
    "closing balance": "closing",
    "statement period": "range",
    "employer": "employer",
    "statement date": "statement_date",
    "payment due date": "payment_due",
    "total amount due": "total_due",
    "minimum amount due": "minimum_due",
    "credit limit": "credit_limit",
}
HEADERS = {
    "date description amount": ["Date", "Description", "Amount"],
    "date description amount balance": ["Date", "Description", "Amount", "Balance"],
    "date description debit credit balance": [
        "Date",
        "Description",
        "Debit",
        "Credit",
        "Balance",
    ],
    "date description amount dr/cr": ["Date", "Description", "Amount", "Dr/Cr"],
}


# Labels describe the source line only; they are not ledger or tax decisions.
CARD_TYPES = (
    (
        r"\b(?:credit card payment|payment received|bill payment|autopay)\b",
        "Bill payment",
    ),
    (r"\breversal\b", "Reversal"),
    (r"\brefund\b", "Refund"),
    (r"\bcash\s*back\b", "Cashback"),
    (r"\b(?:cgst|sgst|igst|gst)\b", "GST"),
    (r"\bprocessing fee", "Processing fee"),
    (r"\bannual fee", "Annual fee"),
    (r"\bemi\b.*\binterest\b|\binterest\b.*\bemi\b", "EMI interest"),
    (r"\bemi\b.*\bprincipal\b|\bprincipal\b.*\bemi\b", "EMI principal"),
    (r"\b(?:purchase|pos)\b", "Purchase"),
)


def card_activity(description: str) -> str:
    return next(
        (
            label
            for pattern, label in CARD_TYPES
            if re.search(pattern, description, re.I)
        ),
        "Needs review",
    )


def columns(line: str) -> list[str] | None:
    if "|" in line:
        fields = [c.strip() for c in line.split("|")]
        if (
            fields[0].lower() in ("date", "transaction date", "txn date")
            and len(fields) >= 3
        ):
            return fields
    return HEADERS.get(" ".join(line.lower().split()))


def parse_line(line: str, header: list[str]) -> list[str]:
    if "|" in line:
        return [v.strip() for v in line.split("|")]
    if header in HEADERS.values():
        tail = CASH
        if "Debit" in header:
            tail = rf"({CASH}|-)\s+({CASH}|-)\s+({CASH})"
        elif "Balance" in header:
            tail = rf"({CASH})\s+({CASH})"
        elif "Dr/Cr" in header:
            tail = rf"({CASH})\s+(CR|DR)"
        else:
            tail = rf"({CASH})"
        match = re.fullmatch(rf"({DAY})\s+(.+?)\s+{tail}", line, re.I)
        if match:
            return [("" if x == "-" else x) for x in match.groups()]
    return [line]


def statement_rows(
    pages: list[tuple[int, str, list[tuple[str, int]]]],
) -> dict[str, Any]:
    header: list[str] = []
    source: dict[int, list[str]] = {}
    meta: dict[int, dict[str, Any]] = {}
    details: dict[str, str] = {}
    raw_pages = []
    for page, method, lines in pages:
        raw_pages.append(
            {"page": page, "method": method, "text": "\n".join(v for v, _ in lines)}
        )
        before = len(meta)
        for index, (line, confidence) in enumerate(lines, 1):
            check_row([line])
            detected = columns(line)
            if detected:
                if header and header != detected:
                    raise Problem(
                        "Different table layouts detected. Import each layout separately."
                    )
                check_row(detected)
                source[1] = header = detected
                continue
            label, sep, val = line.partition(":")
            key = LABELS.get(label.strip().lower())
            if key and sep:
                value = val.strip()
                if key == "suffix":
                    value = re.sub(r"\D", "", value)[-4:]
                if key in details and details[key] != value:
                    raise Problem(
                        "Conflicting statement details. Use one statement per file."
                    )
                details[key] = value
                continue
            if not header:
                if re.search(DAY, line) or re.search(r"\d+\.\d{2}", line):
                    raise Problem(
                        "Possible transaction before the table. Check the document or use a spreadsheet."
                    )
                continue
            n = len(source) + 1
            # Explicit continuation markers avoid folding unreadable transactions into narration.
            if (
                line.startswith("... ")
                and len(meta) > before
                and len(source[n - 1]) > 1
                and "Description" in header
                and not re.search(DAY, line)
                and not re.search(r"\d+\.\d{2}", line)
            ):
                col = header.index("Description")
                if col < len(source[n - 1]):
                    source[n - 1][col] += " " + line[4:]
                    check_row(source[n - 1])
                    meta[n - 1]["text"] += "\n" + line
                    meta[n - 1]["confidence"] = min(
                        meta[n - 1]["confidence"], confidence
                    )
                    continue
            cells = parse_line(line, header)
            check_row(cells)
            if n > 5001:
                raise Problem("Split the statement into at most 5,000 rows.")
            source[n] = cells
            meta[n] = {
                "page": page,
                "line": index,
                "text": line,
                "method": method,
                "confidence": confidence,
            }
        if len(meta) == before:
            raise Problem(
                "No readable transaction table on a page. Try OCR or map a CSV/XLSX export."
            )
    layout = (
        "card"
        if "Dr/Cr" in header
        else "debit-credit"
        if "Debit" in header
        else "signed"
    )
    return {
        "rows": source,
        "meta": meta,
        "details": details,
        "pages": raw_pages,
        "parser": f"table-{layout}-1",
    }
