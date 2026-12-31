"""Synthetic payroll documents, settlements and journal invariants."""

import pytest
from alembic import command

from app import database as db
from tests.test_documents import PASSWORD_PDF, pdf, upload
from tests.test_finance import API, PASSWORD, entry, opened, query, send
from tests.test_finance import user as user
from tests.test_finance import workspace as workspace

FY = "FY_2025_26"
TY = "TY_2026_27"
PAY = {
    "Gross salary": "100000",
    "Net salary": "85000",
    "Employee PF": "5000",
    "TDS": "10000",
    "Basic salary": "80000",
    "HRA": "20000",
    "Employer PF": "5000",
}


def job(c, name="Synthetic Ltd", starts="2025-04-01", **kw):
    return send(c, "employers", name=name, starts=starts, **kw)


def record(j, kind="Payslip", values=PAY, day="2025-04-30", **kw):
    return dict(
        employer=j["employer"],
        employer_revision=j["id"],
        kind=kind,
        values=values,
        day=day,
        period=kw.pop("period", FY),
        note=kw.pop("note", "Synthetic source"),
        reviewed=True,
        **kw,
    )


def report(c, year=FY):
    response = c.get(API + "/employment/" + year)
    assert response.status_code == 200, response.text
    return response.json()


def original(c, raw, password="", filename="pay.pdf"):
    return send(
        c,
        "documents",
        **upload(raw, filename),
        title="Synthetic evidence",
        category="Salary slip",
        month="2025-04",
        password=password,
    )["version"]


def reject(c, path, **kw):
    response = c.post(API + "/" + path, json=kw)
    assert response.status_code == 422, response.text
    return response.text


def test_matching_cash_gross_and_reversals(user):
    c = user
    j = job(c)
    slip = send(c, "pay", **record(j))["id"]
    send(c, "pay", **record(j, "Form 16", {"Gross salary": "100000", "TDS": "10000"}))
    send(
        c,
        "pay",
        **record(j, "Government record", {"Gross salary": "100000", "TDS": "9000"}),
    )
    assert query(c)["metrics"]["Income"] == "0"
    send(
        c,
        "transactions",
        **entry("85000", "Salary", "Income", description="Synthetic Ltd"),
    )
    send(c, "transactions", **entry("84999", "Interest", "Income"))
    exact, wrong = c.get(API + f"/pay/{slip}/credits").json()
    assert exact["named"] and exact["exact"] and wrong["difference"] == "-100"

    def link(r):
        return dict(event=r["event"], version=r["id"], slip=slip, confirm=True)

    reject(c, "pay-links", **link(wrong))
    reject(c, "pay-links", **{**link(exact), "confirm": False})
    number = send(c, "pay-links", **link(exact))["id"]
    reject(c, "pay-links", **link(exact))
    assert report(c)["totals"]["Gross salary"] == "10000000"
    assert query(c, category="Salary")["metrics"]["Income"] == "10000000"
    metrics = query(c)["metrics"]
    assert metrics["Income"] == "18499900" and metrics["Cash flow"] == "16999900"
    assert metrics["Expenditure"] == "0" and metrics["Bank balances"] == "17099900"
    row = query(c, "ledger", metric="Income", category="Salary")["rows"][0]
    assert (
        row["slip"] == slip
        and row["amount"] == "8500000"
        and row["contribution"] == "10000000"
    )
    event = row["event"]
    reject(c, f"transactions/{event}/reverse", version=row["id"], reason="Edited")
    reject(c, f"pay/{slip}/withdraw", confirm=True, reason="Incorrect")
    send(c, f"pay-links/{number}/unlink", confirm=True, reason="Wrong account")
    assert query(c)["metrics"]["Income"] == "16999900"
    history = c.get(API + f"/transactions/{event}").json()
    assert history["pay_links"][0]["reason"] == "Wrong account"
    for revision in history["entries"]:
        assert sum(int(line["amount"]) for line in revision["lines"]) == 0
    assert query(c, "ledger", category="Salary")["rows"][0]["splits"] == [
        {"ledger": "Income", "category": "Salary", "amount": "8500000"}
    ]


def test_recognition_year_not_cash_date(user):
    c = user
    slip = send(c, "pay", **record(job(c), day="2026-03-31"))["id"]
    send(c, "transactions", **entry("85000", "Salary", "Income", day="2026-04-01"))
    credit = c.get(API + f"/pay/{slip}/credits").json()[0]
    send(
        c,
        "pay-links",
        slip=slip,
        event=credit["event"],
        version=credit["id"],
        confirm=True,
    )
    assert query(c)["monthly"]["2026-03"] == {
        "Income": "10000000",
        "Cash flow": "0",
        "Expenditure": "0",
    }
    assert query(c, "ledger", metric="Income")["total"] == "10000000"
    assert query(c, period=TY)["monthly"]["2026-04"]["Cash flow"] == "8500000"
    assert query(c, period=TY)["metrics"]["Income"] == "0"


def test_jobs_gaps_component_mismatch_and_corrections(user):
    c = user
    assert not report(c)["jobs"]
    j = job(c, employee_id="EX-1", tan="ABCD12345A", ends="2025-06-11")
    reject(
        c, "employers", name="Synthetic Ltd", employee_id="EX-1", starts="2025-06-01"
    )
    reject(c, "employers", name="Invalid", starts="2025-05-01", ends="2025-04-01")
    body = record(j)
    first = send(c, "pay", **body)["id"]
    reject(c, "pay", **body)
    reject(c, "employers", **j, name="Changed", starts="2025-05-01")
    current = job(c, **j, ends="2025-06-11")
    reject(c, "pay", **record(j, day="2025-05-01"))
    reject(c, "pay", **record(current, day="2025-06-30"))
    send(
        c,
        "pay",
        **record(
            current,
            day="2025-06-01",
            values={
                **PAY,
                "Basic salary": "79999",
                "YTD Gross salary": "300000",
                "YTD TDS": "20000",
            },
        ),
    )
    data = report(c)
    assert data["jobs"][0]["missing"] == ["2025-05"]
    assert data["totals"]["Gross salary"] == "20000000"
    checks = data["jobs"][0]["checks"]
    assert [x["difference"] for x in checks] == ["0", "0", "100", "0", "10000000", "0"]
    changed = send(c, "pay", **record(current, replaces=first))["id"]
    assert c.get(API + f"/pay/{first}").json()["job"]["employee_id"] == "EX-1"
    assert report(c)["withdrawn"][0]["id"] == first
    send(c, f"pay/{changed}/withdraw", confirm=True, reason="Wrong slip")
    assert report(c)["totals"]["Gross salary"] == "10000000"


@pytest.mark.parametrize(
    "patch",
    [
        {"reviewed": False},
        {"note": ""},
        {"values": {"YTD Gross salary": "1"}},
        {"values": {**PAY, "Net salary": "100001"}},
        {"values": {**PAY, "Total deductions": "1"}},
        {"values": {**PAY, "Bonus": "-1"}},
        {"values": {**PAY, "Bonus": 1}},
        {"period": TY},
    ],
)
def test_invalid_records(user, patch):
    reject(user, "pay", **{**record(job(user)), **patch})
    assert report(user)["records"] == []


def test_password_pdf_reader_and_mtd(user):
    c = user
    version = original(
        c,
        pdf(
            [
                "Salary slip",
                "Salary month: April 2025",
                "Employee ID: 123",
                "Gross earnings: 1,00,000.50",
                "Net pay | 85000 | 85000",
                "YTD Basic: 90000",
                "Bonus: 100",
                "Bonus: 200",
                "TDS: unclear",
            ],
            password=True,
        ),
        PASSWORD_PDF,
    )
    reject(c, "pay/read", version=version)
    src = dict(version=version, password=PASSWORD_PDF)
    read = send(c, "pay/read", **src)
    assert read["day"] == "2025-04-01" and read["kind"] == "Payslip"
    assert read["values"] == {
        "Gross salary": "100000.50",
        "Net salary": "85000",
        "YTD Net salary": "85000",
        "YTD Basic salary": "90000",
    }
    assert len(read["warnings"]) == 2
    j = job(c)
    number = send(
        c,
        "pay",
        **record(
            j, values=read["values"], identity=read["identity"], source=src, note=""
        ),
    )["id"]
    detail = c.get(API + f"/pay/{number}").json()
    assert detail["extraction"] == read and PASSWORD_PDF not in str(detail)
    reject(c, "pay", **record(j, day="2025-05-01", source=src))


def test_salary_upgrade_from_accounting(workspace, monkeypatch):
    upgrade = command.upgrade
    with monkeypatch.context() as m:
        m.setattr(command, "upgrade", lambda cfg, _: upgrade(cfg, "0004"))
        with opened(workspace) as c:
            assert c.get(API + "/profile").status_code == 200
    with opened(workspace) as c:
        job(c)
        assert len(report(c)["jobs"]) == 1
    snapshot = workspace.path.with_suffix(".0004.bak")
    assert b"Example Person" not in snapshot.read_bytes()
    with db.transaction(snapshot, workspace.unlock(PASSWORD)) as con:
        assert (
            con.exec_driver_sql("SELECT version_num FROM alembic_version").scalar()
            == "0004"
        )


def test_reordered_pay_columns_and_missing_cells(user):
    from io import BytesIO

    from openpyxl import Workbook

    wb = Workbook()
    sheet = wb.active
    sheet.append(["Component", "YTD", "MTD"])
    sheet.append(["Gross earnings", 300000, 100000])
    sheet.append(["Net salary", 255000, 85000])
    sheet.append(["HRA", 60000])
    sheet.append(["Bonus", None, 4000])
    stream = BytesIO()
    wb.save(stream)
    version = original(user, stream.getvalue(), filename="sample.xlsx")
    result = send(user, "pay/read", version=version)
    assert result["values"] == {
        "Gross salary": "100000",
        "YTD Gross salary": "300000",
        "Net salary": "85000",
        "YTD Net salary": "255000",
        "Bonus": "4000",
    }
    assert result["warnings"]
    version = original(
        user,
        pdf(
            [
                "Payslip",
                "Earnings MTD YTD",
                "Basic salary 60000 120000",
                "Gross pay 90000 180000",
                "Net salary 80000 160000",
            ]
        ),
    )
    result = send(user, "pay/read", version=version)
    assert result["values"]["Gross salary"] == "90000"
    assert result["values"]["YTD Net salary"] == "160000"


def test_scanned_salary(user):
    version = original(
        user, pdf(["Gross salary: 100000", "Net salary: 85000"], scan=True)
    )
    result = send(user, "pay/read", version=version)
    assert result["lines"][0]["method"] == "OCR"
    assert result["values"] == {"Gross salary": "100000", "Net salary": "85000"}


def test_salary_restore_and_locked_access(workspace, tmp_path):
    import base64

    from app.storage import Workspace
    from tests.support import MemoryStore
    from tests.test_finance import BANK, client, headers

    with opened(workspace) as c:
        send(c, "accounts", **BANK)
        raw = pdf(["Payslip", "Gross pay: 100000", "Net salary: 85000"])
        version = original(c, raw)
        slip = send(c, "pay", **record(job(c), source={"version": version}))["id"]
        send(c, "transactions", **entry("85000", "Salary", "Income"))
        credit = c.get(API + f"/pay/{slip}/credits").json()[0]
        number = send(
            c,
            "pay-links",
            event=credit["event"],
            version=credit["id"],
            slip=slip,
            confirm=True,
        )["id"]
        payload = {"password": PASSWORD, "recovery": "Synthetic recovery phrase"}
        archive = c.post(API + "/backup", json=payload)
        assert archive.status_code == 200 and b"Synthetic Ltd" not in archive.content
        before = report(c)
    restored = Workspace(tmp_path / "restored", MemoryStore())
    with client(restored) as c:
        headers(c)
        send(c, "restore", **payload, data=base64.b64encode(archive.content).decode())
    with client(restored) as c:
        headers(c)
        for route in ["employment/" + FY, f"pay/{slip}", f"pay/{slip}/credits"]:
            assert c.get(API + "/" + route).status_code == 401
        assert c.post(API + "/pay/read", json={"version": version}).status_code == 401
    with opened(restored) as c:
        after = report(c)
        assert after.pop("generated") and before.pop("generated")
        assert after == before
        assert c.get(API + f"/versions/{version}/download").content == raw
        assert query(c)["metrics"]["Income"] == "10000000"
        send(c, f"pay-links/{number}/unlink", confirm=True, reason="Check restore")
        assert query(c)["metrics"]["Income"] == "8500000"
