"""Authenticated local finance routes. A request is one atomic unit of work."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager

from cryptography.exceptions import InvalidTag
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field, SecretStr
from sqlalchemy import Connection

from app import database as db
from app.domain import Input, Period, Unlock
from app.finance import (
    classification,
    employment,
    imports,
    ledger,
    pay_report,
    queries,
    reconciliation,
    vault,
)
from app.finance.extraction import extract
from app.finance.ledger import Row
from app.finance.pay_reader import read_pay
from app.finance.pay_schema import Employer, PayLink, PayRecord, ReadPay
from app.finance.schemas import (
    Account,
    Candidates,
    Classification,
    DashboardFilters,
    DocumentChange,
    Filters,
    Flag,
    Identifier,
    Import,
    Manual,
    Match,
    PreviewFile,
    Problem,
    Reversal,
    Rule,
    Undo,
    Upload,
)
from app.finance.sheets import decode
from app.session import Session
from app.storage import Workspace


class Backup(Unlock):
    recovery: SecretStr = Field(min_length=12, max_length=256)


class Restore(Input):
    password: SecretStr = Field(min_length=12, max_length=256)
    recovery: SecretStr = Field(min_length=12, max_length=256)
    data: str


def routes(
    workspace: Workspace,
    session: Session,
    authorise: Callable[[Request], bytes],
    authenticate: Callable[[str], bytes],
) -> APIRouter:
    api = APIRouter()

    @contextmanager
    def transaction(req: Request) -> Iterator[Connection]:
        with session.mutex, db.transaction(workspace.path, authorise(req)) as con:
            yield con

    @api.get("/employment/{year}")
    def employment_report(req: Request, year: Period) -> Row:
        with transaction(req) as con:
            return pay_report.summary(con, year)

    @api.post("/employers")
    def save_employer(req: Request, body: Employer) -> Row:
        with transaction(req) as con:
            return employment.employer(con, body)

    @api.post("/pay/read")
    def read(req: Request, body: ReadPay) -> Row:
        with transaction(req) as con:
            raw, name = vault.original(con, body.version)
        result = read_pay(
            extract(
                raw,
                name,
                body.password.get_secret_value(),
                mode="employment",
                force=body.force_ocr,
            )
        )
        with transaction(req) as con:
            vault.original(con, body.version)
            return result

    @api.post("/pay")
    def save_pay(req: Request, body: PayRecord) -> Row:
        extraction = read(req, body.source) if body.source else {}
        with transaction(req) as con:
            return employment.save(con, body, extraction)

    @api.get("/pay/{number}")
    def pay_source(req: Request, number: Identifier) -> Row:
        with transaction(req) as con:
            return employment.detail(con, number)

    @api.post("/pay/{number}/withdraw")
    def remove_pay(req: Request, number: Identifier, body: Undo) -> Row:
        with transaction(req) as con:
            employment.withdraw(con, number, body)
            return {"withdrawn": number}

    @api.get("/pay/{number}/credits")
    def salary_candidates(req: Request, number: Identifier) -> list[Row]:
        with transaction(req) as con:
            return employment.credits(con, number)

    @api.post("/pay-links")
    def match_salary(req: Request, body: PayLink) -> Row:
        with transaction(req) as con:
            return employment.link(con, body)

    @api.post("/pay-links/{number}/unlink")
    def unlink_salary(req: Request, number: Identifier, body: Undo) -> Row:
        with transaction(req) as con:
            employment.unlink(con, number, body)
            return {"unlinked": number}

    @api.post("/accounts")
    def add_account(req: Request, body: Account) -> Row:
        with transaction(req) as con:
            return {"id": ledger.save_account(con, body)}

    @api.put("/accounts/{number}")
    def edit_account(req: Request, number: int, body: Account) -> Row:
        with transaction(req) as con:
            return {"id": ledger.save_account(con, body, number)}

    @api.post("/transactions")
    def add(req: Request, body: Manual) -> Row:
        with transaction(req) as con:
            return {"event": ledger.record(con, body)}

    @api.put("/transactions/{event}")
    def edit(req: Request, event: int, body: Manual) -> Row:
        with transaction(req) as con:
            return {"event": ledger.record(con, body, event=event)}

    @api.post("/transactions/{event}/reverse")
    def undo(req: Request, event: int, body: Reversal) -> Row:
        with transaction(req) as con:
            ledger.reverse(con, event, body)
            return {"event": event}

    @api.get("/transactions/{event}")
    def source(req: Request, event: int) -> Row:
        with transaction(req) as con:
            return ledger.history(con, event)

    @api.post("/ledger")
    def search(req: Request, body: Filters) -> Row:
        with transaction(req) as con:
            return queries.transactions(con, body)

    @api.post("/dashboard")
    def summary(req: Request, body: DashboardFilters) -> Row:
        with transaction(req) as con:
            return queries.dashboard(con, Filters(**body.model_dump()))

    @api.get("/rules")
    def list_rules(req: Request) -> list[Row]:
        with transaction(req) as con:
            return classification.rules(con)

    @api.post("/rules")
    def save_rule(req: Request, body: Rule) -> Row:
        with transaction(req) as con:
            return classification.save_rule(con, body)

    @api.post("/review")
    def review(req: Request, body: Filters) -> Row:
        with transaction(req) as con:
            result = queries.transactions(con, body)
            classification.annotate(con, result["rows"])
            return result

    @api.post("/review/flag")
    def flag(req: Request, body: Flag) -> Row:
        with transaction(req) as con:
            classification.flag(con, body)
            return {"flagged": body.flagged}

    @api.post("/review/classify")
    def classify(req: Request, body: Classification) -> Row:
        with transaction(req) as con:
            classification.classify(con, body)
            return {"classified": len(body.items)}

    @api.post("/matches/candidates")
    def candidates(req: Request, body: Candidates) -> Row:
        with transaction(req) as con:
            return reconciliation.candidates(con, body)

    @api.post("/matches")
    def match(req: Request, body: Match) -> Row:
        with transaction(req) as con:
            return reconciliation.confirm(con, body)

    @api.post("/matches/{number}/unlink")
    def unlink(req: Request, number: Identifier, body: Undo) -> Row:
        with transaction(req) as con:
            reconciliation.unlink(con, number, body)
            return {"unlinked": number}

    @api.post("/imports")
    def statement(req: Request, body: Import) -> Row:
        with transaction(req) as con:
            raw, name = vault.resolve(con, body)
            ledger.account(con, body.account)
        extracted = extract(
            raw, name, body.password.get_secret_value(), force=body.force_ocr
        )
        with transaction(req) as con:
            # Do not hold an unlocked session or write lock while the worker parses.
            vault.resolve(con, body)
            return imports.process(con, body, raw, name, extracted)

    @api.get("/documents")
    def listing(req: Request) -> list[Row]:
        with transaction(req) as con:
            return vault.catalogue(con)

    @api.post("/documents")
    def upload(req: Request, body: Upload) -> Row:
        with transaction(req) as con:
            raw, name = vault.resolve(con, body)
        extract(raw, name, body.password.get_secret_value(), mode="validate")
        with transaction(req) as con:
            vault.resolve(con, body)
            return {"version": vault.store(con, body, raw, name)}

    @api.put("/documents/{document}")
    def change_document(
        req: Request, document: Identifier, body: DocumentChange
    ) -> Row:
        with transaction(req) as con:
            vault.change(con, document, body)
            return {"changed": True}

    @api.post("/preview")
    def preview(req: Request, body: PreviewFile) -> Row:
        if not body.version:
            raise Problem("Select a stored version.")
        with transaction(req) as con:
            raw, name = vault.resolve(con, body)
        result = extract(
            raw, name, body.password.get_secret_value(), mode="preview", page=body.page
        )
        with session.mutex:
            authorise(req)
            return result

    @api.get("/versions/{version}/download")
    def download(req: Request, version: Identifier) -> Response:
        with transaction(req) as con:
            raw, _ = vault.original(con, version)
            return Response(
                raw,
                media_type="application/octet-stream",
                headers={"Content-Disposition": "attachment"},
            )

    @api.get("/coverage/{year}")
    def periods(req: Request, year: Period) -> list[Row]:
        with transaction(req) as con:
            return vault.coverage(con, year)

    @api.get("/imports/{batch}")
    def import_report(req: Request, batch: Identifier) -> Row:
        with transaction(req) as con:
            return vault.report(con, batch)

    @api.post("/imports/{batch}/undo")
    def undo_import(req: Request, batch: Identifier, body: Undo) -> Row:
        with transaction(req) as con:
            return vault.withdraw(con, batch, body)

    @api.post("/backup")
    def backup(req: Request, body: Backup) -> Response:
        with session.mutex:
            authorise(req)
            password = body.password.get_secret_value()
            authenticate(password)
            if len(body.recovery.get_secret_value().strip()) < 12:
                raise Problem("Use a longer backup passphrase.")
            if workspace.path.stat().st_size > 63_000_000:
                raise Problem(
                    "Use the offline backup command for databases over 63 MB."
                )
            data = workspace.backup(password, body.recovery.get_secret_value())
            return Response(
                data,
                media_type="application/octet-stream",
                headers={"Content-Disposition": "attachment; filename=Finora.finora"},
            )

    @api.post("/restore")
    def restore(body: Restore) -> Row:
        with session.mutex:
            if workspace.active.exists():
                raise HTTPException(409, "Restore only into an empty installation.")
            try:
                workspace.restore(
                    decode(body.data, 64_000_000),
                    body.recovery.get_secret_value(),
                    body.password.get_secret_value(),
                )
            except (InvalidTag, ValueError):
                raise Problem(
                    "Check your backup, recovery passphrase and new password."
                ) from None
            return {"restored": True}

    return api
