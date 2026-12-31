"""Encrypted originals, append-only versions and statement coverage."""

import hashlib
import json
from calendar import monthrange
from datetime import date, timedelta

from sqlalchemy import Connection

from app.domain import Period
from app.finance.ledger import Row, account, audit, reverse
from app.finance.schemas import (
    DocumentChange,
    FileInput,
    Import,
    Problem,
    Reversal,
    Undo,
    Upload,
    period,
)
from app.finance.sheets import decode


def original(con: Connection, version: int) -> tuple[bytes, str]:
    item = con.exec_driver_sql(
        """SELECT coalesce(v.original,b.original) AS content,v.filename,v.digest
        FROM versions v JOIN vault d ON d.id=v.document LEFT JOIN batches b ON b.id=v.legacy
        WHERE v.id=? AND NOT d.deleted""",
        (version,),
    ).first()
    if not item or hashlib.sha256(item.content).hexdigest() != item.digest:
        raise Problem("Original unavailable or failed its integrity check.")
    return item.content, item.filename


def resolve(con: Connection, body: FileInput) -> tuple[bytes, str]:
    if body.version is not None:
        if body.data or body.filename or isinstance(body, Upload):
            raise Problem("Choose one document version or a new file.")
        if isinstance(body, Import):
            row = con.exec_driver_sql(
                """SELECT d.account,EXISTS(SELECT 1 FROM runs r LEFT JOIN withdrawals w ON w.batch=r.batch
                WHERE r.version=v.id AND w.batch IS NULL) AS active FROM versions v JOIN vault d ON d.id=v.document WHERE v.id=?""",
                (body.version,),
            ).first()
            if not row or row.account not in (None, body.account):
                raise Problem("Select the account attached to this version.")
            if row.active:
                raise Problem(
                    "Undo the active import before reprocessing this version."
                )
        return original(con, body.version)
    if (
        not body.filename
        or "/" in body.filename
        or "\\" in body.filename
        or not body.filename.isprintable()
    ):
        raise Problem("Choose a valid filename.")
    raw = decode(body.data, 12_000_000)
    prior = con.exec_driver_sql(
        """SELECT v.id,d.title,d.deleted FROM versions v JOIN vault d ON d.id=v.document WHERE digest=?""",
        (hashlib.sha256(raw).hexdigest(),),
    ).first()
    if prior:
        raise Problem(
            f"Duplicate file. Already stored as {prior.title} (version ID {prior.id}). Check the vault or deleted items."
        )
    return raw, body.filename


def store(con: Connection, body: Upload, raw: bytes, filename: str) -> int:
    period(date.fromisoformat(body.month + "-01"))
    if body.account:
        account(con, body.account)
    doc = body.document
    if doc:
        previous = con.exec_driver_sql(
            "SELECT * FROM vault WHERE id=? AND NOT deleted", (doc,)
        ).first()
        if (
            not previous
            or previous.account != body.account
            or previous.category != body.category
        ):
            raise Problem("Keep the document type and account when adding a version.")
    else:
        doc = con.exec_driver_sql(
            "INSERT INTO documents(account,title,category) VALUES(?,?,?) RETURNING id",
            (body.account, body.title, body.category),
        ).scalar_one()
    number = con.exec_driver_sql(
        "SELECT count(*)+1 FROM versions WHERE document=?", (doc,)
    ).scalar_one()
    version = int(
        con.exec_driver_sql(
            """INSERT INTO versions(document,number,filename,digest,original,institution,employer,month)
        VALUES(?,?,?,?,?,?,?,?) RETURNING id""",
            (
                doc,
                number,
                filename,
                hashlib.sha256(raw).hexdigest(),
                raw,
                body.institution,
                body.employer,
                body.month,
            ),
        ).scalar_one()
    )
    audit(con, "vault_version", {"document": doc, "version": version})
    return version


def change(con: Connection, doc: int, body: DocumentChange) -> None:
    current = con.exec_driver_sql("SELECT * FROM vault WHERE id=?", (doc,)).first()
    if not current or bool(current.deleted) != (body.action == "restore"):
        raise Problem("Refresh the vault before making changes.")
    if body.action == "rename" and not body.title:
        raise Problem("Enter a display name.")
    if body.action == "delete" and not body.confirm:
        raise Problem("Confirm deletion. Linked records and evidence will remain.")
    title = body.title if body.action == "rename" else current.title
    con.exec_driver_sql(
        "INSERT INTO document_changes(document,title,deleted) VALUES(?,?,?)",
        (doc, title, body.action == "delete"),
    )
    audit(con, "vault_" + body.action, {"document": doc})


def catalogue(con: Connection) -> list[Row]:
    files = []
    for item in con.exec_driver_sql("""SELECT d.*,v.id AS version,v.number,v.filename,v.created,v.digest,
        coalesce(nullif(v.institution,''),a.institution,'') AS institution,v.employer,a.name,coalesce(v.month,(SELECT substr(min(day),1,7) FROM events e JOIN journal j ON j.event=e.id WHERE e.batch=v.legacy)) AS month
        FROM versions v JOIN vault d ON d.id=v.document LEFT JOIN accounts a ON d.account=a.id ORDER BY v.id DESC""").mappings():
        runs = [
            dict(r)
            for r in con.exec_driver_sql(
                """SELECT b.id,b.created,b.parser,b.account,r.revision,r.starts,r.ends,r.partial,
                w.created AS undone,w.reason,count(o.event) AS records,sum(o.decision='link') AS links
                FROM runs r JOIN batches b ON b.id=r.batch LEFT JOIN withdrawals w ON w.batch=b.id
                LEFT JOIN observations o ON o.batch=b.id WHERE r.version=? GROUP BY b.id ORDER BY b.id DESC""",
                (item["version"],),
            ).mappings()
        ]
        files.append({**item, "runs": runs})
    return files


def report(con: Connection, batch: int) -> Row:
    run = con.exec_driver_sql(
        "SELECT extraction FROM runs WHERE batch=?", (batch,)
    ).first()
    if not run:
        raise Problem("Unknown import.")
    items = [
        {**r, "evidence": json.loads(r["evidence"])}
        for r in con.exec_driver_sql(
            """SELECT o.*,j.description,j.day,j.id AS current_id
        FROM observations o LEFT JOIN current_entries j ON j.event=o.event WHERE o.batch=? ORDER BY o.source_row""",
            (batch,),
        ).mappings()
    ]
    return {"extraction": json.loads(run.extraction), "rows": items}


def withdraw(con: Connection, batch: int, body: Undo) -> Row:
    run = con.exec_driver_sql(
        """SELECT r.batch FROM runs r LEFT JOIN withdrawals w ON w.batch=r.batch
          WHERE r.batch=? AND w.batch IS NULL""",
        (batch,),
    ).first()
    if not run or not body.confirm:
        raise Problem("Confirm an active import to undo it.")
    con.exec_driver_sql(
        "INSERT INTO withdrawals(batch,reason) VALUES(?,?)", (batch, body.reason)
    )
    # Manual events are never owned by an import. Shared imported events stay
    # posted until the last active supporting observation is withdrawn.
    orphaned = con.exec_driver_sql(
        """SELECT j.event,j.id FROM current_entries j JOIN observations o ON j.event=o.event
        WHERE o.batch=? AND j.batch IS NOT NULL AND NOT EXISTS(
        SELECT 1 FROM observations x LEFT JOIN withdrawals w ON x.batch=w.batch
        WHERE x.event=j.event AND w.batch IS NULL)""",
        (batch,),
    ).all()
    # Undo is all-or-nothing even after an account has been archived.
    for row in orphaned:
        reverse(con, row.event, Reversal(version=row.id, reason=body.reason))
    audit(con, "undo_import", {"batch": batch, "reversed": len(orphaned)})
    return {"reversed": len(orphaned)}


def coverage(con: Connection, year: Period) -> list[Row]:
    bounds = con.exec_driver_sql(
        "SELECT starts,ends FROM periods WHERE id=?", (year,)
    ).one()
    results = []
    for a in con.exec_driver_sql(
        "SELECT id,name,opened FROM accounts WHERE opened<=?", (bounds.ends,)
    ):
        start = max(a.opened, bounds.starts)
        counts: dict[str, int] = {}
        unknown = 0
        for r in con.exec_driver_sql(
            """SELECT r.starts,r.ends,r.partial FROM runs r JOIN batches b ON b.id=r.batch
            LEFT JOIN withdrawals w ON r.batch=w.batch WHERE b.account=? AND w.batch IS NULL""",
            (a.id,),
        ):
            if not r.starts or r.partial:
                unknown += 1
                continue
            day = date.fromisoformat(max(start, r.starts))
            while day.isoformat() <= min(r.ends, bounds.ends):
                key = day.isoformat()
                counts[key] = counts.get(key, 0) + 1
                day += timedelta(days=1)
        months = []
        first = date.fromisoformat(start)
        while first.isoformat() <= bounds.ends:
            last = first.replace(day=monthrange(first.year, first.month)[1])
            days = [
                counts.get((first + timedelta(days=i)).isoformat(), 0)
                for i in range((last - first).days + 1)
            ]
            months.append(
                {
                    "month": first.isoformat()[:7],
                    "missing": days.count(0),
                    "overlap": sum(n > 1 for n in days),
                    "days": len(days),
                }
            )
            first = last + timedelta(days=1)
        results.append(
            {"account": a.id, "name": a.name, "months": months, "unverified": unknown}
        )
    return results
