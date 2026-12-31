"""Deterministic, local classification. A suggestion is not a tax fact."""

import re
from datetime import date

from sqlalchemy import Connection

from app.finance import ledger
from app.finance.ledger import Row
from app.finance.overlap import normal
from app.finance.schemas import Classification, Flag, Problem, Reversal, Revision, Rule

ALLOWED = {
    "Debit": {"Expense", "Investment", "Adjustment", "Transfer", "Card payment"},
    "Credit": {
        "Income",
        "Redemption",
        "Refund",
        "Adjustment",
        "Transfer",
        "Card payment",
    },
}


def rules(con: Connection) -> list[Row]:
    return [
        {**r, "automatic": bool(r["automatic"]), "enabled": bool(r["enabled"])}
        for r in con.exec_driver_sql(
            """SELECT id AS version,rule,pattern,mode,direction,treatment,category,automatic,enabled
        FROM rule_versions WHERE id IN (SELECT max(id) FROM rule_versions GROUP BY rule)
        ORDER BY rule DESC"""
        ).mappings()
    ]


def save_rule(con: Connection, body: Rule) -> Row:
    if body.treatment not in ALLOWED[body.direction] or body.treatment in (
        "Transfer",
        "Card payment",
        "Refund",
    ):
        raise Problem(
            "Choose a compatible category treatment. Reconcile payments and refunds separately."
        )
    if (
        body.enabled
        and body.mode == "Exact"
        and any(
            r["enabled"]
            and r["rule"] != body.rule
            and r["mode"] == "Exact"
            and r["direction"] == body.direction
            and normal(r["pattern"]) == normal(body.pattern)
            for r in rules(con)
        )
    ):
        raise Problem("An exact rule already exists. Edit it in Rules instead.")
    if body.rule:
        current = con.exec_driver_sql(
            "SELECT max(id) FROM rule_versions WHERE rule=?", (body.rule,)
        ).scalar()
        if not current or current != body.version:
            raise Problem("Rule changed. Refresh before editing.")
    elif body.version:
        raise Problem("Choose a rule to edit.")
    data = body.model_dump()
    data["rule"] = (
        body.rule
        or con.exec_driver_sql(
            "SELECT coalesce(max(rule),0)+1 FROM rule_versions"
        ).scalar_one()
    )
    data["version"] = con.exec_driver_sql(
        """INSERT INTO rule_versions(rule,pattern,mode,direction,treatment,category,automatic,enabled)
        VALUES(:rule,:pattern,:mode,:direction,:treatment,:category,:automatic,:enabled) RETURNING id""",
        data,
    ).scalar_one()
    ledger.audit(con, "classification_rule", data)
    return data


def matches(rule: Row, description: str, reference: str) -> bool:
    pattern = normal(rule["pattern"])
    match rule["mode"]:
        case "Reference":
            return normal(reference) == pattern
        case "Merchant":
            return bool(
                re.search(
                    r"(?<![^\W_])" + re.escape(pattern) + r"(?![^\W_])", description
                )
            )
        case "Exact":
            return description == pattern
        case _:
            return pattern in description


def suggest(
    active: list[Row], suffixes: set[str], description: str, reference: str, signed: int
) -> Row | None:
    direction = "Debit" if signed < 0 else "Credit"
    desc = normal(description)
    hits = [
        r
        for r in active
        if r["enabled"] and r["direction"] == direction and matches(r, desc, reference)
    ]
    # A user-approved exact narration overrides more general keyword rules.
    exact = [r for r in hits if r["mode"] == "Exact"]
    hits = exact or hits
    if len({(r["category"], r["treatment"]) for r in hits}) > 1:
        return {
            "reason": "Conflicting rules · choose manually",
            "confidence": 0,
            "automatic": False,
        }
    suffix = next(
        (s for s in sorted(suffixes) if re.search(r"(?<!\d)" + s + r"(?!\d)", desc)),
        None,
    )
    if not exact and (
        suffix
        or re.search(
            r"\b(neft|imps|rtgs|transfer|emi|reversal|refund|card payment)\b", desc
        )
    ):
        return {
            "reason": ("Known account •" + suffix if suffix else "Payment pattern")
            + " · check for a match",
            "confidence": 55,
            "automatic": False,
        }
    if not hits:
        return None
    best = hits[0]
    return {
        **best,
        "confidence": 98 if exact else 90 if best["automatic"] else 75,
        "reason": best["mode"] + " · " + best["pattern"],
    }


def preview(con: Connection, account: int, rows: list[Row]) -> None:
    annotate(
        con,
        [row for row in rows if row.get("amount") and row.get("decision") == "new"],
        account,
    )


def annotate(con: Connection, rows: list[Row], account: int | None = None) -> None:
    active = rules(con)
    accounts: dict[int, str] = {
        r.id: r.suffix for r in con.exec_driver_sql("SELECT id,suffix FROM accounts")
    }
    corrections = {
        (r.account, normal(r.description), r.amount < 0): (r.treatment, r.category)
        for r in con.exec_driver_sql("""SELECT j.account,j.description,j.amount,j.treatment,l.category FROM current_entries j JOIN lines l ON l.entry=j.id AND l.category IS NOT NULL
            WHERE j.treatment IN ('Income','Expense','Redemption','Investment','Adjustment')
            AND EXISTS(SELECT 1 FROM journal old WHERE old.event=j.event AND old.reversal_of IS NOT NULL)
            AND (SELECT count(*) FROM lines WHERE entry=j.id)=2 ORDER BY j.id""")
    }
    for r in rows:
        if account is None and r["treatment"] != "Unclassified":
            continue
        number = account or r["account"]
        suggestion = suggest(
            active,
            {v for k, v in accounts.items() if k != number},
            r["description"],
            r["reference"],
            int(r["amount"]),
        )
        previous = corrections.get(
            (number, normal(r["description"]), int(r["amount"]) < 0)
        )
        if previous and (
            not suggestion
            or suggestion.get("category")
            and suggestion.get("mode") != "Exact"
        ):
            suggestion = {
                "confidence": 85,
                "reason": "Previous correction on this account",
                "treatment": previous[0],
                "category": previous[1],
                "automatic": False,
            }
        r["suggestion"] = suggestion


def current(con: Connection, item: Revision) -> Row:
    row = (
        con.exec_driver_sql(
            """SELECT j.*,a.kind,a.name,a.suffix FROM current_entries j
        JOIN accounts a ON a.id=j.account WHERE j.event=? AND j.id=? AND j.treatment<>'Opening' AND NOT a.archived""",
            (item.event, item.version),
        )
        .mappings()
        .first()
    )
    if not row:
        raise Problem(
            "Transaction changed or archived. Refresh or reactivate its account."
        )
    return dict(row)


def replace(
    con: Connection,
    r: Row,
    treatment: str,
    parts: list[tuple[str, str | None, int]],
    reason: str,
) -> int:
    ledger.reverse(con, r["event"], Reversal(version=r["id"], reason=reason))
    return ledger.post(
        con,
        r["event"],
        date.fromisoformat(r["day"]),
        r["description"],
        treatment,
        [(f"Account:{r['account']}", None, r["amount"]), *parts],
        r["reference"],
        r["notes"],
    )


def flag(con: Connection, body: Flag) -> None:
    r = current(con, body)
    con.exec_driver_sql(
        "INSERT INTO review_flags(entry,flagged) VALUES(?,?)", (r["id"], body.flagged)
    )
    ledger.audit(con, "review_flag", body.model_dump(), r["period"])


def classify(con: Connection, body: Classification) -> None:
    if body.remember and len(body.items) != 1:
        raise Problem("Approve recurring descriptions one at a time.")
    for item in body.items:
        r = current(con, item)
        direction = "Debit" if r["amount"] < 0 else "Credit"
        if body.treatment not in ALLOWED[direction] or (
            body.treatment == "Card payment"
            and (r["kind"] == "Card") != (direction == "Credit")
        ):
            raise Problem(
                "Choose a treatment compatible with every selected direction and account."
            )
        if r["treatment"] in ("Loan repayment", "EMI instalment") or (
            con.exec_driver_sql(
                "SELECT count(*) FROM lines WHERE entry=?", (r["id"],)
            ).scalar_one()
            != 2
        ):
            raise Problem(
                "Edit split entries individually to preserve their allocations."
            )
        replace(
            con,
            r,
            body.treatment,
            [(ledger.CONTRA[body.treatment], body.category, -r["amount"])],
            "Classification approved",
        )
        if body.remember:
            save_rule(
                con,
                Rule(
                    mode="Exact",
                    pattern=r["description"],
                    direction=direction,
                    treatment=body.treatment,
                    category=body.category,
                    automatic=True,
                ),
            )
    ledger.audit(con, "classify", body.model_dump())
