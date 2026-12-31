"""Versioned, user-confirmed payroll evidence and reversible bank settlements."""

import json
from datetime import date

from sqlalchemy import Connection

from app.finance import ledger, vault
from app.finance.classification import current, replace
from app.finance.ledger import Row
from app.finance.pay_schema import FIELDS, IDENTITY, SLIP, Employer, PayLink, PayRecord
from app.finance.reconciliation import parts
from app.finance.schemas import Problem, Undo, amount, period


def employer(con: Connection, body: Employer) -> Row:
    if body.ends and body.ends < body.starts:
        raise Problem("Employment cannot end before it starts.")
    number = body.employer
    if number:
        if not con.exec_driver_sql(
            "SELECT 1 FROM current_employers WHERE employer=? AND id=?",
            (number, body.id),
        ).first():
            raise Problem("Employer changed. Refresh before editing.")
        if con.exec_driver_sql(
            """SELECT 1 FROM active_pay WHERE employer=? AND kind='Payslip'
            AND day NOT BETWEEN ? AND ?""",
            (
                number,
                body.starts.isoformat(),
                body.ends.isoformat() if body.ends else "9999-12-31",
            ),
        ).first():
            raise Problem("The revised dates exclude a confirmed payslip.")
    else:
        number = con.exec_driver_sql(
            "INSERT INTO employers DEFAULT VALUES RETURNING id"
        ).scalar_one()
    if con.exec_driver_sql(
        """SELECT 1 FROM current_employers WHERE employer<>? AND
        ((tan<>'' AND tan=?) OR lower(name)=lower(?)) AND employee_id=? AND
        starts<=? AND coalesce(ends,'9999-12-31')>=?""",
        (
            number,
            body.tan,
            body.name,
            body.employee_id,
            body.ends.isoformat() if body.ends else "9999-12-31",
            body.starts.isoformat(),
        ),
    ).first():
        raise Problem("This employment already exists for these dates.")
    revision = con.exec_driver_sql(
        """INSERT INTO employer_revisions(employer,name,tan,employee_id,starts,ends)
        VALUES(?,?,?,?,?,?) RETURNING id""",
        (
            number,
            body.name,
            body.tan,
            body.employee_id,
            body.starts.isoformat(),
            body.ends.isoformat() if body.ends else None,
        ),
    ).scalar_one()
    ledger.audit(con, "employer", {"employer": number, "revision": revision})
    return {"employer": number, "id": revision}


def kinds(year: str) -> list[str]:
    excluded = "Form 13" if year == "FY_2025_26" else "Form 16"
    return [k for k in FIELDS if not k.startswith(excluded)]


def validate(body: PayRecord) -> dict[str, int]:
    if period(body.day) != body.period or body.kind not in kinds(body.period):
        raise Problem("Choose the correct form and recognition date for this year.")
    if set(body.identity) - set(IDENTITY) or any(
        len(v) > 150 for v in body.identity.values()
    ):
        raise Problem("Check the document identity fields.")
    allowed = set(FIELDS[body.kind])
    slip = body.kind == "Payslip"
    if slip:
        allowed.update("YTD " + key for key in SLIP)
    if not body.values or set(body.values) - allowed:
        raise Problem("Enter applicable amounts only. Leave unknown amounts blank.")
    values = {key: amount(value) for key, value in body.values.items()}
    if any(v < 0 for v in values.values()):
        raise Problem("Use positive amounts for earnings and deductions.")
    if slip:
        if (
            not {"Gross salary", "Net salary"} <= values.keys()
            or not values["Gross salary"]
        ):
            raise Problem(
                "Enter this month’s gross and net pay. YTD is not monthly pay."
            )
        gap = values["Gross salary"] - values["Net salary"]
        if gap < 0 or values.get("Total deductions", gap) != gap:
            raise Problem(
                "Gross less total deductions must equal net pay. Check the monthly column."
            )
    if body.prior and (
        not {"Prior salary included", "Prior TDS included"}.intersection(values)
        or len(set(body.prior)) != len(body.prior)
    ):
        raise Problem(
            "Enter the prior salary or TDS included and select each prior employer once."
        )
    for key, total in [
        ("Prior salary included", "Gross salary"),
        ("Prior TDS included", "TDS"),
    ]:
        if key in values and (total not in values or values[key] > values[total]):
            raise Problem(
                "Prior amounts must be included in, and no greater than, the reported totals."
            )
    if not body.source and not body.note.strip():
        raise Problem("Describe the source for this manual entry.")
    return values


def withdraw(con: Connection, record: int, body: Undo) -> None:
    if (
        not body.confirm
        or not con.exec_driver_sql(
            "SELECT 1 FROM active_pay WHERE id=?", (record,)
        ).first()
    ):
        raise Problem("Confirm an active payroll record.")
    if con.exec_driver_sql(
        "SELECT 1 FROM active_pay_links WHERE slip=?", (record,)
    ).first():
        raise Problem("Unlink the bank credit before changing the payslip.")
    con.exec_driver_sql(
        "INSERT INTO pay_withdrawals(record,reason) VALUES(?,?)", (record, body.reason)
    )
    ledger.audit(con, "withdraw_pay", {"record": record, "reason": body.reason})


def save(con: Connection, body: PayRecord, extraction: Row) -> Row:
    values = validate(body)
    day = body.day.isoformat()
    job = con.exec_driver_sql(
        "SELECT * FROM current_employers WHERE employer=? AND id=?",
        (body.employer, body.employer_revision),
    ).first()
    if not job or (
        body.kind == "Payslip" and (day < job.starts or job.ends and day > job.ends)
    ):
        raise Problem("Check employer revision and employment dates.")
    if (
        extraction.get("kind")
        and extraction["kind"] != body.kind
        and not body.note.strip()
    ):
        raise Problem(
            "The detected form differs. Check the record type and explain any override in the source note."
        )
    version = body.source.version if body.source else None
    if version:
        vault.original(con, version)
    if body.replaces:
        if not con.exec_driver_sql(
            "SELECT 1 FROM active_pay WHERE id=? AND employer=? AND period=?",
            (body.replaces, body.employer, body.period),
        ).first():
            raise Problem("The record changed. Refresh before correcting.")
        withdraw(
            con, body.replaces, Undo(reason="Replaced by correction", confirm=True)
        )
    if (
        version
        and con.exec_driver_sql(
            """SELECT 1 FROM active_pay p JOIN versions v ON p.version=v.id
        WHERE v.document=(SELECT document FROM versions WHERE id=?)""",
            (version,),
        ).first()
    ):
        raise Problem(
            "This document already supports a record. Correct that record instead."
        )
    for prior in body.prior:
        if not con.exec_driver_sql(
            "SELECT 1 FROM current_employers WHERE employer=? AND starts<?",
            (prior, job.starts),
        ).first():
            raise Problem("Choose an earlier employer for prior pay.")
    for existing in con.exec_driver_sql(
        "SELECT kind,day FROM active_pay WHERE employer=? AND period=?",
        (body.employer, body.period),
    ):
        same = existing.kind == body.kind
        if body.kind == "Deduction proof":
            # Each receipt contributes to the substantiated total. The vault
            # identity check above prevents reuse of the same document.
            continue
        if body.kind == "Payslip":
            same = same and existing.day[:7] == day[:7]
        elif body.kind in ("Form 16A", "Form 131"):
            same = (
                same and (int(existing.day[5:7]) - 1) // 3 == (body.day.month - 1) // 3
            )
        elif body.kind.startswith("Form 16") and existing.kind in (
            "Form 16",
            "Form 16 Part A",
            "Form 16 Part B",
        ):
            same = same or "Form 16" in (body.kind, existing.kind)
        if same:
            raise Problem(
                "An active record already covers this period. Correct it instead."
            )
    details = {"identity": body.identity, "prior": body.prior, "note": body.note}
    record = con.exec_driver_sql(
        """INSERT INTO pay_records(employer,employer_revision,day,period,kind,version,replaces,details,extraction)
        VALUES(?,?,?,?,?,?,?,?,?) RETURNING id""",
        (
            body.employer,
            job.id,
            day,
            body.period,
            body.kind,
            version,
            body.replaces,
            json.dumps(details),
            json.dumps(extraction),
        ),
    ).scalar_one()
    con.exec_driver_sql(
        "INSERT INTO pay_components(record,field,amount) VALUES(?,?,?)",
        [(record, k, v) for k, v in values.items()],
    )
    ledger.audit(con, "confirm_pay", {"record": record}, body.period)
    return {"id": record}


def detail(con: Connection, number: int) -> Row:
    item = (
        con.exec_driver_sql(
            """SELECT p.*,v.filename,v.digest,d.deleted,w.reason FROM pay_records p
        LEFT JOIN versions v ON p.version=v.id LEFT JOIN vault d ON d.id=v.document
        LEFT JOIN pay_withdrawals w ON w.record=p.id WHERE p.id=?""",
            (number,),
        )
        .mappings()
        .first()
    )
    if not item:
        raise Problem("Unknown employment evidence.")
    return {
        **{k: v for k, v in item.items() if k != "details"},
        "job": dict(
            con.exec_driver_sql(
                "SELECT * FROM employer_revisions WHERE id=?",
                (item["employer_revision"],),
            )
            .mappings()
            .one()
        ),
        **json.loads(item["details"]),
        "extraction": json.loads(item["extraction"]),
        "values": {
            r.field: str(r.amount)
            for r in con.exec_driver_sql(
                "SELECT * FROM pay_components WHERE record=?", (number,)
            )
        },
    }


def slip_data(con: Connection, slip: int) -> Row:
    row = (
        con.exec_driver_sql(
            """SELECT p.day,p.period,e.name,g.amount gross,n.amount net FROM active_pay p
        JOIN current_employers e ON e.employer=p.employer
        JOIN pay_components g ON g.record=p.id AND g.field='Gross salary'
        JOIN pay_components n ON n.record=p.id AND n.field='Net salary'
        WHERE p.kind='Payslip' AND p.id=?""",
            (slip,),
        )
        .mappings()
        .first()
    )
    if not row:
        raise Problem("Choose an active payslip.")
    return dict(row)


def credits(con: Connection, slip: int) -> list[Row]:
    data = slip_data(con, slip)
    rows = []
    for r in con.exec_driver_sql("""SELECT j.event,j.id,j.amount,j.day,j.description,j.reference,j.notes,j.treatment,j.batch,a.name
        FROM current_entries j JOIN accounts a ON a.id=j.account
        WHERE a.kind='Bank' AND NOT a.archived AND j.amount>0 AND j.treatment IN ('Unclassified','Income','Adjustment')
        AND NOT EXISTS(SELECT 1 FROM active_matches m WHERE m.credit=j.event OR m.debit=j.event)
        AND NOT EXISTS(SELECT 1 FROM active_pay_links l WHERE l.event=j.event)
        ORDER BY j.day DESC,j.id DESC""").mappings():
        days = abs(
            (date.fromisoformat(r["day"]) - date.fromisoformat(data["day"])).days
        )
        named = data["name"].casefold() in r["description"].casefold()
        exact = data["net"] == r["amount"]
        rows.append(
            {
                **r,
                "amount": str(r["amount"]),
                "difference": str(r["amount"] - data["net"]),
                "days": days,
                "named": named,
                "exact": exact,
            }
        )
    return sorted(rows, key=lambda x: (not x["exact"], not x["named"], x["days"]))


def link(con: Connection, body: PayLink) -> Row:
    data = slip_data(con, body.slip)
    r = current(con, body)
    if con.exec_driver_sql(
        "SELECT 1 FROM active_pay_links WHERE slip=?", (body.slip,)
    ).first():
        raise Problem("This payslip is already matched.")
    if (
        r["kind"] != "Bank"
        or r["amount"] != data["net"]
        or r["amount"] <= 0
        or r["treatment"] not in ("Unclassified", "Income", "Adjustment")
    ):
        raise Problem("Choose a bank credit matching the net pay exactly.")
    # Replace a net credit, never add another movement. Charges are payroll
    # withholding, not inferred expenses or confirmed tax credits.
    lines: list[tuple[str, str | None, int]] = [("Income", "Salary", -data["gross"])]
    if data["gross"] != data["net"]:
        lines.append(
            ("Clearing:Payroll", "Payroll deductions", data["gross"] - data["net"])
        )
    entry = replace(con, r, "Income", lines, "Confirmed net salary credit")
    number = con.exec_driver_sql(
        "INSERT INTO pay_links(slip,event,original,entry) VALUES(?,?,?,?) RETURNING id",
        (body.slip, r["event"], r["id"], entry),
    ).scalar_one()
    ledger.audit(
        con,
        "salary_link",
        {"link": number, "slip": body.slip, "event": r["event"]},
        data["period"],
    )
    return {"id": number}


def unlink(con: Connection, number: int, body: Undo) -> None:
    match = con.exec_driver_sql(
        """SELECT l.*,j.treatment FROM active_pay_links l JOIN journal j ON l.original=j.id WHERE l.id=?""",
        (number,),
    ).first()
    if not match or not body.confirm:
        raise Problem("Confirm an active payroll match.")
    r = dict(
        con.exec_driver_sql("SELECT * FROM current_entries WHERE id=?", (match.entry,))
        .mappings()
        .one()
    )
    con.exec_driver_sql(
        "INSERT INTO pay_unlinks(link,reason) VALUES(?,?)", (number, body.reason)
    )
    restored = replace(con, r, match.treatment, parts(con, match.original), body.reason)
    con.exec_driver_sql(
        """INSERT INTO review_flags(entry,flagged) SELECT ?,flagged FROM review_flags WHERE entry=? ORDER BY id DESC LIMIT 1""",
        (restored, match.original),
    )
    ledger.audit(con, "salary_unlink", {"link": number, "reason": body.reason})
