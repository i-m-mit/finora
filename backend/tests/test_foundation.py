import os
import sqlite3
import time
from datetime import date
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidTag
from fastapi.testclient import TestClient
from sqlalchemy.exc import DatabaseError

from app import database as db
from app.domain import Profile, paise, period_for
from app.main import create_app
from app.storage import SERVICE, Workspace, system_store
from tests.support import MemoryStore

ORIGIN = "http://127.0.0.1:3100"
API = "/api/v1"
PASSWORD = "synthetic password only"
PROFILE = {
    "name": "Example Person",
    "period": "FY_2025_26",
    "pan": "ABCDE1234F",
    "sources": ["Salary"],
    "residency": "Resident",
}
SETUP = {"profile": PROFILE, "password": PASSWORD}


@pytest.fixture
def workspace(tmp_path):
    return Workspace(tmp_path, MemoryStore())


def client(workspace):
    return TestClient(create_app(workspace), base_url=ORIGIN)


def headers(c):
    c.headers.update(
        {"origin": ORIGIN, "x-finora-csrf": c.get(API + "/session").json()["csrf"]}
    )


def test_boundary_and_paise():
    assert period_for(date(2026, 3, 31)) == "FY_2025_26"
    assert period_for(date(2026, 4, 1)) == "TY_2026_27"
    assert paise("-0.01") == -1
    assert paise("100000.50") == 10000050
    assert paise("92233720368547758.07") == 2**63 - 1
    with pytest.raises(OverflowError):
        paise("92233720368547758.08")
    for value in ["1.001", "1e8", 0.1]:
        with pytest.raises(ValueError):
            paise(value)


def test_guards_and_validation(workspace):
    with client(workspace) as c:
        assert c.get(API + "/profile").status_code == 401
        assert c.post(API + "/setup", json=SETUP).status_code == 403
        assert (
            c.get(API + "/session", headers={"host": "example.test"}).status_code == 403
        )
        headers(c)
        assert (
            c.post(
                API + "/setup", json=SETUP, headers={"origin": "https://example.test"}
            ).status_code
            == 403
        )
        res = c.post(API + "/setup", json={**SETUP, "password": "test-secret"})
        assert res.status_code == 422 and "test-secret" not in res.text
        assert not workspace.active.exists()


def test_restart_settings_and_lock(workspace):
    with client(workspace) as c:
        headers(c)
        res = c.post(API + "/setup", json=SETUP)
        assert res.status_code == 200, res.text
        assert (
            PROFILE["pan"] not in res.text and "HttpOnly" in res.headers["set-cookie"]
        )
        assert c.post(API + "/setup", json=SETUP).status_code == 409
        assert c.get(API + "/profile").headers["cache-control"] == "no-store"
        assert (
            c.post(API + "/year", json={"period": "TY_2026_27"}).json()["sources"] == []
        )
        assert c.put(API + "/profile", json=PROFILE).status_code == 409
        assert c.post(API + "/year", json={"period": "FY_2025_26"}).json()[
            "sources"
        ] == ["Salary"]
        assert (
            c.put(
                API + "/profile",
                json={**PROFILE, "name": "New Person", "pan": "", "minutes": 5},
            ).json()["panSuffix"]
            == "34F"
        )
        assert (
            c.post(
                API + "/password",
                json={"password": PASSWORD, "replacement": PASSWORD + "2"},
            ).status_code
            == 200
        )
        assert c.post(API + "/lock", json={}).status_code == 200
        assert c.get(API + "/profile").status_code == 401
    with client(workspace) as c:
        headers(c)
        assert c.post(API + "/unlock", json={"password": PASSWORD}).status_code == 401
        assert (
            c.post(API + "/unlock", json={"password": PASSWORD + "2"}).json()["name"]
            == "New Person"
        )
        c.app.state.session.deadline = time.monotonic() - 1
        assert c.post(API + "/activity", json={}).status_code == 401
        assert c.app.state.session.key is None
    with db.transaction(workspace.path, workspace.unlock(PASSWORD + "2")) as con:
        assert (
            con.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
            == "0002"
        )
        assert con.exec_driver_sql("SELECT count(*) FROM audit_log").scalar_one() >= 5


def test_encryption_and_restore(workspace, tmp_path):
    with workspace.exclusive():
        key = workspace.create(PASSWORD, profile=Profile.model_validate(PROFILE))
        assert b"Example Person" not in workspace.path.read_bytes()
        with (
            pytest.raises(sqlite3.DatabaseError),
            sqlite3.connect(workspace.path) as conn,
        ):
            conn.execute("SELECT * FROM sqlite_master").fetchall()
        with (
            pytest.raises(DatabaseError),
            db.transaction(workspace.path, os.urandom(32)),
        ):
            pass
        with pytest.raises(RuntimeError), db.transaction(workspace.path, key) as con:
            con.exec_driver_sql("DELETE FROM income_sources")
            raise RuntimeError("Simulated failure")
        blob = workspace.backup(PASSWORD, "separate recovery key")
    other = Workspace(tmp_path / "fresh", MemoryStore())
    with other.exclusive():
        with pytest.raises(InvalidTag):
            other.restore(blob, "wrong password", PASSWORD)
        with pytest.raises(InvalidTag):
            other.restore(
                blob[:-1] + bytes([blob[-1] ^ 1]), "separate recovery key", PASSWORD
            )
        assert not other.active.exists()
        other.restore(blob, "separate recovery key", PASSWORD + "new")
        with db.transaction(other.path, other.unlock(PASSWORD + "new")) as con:
            assert db.load(con) == Profile.model_validate(PROFILE)
        with pytest.raises(FileExistsError):
            other.create(PASSWORD, profile=Profile.model_validate(PROFILE))


def test_missing_device_key(workspace):
    with client(workspace) as c:
        headers(c)
        c.post(API + "/setup", json=SETUP)
        c.post(API + "/lock", json={})
        workspace.store.keys.clear()
        assert c.post(API + "/unlock", json={"password": PASSWORD}).status_code == 503
        assert c.get(API + "/profile").status_code == 401


@pytest.mark.skipif(
    os.getenv("FINORA_TEST_KEYCHAIN") != "1", reason="opt-in macOS Keychain exercise"
)
def test_native_keychain(tmp_path: Path):
    workspace = Workspace(tmp_path, system_store())
    with workspace.exclusive():
        key = workspace.create(PASSWORD, profile=Profile.model_validate(PROFILE))
        identifier = workspace.envelope.read_bytes()[:16].hex()
        try:
            assert Workspace(tmp_path, system_store()).unlock(PASSWORD) == key
        finally:
            workspace.store.delete_password(SERVICE, identifier)


def test_offline_recovery_cli(tmp_path, workspace, monkeypatch):
    import sys

    from app import recovery

    store = MemoryStore()
    target = tmp_path / "other device"
    backup = tmp_path / "offline snapshot.finora"
    with workspace.exclusive():
        workspace.create(PASSWORD, profile=Profile.model_validate(PROFILE))
    monkeypatch.setattr(recovery, "HOME", workspace.root)
    monkeypatch.setattr(recovery, "system_store", lambda: workspace.store)
    monkeypatch.setattr(sys, "argv", ["recovery", "backup", str(backup)])
    answers = iter([PASSWORD, "independent recovery", "independent recovery"])
    monkeypatch.setattr(recovery, "getpass", lambda _: next(answers))
    previous = os.umask(0o077)
    try:
        recovery.main()
        assert backup.stat().st_mode & 0o077 == 0
        assert PROFILE["name"].encode() not in backup.read_bytes()
        monkeypatch.setattr(recovery, "HOME", target)
        monkeypatch.setattr(recovery, "system_store", lambda: store)
        monkeypatch.setattr(sys, "argv", ["recovery", "restore", str(backup)])
        answers = iter(["independent recovery", PASSWORD + "2", PASSWORD + "2"])
        recovery.main()
        other = Workspace(target, store)
        with db.transaction(other.path, other.unlock(PASSWORD + "2")) as con:
            assert db.load(con) == Profile.model_validate(PROFILE)
    finally:
        os.umask(previous)


def test_lockout_and_request_limits(workspace):
    with client(workspace) as c:
        headers(c)
        assert c.post(API + "/setup", json=SETUP).status_code == 200
        assert c.post(API + "/lock", json={}).status_code == 200
        assert (
            c.post(API + "/unlock", json={"password": "x" * 20000}).status_code == 413
        )
        for _ in range(4):
            assert (
                c.post(API + "/unlock", json={"password": "invalid"}).status_code == 401
            )
        assert c.post(API + "/unlock", json={"password": "invalid"}).status_code == 429
        assert c.get(API + "/profile").status_code == 401
