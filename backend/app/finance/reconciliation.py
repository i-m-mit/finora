"""Match existing movements without ever creating a second cash movement."""

import re
from collections import defaultdict
from datetime import date

from sqlalchemy import Connection

from app.finance import ledger
from app.finance.classification import current, replace
from app.finance.ledger import Row
from app.finance.overlap import normal
from app.finance.schemas import Candidates, Match, Problem, Undo

RETURNS = ("Refund", "Reimbursement")
PAIRED = ("Transfer", "Card payment", "Reversal")


def links(con: Connection) -> dict[int, list[Row]]:
    result: dict[int, list[Row]] = defaultdict(list)
    for row in con.exec_driver_sql("""SELECT m.*,j.amount FROM active_matches m
        JOIN current_entries j ON j.event=m.credit ORDER BY m.id""").mappings():
        for side in ("debit", "credit"):
            result[row[side]].append(dict(row))
    return result


def choices(debit: Row, credit: Row, used: dict[int, list[Row]]) -> list[str]:
    if debit["amount"] >= 0 or credit["amount"] <= 0 or used.get(credit["event"]):
        return []
    prior = used.get(debit["event"], [])
    same = debit["account"] == credit["account"]
    equal = debit["amount"] == -credit["amount"]
    options = []
    if not prior and equal:
        if same:
            options.append("Reversal")
            if (
                debit["kind"] == "Card"
                and debit["treatment"] == "Expense"
                and debit["day"] <= credit["day"]
            ):
                options.append("EMI conversion")
        elif debit["kind"] == "Bank":
            options.append("Transfer" if credit["kind"] == "Bank" else "Card payment")
    if (
        debit["treatment"] == "Expense"
        and debit["day"] <= credit["day"]
        and all(m["kind"] in RETURNS for m in prior)
        and sum(m["amount"] for m in prior) + credit["amount"] <= -debit["amount"]
    ):
        options.extend(RETURNS)
    return options


def evidence(a: Row, b: Row) -> tuple[int, list[str]]:
    days = abs((date.fromisoformat(a["day"]) - date.fromisoformat(b["day"])).days)
    reasons = []
    left, right = normal(a["description"]), normal(b["description"])
    ref, other = normal(a["reference"]), normal(b["reference"])
    score = 0
    if ref and ref == other:
        reasons.append("Same reference")
        score += 55
    elif any(len(x) >= 6 and x in desc for x, desc in [(ref, right), (other, left)]):
        reasons.append("Reference in narration")
        score += 45
    if a["account"] != b["account"] and any(
        re.search(r"(?<!\d)" + suffix + r"(?!\d)", desc)
        for suffix, desc in [(a["suffix"], right), (b["suffix"], left)]
    ):
        reasons.append("Account ending")
        score += 35
    common = set(re.findall(r"\w{4,}", left)) & set(re.findall(r"\w{4,}", right))
    if common:
        reasons.append("Shared narration")
        score += 25
    # A generic "refund" label on a partial credit cannot identify every
    # larger purchase in the ledger. Require another signal for partial amounts.
    if a["amount"] == -b["amount"] and re.search(
        r"\b(transfer|neft|imps|rtgs|refund|reversal|reimbursement|emi|card payment|bill pay)\b",
        left + " " + right,
    ):
        reasons.append("Payment pattern")
        score += 15
    if not reasons:
        return 0, ["Manual selection · no corroborating reference or narration"]
    if ref and other and ref != other:
        reasons.append("Different references")
        score -= 25
    if a["amount"] == -b["amount"]:
        reasons.append("Equal amount")
        score += 15
    reasons.append(
        "Same day" if not days else "1 day apart" if days == 1 else f"{days} days apart"
    )
    return max(1, min(99, score + max(0, 20 - days * 3))), reasons


def summary(row: Row) -> Row:
    return {**row, "amount": str(row["amount"])}


def candidates(con: Connection, body: Candidates) -> Row:
    origin = current(con, body)
    used = links(con)
    active = []
    options: list[Row] = []
    search = normal(body.search)
    for row in con.exec_driver_sql(
        """SELECT j.event,j.id,j.amount,j.day,j.description,j.reference,j.treatment,j.notes,j.batch,
        j.account,a.name,a.suffix,a.kind,a.archived FROM current_entries j JOIN accounts a ON a.id=j.account
        WHERE j.treatment<>'Opening' AND NOT EXISTS(SELECT 1 FROM active_pay_links p WHERE p.event=j.event) AND (j.amount<0)=? ORDER BY j.day DESC,j.id DESC""",
        (origin["amount"] > 0,),
    ).mappings():
        other = dict(row)
        paired = next(
            (
                m
                for m in used.get(body.event, [])
                if other["event"] in (m["debit"], m["credit"])
            ),
            None,
        )
        if paired:
            active.append(
                {"id": paired["id"], "kind": paired["kind"], "other": summary(other)}
            )
            continue
        if (
            search.startswith("#")
            and search[1:].isdigit()
            and search != f"#{row['event']}"
        ):
            continue
        if row["archived"] or (
            search
            and search
            not in normal(
                f"{row['description']} {row['reference']} {row['name']} #{row['event']}"
            )
        ):
            continue
        debit, credit = (origin, other) if origin["amount"] < 0 else (other, origin)
        kinds = choices(debit, credit, used)
        if kinds:
            score, reasons = evidence(origin, other)
            if score or search:
                options.append(
                    {
                        "other": summary(other),
                        "kinds": kinds,
                        "confidence": score,
                        "reasons": reasons,
                    }
                )
    options.sort(key=lambda x: -x["confidence"])
    start = (body.page - 1) * 10
    return {
        "active": active,
        "options": options[start : start + 10],
        "count": len(options),
    }


def parts(con: Connection, entry: int) -> list[tuple[str, str | None, int]]:
    return [
        (r.ledger, r.category, r.amount)
        for r in con.exec_driver_sql(
            "SELECT * FROM lines WHERE entry=? AND category IS NOT NULL ORDER BY id",
            (entry,),
        )
    ]


def allocate(
    con: Connection, debit: Row, value: int, prior: list[Row]
) -> list[tuple[str, str | None, int]]:
    # Apply credits to remaining categories in the original split order. Recompute
    # capacity by category, not by total, so unlinking a middle credit is safe.
    available: dict[str | None, int] = defaultdict(int)
    for _, category, n in parts(con, debit["id"]):
        available[category] += n
    for match in prior:
        entry = con.exec_driver_sql(
            "SELECT id FROM current_entries WHERE event=?", (match["credit"],)
        ).scalar_one()
        for _, category, n in parts(con, entry):
            available[category] += n
    result = []
    for category, n in available.items():
        take = min(value, n)
        if take:
            result.append(("Expense", category, -take))
            value -= take
    if value:
        raise Problem("Credit exceeds the remaining expense.")
    return result


def confirm(con: Connection, body: Match) -> Row:
    a, b = current(con, body.first), current(con, body.second)
    debit, credit = (a, b) if a["amount"] < 0 else (b, a)
    used = links(con)
    kind = body.kind
    if not body.confirm or kind not in choices(debit, credit, used):
        raise Problem(
            "Check directions, accounts, amounts and existing links before confirming."
        )
    if kind in PAIRED:
        replace(
            con,
            debit,
            kind,
            [(ledger.CONTRA[kind], kind, -debit["amount"])],
            "Match confirmed",
        )
    credit_parts: list[tuple[str, str | None, int]] = (
        allocate(con, debit, credit["amount"], used.get(debit["event"], []))
        if kind in RETURNS
        else [(ledger.CONTRA[kind], kind, -credit["amount"])]
    )
    replace(con, credit, kind, credit_parts, "Match confirmed")
    number = con.exec_driver_sql(
        """INSERT INTO matches(kind,debit,credit,debit_before,credit_before)
        VALUES(?,?,?,?,?) RETURNING id""",
        (kind, debit["event"], credit["event"], debit["id"], credit["id"]),
    ).scalar_one()
    ledger.audit(con, "match", {"id": number, **body.model_dump()})
    return {"id": number}


def unlink(con: Connection, number: int, body: Undo) -> None:
    link = (
        con.exec_driver_sql("SELECT * FROM active_matches WHERE id=?", (number,))
        .mappings()
        .first()
    )
    if not body.confirm or not link:
        raise Problem("Confirm an active match to unlink.")
    con.exec_driver_sql(
        "INSERT INTO unlinks(id,reason) VALUES(?,?)", (number, body.reason)
    )
    for side in ("credit", "debit") if link["kind"] in PAIRED else ("credit",):
        before = link[side + "_before"]
        row = (
            con.exec_driver_sql(
                "SELECT * FROM current_entries WHERE event=?", (link[side],)
            )
            .mappings()
            .one()
        )
        prior = con.exec_driver_sql(
            "SELECT treatment FROM journal WHERE id=?", (before,)
        ).scalar_one()
        restored = replace(con, dict(row), prior, parts(con, before), body.reason)
        con.exec_driver_sql(
            """INSERT INTO review_flags(entry,flagged) SELECT ?,flagged FROM review_flags
            WHERE entry=? ORDER BY id DESC LIMIT 1""",
            (restored, before),
        )
    ledger.audit(con, "unlink", {"id": number, "reason": body.reason})
