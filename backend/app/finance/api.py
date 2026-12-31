"""Authenticated local finance routes. A request is one atomic unit of work."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager

from cryptography.exceptions import InvalidTag
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field, SecretStr
from sqlalchemy import Connection

from app import database as db
from app.domain import Input, Unlock
from app.finance import imports, ledger, queries
from app.finance.ledger import Row
from app.finance.schemas import (
    Account,
    DashboardFilters,
    Filters,
    Import,
    Manual,
    Problem,
    Reversal,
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

    @api.post("/imports")
    def statement(req: Request, body: Import) -> Row:
        with transaction(req) as con:
            return imports.process(con, body)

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
