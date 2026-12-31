"""Synthetic fixtures only: even full API tests have private, disposable key stores."""

import base64
from contextlib import contextmanager
from datetime import date
from io import BytesIO
from uuid import uuid4

import pytest
from alembic import command
from openpyxl import Workbook
from sqlalchemy.exc import IntegrityError

from app import database as db
from app.storage import Workspace
from tests.support import MemoryStore
from tests.test_foundation import API, PASSWORD, SETUP, client, headers

BANK = {
    "name": "Everyday",
    "institution": "Example Bank",
    "suffix": "1234",
    "opened": "2025-04-01",
    "kind": "Bank",
    "opening": "1000",
}
CARD = {
    **BANK,
    "name": "Rewards",
    "kind": "Card",
    "credit_limit": "250000",
    "opening": "0",
}


def entry(value="-125.55", category="Dining", treatment="Expense", **kwargs):
    return {
        "account": 1,
        "day": "2025-04-02",
        "description": "Lunch",
        "amount": value,
        "treatment": treatment,
        "splits": [{"category": category, "amount": value.lstrip("-")}],
        "request_id": str(uuid4()),
        **kwargs,
    }


def send(c, route, **body):
    result = c.post(API + "/" + route, json=body)
    assert result.status_code == 200, result.text
    return result.json()


def query(c, route="dashboard", **params):
    return send(c, route, **{"period": "FY_2025_26", **params})


@contextmanager
def opened(w):
    with client(w) as c:
        headers(c)
        if not w.active.exists():
            send(c, "setup", **SETUP)
        else:
            send(c, "unlock", password=PASSWORD)
        yield c


@pytest.fixture
def workspace(tmp_path):
    return Workspace(tmp_path / "local", MemoryStore())


@pytest.fixture
def user(workspace):
    with opened(workspace) as c:
        send(c, "accounts", **BANK)
        send(c, "accounts", **CARD)
        yield c


def test_ledger_upgrade_and_rollback(workspace, monkeypatch):
    original = command.upgrade
    with monkeypatch.context() as m:
        m.setattr(command, "upgrade", lambda cfg, _: original(cfg, "0001"))
        with opened(workspace) as c:
            assert c.get(API + "/profile").json()["name"] == "Example Person"
    with monkeypatch.context() as m:

        def failed_upgrade(cfg, target):
            original(cfg, target)
            raise RuntimeError("Simulated interruption")

        m.setattr(command, "upgrade", failed_upgrade)
        with client(workspace) as c:
            headers(c)
            assert (
                c.post(API + "/unlock", json={"password": PASSWORD}).status_code == 503
            )
    snapshot = workspace.path.with_suffix(".0001.bak")
    before_retry = snapshot.read_bytes()
    with opened(workspace) as c:
        assert query(c)["accounts"] == []
        assert c.get(API + "/profile").json()["sources"] == ["Salary"]
    assert snapshot.read_bytes() == before_retry
    assert b"Example Person" not in snapshot.read_bytes()
    key = workspace.unlock(PASSWORD)
    with db.transaction(snapshot, key) as con:
        assert (
            con.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
            == "0001"
        )
    with pytest.raises(IntegrityError), db.transaction(workspace.path, key) as con:
        con.exec_driver_sql(
            "INSERT INTO accounts(name,institution,kind,suffix,opened,details) VALUES('a','b','Bank','0123','2025-04-01','{}')"
        )
        con.exec_driver_sql("INSERT INTO events(account,evidence) VALUES(1,'{}')")
        con.exec_driver_sql(
            "INSERT INTO journal(event,day,period,description,reference,notes,treatment) VALUES(1,'2025-05-01','FY_2025_26','Test','','','Income')"
        )
        con.exec_driver_sql("UPDATE journal SET posted=1")
    with opened(workspace) as c:
        assert not query(c)["accounts"]


def test_ledger_splits_revision_reversal(user, workspace):
    c = user
    body = entry(
        splits=[
            {"category": "Fuel", "amount": "25.55"},
            {"category": "Dining", "amount": "100"},
        ]
    )
    first = send(c, "transactions", **body)
    assert send(c, "transactions", **body) == first
    send(c, "transactions", **{**body, "request_id": str(uuid4())})
    assert query(c, "ledger", query="fuel", size=1, page=2)["count"] == 2
    tx = query(c, "ledger", sort="Oldest")["rows"][0]
    assert query(c, category="Fuel")["metrics"]["Expenditure"] == "5110"
    assert (
        c.put(
            API + f"/transactions/{tx['event']}",
            json=entry(version=tx["id"], amount="-4"),
        ).status_code
        == 422
    )
    assert c.put(
        API + f"/transactions/{tx['event']}", json=entry("-4", version=tx["id"])
    ).is_success
    assert query(c)["metrics"]["Expenditure"] == "12955"
    assert query(c, "ledger", reversed_only=True)["count"] == 0
    history = c.get(API + f"/transactions/{tx['event']}").json()
    assert len(history["entries"]) == 3 and history["evidence"]["amount"] == "-125.55"
    for revision in history["entries"]:
        assert sum(int(line["amount"]) for line in revision["lines"]) == 0
    send(
        c,
        f"transactions/{tx['event']}/reverse",
        version=history["entries"][0]["id"],
        reason="Not mine",
    )
    assert query(c)["metrics"]["Expenditure"] == "12555"
    reversed_rows = query(c, "ledger", reversed_only=True)["rows"]
    assert len(reversed_rows) == 1 and reversed_rows[0]["amount"] == "-400"
    assert query(c)["accounts"][0]["balance"] == "87445"
    with db.transaction(workspace.path, workspace.unlock(PASSWORD)) as con:
        assert con.exec_driver_sql("SELECT sum(amount) FROM lines").scalar_one() == 0


def test_dashboard_accounting_and_years(user):
    c = user
    send(c, "transactions", **entry("-50000", account=2))
    send(c, "transactions", **entry("-50000", "Credit card payment", "Card payment"))
    send(
        c,
        "transactions",
        **entry("50000", "Credit card payment", "Card payment", account=2),
    )
    send(c, "transactions", **entry("2000", "Dining", "Refund", account=2))
    send(c, "transactions", **entry("400", "Unknown", "Unclassified"))
    send(c, "transactions", **entry("65000", "Salary", "Income", day="2026-03-31"))
    send(c, "transactions", **entry("-1000", "PPF", "Investment", day="2026-04-01"))
    result = query(c)
    assert result["metrics"] == {
        "Income": "6500000",
        "Expenditure": "4800000",
        "Cash flow": "1540000",
        "Investments": "0",
        "Review": "1",
        "Bank balances": "1640000",
        "Card outstanding": "-200000",
    }
    assert result["spending"] == {"Dining": "4800000"}
    assert query(c, "ledger", metric="Expenditure")["count"] == 2
    assert query(c, start="2025-05-01")["metrics"]["Expenditure"] == "0"
    newer = query(c, period="TY_2026_27")
    assert (
        newer["metrics"]["Income"] == "0"
        and newer["metrics"]["Investments"] == "100000"
    )
    assert newer["metrics"]["Bank balances"] == "1540000"
    drill = query(c, "ledger", metric="Bank balances", period="TY_2026_27")
    assert sum(int(r["amount"]) for r in drill["rows"]) == 1540000
    assert query(c, account=2)["metrics"]["Cash flow"] == "0"
    for metric, value in result["metrics"].items():
        drill = query(c, "ledger", metric=metric, size=1)
        assert (str(drill["count"]) if metric == "Review" else drill["total"]) == value


def test_dashboard_transfer_split_and_month(user):
    c = user
    send(
        c, "accounts", **{**BANK, "name": "Secondary", "suffix": "5555", "opening": "0"}
    )
    send(c, "transactions", **entry("-100000", "Transfer", "Transfer"))
    send(c, "transactions", **entry("100000", "Transfer", "Transfer", account=3))
    metrics = query(c)["metrics"]
    assert metrics["Cash flow"] == metrics["Income"] == metrics["Expenditure"] == "0"
    send(
        c,
        "transactions",
        **entry(
            "-5000",
            splits=[
                {"category": "Food", "amount": "4000"},
                {"category": "Fuel", "amount": "1000"},
            ],
        ),
    )
    send(c, "transactions", **entry("2000", "Food", "Refund"))
    assert query(c)["metrics"]["Expenditure"] == "300000"
    assert query(c, category="Food")["monthly"]["2025-04"]["Expenditure"] == "200000"
    filtered = query(
        c,
        "ledger",
        category="Food",
        month="2025-04",
        metric="Expenditure",
        sort="Highest",
    )
    assert (
        filtered["total"] == "200000" and filtered["rows"][0]["treatment"] == "Refund"
    )
    assert query(c, "ledger", category="Food", month="2025-05")["count"] == 0


def test_ledger_archive_and_lock(user):
    bad_card = {**CARD, "minimum_due": "5", "total_due": "1", "version": 1}
    rejected = user.put(API + "/accounts/2", json=bad_card)
    assert rejected.status_code == 422 and "Minimum due" in rejected.json()["detail"]
    good_card = {**bad_card, "total_due": "25.12"}
    assert user.put(API + "/accounts/2", json=good_card).is_success
    assert query(user)["accounts"][1]["total_due"] == "2512"
    assert user.put(API + "/accounts/2", json=good_card).status_code == 422
    assert user.put(
        API + "/accounts/1", json={**BANK, "version": 1, "archived": True}
    ).is_success
    assert user.post(API + "/transactions", json=entry()).status_code == 422
    send(user, "lock")
    for route, body in [
        ("ledger", {"period": "FY_2025_26"}),
        ("accounts", CARD),
        ("transactions", entry()),
        ("imports", statement()),
        ("backup", {"password": PASSWORD, "recovery": PASSWORD}),
    ]:
        assert user.post(API + "/" + route, json=body).status_code == 401
    assert user.get(API + "/transactions/1").status_code == 401


def statement(
    raw=b"Date,Narration,Debit,Credit,Balance\n01/04/2025,Lunch,50,,950\n02/04/2025,Deposit,,200,1150\n",
):
    return {
        "account": 1,
        "filename": "example.csv",
        "data": base64.b64encode(raw).decode(),
        "mapping": {"day": 0, "description": 1, "debit": 2, "credit": 3, "balance": 4},
    }


def test_imports_preview_duplicate_and_evidence(user):
    c = user
    data = statement()
    preview = send(c, "imports", **data)
    assert preview["token"] and preview["closing"] == "115000"
    assert not query(c)["has_records"]
    assert send(c, "imports", **data, confirm=preview["token"])["count"] == 2
    assert c.post(API + "/imports", json=data).status_code == 422
    assert query(c)["metrics"]["Income"] == "0"
    assert query(c)["metrics"]["Review"] == "2"
    row = query(c, "ledger")["rows"][0]
    source = c.get(API + f"/transactions/{row['event']}").json()
    assert source["source_row"] == 3 and source["evidence"]["original"][3] == "200"
    assert (
        send(
            c,
            "imports",
            **{
                **statement(
                    b"Date,Narration,Debit,Credit,Balance\n02/05/2025,Shop,15,,1135"
                ),
                "mapping": None,
            },
        )["saved"]["balance"]
        == 4
    )


def test_imports_corrections(user):
    data = statement(
        b"Date,Text,Debit,Credit,Balance\n01/04/2025,A,25,,975\n02/04/2025,B,25,,951"
    )
    assert not send(user, "imports", **data)["token"]
    data["corrections"] = {"3": {"4": "950"}}
    preview = send(user, "imports", **data)
    assert preview["token"]
    assert (
        user.post(
            API + "/imports",
            json={**data, "corrections": {}, "confirm": preview["token"]},
        ).status_code
        == 422
    )
    assert not query(user)["has_records"]
    send(user, "imports", **data, confirm=preview["token"])
    assert query(user)["metrics"]["Bank balances"] == "95000"


def test_imports_excel_and_boundary(user):
    book = Workbook()
    sheet = book.active
    sheet.append(["Date", "Details", "Signed amount"])
    sheet.append([date(2026, 4, 1), "B", "1,25,000.50"])
    sheet.append([date(2026, 3, 31), "A", -10.25])

    def payload():
        buffer = BytesIO()
        book.save(buffer)
        return {
            **statement(buffer.getvalue()),
            "filename": "test.xlsx",
            "mapping": {"day": 0, "description": 1, "amount": 2, "reverse": True},
        }

    data = payload()
    preview = send(user, "imports", **data)
    assert preview["token"] and preview["inflow"] == "12500050"
    send(user, "imports", **data, confirm=preview["token"])
    assert (
        query(user, "ledger")["count"]
        == query(user, "ledger", period="TY_2026_27")["count"]
        == 1
    )
    sheet.append(["01/05/2026", "X", "=SUM(A1:A2)"])
    assert user.post(API + "/imports", json=payload()).status_code == 422


def test_imports_card_direction_and_statement_balances(user):
    payload = {
        **statement(
            b"date,item,amount,indicator,owed,ref\n01/04/2025,Purchase,500,DR,500,A\n02/04/2025,Payment,100,CR,400,B"
        ),
        "account": 2,
        "mapping": {
            "day": 0,
            "description": 1,
            "amount": 2,
            "direction": 3,
            "balance": 4,
            "reference": 5,
            "opening": "0",
            "closing": "500",
        },
    }
    assert send(user, "imports", **payload)["token"] is None
    payload["mapping"]["closing"] = "400"
    preview = send(user, "imports", **payload)
    assert preview["token"] and preview["closing"] == "40000"
    send(user, "imports", **payload, confirm=preview["token"])
    assert query(user)["metrics"]["Card outstanding"] == "40000"
    assert query(user, "ledger", query="Payment")["rows"][0]["reference"] == "B"
    assert query(user)["metrics"]["Cash flow"] == "0"


def test_imports_fail_closed_on_bad_files_and_corrections(user):
    for raw in (
        b"PKfake",
        b"bad\xff",
        b'a,b\nunterminated,"quote',
        b"a,b\nx," + b"1" * 2001,
    ):
        assert user.post(API + "/imports", json=statement(raw)).status_code == 422
    for patch in ({"1": {"2": "0"}}, {"101": {"3": "50"}}):
        assert (
            user.post(
                API + "/imports", json={**statement(), "corrections": patch}
            ).status_code
            == 422
        )
    assert not query(user)["has_records"]


def test_backup_restores_ledger_and_restart(workspace, tmp_path):
    with opened(workspace) as c:
        send(c, "accounts", **BANK)
        send(c, "transactions", **entry())
        data = statement()
        send(c, "imports", **data, confirm=send(c, "imports", **data)["token"])
        expected = query(c, "ledger")
        payload = {"password": PASSWORD, "recovery": "a synthetic backup"}
        archive = c.post(API + "/backup", json=payload)
        assert archive.status_code == 200 and b"Lunch" not in archive.content
        payload["data"] = base64.b64encode(archive.content).decode()
        assert c.post(API + "/restore", json=payload).status_code == 409
    with opened(workspace) as c:
        assert query(c, "ledger") == expected
    other = Workspace(tmp_path / "restored", MemoryStore())
    with client(other) as c:
        headers(c)
        assert (
            c.post(
                API + "/restore", json={**payload, "recovery": "another password"}
            ).status_code
            == 422
        )
        send(c, "restore", **payload)
    with opened(other) as c:
        assert query(c, "ledger") == expected
        assert c.post(API + "/imports", json=data).status_code == 422
