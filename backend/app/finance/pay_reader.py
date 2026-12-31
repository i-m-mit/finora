"""Conservative label/value extraction, with page and line evidence for review."""

import re
from datetime import datetime

from app.finance.ledger import Row
from app.finance.pay_schema import FIELDS, IDENTITY, SLIP
from app.finance.schemas import Problem, amount

ALIASES = {
    "basic pay": "Basic salary",
    "salary for the month of": "Date",
    "pay month": "Date",
    "net salary payable": "Net salary",
    "total gross earnings": "Gross salary",
    "tax deducted": "TDS",
    "amount paid/credited": "Amount paid",
    "tax deducted and deposited": "TDS",
    "name of employee": "Employee",
    "name of employer": "Employer",
    "pan of employee": "PAN",
    "tan of employer": "TAN",
    "pan of the employee": "PAN",
    "tan of the deductor": "TAN",
    "basic": "Basic salary",
    "house rent allowance": "HRA",
    "other allowance": "Other allowances",
    "incentive": "Incentives",
    "gross earnings": "Gross salary",
    "gross pay": "Gross salary",
    "income tax": "TDS",
    "income tax deducted": "TDS",
    "tax deducted at source": "TDS",
    "total tax deducted": "TDS",
    "net pay": "Net salary",
    "total earnings": "Gross salary",
    "provident fund": "Employee PF",
    "employee epf": "Employee PF",
    "employer epf": "Employer PF",
    "employer name": "Employer",
    "deductor": "Employer",
    "employee name": "Employee",
    "deductee": "Employee",
    "financial year": "Year",
    "tax year": "Year",
    "employment start": "From",
    "employment end": "Through",
    "pay date": "Date",
    "salary month": "Date",
    "pay period": "Date",
    "payment date": "Date",
    "other income reported to employer": "Other income",
    "income chargeable under the head salaries": "Income chargeable under salary",
    "tax calculation": "Tax calculated",
    "previous employer salary": "Prior salary included",
    "previous employer tds": "Prior TDS included",
    "cess": "Health and education cess",
}
for group in [*FIELDS.values(), IDENTITY, ("Date",)]:
    ALIASES.update({key.casefold(): key for key in group})
LABELS = "|".join(re.escape(k) for k in sorted(ALIASES, key=len, reverse=True))
PAIR = re.compile(
    rf"^(?:(ytd|mtd) +)?({LABELS})(?: +\b(ytd|mtd))?(?: *[:=|] *| +)(.+)$", re.I
)
NUMBER = re.compile(
    r"(?:₹|INR|Rs\.?)? *(-?(?:\d+|\d{1,3}(?:,\d{2})*,\d{3}|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2})?)",
    re.I,
)


def business_date(value: str) -> str:
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%B %Y", "%b %Y", "%Y-%m"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    return ""


# Headers determine column order; do not infer which amount is larger.
HEADER = re.compile(
    r"^(?:(?:components?|particulars|description|earnings|deductions) *[| ]+)?"
    r"(mtd|ytd|monthly|current|month to date|year to date)(?: *[| ]+"
    r"(mtd|ytd|monthly|current|month to date|year to date))?$",
    re.I,
)


def read_pay(data: Row) -> Row:
    fields: dict[str, str] = {}
    evidence: list[Row] = []
    conflicts = set()
    warnings = []
    headings: set[str] = set()

    def record(key: str, value: str) -> None:
        if key in fields and fields[key] != value:
            conflicts.add(key)
        fields[key] = value

    for page, method, lines in data["pages"]:
        layout: tuple[bool, ...] = ()
        for n, (raw, confidence) in enumerate(lines, 1):
            line = " ".join(raw.split())
            if len(line) > 2000 or len(evidence) >= 3000:
                raise Problem("Split this document into shorter payroll records.")
            if not line:
                continue
            evidence.append(
                {
                    "page": page,
                    "line": n,
                    "method": method,
                    "confidence": confidence,
                    "text": line,
                }
            )
            form = re.search(r"\bform *(?:no\.? *)?(16A|16|130|131)\b", line, re.I)
            if form:
                headings.add("Form " + form[1].upper())
            if part := re.search(r"\bpart[ -]+([AB])\b", line, re.I):
                headings.add("Part " + part[1].upper())
            if re.search(r"\b(?:pay|salary) *slip\b", line, re.I):
                headings.add("Payslip")
            if header := HEADER.fullmatch(line.replace("-", " ")):
                layout = tuple(
                    x.lower() in ("ytd", "year to date") for x in header.groups() if x
                )
                continue
            match = PAIR.fullmatch(line)
            if not match:
                continue
            prefix, label, suffix, value = match.groups()
            label = ALIASES[label.casefold()]
            if label in IDENTITY:
                record(label, value[:150])
            elif label == "Date":
                if day := business_date(value):
                    record("Date", day)
                else:
                    warnings.append("Check the recognition date.")
            else:
                columns = [x.strip() for x in value.split("|")]
                basis = (prefix or suffix or "").lower()
                if (
                    len(layout) == 2
                    and not basis
                    and len(columns) == 1
                    and label in SLIP
                ):
                    pair = re.fullmatch(r"([0-9,.]+) +([0-9,.]+)", value)
                    if pair:
                        columns = list(pair.groups())
                if (
                    (
                        not basis
                        and label in SLIP
                        and layout
                        and (
                            len(layout) != len(columns)
                            or len(set(layout)) != len(layout)
                        )
                    )
                    or len(columns) > 2
                    or len(columns) == 2
                    and (basis or label not in SLIP)
                ):
                    warnings.append(f"Check columns for {label}.")
                    continue
                for i, col in enumerate(columns):
                    number = NUMBER.fullmatch(col)
                    ytd = (
                        layout[i]
                        if layout and not basis and label in SLIP
                        else (i == 1 or basis == "ytd")
                    )
                    key = ("YTD " if ytd else "") + label
                    if number:
                        money = number[1].replace(",", "")
                        amount(money)
                        record(key, money)
                    else:
                        warnings.append(f"Check {key}; amount not recognised.")
    for key in sorted(conflicts):
        fields.pop(key)
        warnings.append(f"Multiple values for {key}. Enter the correct figure.")
    kinds = {x for x in headings if x in FIELDS}
    kind = next(iter(kinds)) if len(kinds) == 1 else ""
    parts = headings & {"Part A", "Part B"}
    if kind == "Form 16" and len(parts) == 1:
        kind += " " + next(iter(parts))
    if not fields:
        warnings.append(
            "No labelled values detected. Transcribe from the source or enter manually."
        )
    return {
        "kind": kind,
        "day": fields.pop("Date", ""),
        "identity": {k: fields.pop(k) for k in IDENTITY if k in fields},
        "values": fields,
        "warnings": list(dict.fromkeys(warnings)),
        "lines": evidence,
        "parser": "employment-1",
    }
