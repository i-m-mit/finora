"""One-to-one evidence allocation, not fuzzy automatic deduplication."""

import json
from collections import defaultdict

from sqlalchemy import Connection

from app.finance.ledger import Row
from app.finance.schemas import Entry, Import, Problem, amount

Prepared = list[tuple[Entry, int, Row]]


def normal(value: str) -> str:
    return " ".join(value.casefold().split())


def reconcile(
    con: Connection, body: Import, prepared: Prepared, rows: list[Row]
) -> list[str]:
    if not prepared:
        return ["Include at least one valid row."]
    by_number = {row["row"]: row for row in rows}
    days = [e.day.isoformat() for e, _, _ in prepared]
    existing: dict[tuple[str, int], list[Row]] = defaultdict(list)
    prior: tuple[str, int, str] | None = None
    for tx in con.exec_driver_sql(
        """SELECT j.event,j.id,j.amount,j.day,j.description,j.reference,e.evidence
        FROM current_entries j JOIN events e ON e.id=j.event WHERE j.account=? AND j.day BETWEEN ? AND ?
        AND j.treatment!='Opening' ORDER BY j.day,j.event""",
        (body.account, min(days), max(days)),
    ).mappings():
        item = {
            **tx,
            "balance": json.loads(tx["evidence"]).get("balance"),
            "prior": prior,
        }
        existing[tx["day"], tx["amount"]].append(item)
        prior = (tx["day"], tx["amount"], normal(tx["description"]))
    if (
        sum(len(existing[e.day.isoformat(), amount(e.amount)]) for e, _, _ in prepared)
        > 15000
    ):
        raise Problem(
            "Too many possible overlaps. Split the statement into smaller files."
        )
    used = set()
    issues = []
    prior = None
    for entry, n, evidence in prepared:
        row = by_number[n]
        candidates = []
        key = (entry.day.isoformat(), amount(entry.amount))
        for candidate in existing[key]:
            same_desc = normal(candidate["description"]) == normal(entry.description)
            ref = bool(entry.reference) and normal(entry.reference) == normal(
                candidate["reference"]
            )
            conflict = bool(entry.reference and candidate["reference"] and not ref)
            balance = (
                evidence["balance"] is not None
                and evidence["balance"] == candidate["balance"]
            )
            if (
                evidence["balance"] is not None
                and candidate["balance"] is not None
                and not balance
            ):
                conflict = True
            context = prior is not None and candidate["prior"] == prior
            reasons = [
                name
                for name, ok in [
                    ("reference", ref),
                    ("description", same_desc),
                    ("balance", balance),
                    ("preceding row", context),
                ]
                if ok
            ]
            candidates.append(
                {
                    "event": candidate["event"],
                    "revision": candidate["id"],
                    "description": candidate["description"],
                    "reference": candidate["reference"],
                    "reasons": reasons,
                    "strong": not conflict and same_desc and (ref or balance),
                }
            )
        prior = (*key, normal(entry.description))
        decision = body.decisions.get(n)
        if candidates:
            row["candidates"] = candidates
            if (
                decision is None
                and len(candidates) == 1
                and candidates[0]["strong"]
                and candidates[0]["event"] not in used
            ):
                decision = candidates[0]["event"]
            if decision is None:
                issues.append(
                    f"Row {n}: choose an existing transaction or confirm this is separate."
                )
        if isinstance(decision, int):
            if not any(c["event"] == decision for c in candidates) or decision in used:
                issues.append(
                    f"Row {n}: select a different matching transaction. Each can be linked only once."
                )
            used.add(decision)
        row["decision"] = decision or ("new" if not candidates else None)
        evidence["matches"] = candidates
    return issues
