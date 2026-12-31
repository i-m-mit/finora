"""Preview and confirmation share the same deterministic parser and validations."""

import hashlib
import json
import re
from datetime import date, datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import Connection

from app.finance.ledger import Row, account, audit, record
from app.finance.schemas import Entry, Import, Mapping, Problem, Split, amount, period
from app.finance.sheets import decode, read

VERSION = "generic-1"


def money(value: str) -> int:
    raw = value.strip().replace("₹", "").strip()
    if raw.startswith("(") and raw.endswith(")"):
        raw = "-" + raw[1:-1]
    if "," in raw and not re.fullmatch(
        r"-?(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3})(?:\.\d{1,2})?", raw
    ):
        raise Problem("Check the grouping of digits.")
    return amount(raw.removeprefix("+").replace(",", ""))


def rupees(n: int) -> str:
    return ("-" if n < 0 else "") + f"{abs(n) // 100}.{abs(n) % 100:02d}"


def parse_day(raw: str, fmt: str, excel: bool) -> date:
    try:
        if excel and re.fullmatch(r"[0-9]{5}(?:\.0+)?", raw):
            return date(1899, 12, 30) + timedelta(days=int(raw[:5]))
        cleaned = raw.replace("-", "/").replace(".", "/")
        pattern = {"DMY": "%d/%m/%Y", "MDY": "%m/%d/%Y", "YMD": "%Y/%m/%d"}[fmt]
        if re.match(r"^\d{4}/", cleaned):
            pattern = "%Y/%m/%d"
        return datetime.strptime(cleaned, pattern).date()
    except ValueError:
        raise Problem("Check the date and date order.") from None


def signed(row: list[str], m: Mapping) -> int:
    if m.amount is not None:
        value = money(row[m.amount])
        if m.direction is not None:
            side = row[m.direction].strip().upper()
            if side not in ("D", "DR", "DEBIT", "C", "CR", "CREDIT"):
                raise Problem("Expected a debit or credit indicator.")
            value = abs(value) * (-1 if side in ("D", "DR", "DEBIT") else 1)
        elif m.invert:
            value = -value
        return value
    assert m.debit is not None and m.credit is not None
    debit = money(row[m.debit].strip() or "0")
    credit = money(row[m.credit].strip() or "0")
    if debit < 0 or credit < 0 or bool(debit) == bool(credit):
        raise Problem("Supply exactly one positive debit or credit.")
    return credit - debit


def validate_mapping(m: Mapping, width: int) -> None:
    columns = [v for v in m.model_dump().values() if type(v) is int]
    if len(set(columns)) != len(columns) or any(not 0 <= v < width for v in columns):
        raise Problem("Map each field to a distinct, available column.")
    if m.amount is None:
        if m.debit is None or m.credit is None or m.direction is not None or m.invert:
            raise Problem("Map a signed amount or separate debit and credit columns.")
    elif (
        m.debit is not None
        or m.credit is not None
        or (m.invert and m.direction is not None)
    ):
        raise Problem("Choose only one amount format.")
    if (m.opening is None) != (m.closing is None):
        raise Problem("Supply both statement balances, or neither.")


def process(con: Connection, body: Import) -> Row:
    acct = account(con, body.account)
    raw = decode(body.data, 4_000_000)
    digest = hashlib.sha256(raw).hexdigest()
    previous = con.exec_driver_sql(
        "SELECT id FROM batches WHERE digest=?", (digest,)
    ).first()
    if previous:
        raise Problem(f"Duplicate file. Already imported in batch {previous.id}.")
    source = read(raw, body.filename)
    header = source.get(body.header, [])
    if len(header) < 2:
        raise Problem("Select the header row with at least two columns.")
    signature = hashlib.sha256(json.dumps(header).encode()).hexdigest()
    data = [
        (n, r)
        for n, r in sorted(source.items())
        if n > body.header and any(c.strip() for c in r)
    ]
    if not 1 <= len(data) <= 5000:
        raise Problem("Select a header followed by 1–5,000 records.")
    m = body.mapping
    if not m:
        saved = con.exec_driver_sql(
            "SELECT mapping FROM mappings WHERE account=? AND signature=?",
            (body.account, signature),
        ).scalar()
        return {
            "headers": header,
            "sample": data[0][1],
            "saved": json.loads(saved) if saved else None,
        }
    validate_mapping(m, len(header))
    if body.corrections.keys() - {n for n, _ in data}:
        raise Problem("Correct only rows included in the preview.")
    card = acct["kind"] == "Card"
    factor = -1 if card else 1
    running = amount(m.opening) * factor if m.opening is not None else None
    opening = running
    if m.reverse:
        data.reverse()
    rows: list[Row] = []
    prepared: list[tuple[Entry, int, Row]] = []
    inflow = outflow = 0
    last: date | None = None
    excel = body.filename.lower().endswith(".xlsx")
    for n, original in data:
        cells = original + [""] * (len(header) - len(original))
        patch = body.corrections.get(n, {})
        out: Row = {
            "row": n,
            "day": cells[m.day],
            "description": cells[m.description],
            "amount": "",
            "error": "",
            "reference": "",
        }
        rows.append(out)
        try:
            if len(cells) > len(header) and any(cells[len(header) :]):
                raise Problem("Extra columns. Check your header row.")
            for col, replacement in patch.items():
                if (
                    not re.fullmatch(r"0|[1-9][0-9]?", col)
                    or int(col) >= len(header)
                    or len(replacement) > 2000
                    or "\x00" in replacement
                ):
                    raise Problem("Invalid cell correction.")
                cells[int(col)] = replacement
            day = parse_day(cells[m.day].strip(), m.date_format, excel)
            year = period(day)
            if day.isoformat() < acct["opened"]:
                raise Problem("Date before account opening.")
            if last and day < last:
                raise Problem("Rows are out of order. Check newest-first.")
            last = day
            value = signed(cells, m)
            ref = cells[m.reference].strip() if m.reference is not None else ""
            value_day = (
                parse_day(cells[m.value_date].strip(), m.date_format, excel).isoformat()
                if m.value_date is not None and cells[m.value_date].strip()
                else None
            )
            entry = Entry(
                account=body.account,
                day=day,
                description=cells[m.description],
                amount=rupees(value),
                reference=ref,
                treatment="Unclassified",
                splits=[Split(category="Unknown", amount=rupees(abs(value)))],
            )
            entry.checked()
            out.update(
                day=day.isoformat(),
                description=entry.description,
                amount=str(value),
                reference=ref,
                period=year,
            )
            actual = money(cells[m.balance]) * factor if m.balance is not None else None
            if running is None and actual is not None:
                opening = running = actual - value
            if running is not None:
                running += value
                if actual is not None and running != actual:
                    raise Problem("Running balance does not match this movement.")
            inflow += max(value, 0)
            outflow += max(-value, 0)
            prepared.append(
                (
                    entry,
                    n,
                    {
                        "original": original,
                        "corrections": patch,
                        "value_date": value_day,
                        "parsed": entry.model_dump(mode="json"),
                        "balance": str(actual * factor) if actual is not None else None,
                    },
                )
            )
        except (Problem, ValidationError) as exc:
            out["error"] = (
                str(exc)
                if isinstance(exc, Problem)
                else "Check description and reference lengths."
            )
        out["cells"] = cells
    issues = []
    if m.closing is not None and running != factor * amount(m.closing):
        issues.append(
            "Opening balance and movements do not match the stated closing balance."
        )
    if m.closing is not None and m.balance is not None and last and rows[-1]["error"]:
        issues.append("Correct the running balances before confirming.")
    if prepared and opening is not None:
        prior = sum(
            int(r.amount)
            for r in con.exec_driver_sql(
                """SELECT amount FROM current_entries
            WHERE account=? AND (day<? OR (day=? AND treatment='Opening'))""",
                (
                    body.account,
                    prepared[0][0].day.isoformat(),
                    prepared[0][0].day.isoformat(),
                ),
            )
        )
        if prior != opening:
            issues.append(
                "Statement opening differs from the recorded balance. Check earlier activity or the opening balance."
            )
    # Hash the preview inputs, including corrections. Revalidate against the live ledger on confirm.
    token = hashlib.sha256(
        (
            VERSION
            + digest
            + body.model_dump_json(exclude={"data", "confirm", "remember"})
        ).encode()
    ).hexdigest()
    result: Row = {
        "rows": rows,
        "issues": issues,
        "inflow": str(inflow),
        "outflow": str(outflow),
        "opening": str(opening * factor) if opening is not None else None,
        "closing": str(running * factor) if running is not None else None,
        "token": token if len(prepared) == len(rows) and not issues else None,
    }
    if body.confirm is None:
        return result
    if body.confirm != result["token"]:
        raise Problem("Recheck the preview and resolve all errors before confirming.")
    mapping = {"columns": m.model_dump(), "header": header, "row": body.header}
    batch = con.exec_driver_sql(
        """INSERT INTO batches(account,digest,filename,original,mapping,parser)
         VALUES(?,?,?,?,?,?) RETURNING id""",
        (body.account, digest, body.filename, raw, json.dumps(mapping), VERSION),
    ).scalar_one()
    for entry, n, evidence in prepared:
        record(con, entry, batch=batch, row=n, evidence=evidence)
    if body.remember:
        con.exec_driver_sql(
            "INSERT INTO mappings VALUES(?,?,?) ON CONFLICT(account,signature) DO UPDATE SET mapping=excluded.mapping",
            (
                body.account,
                signature,
                m.model_dump_json(exclude={"opening", "closing"}),
            ),
        )
    audit(con, "import", {"batch": batch, "count": len(rows)})
    return {
        "batch": batch,
        "count": len(rows),
        "periods": sorted({r["period"] for r in rows}),
    }
