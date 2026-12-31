"""Post balanced events. Never update a previously posted line or original evidence."""

import json
from datetime import date
from typing import Any

from sqlalchemy import Connection, text

from app.finance.schemas import (
    Account,
    Entry,
    Manual,
    Problem,
    Reversal,
    amount,
    period,
)

Row = dict[str, Any]
ACCOUNT_MONEY = ("opening", "credit_limit", "minimum_due", "total_due")
CONTRA = {
    "Opening": "Equity:Opening",
    "Income": "Income",
    "Expense": "Expense",
    "Refund": "Expense",
    "Reimbursement": "Expense",
    "Reversal": "Clearing:Reversals",
    "Loan received": "Liability:Loan",
    "Loan repayment": "Liability:Loan",
    "EMI conversion": "Liability:EMI",
    "EMI instalment": "Liability:EMI",
    "Investment": "Asset:Investments",
    "Redemption": "Asset:Investments",
    "Card payment": "Clearing:Card",
    "Transfer": "Clearing:Transfers",
    "Adjustment": "Clearing:Adjustments",
    "Unclassified": "Clearing:Review",
}


def account(con: Connection, number: int, active: bool = True) -> Row:
    row = (
        con.execute(text("SELECT * FROM accounts WHERE id=:id"), {"id": number})
        .mappings()
        .first()
    )
    if not row or (active and row["archived"]):
        raise Problem("Choose an active account.")
    return dict(row)


def audit(con: Connection, action: str, data: Row, year: str | None = None) -> None:
    con.execute(
        text("INSERT INTO audit_log(action,period,snapshot) VALUES(:a,:p,:s)"),
        {"a": action, "p": year, "s": json.dumps(data, ensure_ascii=False)},
    )


def post(
    con: Connection,
    event: int,
    day: date,
    description: str,
    treatment: str,
    lines: list[tuple[str, str | None, int]],
    reference: str = "",
    notes: str = "",
    reverse: int | None = None,
) -> int:
    if sum(x[2] for x in lines) or len(lines) < 2:
        raise Problem("Cannot post an unbalanced entry.")
    year = period(day)
    entry = int(
        con.exec_driver_sql(
            """INSERT INTO journal(event,day,period,description,reference,notes,treatment,reversal_of)
        VALUES(?,?,?,?,?,?,?,?) RETURNING id""",
            (
                event,
                day.isoformat(),
                year,
                description,
                reference,
                notes,
                treatment,
                reverse,
            ),
        ).scalar_one()
    )
    con.exec_driver_sql(
        "INSERT INTO lines(entry,ledger,category,amount) VALUES (?,?,?,?)",
        [(entry, *line) for line in lines],
    )
    con.exec_driver_sql("UPDATE journal SET posted=1 WHERE id=?", (entry,))
    audit(con, "reverse" if reverse else "post", {"event": event, "entry": entry}, year)
    return entry


def save_account(con: Connection, body: Account, number: int | None = None) -> int:
    year = period(body.opened)
    opening = amount(body.opening) * (-1 if body.kind == "Card" else 1)
    if con.exec_driver_sql(
        "SELECT id FROM accounts WHERE name=? AND id<>?", (body.name, number or 0)
    ).first():
        raise Problem("Use a different account name.")
    attributes = body.model_dump(
        mode="json",
        exclude={
            "name",
            "kind",
            "institution",
            "suffix",
            "opened",
            "archived",
            "version",
        },
    )
    for field in ACCOUNT_MONEY:
        if attributes[field] is not None:
            attributes[field] = amount(attributes[field])
    details = json.dumps(attributes)
    if number is None:
        number = int(
            con.exec_driver_sql(
                """INSERT INTO accounts(name,kind,institution,suffix,opened,details)
            VALUES(?,?,?,?,?,?) RETURNING id""",
                (
                    body.name,
                    body.kind,
                    body.institution,
                    body.suffix,
                    body.opened.isoformat(),
                    details,
                ),
            ).scalar_one()
        )
        if opening:
            event = con.exec_driver_sql(
                "INSERT INTO events(account,evidence) VALUES(?,?) RETURNING id",
                (number, body.model_dump_json()),
            ).scalar_one()
            post(
                con,
                event,
                body.opened,
                "Opening balance",
                "Opening",
                [
                    (f"Account:{number}", None, opening),
                    (CONTRA["Opening"], "Opening balance", -opening),
                ],
            )
    else:
        old = account(con, number, False)
        if (
            old["version"] != body.version
            or old["kind"] != body.kind
            or old["opened"] != body.opened.isoformat()
            or json.loads(old["details"])["opening"] != attributes["opening"]
        ):
            raise Problem(
                "Account changed or opening details differ. Reload before editing."
            )
        con.exec_driver_sql(
            """UPDATE accounts SET name=?,institution=?,suffix=?,details=?,archived=?,version=version+1 WHERE id=?""",
            (body.name, body.institution, body.suffix, details, body.archived, number),
        )
    audit(con, "account", {"id": number, **body.model_dump(mode="json")}, year)
    return number


def reverse(con: Connection, event: int, body: Reversal) -> Row:
    old = (
        con.exec_driver_sql("SELECT * FROM current_entries WHERE event=?", (event,))
        .mappings()
        .first()
    )
    if not old or old["id"] != body.version or old["treatment"] == "Opening":
        raise Problem("Entry cannot be changed. Refresh the ledger.")
    if con.exec_driver_sql(
        "SELECT 1 FROM active_matches WHERE debit=? OR credit=?", (event, event)
    ).first():
        raise Problem("Unlink the match in Review before changing this transaction.")
    if con.exec_driver_sql(
        "SELECT 1 FROM active_pay_links WHERE event=?", (event,)
    ).first():
        raise Problem(
            "Unlink this credit in Employment before changing the transaction."
        )
    account(con, old["account"])
    lines = [
        (r.ledger, r.category, -r.amount)
        for r in con.exec_driver_sql(
            "SELECT * FROM lines WHERE entry=?", (body.version,)
        )
    ]
    post(
        con,
        event,
        date.fromisoformat(old["day"]),
        old["description"],
        old["treatment"],
        lines,
        old["reference"],
        body.reason,
        body.version,
    )
    return dict(old)


def record(
    con: Connection,
    body: Entry,
    *,
    event: int | None = None,
    batch: int | None = None,
    row: int | None = None,
    evidence: Row | None = None,
) -> int:
    signed = body.checked()
    acct = account(con, body.account)
    if body.day.isoformat() < acct["opened"]:
        raise Problem("A transaction cannot predate its account opening balance.")
    if body.treatment == "Card payment" and (acct["kind"] == "Card") != (signed > 0):
        raise Problem("A card payment leaves the bank or reduces the card balance.")
    if body.treatment in ("Reversal", "Reimbursement", "EMI conversion"):
        raise Problem("Confirm this treatment against its original in Review.")
    if body.treatment in ("Loan received", "Loan repayment") and acct["kind"] != "Bank":
        raise Problem("Record loans through a bank account.")
    request_id = str(body.request_id) if isinstance(body, Manual) else None
    original = json.dumps(evidence or body.model_dump(mode="json"), ensure_ascii=False)
    if event is None:
        if request_id:
            previous = con.exec_driver_sql(
                "SELECT id,evidence FROM events WHERE request_id=?", (request_id,)
            ).first()
            if previous:
                prior = json.loads(previous.evidence)
                # 0002/0003 manual requests had no separate financing charges.
                prior.setdefault("interest", "0")
                prior.setdefault("fees", "0")
                if prior != json.loads(original):
                    raise Problem("This request was already used.")
                return int(previous.id)
        event = int(
            con.exec_driver_sql(
                "INSERT INTO events(account,batch,source_row,evidence,request_id) VALUES(?,?,?,?,?) RETURNING id",
                (body.account, batch, row, original, request_id),
            ).scalar_one()
        )
    else:
        if not isinstance(body, Manual) or not body.version:
            raise Problem("Missing entry revision.")
        old = reverse(
            con, event, Reversal(version=body.version, reason="Replaced by correction")
        )
        if old["account"] != body.account:
            raise Problem("Cannot move original evidence between accounts.")
    lines: list[tuple[str, str | None, int]] = [
        (f"Account:{body.account}", None, signed)
    ]
    lines.extend(
        (
            CONTRA[body.treatment],
            s.category,
            amount(s.amount) * (-1 if signed > 0 else 1),
        )
        for s in body.splits
    )
    if body.treatment in ("Loan repayment", "EMI instalment"):
        interest, fees = amount(body.interest), amount(body.fees)
        ledger, category, total = lines.pop()
        if total > interest + fees:
            lines.append((ledger, category, total - interest - fees))
        if interest:
            lines.append(("Expense", "Interest expenses", interest))
        if fees:
            lines.append(("Expense", "Bank charges", fees))
    post(
        con,
        event,
        body.day,
        body.description,
        body.treatment,
        lines,
        body.reference,
        body.notes,
    )
    return event


def history(con: Connection, event: int) -> Row:
    source = (
        con.exec_driver_sql(
            """SELECT e.*,b.filename,b.parser,v.digest,b.mapping FROM events e LEFT JOIN batches b ON b.id=e.batch LEFT JOIN runs r ON r.batch=b.id LEFT JOIN versions v ON r.version=v.id WHERE e.id=?""",
            (event,),
        )
        .mappings()
        .first()
    )
    if not source:
        raise Problem("No source found.")
    entries = []
    for revision in con.exec_driver_sql(
        "SELECT * FROM journal WHERE event=? ORDER BY id DESC", (event,)
    ).mappings():
        lines = [
            {**r, "amount": str(r["amount"])}
            for r in con.exec_driver_sql(
                "SELECT * FROM lines WHERE entry=? ORDER BY id", (revision["id"],)
            ).mappings()
        ]
        entries.append({**revision, "lines": lines})
    mapping = json.loads(source["mapping"]) if source["mapping"] else None
    return {
        **source,
        "mapping": mapping,
        "evidence": json.loads(source["evidence"]),
        "entries": entries,
        "pay_links": [
            dict(link)
            for link in con.exec_driver_sql(
                """SELECT p.id,p.slip,r.day,e.name,u.reason
            FROM pay_links p JOIN pay_records r ON r.id=p.slip JOIN employer_revisions e ON e.id=r.employer_revision
            LEFT JOIN pay_unlinks u ON u.link=p.id WHERE p.event=? ORDER BY p.id DESC""",
                (event,),
            ).mappings()
        ],
        "matches": [
            dict(m)
            for m in con.exec_driver_sql(
                """SELECT m.id,m.kind,m.created,
            CASE WHEN m.debit=? THEN m.credit ELSE m.debit END AS counterpart,
            u.created AS unlinked,u.reason FROM matches m LEFT JOIN unlinks u ON u.id=m.id
            WHERE m.debit=? OR m.credit=? ORDER BY m.id DESC""",
                (event, event, event),
            ).mappings()
        ],
        "sources": [
            {**r, "evidence": json.loads(r["evidence"])}
            for r in con.exec_driver_sql(
                """SELECT o.batch,o.source_row,o.decision,o.evidence,r.version,b.filename,b.parser,w.reason AS withdrawn
        FROM observations o JOIN runs r ON o.batch=r.batch JOIN batches b ON b.id=o.batch LEFT JOIN withdrawals w ON w.batch=r.batch
        WHERE o.event=? ORDER BY o.batch""",
                (event,),
            ).mappings()
        ],
    }
