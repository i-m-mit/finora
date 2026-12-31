"""Source-bound comparisons; missing evidence is not a zero and never creates income."""

import json
import re
from datetime import UTC, datetime

from sqlalchemy import Connection

from app.domain import INDIA, Period
from app.finance.employment import kinds
from app.finance.ledger import Row
from app.finance.pay_reader import business_date
from app.finance.pay_schema import (
    DEDUCTIONS,
    EARNINGS,
    FIELDS,
    IDENTITY,
    QUARTERS,
    SLIP,
)


def total(rows: list[Row], field: str) -> int | None:
    if not rows or any(field not in r["values"] for r in rows):
        return None
    return sum(int(r["values"][field]) for r in rows)


def ids(rows: list[Row]) -> list[int]:
    return [r["id"] for r in rows]


def side(label: str, value: int | None, sources: list[int]) -> Row:
    return {
        "label": label,
        "value": str(value) if value is not None else None,
        "sources": sources,
    }


def compare(checks: list[Row], field: str, left: Row, right: Row) -> None:
    difference = None
    if left["value"] is not None and right["value"] is not None:
        difference = str(int(left["value"]) - int(right["value"]))
    checks.append(
        {"field": field, "left": left, "right": right, "difference": difference}
    )


def payroll_checks(rows: list[Row], checks: list[Row]) -> None:
    running: list[Row] = []
    for r in rows:
        running.append(r)
        v = r["values"]
        for keys, key in [(EARNINGS, "Gross salary"), (DEDUCTIONS, "Total deductions")]:
            actual = int(v.get(key, int(v["Gross salary"]) - int(v["Net salary"])))
            entered = [int(v[k]) for k in keys if k in v]
            compare(
                checks,
                r["day"] + " · " + key,
                side("Reported or implied", actual, ids([r])),
                side("Listed components", sum(entered) if entered else None, ids([r])),
            )
        for key in SLIP:
            if "YTD " + key in v:
                compare(
                    checks,
                    r["day"] + " · " + key,
                    side("Printed YTD", int(v["YTD " + key]), ids([r])),
                    side("Monthly slips to date", total(running, key), ids(running)),
                )


def identity_value(key: str, value: str) -> str:
    return "•••" + value[-3:] if key == "PAN" else value


def fiscal_quarter(day: str) -> str:
    return QUARTERS[((int(day[5:7]) - 4) % 12) // 3]


def comparisons(
    job: Row, records: list[Row], all_slips: list[Row], year: Period, profile: Row
) -> list[Row]:
    checks: list[Row] = []
    slips = [r for r in records if r["kind"] == "Payslip"]
    payroll_checks(slips, checks)
    groups = {r["kind"]: r for r in records}

    def reported(kind: str, key: str) -> Row:
        r = groups.get(kind)
        return side(kind, total([r], key) if r else None, [r["id"]] if r else [])

    for r in records:
        v = r["values"]
        identity = r["identity"]
        r["issues"] = []
        for field, expected in {
            "Employer": job["name"],
            "TAN": job["tan"],
            "Employee ID": job["employee_id"],
            "PAN": profile["pan"],
            "Employee": profile["name"],
        }.items():
            if (
                identity.get(field)
                and expected
                and identity[field].strip().casefold() != expected.casefold()
            ):
                r["issues"].append(
                    f"{field} differs. Document: {identity_value(field, identity[field])}; saved profile or employer: {identity_value(field, expected)}."
                )
        start = int(year[3:7])
        if identity.get("Year") and not re.fullmatch(
            rf"(?:(?:fy|ty|financial year|tax year)[ :_-]*)?{start}(?:\s*[-_/–]\s*(?:{start + 1}|{(start + 1) % 100:02d}))?",
            identity["Year"].strip(),
            re.I,
        ):
            r["issues"].append(
                f"Printed year {identity['Year']} differs from the selected reporting year {start}–{start + 1}."
            )
        for key, expected in [
            ("From", max(job["starts"], f"{start}-04-01")),
            ("Through", min(job["ends"] or "9999", f"{start + 1}-03-31")),
        ]:
            if identity.get(key) and business_date(identity[key]) != expected:
                r["issues"].append(
                    f"Check {key}: document shows {identity[key]}, employment in this year shows {expected}."
                )
        kind = r["kind"]
        if kind == "Payslip":
            continue
        if not r["prior"] and any(
            int(v.get(k, "0")) for k in ("Prior salary included", "Prior TDS included")
        ):
            r["issues"].append(
                "Prior amounts are reported without an earlier employer. Select the earlier job to verify them."
            )
        number = ids([r])
        if kind in ("Form 16A", "Form 131"):
            # These certificates cover one fiscal quarter, not the whole year.
            q = fiscal_quarter(r["day"])
            if any(k in v for k in QUARTERS):
                compare(
                    checks,
                    q,
                    side(kind + " · non-salary", total([r], "TDS"), number),
                    side("Printed quarter", total([r], q), number),
                )
                if any(k != q and int(v.get(k, 0)) for k in QUARTERS):
                    r["issues"].append(
                        f"Amounts outside {q[:2]} appear on a quarterly certificate. Check the recognition date and quarters."
                    )
        elif any(q in v for q in QUARTERS):
            compare(
                checks,
                "Quarterly TDS",
                reported(kind, "TDS"),
                side(
                    "Four quarters",
                    sum(int(v[q]) for q in QUARTERS)
                    if all(q in v for q in QUARTERS)
                    else None,
                    number,
                ),
            )
        if kind not in ("Form 16", "Form 16 Part A", "Form 16 Part B", "Form 130"):
            continue
        if kind == "Form 16 Part A" and "Amount paid" in v:
            compare(
                checks,
                "Amount paid vs gross salary",
                reported(kind, "Amount paid"),
                side(
                    "Employer slips · gross", total(slips, "Gross salary"), ids(slips)
                ),
            )
        for q in QUARTERS:
            if q in v:
                compare(checks, q, reported(kind, q), reported("Government record", q))
                if not int(v.get("Prior TDS included", 0)):
                    in_quarter = [s for s in slips if fiscal_quarter(s["day"]) == q]
                    if in_quarter or int(v[q]):
                        compare(
                            checks,
                            q,
                            reported(kind, q),
                            side(
                                "Employer slips · quarter",
                                total(in_quarter, "TDS"),
                                ids(in_quarter),
                            ),
                        )
        prior = [s for s in all_slips if s["employer"] in r["prior"]]
        if r["prior"] and "Prior TDS included" not in v and "TDS" in v:
            r["issues"].append(
                "Earlier salary is included. Check whether TDS also includes previous employers; record zero if none."
            )
        for key, offset in [
            ("Gross salary", "Prior salary included"),
            ("TDS", "Prior TDS included"),
            ("Professional tax", ""),
        ]:
            if key not in v:
                continue
            if offset in v:
                if int(v[offset]) or r["prior"]:
                    compare(
                        checks,
                        offset,
                        reported(kind, offset),
                        side(
                            "Earlier employers’ slips",
                            total(prior, key)
                            if set(r["prior"]) == {s["employer"] for s in prior}
                            else None,
                            ids(prior),
                        ),
                    )
            own = int(v[key]) - int(v.get(offset, 0))
            left = side(kind + (" less prior" if offset in v else ""), own, number)
            compare(
                checks, key, left, side("Employer slips", total(slips, key), ids(slips))
            )
            if key != "Professional tax":
                compare(checks, key, left, reported("Government record", key))
        proofs = [p for p in records if p["kind"] == "Deduction proof"]
        if "Eligible deductions" in v or (proofs and kind != "Form 16 Part A"):
            compare(
                checks,
                "Deductions",
                reported(kind, "Eligible deductions"),
                side(
                    "Deduction proof", total(proofs, "Eligible deductions"), ids(proofs)
                ),
            )
        if kind == "Form 16 Part B" and "Form 16 Part A" in groups and "TDS" in v:
            compare(
                checks,
                "TDS across parts",
                side(
                    kind + " less prior",
                    int(v["TDS"]) - int(v.get("Prior TDS included", 0)),
                    number,
                ),
                reported("Form 16 Part A", "TDS"),
            )
    for kind in ("Form 16A", "Form 131"):
        other = [r for r in records if r["kind"] == kind]
        if other:
            for field in ("Amount paid", "TDS", *QUARTERS):
                applicable = (
                    other
                    if field not in QUARTERS
                    else [r for r in other if field in r["values"]]
                )
                if not applicable:
                    continue
                compare(
                    checks,
                    field,
                    side(
                        kind + " · non-salary",
                        total(applicable, field),
                        ids(applicable),
                    ),
                    reported("Non-salary government record", field),
                )
    return checks


def summary(con: Connection, year: Period) -> Row:
    bounds = con.exec_driver_sql(
        "SELECT starts,ends FROM periods WHERE id=?", (year,)
    ).one()
    profile = dict(con.exec_driver_sql("SELECT name,pan FROM person").mappings().one())
    jobs = [
        dict(r)
        for r in con.exec_driver_sql(
            "SELECT employer,id,name,tan,employee_id,starts,ends FROM current_employers ORDER BY starts,employer"
        ).mappings()
    ]
    records: list[Row] = []
    for row in con.exec_driver_sql(
        """SELECT p.id,p.kind,p.employer,p.day,p.version,p.replaces,p.details,v.filename,j.reference,j.notes,j.batch,j.treatment,
        l.id AS link,j.event,j.id AS entry,j.amount,j.day AS bank_day,j.description,a.name AS account
        FROM active_pay p LEFT JOIN versions v ON p.version=v.id LEFT JOIN active_pay_links l ON p.id=l.slip
        LEFT JOIN current_entries j ON j.id=l.entry LEFT JOIN accounts a ON a.id=j.account
        WHERE p.period=? ORDER BY p.day,p.id""",
        (year,),
    ).mappings():
        r = dict(row)
        r.update(json.loads(r.pop("details")))
        if r["amount"] is not None:
            r["amount"] = str(r["amount"])
        r["values"] = {}
        records.append(r)
    index = {r["id"]: r for r in records}
    for part in con.exec_driver_sql(
        """SELECT c.* FROM pay_components c JOIN active_pay p ON p.id=c.record WHERE p.period=?""",
        (year,),
    ):
        index[part.record]["values"][part.field] = str(part.amount)
    slips = [r for r in records if r["kind"] == "Payslip"]

    def totals(items: list[Row]) -> Row:
        return {
            key: str(sum(int(r["values"][key]) for r in items if key in r["values"]))
            for key in SLIP
            if any(key in r["values"] for r in items)
        }

    months = [
        f"{int(bounds.starts[:4]) + (i + 3) // 12}-{(i + 3) % 12 + 1:02}"
        for i in range(12)
    ]
    today = datetime.now(INDIA).date().isoformat()
    for job in jobs:
        items = [r for r in records if r["employer"] == job["employer"]]
        pay = [r for r in items if r["kind"] == "Payslip"]
        job["totals"] = totals(pay)
        job["missing"] = [
            m
            for m in months
            if job["starts"][:7] <= m <= (job["ends"] or bounds.ends)[:7]
            and m < today[:7]
            and not any(r["day"][:7] == m for r in pay)
        ]
        job["checks"] = comparisons(job, items, slips, year, profile)
    for r in records:
        if pan := r["identity"].get("PAN"):
            r["identity"]["PAN"] = identity_value("PAN", pan)
    return {
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "jobs": jobs,
        "records": records,
        "totals": totals(slips),
        "months": months,
        "fields": {k: FIELDS[k] for k in kinds(year)},
        "identity": IDENTITY,
        "withdrawn": [
            dict(r)
            for r in con.exec_driver_sql(
                """SELECT p.id,p.kind,p.day,p.employer,w.reason FROM pay_records p
            JOIN pay_withdrawals w ON p.id=w.record WHERE p.period=? ORDER BY p.id DESC""",
                (year,),
            ).mappings()
        ],
    }
