"""Economic totals must reconcile to evidence, not to statement row counts."""

import base64

from alembic import command

from app.storage import Workspace
from tests.support import MemoryStore
from tests.test_finance import BANK, entry, opened, query, send
from tests.test_finance import user as user
from tests.test_finance import workspace as workspace
from tests.test_foundation import API, PASSWORD, client, headers
from tests.test_reconciliation import add, link, reject, rev, unlink


def check(c, **expected):
    metrics = query(c)["metrics"]
    for key, value in expected.items():
        metric = key.replace("_", " ")
        assert metrics[metric] == str(value)
        assert query(c, "ledger", metric=metric)["total"] == str(value)


def test_transfer_boundary_and_card_payment(user):
    c = user
    send(c, "accounts", **{**BANK, "name": "Second", "suffix": "8754", "opening": "0"})
    bank = add(c, "-100000", "NEFT", day="2026-03-31")
    deposit = add(c, "100000", "NEFT credit", 3, day="2026-04-01")
    link(c, bank, deposit, "Transfer")
    check(c, Income=0, Expenditure=0, Cash_flow=0)
    assert query(c, period="TY_2026_27")["metrics"]["Cash flow"] == "0"
    add(c, "-50000", "Computer", 2, "Expense", "Shopping")
    bank = add(c, "-50000", "Card payment")
    card = add(c, "50000", "Paid", 2)
    link(c, bank, card, "Card payment")
    check(c, Income=0, Expenditure=5000000, Card_outstanding=0, Cash_flow=-5000000)
    for value in ("-100", "-200"):
        add(c, value, "Separate purchase", 2, "Expense", "Shopping")
    link(c, add(c, "-225", "Partial bill"), add(c, "225", "Paid", 2), "Card payment")
    check(c, Income=0, Expenditure=5030000, Card_outstanding=7500, Cash_flow=-5022500)


def test_refunds_and_reimbursements_bounded_across_splits(user):
    c = user
    debit = add(
        c,
        "-5000",
        "Trip",
        treatment="Expense",
        splits=[
            {"category": "Travel", "amount": "3000"},
            {"category": "Food", "amount": "2000"},
        ],
    )
    first = link(c, debit, add(c, "2000", "Trip refund"), "Refund")
    check(c, Expenditure=300000, Income=0)
    link(c, debit, add(c, "2500", "Trip reimbursement"), "Reimbursement")
    assert query(c)["spending"] == {"Travel": "0", "Food": "50000"}
    over = add(c, "800", "Extra")
    reject(c, "matches", first=debit, second=over, kind="Refund", confirm=True)
    unlink(c, first)
    link(c, debit, over, "Refund")
    assert query(c)["spending"] == {"Travel": "120000", "Food": "50000"}
    check(c, Expenditure=170000, Income=0)


def test_emi_loan_and_investment_flows(user):
    c = user
    charge = add(c, "-1200", "Phone", 2, "Expense", "Shopping")
    link(c, charge, add(c, "1200", "Phone EMI", 2), "EMI conversion")
    add(
        c,
        "-110.25",
        "EMI",
        2,
        "EMI instalment",
        "Phone principal",
        interest="10",
        fees="0.25",
    )
    check(c, Expenditure=121025, Card_outstanding=11025, Income=0, Cash_flow=0)
    add(c, "15000", "Loan", 1, "Loan received", "Loan")
    add(
        c,
        "-550",
        "Loan instalment",
        1,
        "Loan repayment",
        "Loan",
        interest="45",
        fees="5",
    )
    add(c, "-250", "Fund", 1, "Investment", "Mutual funds")
    add(c, "150", "Fund redemption", 1, "Redemption", "Mutual funds")
    check(c, Income=0, Expenditure=126025, Investments=25000, Cash_flow=1435000)
    assert query(c, category="Loan")["metrics"]["Expenditure"] == "0"
    assert (
        query(c, "ledger", metric="Expenditure", category="Interest expenses")["total"]
        == "5500"
    )
    assert query(c)["spending"] == {
        "Shopping": "120000",
        "Interest expenses": "5500",
        "Bank charges": "525",
    }
    for interest in ("100.01", "-1", "1.999"):
        reject(
            c,
            "transactions",
            **entry("-100", "Loan", "Loan repayment", interest=interest),
        )
    reject(c, "transactions", **entry("100", "Loan", "Loan repayment"))
    reject(c, "transactions", **entry("-100", "Shopping", "Expense", fees="1"))
    reject(c, "transactions", **entry("100", "Phone", "EMI conversion", account=2))


def test_upgrade_preserves_ledger_and_match_survives_restart(workspace, monkeypatch):
    original = command.upgrade
    with monkeypatch.context() as m:
        m.setattr(command, "upgrade", lambda cfg, _: original(cfg, "0003"))
        with opened(workspace) as c:
            send(c, "accounts", **BANK)
            send(c, "transactions", **entry())
    with opened(workspace) as c:
        assert workspace.path.with_suffix(".0003.bak").is_file()
        before = query(c, "ledger")["rows"][0]
        number = link(c, rev(c, before["event"]), add(c, "125.55", "Refund"), "Refund")
    with opened(workspace) as c:
        check(c, Expenditure=0)
        unlink(c, number)
        check(c, Expenditure=12555)


def test_restore_preserves_rules_matches_and_evidence(workspace, tmp_path):
    with opened(workspace) as c:
        send(c, "accounts", **BANK)
        a = add(c, "-1.23", "Travel")
        send(
            c,
            "review/classify",
            items=[a],
            treatment="Expense",
            category="Transport",
            remember=True,
        )
        number = link(c, rev(c, a["event"]), add(c, "1.23", "Refund"), "Refund")
        rules = c.get(API + "/rules").json()
        payload = {"password": PASSWORD, "recovery": "Synthetic recovery phrase"}
        archive = c.post(API + "/backup", json=payload)
        assert archive.status_code == 200 and b"Transport" not in archive.content
    restored = Workspace(tmp_path / "restored", MemoryStore())
    with client(restored) as c:
        headers(c)
        send(c, "restore", **payload, data=base64.b64encode(archive.content).decode())
    with opened(restored) as c:
        assert c.get(API + "/rules").json() == rules
        check(c, Expenditure=0)
        unlink(c, number)
        check(c, Expenditure=123)
        assert query(c)["spending"] == {"Transport": "123"}
