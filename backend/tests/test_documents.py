"""End-to-end document checks using only generated files and disposable encrypted profiles."""

import base64
from io import BytesIO

import pytest
from alembic import command
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader, PdfWriter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from app import database as db
from app.finance.extraction import extract
from app.finance.layouts import card_activity
from app.finance.schemas import Problem
from app.storage import Workspace
from tests.support import MemoryStore
from tests.test_finance import (
    API,
    BANK,
    PASSWORD,
    client,
    headers,
    opened,
    query,
    send,
    statement,
)
from tests.test_finance import user as user
from tests.test_finance import workspace as workspace

PASSWORD_PDF = "synthetic-pdf-test"
TABLE = ["Date Description Amount Balance", "02/04/2025 Coffee -10.00 990.00"]
COLUMNS = {"day": 0, "description": 1, "amount": 2, "balance": 3}


def pdf(lines=TABLE, *, password=False, scan=False):
    data = BytesIO()
    canvas = Canvas(data, pagesize=(650, 400))
    if scan:
        image = Image.new("RGB", (1300, 320), "white")
        draw = ImageDraw.Draw(image)
        draw.multiline_text(
            (45, 60),
            "\n".join(lines),
            fill="black",
            font=ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 52),
            spacing=32,
        )
        canvas.drawImage(ImageReader(image), 0, 200, 650, 160)
    else:
        canvas.setFont("Helvetica", 14)
        for i, line in enumerate(lines):
            canvas.drawString(24, 365 - i * 26, line)
    canvas.save()
    if not password:
        return data.getvalue()
    writer = PdfWriter(clone_from=PdfReader(data))
    writer.encrypt(PASSWORD_PDF, algorithm="AES-256")
    result = BytesIO()
    writer.write(result)
    return result.getvalue()


def upload(raw, name="statement.pdf"):
    return {"filename": name, "data": base64.b64encode(raw).decode()}


def commit(c, body):
    preview = send(c, "imports", **body)
    assert preview["token"], preview
    return send(c, "imports", **body, confirm=preview["token"])


def undo(c, batch):
    return send(c, f"imports/{batch}/undo", confirm=True, reason="Synthetic rollback")[
        "reversed"
    ]


def test_parsers_password_pdf_and_evidence(user, workspace):
    data = pdf(
        [
            "Account holder: Example Person",
            "Account number: XXXX1234",
            "Statement period: 01/04/2025 to 30/04/2025",
            *TABLE,
            "... Roastery",
        ],
        password=True,
    )
    body = {**upload(data), "account": 1}
    for secret in ("", "wrong"):
        response = user.post(API + "/imports", json={**body, "password": secret})
        assert response.status_code == 422 and "Password required" in response.text
    body["password"] = PASSWORD_PDF
    assert send(user, "imports", **body)["details"]["end"] == "2025-04-30"
    body["mapping"] = COLUMNS
    assert not send(user, "imports", **body)["token"]
    receipt = commit(user, {**body, "reviewed": True})
    report = user.get(API + f"/imports/{receipt['batch']}").json()
    assert report["rows"][0]["evidence"]["source"]["page"] == 1
    assert query(user, "ledger")["rows"][0]["description"] == "Coffee Roastery"
    assert PASSWORD_PDF not in str(report)
    with db.transaction(workspace.path, workspace.unlock(PASSWORD)) as con:
        for table in [
            "runs",
            "events",
            "observations",
            "audit_log",
            "batches",
            "versions",
        ]:
            assert PASSWORD_PDF not in str(
                con.exec_driver_sql("SELECT * FROM " + table).all()
            )
    assert "image" in send(
        user, "preview", version=receipt["version"], password=PASSWORD_PDF
    )


def test_parsers_ocr_scanned_statement(user):
    body = {**upload(pdf(scan=True)), "account": 1, "mapping": COLUMNS}
    row = send(user, "imports", **body)["rows"][0]
    assert row["source"]["method"] == "OCR" and 0 <= row["source"]["confidence"] <= 100
    assert row["amount"] == "-1000"
    commit(user, {**body, "reviewed": True})
    assert query(user)["metrics"]["Bank balances"] == "99000"


def test_parsers_debit_card_and_invalid(user):
    for lines, acct, columns in [
        (
            [
                "Date Description Debit Credit Balance",
                "02/04/2025 Grocery 10.50 - 989.50",
            ],
            1,
            {"day": 0, "description": 1, "debit": 2, "credit": 3, "balance": 4},
        ),
        (
            [
                "Date Description Amount Dr/Cr",
                "02/04/2025 Book shop 20.50 DR",
                "03/04/2025 Refund 2.00 CR",
            ],
            2,
            {"day": 0, "description": 1, "amount": 2, "direction": 3},
        ),
        (
            [
                "Date | Description | Value date | Reference | Amount",
                "04/04/2025 | Train fare | 05/04/2025 | ABC | -50",
            ],
            1,
            {"day": 0, "description": 1, "value_date": 2, "reference": 3, "amount": 4},
        ),
    ]:
        commit(
            user,
            {
                **upload(pdf(lines)),
                "mapping": columns,
                "account": acct,
                "reviewed": True,
            },
        )
    assert query(user)["metrics"]["Card outstanding"] == "1850"
    for raw in (b"%PDF-Invalid", b"other", pdf(["Not a statement"])):
        with pytest.raises(Problem):
            extract(raw, "bad.pdf")
    assert (
        user.post(
            API + "/imports",
            json={**upload(pdf(["Card number: XXXX5555", *TABLE])), "account": 2},
        ).status_code
        == 422
    )


def test_vault_versions_delete_restore_and_lock(user, workspace, tmp_path):
    c = user
    raw = b'{"issuer":"Synthetic Ltd"}'
    body = {
        **upload(raw, "proof.json"),
        "month": "2025-06",
        "category": "Certificate",
        "title": "First",
        "employer": "Synthetic Ltd",
    }
    version = send(c, "documents", **body)["version"]
    assert c.post(API + "/documents", json=body).status_code == 422
    send(c, "documents", **{**body, **upload(pdf(), "second.pdf"), "document": 1})
    assert len(c.get(API + "/documents").json()) == 2
    url = API + f"/versions/{version}/download"
    assert c.get(url).content == raw
    assert b"Synthetic Ltd" not in workspace.path.read_bytes()
    assert "Synthetic Ltd" in send(c, "preview", version=version)["text"]
    doc = API + "/documents/1"
    assert c.put(doc, json={"action": "delete"}).status_code == 422
    assert c.put(doc, json={"action": "rename", "title": "Revised"}).is_success
    assert c.put(doc, json={"action": "delete", "confirm": True}).is_success
    assert c.get(url).status_code == 422
    assert c.put(doc, json={"action": "restore"}).is_success
    assert c.get(API + "/documents").json()[0]["title"] == "Revised"
    archive = c.post(API + "/backup", json={"password": PASSWORD, "recovery": PASSWORD})
    other = Workspace(tmp_path / "restore", MemoryStore())
    with client(other) as restored:
        headers(restored)
        send(
            restored,
            "restore",
            password=PASSWORD,
            recovery=PASSWORD,
            data=base64.b64encode(archive.content).decode(),
        )
        send(restored, "unlock", password=PASSWORD)
        assert restored.get(url).content == raw
    send(c, "lock")
    for path in [
        url,
        API + "/documents",
        API + "/coverage/FY_2025_26",
        API + "/imports/1",
    ]:
        assert c.get(path).status_code == 401
    assert c.post(API + "/preview", json={"version": version}).status_code == 401


def test_vault_upgrade_old_batches(workspace, monkeypatch):
    upgrade = command.upgrade
    with monkeypatch.context() as m:
        m.setattr(command, "upgrade", lambda cfg, _: upgrade(cfg, "0002"))
        with opened(workspace) as c:
            send(c, "accounts", **BANK)
        with db.transaction(workspace.path, workspace.unlock(PASSWORD)) as con:
            import hashlib

            raw = b"Date,Details\nA,B"
            con.exec_driver_sql(
                "INSERT INTO batches(account,digest,filename,original,mapping,parser) VALUES(1,?,'old.csv',?,'{}','generic-1')",
                (hashlib.sha256(raw).hexdigest(), raw),
            )
    with opened(workspace) as c:
        assert c.get(API + "/versions/1/download").content == raw
        assert c.get(API + "/documents").json()[0]["runs"][0]["parser"] == "generic-1"
    assert workspace.path.with_suffix(".0002.bak").is_file()


def test_import_integrity_overlap_coverage_undo_reprocess(user):
    c = user
    first = commit(c, {**statement(), "start": "2025-04-01", "end": "2025-04-30"})
    second = {
        **statement(
            b"Date,Narration,Debit,Credit,Balance\n02/04/2025,Deposit,,200,1150\n03/04/2025,Fuel,50,,1100"
        ),
        "start": "2025-04-02",
        "end": "2025-05-31",
    }
    preview = send(c, "imports", **second)
    assert preview["linked"] == 1 and preview["overlaps"] == [first["batch"]]
    other = commit(c, second)
    assert query(c, "ledger")["count"] == 3
    shared = query(c, "ledger", query="Deposit")["rows"][0]["event"]
    assert len(c.get(API + f"/transactions/{shared}").json()["sources"]) == 2
    months = c.get(API + "/coverage/FY_2025_26").json()[0]["months"]
    assert (
        months[0]["overlap"] == 29
        and months[1]["missing"] == 0
        and months[2]["missing"] == 30
    )
    assert undo(c, first["batch"]) == 1
    assert query(c, "ledger")["count"] == 2
    assert undo(c, other["batch"]) == 2
    assert query(c, "ledger")["count"] == 0
    new = commit(
        c,
        {"account": 1, "version": first["version"], "mapping": statement()["mapping"]},
    )
    assert new["batch"] != first["batch"]
    assert (
        c.get(API + f"/imports/{first['batch']}").json()["rows"][0]["evidence"][
            "original"
        ][1]
        == "Lunch"
    )


def test_import_integrity_ambiguous_partial_stale(user):
    c = user
    mapping = {"day": 0, "description": 1, "amount": 2}

    def file(rows):
        return {
            **upload(("Date,Description,Amount\n" + rows).encode(), "file.csv"),
            "account": 1,
            "mapping": mapping,
        }

    row = "01/04/2025,Coffee,-25"
    pending = file(row + "\n" + row)
    old = send(c, "imports", **pending)["token"]
    commit(c, file(row))
    assert c.post(API + "/imports", json={**pending, "confirm": old}).status_code == 422
    review = send(c, "imports", **pending)
    assert not review["token"]
    event = review["rows"][0]["candidates"][0]["event"]
    assert not send(c, "imports", **pending, decisions={"2": event, "3": event})[
        "token"
    ]
    commit(c, {**pending, "decisions": {"2": event, "3": "new"}})
    assert query(c, "ledger")["count"] == 2
    bad = file("bad,row,-1\n02/04/2025,Bus,-4")
    assert not send(c, "imports", **bad)["token"]
    assert query(c, "ledger")["count"] == 2
    receipt = commit(c, {**bad, "decisions": {"2": "exclude"}})
    assert receipt["excluded"] == 1 and query(c, "ledger")["count"] == 3


def test_parsers_card_activity_and_sign(user):
    examples = {
        "POS store": "Purchase",
        "REFUND Shop": "Refund",
        "Reversal": "Reversal",
        "EMI principal": "EMI principal",
        "EMI interest": "EMI interest",
        "Processing fees": "Processing fee",
        "annual fees": "Annual fee",
        "IGST": "GST",
        "Cash back": "Cashback",
        "payment received": "Bill payment",
        "Mystery": "Needs review",
    }
    for text, label in examples.items():
        assert card_activity(text) == label
    body = {
        **upload(
            b"Date,Description,Amount,DR/CR\n02/04/2025,Cashback,-4,CR", "card.csv"
        ),
        "account": 2,
        "mapping": {"day": 0, "description": 1, "amount": 2, "direction": 3},
    }
    assert not send(user, "imports", **body)["token"]
    result = send(user, "imports", **body, corrections={"2": {"2": "4"}})
    assert result["token"] and result["rows"][0]["activity"] == "Cashback"


def test_import_integrity_link_to_manual_and_reject_stale_undo(user):
    from tests.test_finance import entry

    c = user
    event = send(c, "transactions", **entry("-25", description="Coffee"))["event"]
    body = {
        **upload(
            b"Date,Description,Amount\n02/04/2025,Coffee,-25\n03/04/2025,Tea,-12",
            "bank.csv",
        ),
        "account": 1,
        "mapping": {"day": 0, "description": 1, "amount": 2},
        "decisions": {"2": event},
    }
    receipt = commit(c, body)
    assert receipt["linked"] == 1 and receipt["count"] == 1
    route = f"/imports/{receipt['batch']}/undo"
    assert (
        c.post(API + route, json={"confirm": False, "reason": "Cancel"}).status_code
        == 422
    )
    assert query(c, "ledger")["count"] == 2
    assert undo(c, receipt["batch"]) == 1
    assert (
        c.post(API + route, json={"confirm": True, "reason": "Again"}).status_code
        == 422
    )
    assert query(c, "ledger")["rows"][0]["event"] == event


def test_vault_image_formats_and_mismatched_files(user):
    for fmt in ("PNG", "JPEG"):
        data = BytesIO()
        Image.new("RGB", (120, 60), "white").save(data, format=fmt)
        body = {
            **upload(data.getvalue(), "example." + fmt.lower()),
            "category": "Proof",
            "month": "2025-08",
            "title": "Synthetic",
        }
        version = send(user, "documents", **body)["version"]
        assert send(user, "preview", version=version)["image"].startswith(
            "data:image/png;base64,"
        )
    for name in ("invalid.png", "fake.pdf", "fake.json", "fake.csv"):
        assert (
            user.post(
                API + "/documents",
                json={**body, **upload(b"%PDF-not a real image", name)},
            ).status_code
            == 422
        )
