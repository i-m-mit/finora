"""Local API scenarios for matching, review and import decisions."""

from tests.test_finance import BANK, entry, query, send, statement
from tests.test_finance import user as user
from tests.test_finance import workspace as workspace
from tests.test_foundation import API


def add(
    c,
    value,
    description,
    account=1,
    treatment="Unclassified",
    category="Unknown",
    **kwargs,
):
    event = send(
        c,
        "transactions",
        **entry(
            value,
            category,
            treatment,
            description=description,
            account=account,
            **kwargs,
        ),
    )["event"]
    return rev(c, event)


def rev(c, event):
    return {
        "event": event,
        "version": c.get(f"{API}/transactions/{event}").json()["entries"][0]["id"],
    }


def link(c, first, second, kind):
    return send(c, "matches", first=first, second=second, kind=kind, confirm=True)["id"]


def unlink(c, number):
    send(c, f"matches/{number}/unlink", reason="Wrong counterpart", confirm=True)


def reject(c, path, **data):
    res = c.post(f"{API}/{path}", json=data)
    assert res.status_code == 422, res.text


def test_ambiguous_matches_require_confirmation_and_fresh_revisions(user):
    c = user
    send(c, "accounts", **{**BANK, "name": "Second", "suffix": "8754", "opening": "0"})
    first = add(c, "-100000", "NEFT to 8754", reference="UTR1001")
    second = add(c, "100000", "Credit", 3, reference="UTR1001")
    third = add(c, "100000", "Credit", 3, reference="UTR1002")
    candidates = send(c, "matches/candidates", **first)
    assert (
        candidates["count"] == 2
        and candidates["options"][0]["other"]["event"] == second["event"]
    )
    assert "Account ending" in candidates["options"][0]["reasons"]
    assert query(c)["metrics"]["Review"] == "3"
    reject(c, "matches", first=first, second=second, kind="Transfer", confirm=False)
    reject(c, "matches", first=first, second=second, kind="Card payment", confirm=True)
    number = link(c, second, first, "Transfer")
    reject(c, "matches", first=first, second=third, kind="Transfer", confirm=True)
    current = rev(c, first["event"])
    reject(c, "matches", first=current, second=third, kind="Transfer", confirm=True)
    reject(
        c,
        f"transactions/{first['event']}/reverse",
        version=current["version"],
        reason="Invalid",
    )
    assert query(c, "ledger", matched_only=True)["count"] == 2
    assert query(c, account=1)["metrics"]["Cash flow"] == "0"
    assert query(c)["metrics"]["Review"] == "1"
    unlink(c, number)
    assert query(c)["metrics"]["Review"] == "3"
    assert query(c, "ledger", matched_only=True)["count"] == 0
    reject(c, f"matches/{number}/unlink", reason="Repeat", confirm=True)


def test_equal_amount_alone_not_suggested_and_reversal_history(user):
    a = add(user, "-30", "Shop", treatment="Expense", category="Books")
    b = add(user, "30", "Returned")
    assert not send(user, "matches/candidates", **a)["options"]
    assert (
        send(user, "matches/candidates", **a, search="Returned")["options"][0][
            "confidence"
        ]
        == 0
    )
    number = link(user, a, b, "Reversal")
    assert query(user)["metrics"]["Expenditure"] == "0"
    unlink(user, number)
    assert query(user)["spending"] == {"Books": "3000"}
    assert len(user.get(f"{API}/transactions/{a['event']}").json()["entries"]) == 5


def test_rules_import_conflict_revision_and_undo_guard(user):
    c = user
    raw = statement(
        b"Date,Narration,Debit,Credit,Balance\n01/04/2025,UPI/SWIGGY,50,,950\n02/04/2025,SALARY,,200,1150\n"
    )
    before = send(c, "imports", **raw)
    assert before["rows"][0]["suggestion"]["automatic"]
    assert before["rows"][1]["suggestion"]["category"] == "Potential salary"
    rule = send(
        c,
        "rules",
        pattern="SWIGGY",
        mode="Contains",
        direction="Debit",
        category="Food",
        treatment="Expense",
        automatic=True,
    )
    reject(c, "imports", **raw, confirm=before["token"])
    assert send(c, "imports", **raw)["rows"][0]["suggestion"]["confidence"] == 0
    send(c, "rules", **{**rule, "enabled": False})
    reject(c, "rules", **rule)
    preview = send(c, "imports", **raw)
    result = send(c, "imports", **raw, confirm=preview["token"])
    assert query(c)["spending"] == {"Dining": "5000"}
    assert query(c)["metrics"]["Review"] == "1" and query(c)["metrics"]["Income"] == "0"
    row = query(c, "review", metric="Review")["rows"][0]
    assert row["suggestion"]["confidence"] == 75
    other = add(c, "-200", "Correction")
    number = link(c, other, rev(c, row["event"]), "Reversal")
    path = f"imports/{result['batch']}/undo"
    reject(c, path, reason="Replace", confirm=True)
    assert query(c)["spending"] == {"Dining": "5000"}
    unlink(c, number)
    assert send(c, path, reason="Replace", confirm=True)["reversed"] == 2


def test_classification_learning_flag_and_atomic_bulk(user):
    c = user
    a = add(c, "-21", "Example store")
    b = add(c, "-22", "Example store")
    credit = add(c, "21", "Unknown")
    body = {"category": "Books", "treatment": "Expense"}
    reject(c, "review/classify", items=[a, credit], **body)
    send(c, "review/classify", items=[a], **body)
    assert (
        query(c, "review", query="Example", metric="Review")["rows"][0]["suggestion"][
            "category"
        ]
        == "Books"
    )
    send(c, "review/classify", items=[b], remember=True, **body)
    raw = statement(
        b"Date,Narration,Debit,Credit,Balance\n01/04/2025,Example store,3,,997\n"
    )
    preview = send(c, "imports", **raw)
    assert preview["rows"][0]["suggestion"]["automatic"]
    send(c, "imports", **raw, confirm=preview["token"])
    assert query(c)["spending"] == {"Books": "4600"}
    fresh = rev(c, a["event"])
    send(c, "review/flag", **fresh, flagged=True)
    assert query(c)["metrics"]["Review"] == "2"
    send(c, "review/flag", **fresh, flagged=False)
    assert query(c)["metrics"]["Review"] == "1"
    assert query(c)["metrics"]["Income"] == "0"
    reject(c, "review/classify", items=[a], **body)
    send(
        c,
        "review/classify",
        items=[fresh, rev(c, b["event"])],
        category="Stationery",
        treatment="Expense",
    )
    assert query(c)["spending"]["Stationery"] == "4300"
    send(c, "lock")
    assert c.get(API + "/rules").status_code == 401
    assert c.post(API + "/matches/candidates", json=credit).status_code == 401


def test_seed_boundaries_reference_and_exact_rules(user):
    c = user
    for name, category in [
        ("UPI-Zomato", "Dining"),
        ("UBER * TRIP", "Travel"),
        ("netflix", "Subscriptions"),
    ]:
        add(c, "-1", name)
        r = query(c, "review", query=name)["rows"][0]
        assert r["suggestion"]["category"] == category
    add(c, "-1", "tuber")
    assert query(c, "review", query="tuber")["rows"][0]["suggestion"] is None
    add(c, "1", "INT.PD")
    assert not query(c, "review", query="INT.PD")["rows"][0]["suggestion"]["automatic"]
    add(c, "-1", "EMI SWIGGY")
    assert (
        query(c, "review", query="EMI SWIGGY")["rows"][0]["suggestion"]["confidence"]
        == 55
    )
    add(c, "-1", "Known payee", reference="UTR42")
    rule = dict(
        mode="Reference",
        pattern="utr42",
        direction="Debit",
        category="Fund",
        treatment="Investment",
    )
    send(c, "rules", **rule)
    assert (
        query(c, "review", query="Known payee")["rows"][0]["suggestion"]["category"]
        == "Fund"
    )
    exact = {**rule, "mode": "Exact", "pattern": "Known payee", "automatic": True}
    send(c, "rules", **exact)
    reject(c, "rules", **{**exact, "pattern": "  KNOWN   payee "})
    reject(c, "rules", **{**rule, "treatment": "Income"})
    assert query(c)["metrics"]["Income"] == "0"


def test_partial_refund_search_and_restoration_of_flags(user):
    c = user
    debit = add(c, "-18", "Train", 1, "Expense", "Travel")
    credit = add(c, "9", "Refund", 1, "Adjustment", "Check")
    send(c, "review/flag", **credit, flagged=True)
    assert not send(c, "matches/candidates", **credit)["options"]
    found = send(c, "matches/candidates", **credit, search="#" + str(debit["event"]))
    assert found["count"] == 1 and found["options"][0]["confidence"] == 0
    number = link(c, debit, credit, "Refund")
    assert query(c)["metrics"]["Review"] == "0"
    unlink(c, number)
    assert query(c)["metrics"]["Review"] == "1"
    for r in (debit, credit):
        history = c.get(f"{API}/transactions/{r['event']}").json()
        assert history["matches"][0]["reason"] == "Wrong counterpart"
        for j in history["entries"]:
            assert sum(int(line["amount"]) for line in j["lines"]) == 0
