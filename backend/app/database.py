"""SQLCipher is mandatory. Connections are short-lived and never pooled."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from typing import Any

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.pool import NullPool
from sqlcipher3 import dbapi2 as cipher

from app.domain import Profile


@contextmanager
def transaction(
    path: Path, key: bytes, *, create: bool = False
) -> Iterator[Connection]:
    if len(key) != 32 or (not create and not path.is_file()):
        raise RuntimeError("Protected database unavailable")

    def connect() -> Any:
        db = cipher.connect(str(path), isolation_level=None)
        try:
            if not db.execute("PRAGMA cipher_version").fetchone():
                raise RuntimeError("SQLCipher missing")
            db.execute(f"""PRAGMA key = "x'{key.hex()}'" """)
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA temp_store=MEMORY")
            db.execute("PRAGMA synchronous=FULL")
            if db.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
                raise RuntimeError("Unexpected journal mode")
            return db
        except Exception:
            db.close()
            raise

    engine = create_engine(
        "sqlite://",
        creator=connect,
        module=cipher,
        poolclass=NullPool,
        hide_parameters=True,
    )
    try:
        with engine.begin() as con:
            con.exec_driver_sql("BEGIN IMMEDIATE")
            yield con
    finally:
        engine.dispose()


def migrate(con: Connection, path: Path) -> None:
    config = Config()
    config.set_main_option(
        "script_location", str(Path(__file__).resolve().parents[1] / "migrations")
    )
    config.attributes["connection"] = con
    head = ScriptDirectory.from_config(config).get_current_head()
    if con.exec_driver_sql(
        "SELECT 1 FROM sqlite_master WHERE name='alembic_version'"
    ).scalar():
        current = con.exec_driver_sql(
            "SELECT version_num FROM alembic_version"
        ).scalar_one()
        if current == head:
            return
        # No writes have happened yet, and BEGIN IMMEDIATE excludes other writers.
        # A failed upgrade can be retried without overwriting the first snapshot.
        if current is None or not current.isalnum():
            raise RuntimeError("Unrecognised migration identifier")
        target = path.with_suffix(f".{current}.bak")
        with NamedTemporaryFile(
            dir=path.parent, suffix=".bak", delete=False
        ) as snapshot:
            temp = Path(snapshot.name)
            if target.exists():
                target = temp
            try:
                with path.open("rb") as source:
                    copyfileobj(source, snapshot)
                snapshot.flush()
                os.fsync(snapshot.fileno())
                if temp != target:
                    temp.rename(target)
            except BaseException:
                temp.unlink(missing_ok=True)
                raise
    command.upgrade(config, "head")


def audit(con: Connection, action: str, profile: Profile | None = None) -> None:
    con.execute(
        text(
            "INSERT INTO audit_log(action,period,snapshot) VALUES(:action,:period,:snapshot)"
        ),
        {
            "action": action,
            "period": profile.period if profile else None,
            "snapshot": profile.model_dump_json(exclude={"pan"}) if profile else None,
        },
    )


def save(con: Connection, p: Profile, *, initial: bool = False) -> None:
    values = p.model_dump(mode="json")
    if initial:
        con.execute(text("INSERT INTO person VALUES(1,:name,:dob,:pan)"), values)
        con.execute(
            text("INSERT INTO preferences VALUES(1,:period,:minutes,:theme,:private)"),
            values,
        )
    else:
        if load(con).period != p.period:
            raise ValueError("Period changed. Refresh before saving.")
        con.execute(
            text(
                "UPDATE person SET name=:name,dob=:dob,pan=COALESCE(NULLIF(:pan,''),pan)"
            ),
            values,
        )
        con.execute(
            text(
                "UPDATE preferences SET minutes=:minutes,theme=:theme,private=:private"
            ),
            values,
        )
    con.execute(
        text("UPDATE tax_profiles SET residency=:residency WHERE period=:period"),
        values,
    )
    con.execute(text("DELETE FROM income_sources WHERE period=:period"), values)
    for source in p.sources:
        con.execute(
            text("INSERT INTO income_sources VALUES(:period,:source)"),
            {"period": p.period, "source": source},
        )
    audit(con, "setup" if initial else "settings", p)


def load(con: Connection) -> Profile:
    row = (
        con.exec_driver_sql("""SELECT name,dob,pan,preferences.period,minutes,theme,private,residency FROM person
        JOIN preferences ON owner=person.id JOIN tax_profiles ON tax_profiles.period=preferences.period""")
        .mappings()
        .one()
    )
    sources = (
        con.execute(
            text(
                "SELECT source FROM income_sources WHERE period=:period ORDER BY source"
            ),
            {"period": row["period"]},
        )
        .scalars()
        .all()
    )
    return Profile.model_validate({**row, "sources": sources})
