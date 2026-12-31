import asyncio
import errno
import os
import secrets
import socket
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, closing, suppress
from http.client import HTTPConnection
from http.client import HTTPException as HTTPClientError
from pathlib import Path
from typing import Any

import uvicorn
from cryptography.exceptions import InvalidTag
from fastapi import APIRouter, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from app import database as db
from app.domain import ChangePassword, Profile, SelectPeriod, Setup, Unlock
from app.finance.api import routes
from app.finance.schemas import Problem
from app.security import content_policy
from app.session import Session
from app.storage import HOME, Workspace, system_store

HOST = "127.0.0.1"
LOCAL_NAME = "finora.localhost"
PORT = 3100
COOKIE = "finora_session"
STATIC = Path(__file__).resolve().parents[2] / "frontend/out"
Result = dict[str, Any]


def present(p: Profile) -> Result:
    return {**p.model_dump(exclude={"pan"}), "panSuffix": p.pan[-3:]}


def create_app(workspace: Workspace, port: int = PORT) -> FastAPI:
    session = Session()
    csp = content_policy(STATIC)
    allowed_hosts = {f"{name}:{port}" for name in (HOST, LOCAL_NAME)}

    async def reap() -> None:
        while True:
            await asyncio.sleep(1)
            await run_in_threadpool(session.expire)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        with workspace.exclusive():
            timer = asyncio.create_task(reap())
            try:
                yield
            finally:
                timer.cancel()
                with suppress(asyncio.CancelledError):
                    await timer
                session.lock()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    api = APIRouter(prefix="/api/v1")
    app.state.session = session

    @app.exception_handler(Problem)
    async def invalid_finance(_: Request, exc: Problem) -> Response:
        return JSONResponse({"detail": str(exc)}, 422)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError) -> Response:
        issue = exc.errors()[0]
        field = issue["loc"][-1]
        cause = issue.get("ctx", {}).get("error")
        if isinstance(cause, Problem):
            return JSONResponse({"detail": str(cause)}, 422)
        message = {
            "dob": "Check your date of birth.",
            "pan": "Check the PAN format.",
            "name": "Enter a valid name.",
            "password": "Check your password length.",
            "replacement": "Use at least 12 characters.",
            "day": "Choose a valid transaction date or map its column.",
            "description": "Enter a description or map its column.",
            "header": "Choose a header row between 1 and 100.",
            "suffix": "Enter the last four digits.",
            "recovery": "Use a backup passphrase of 12–256 characters.",
        }.get(str(field), "Check the entered details.")
        return JSONResponse({"detail": message}, 422)

    @app.middleware("http")
    async def guard(
        req: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        hosts = req.headers.getlist("host")
        origins = req.headers.getlist("origin")
        if (
            len(hosts) != 1
            or hosts[0] not in allowed_hosts
            or (origins and origins != [f"http://{hosts[0]}"])
            or req.headers.get("sec-fetch-site") == "cross-site"
        ):
            return JSONResponse({"detail": "Invalid origin."}, 403)
        if req.method not in ("GET", "HEAD"):
            if not origins or not secrets.compare_digest(
                req.headers.get("x-finora-csrf", "").encode(), session.csrf.encode()
            ):
                return JSONResponse({"detail": "Refresh Finora and try again."}, 403)
            size = req.headers.get("content-length", "")
            limit = {
                "/api/v1/imports": 20_000_000,
                "/api/v1/documents": 17_000_000,
                "/api/v1/restore": 86_000_000,
            }.get(req.url.path, 16384)
            if not size.isdecimal() or len(size) > 8 or int(size) > limit:
                return JSONResponse({"detail": "Request too large."}, 413)
            if req.headers.get("content-type", "").split(";")[0] != "application/json":
                return JSONResponse({"detail": "JSON required."}, 415)
        try:
            res = await call_next(req)
        except Exception:
            res = JSONResponse(
                {
                    "detail": "Could not access protected storage. Check macOS Keychain and retry."
                },
                503,
            )
        res.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": csp,
            }
        )
        return res

    def authorise(req: Request) -> bytes:
        if not session.valid(req.cookies.get(COOKIE, "")) or session.key is None:
            raise HTTPException(401, "Your workspace is locked.")
        return session.key

    def authenticate(password: str) -> bytes:
        if session.retry_at > time.monotonic():
            raise HTTPException(429, "Too many attempts. Wait a minute and try again.")
        try:
            return workspace.unlock(password)
        except InvalidTag:
            session.failed()
            raise HTTPException(401, "Incorrect password. Try again.") from None

    def login(res: Response, key: bytes, p: Profile) -> Result:
        res.set_cookie(
            COOKIE,
            session.begin(key, p.minutes),
            httponly=True,
            samesite="strict",
            path="/api/v1",
        )
        return present(p)

    @app.get("/health")
    def health() -> Result:
        return {"status": "ok"}

    @api.get("/session")
    def status(req: Request) -> Result:
        with session.mutex:
            return {
                "configured": workspace.active.exists(),
                "unlocked": session.valid(req.cookies.get(COOKIE, "")),
                "csrf": session.csrf,
            }

    @api.post("/setup")
    def setup(body: Setup, res: Response) -> Result:
        with session.mutex:
            if workspace.active.exists():
                raise HTTPException(409, "A profile already exists. Refresh to unlock.")
            try:
                key = workspace.create(
                    body.password.get_secret_value(), profile=body.profile
                )
            except ValueError:
                raise HTTPException(
                    422, "Check your password and profile details."
                ) from None
            return login(res, key, body.profile)

    @api.post("/unlock")
    def unlock(body: Unlock, res: Response) -> Result:
        with session.mutex:
            key = authenticate(body.password.get_secret_value())
            with db.transaction(workspace.path, key) as con:
                db.migrate(con, workspace.path)
                p = db.load(con)
                db.audit(con, "unlock")
            return login(res, key, p)

    @api.post("/lock")
    def lock(req: Request, res: Response) -> Result:
        with session.mutex:
            authorise(req)
            session.lock()
            res.delete_cookie(COOKIE, path="/api/v1")
            return {"locked": True}

    @api.get("/profile")
    def profile(req: Request) -> Result:
        with session.mutex, db.transaction(workspace.path, authorise(req)) as con:
            return present(db.load(con))

    @api.post("/activity")
    def activity(req: Request) -> Result:
        with session.mutex, db.transaction(workspace.path, authorise(req)) as con:
            session.touch(db.load(con).minutes)
            return {"active": True}

    @api.put("/profile")
    def update(body: Profile, req: Request) -> Result:
        with session.mutex:
            with db.transaction(workspace.path, authorise(req)) as con:
                try:
                    db.save(con, body)
                except ValueError:
                    raise HTTPException(
                        409, "Year changed. Refresh and retry."
                    ) from None
                saved = db.load(con)
            session.touch(saved.minutes)
            return present(saved)

    @api.post("/year")
    def year(body: SelectPeriod, req: Request) -> Result:
        with session.mutex, db.transaction(workspace.path, authorise(req)) as con:
            con.execute(
                text("UPDATE preferences SET period=:period"), {"period": body.period}
            )
            p = db.load(con)
            db.audit(con, "select_year", p)
            session.touch(p.minutes)
            return present(p)

    @api.post("/password")
    def password(body: ChangePassword, req: Request, res: Response) -> Result:
        with session.mutex:
            key = authorise(req)
            old = body.password.get_secret_value()
            authenticate(old)
            with db.transaction(workspace.path, key) as con:
                p = db.load(con)
                db.audit(con, "password_change_requested")
            try:
                workspace.change(old, body.replacement.get_secret_value())
            except ValueError:
                raise HTTPException(
                    422, "Use at least 12 non-padding characters."
                ) from None
            return login(res, key, p)

    api.include_router(routes(workspace, session, authorise, authenticate))
    app.include_router(api)
    if STATIC.is_dir():
        app.mount("/", StaticFiles(directory=STATIC, html=True))
    return app


def running_finora(port: int) -> bool:
    """Check public resources only, without sending cookies or following redirects."""
    try:
        with closing(HTTPConnection(HOST, port, timeout=2)) as client:
            client.request("GET", "/health")
            health = client.getresponse()
            if health.status != 200 or health.read(128) != b'{"status":"ok"}':
                return False
            client.request("GET", "/")
            page = client.getresponse()
            return page.status == 200 and b"<title>Finora " in page.read(16384)
    except (OSError, HTTPClientError):
        return False


def serve(workspace: Workspace, port: int = PORT) -> None:
    # Reserve the socket before Uvicorn's lifespan takes the exclusive profile lock.
    # A second launch must never open or unlock the active database.
    url = f"http://{LOCAL_NAME}:{port}/ (http://{HOST}:{port}/)"
    try:
        listener = socket.create_server((HOST, port))
    except OSError as exc:
        if exc.errno != errno.EADDRINUSE:
            raise
        if running_finora(port):
            print(f"Finora is already running at {url}")
            return
        raise SystemExit(
            f"Port {port} is busy and Finora could not be verified. "
            "Check the original server terminal or free the port, then retry."
        ) from None
    with listener:
        config = uvicorn.Config(
            create_app(workspace, port),
            host=HOST,
            port=port,
            access_log=False,
            proxy_headers=False,
        )
        server = uvicorn.Server(config)
        print(f"Starting Finora at {url}", flush=True)
        server.run(sockets=[listener])
        if not server.started:
            raise SystemExit("Finora failed to start. Check the server output above.")


if __name__ == "__main__":
    os.umask(0o077)
    if not (STATIC / "index.html").is_file():
        raise SystemExit("Build the frontend with make build first.")
    serve(Workspace(HOME, system_store()))
