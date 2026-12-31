"""Shared journal projections: a metric and its drill-down use identical predicates."""

import json

from sqlalchemy import Connection, text

from app.finance.ledger import ACCOUNT_MONEY, Row
from app.finance.schemas import CATEGORIES, Filters, Problem

METRICS = {
    "Income": "treatment='Income'",
    "Expenditure": "EXISTS(SELECT 1 FROM lines x WHERE x.entry=j.id AND x.ledger='Expense')",
    "Cash flow": "kind='Bank' AND treatment NOT IN ('Opening','Transfer')",
    "Investments": "treatment='Investment'",
    "Review": "(j.treatment='Unclassified' OR (SELECT flagged FROM review_flags WHERE entry=j.id ORDER BY id DESC LIMIT 1)=1)",
    "Bank balances": "kind='Bank'",
    "Card outstanding": "kind='Card'",
}
BALANCES = ("Bank balances", "Card outstanding")
NEGATED = ("Expenditure", "Investments", "Card outstanding")

# Keep the last original posting of fully reversed events discoverable.
# Corrected events have a replacement after the reversal and stay current.
REVERSED = """(
    SELECT j.*, e.account, e.batch, e.source_row, l.amount
    FROM journal j JOIN events e ON e.id=j.event
    JOIN lines l ON l.entry=j.id AND l.category IS NULL
    JOIN journal undo ON undo.reversal_of=j.id AND undo.posted=1
    WHERE j.posted=1 AND j.reversal_of IS NULL AND NOT EXISTS
    (SELECT 1 FROM journal newer WHERE newer.event=j.event AND newer.id>undo.id AND newer.posted=1)
)"""


def dates(con: Connection, f: Filters) -> tuple[str, str]:
    bounds = con.exec_driver_sql(
        "SELECT starts,ends FROM periods WHERE id=?", (f.period,)
    ).one()
    start = f.start.isoformat() if f.start else bounds.starts
    end = f.end.isoformat() if f.end else bounds.ends
    if not bounds.starts <= start <= end <= bounds.ends:
        raise Problem("Choose dates in order within the selected financial year.")
    return start, end


def accounts(con: Connection, end: str) -> list[Row]:
    result = []
    for r in con.exec_driver_sql(
        """SELECT a.*,max(c.day) AS last_day FROM accounts a
      LEFT JOIN current_entries c ON c.account=a.id AND c.day<=? GROUP BY a.id ORDER BY a.archived,a.id""",
        (end,),
    ).mappings():
        details = json.loads(r["details"])
        for name in ACCOUNT_MONEY:
            if details[name] is not None:
                details[name] = str(details[name])
        result.append(
            {**r, **details, "details": None, "archived": bool(r["archived"])}
        )
    return result


def projection(con: Connection, f: Filters) -> tuple[str, Row]:
    start, end = dates(con, f)
    balance = f.metric in BALANCES
    # Earnings belong to the payslip period. Bank movement stays on its actual day.
    income = f.metric == "Income"
    day = "coalesce(pay.day,j.day)" if income else "j.day"
    year = "coalesce(pay.period,j.period)" if income else "j.period"
    where = [day + "<=:end"]
    params: Row = {"start": start, "end": end, "period": f.period}
    if not balance:
        where.extend([year + "=:period", day + ">=:start", "j.treatment<>'Opening'"])
    if f.matched_only:
        where.append(
            "EXISTS(SELECT 1 FROM active_matches m WHERE m.debit=j.event OR m.credit=j.event)"
        )
    if f.account:
        where.append("j.account=:account")
        params["account"] = f.account
    if f.treatment:
        where.append("j.treatment=:treatment")
        params["treatment"] = f.treatment
    if f.month:
        where.append(f"substr({day},1,7)=:month")
        params["month"] = f.month
    if f.query.strip():
        where.append("""(instr(lower(j.description||' '||j.reference||' '||j.notes||' '||a.name),lower(:q))>0 OR
            EXISTS(SELECT 1 FROM lines l WHERE l.entry=j.id AND instr(lower(l.category),lower(:q))>0))""")
        params["q"] = f.query.strip()
    value = "j.amount"
    if f.category and not balance:
        params["category"] = f.category
        value = "(SELECT -sum(l.amount) FROM lines l WHERE l.entry=j.id AND l.category=:category)"
        where.append(value + " IS NOT NULL")
    if income:
        value = (
            "(SELECT -sum(l.amount) FROM lines l WHERE l.entry=j.id AND l.ledger='Income'"
            + (" AND l.category=:category" if f.category else "")
            + ")"
        )
        where.append(value + " IS NOT NULL")
    elif f.category and not balance:
        where.append("(pay.id IS NULL OR :category='Salary')")
        value = f"CASE WHEN pay.id IS NOT NULL THEN j.amount ELSE {value} END"
    if f.metric == "Expenditure":
        category = " AND l.category=:category" if f.category else ""
        value = f"(SELECT -sum(l.amount) FROM lines l WHERE l.entry=j.id AND l.ledger='Expense'{category})"
        where.append(value + " IS NOT NULL")
    if f.metric:
        where.append(METRICS[f.metric])
    source = REVERSED if f.reversed_only else "current_entries"
    return (
        f"""SELECT j.*,a.name,a.kind,a.archived,pay.slip,pay.period AS pay_period,{day} AS reporting_day,({METRICS["Review"]}) AS pending,
        (SELECT m.id FROM active_matches m WHERE m.debit=j.event OR m.credit=j.event LIMIT 1) AS matched,{value} AS contribution FROM {source} j
        JOIN accounts a ON a.id=j.account LEFT JOIN active_pay_links pay ON pay.entry=j.id WHERE {" AND ".join(where)}""",
        params,
    )


def transactions(con: Connection, f: Filters) -> Row:
    sql, params = projection(con, f)
    order = {
        "Newest": "reporting_day DESC,j.id DESC",
        "Oldest": "reporting_day,j.id",
        "Highest": "contribution DESC,j.id",
        "Lowest": "contribution,j.id",
    }[f.sort]
    # Python integers avoid overflowing SQLite's 64-bit SUM across many entries.
    count = total = 0
    for contribution in con.execute(
        text(f"SELECT contribution FROM ({sql})"), params
    ).scalars():
        count += 1
        total += contribution
    rows = []
    for r in con.execute(
        text(f"{sql} ORDER BY {order} LIMIT :size OFFSET :offset"),
        {**params, "size": f.size, "offset": (f.page - 1) * f.size},
    ).mappings():
        splits = [
            {"category": s.category, "amount": str(abs(s.amount)), "ledger": s.ledger}
            for s in con.exec_driver_sql(
                "SELECT * FROM lines WHERE entry=? AND category IS NOT NULL ORDER BY id",
                (r["id"],),
            )
        ]
        rows.append(
            {
                **r,
                "amount": str(r["amount"]),
                "contribution": str(r["contribution"]),
                "splits": splits,
            }
        )
    return {
        "rows": rows,
        "count": count,
        "total": str(-total if f.metric in NEGATED else total),
    }


def dashboard(con: Connection, f: Filters) -> Row:
    start, end = dates(con, f)
    accts = accounts(con, end)
    totals = {key: 0 for key in METRICS}
    monthly: dict[str, dict[str, int]] = {}
    spending: dict[str, int] = {}
    for a in accts:
        # Carry forward only the account position, never prior-year income or spending.
        balance = sum(
            int(r.amount)
            for r in con.exec_driver_sql(
                """SELECT l.amount FROM lines l JOIN journal j ON l.entry=j.id
            WHERE j.posted=1 AND l.ledger=? AND j.day<=?""",
                (f"Account:{a['id']}", end),
            )
        )
        if a["kind"] == "Card":
            balance = -balance
        a["balance"] = str(balance) if a["opened"] <= end else None
        if not f.account or f.account == a["id"]:
            totals[BALANCES[int(a["kind"] == "Card")]] += balance
    sql, params = projection(con, f)
    has_income = False
    for key in METRICS:
        if key in BALANCES:
            continue
        sign = -1 if key in NEGATED else 1
        metric_sql, metric_params = projection(
            con, f.model_copy(update={"metric": key})
        )
        for row in con.execute(text(metric_sql), metric_params):
            has_income = key == "Income" or has_income
            val = int(row.contribution) * sign
            totals[key] += 1 if key == "Review" else val
            if key in ("Income", "Expenditure", "Cash flow"):
                m = monthly.setdefault(
                    row.reporting_day[:7],
                    {"Income": 0, "Expenditure": 0, "Cash flow": 0},
                )
                m[key] += val
    has_records = has_income or bool(
        con.execute(text(f"SELECT 1 FROM ({sql}) LIMIT 1"), params).first()
    )
    for part in con.execute(
        text(f"""SELECT l.category,l.amount FROM ({sql}) t JOIN lines l ON l.entry=t.id
      WHERE l.ledger='Expense' AND l.category IS NOT NULL AND (:filter='' OR l.category=:filter)"""),
        {**params, "filter": f.category},
    ):
        spending[part.category] = spending.get(part.category, 0) + part.amount
    categories = {v for group in CATEGORIES.values() for v in group}
    categories.update(
        con.exec_driver_sql(
            "SELECT DISTINCT category FROM lines WHERE category IS NOT NULL AND category!='Opening balance' AND ledger!='Clearing:Payroll'"
        ).scalars()
    )
    return {
        "accounts": accts,
        "selected_account": f.account,
        "start": start,
        "end": end,
        "has_records": has_records,
        "metrics": {k: str(v) for k, v in totals.items()},
        "categories": sorted(categories),
        "monthly": {
            k: {key: str(n) for key, n in month.items()}
            for k, month in sorted(monthly.items())
        },
        "spending": {
            k: str(v) for k, v in sorted(spending.items(), key=lambda i: -i[1])
        },
    }
