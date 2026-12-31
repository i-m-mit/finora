"""Immutable vault versions, observation links and compensating import actions."""

from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    op.execute("""CREATE TABLE documents(
        id INTEGER PRIMARY KEY, account INTEGER REFERENCES accounts(id),
        title TEXT NOT NULL, category TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    op.execute("""CREATE TABLE versions(
        id INTEGER PRIMARY KEY, document INTEGER NOT NULL REFERENCES documents(id),
        number INTEGER NOT NULL, filename TEXT NOT NULL, digest TEXT NOT NULL UNIQUE,
        institution TEXT NOT NULL DEFAULT '', employer TEXT NOT NULL DEFAULT '', month TEXT, original BLOB, legacy INTEGER UNIQUE REFERENCES batches(id),
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CHECK ((original IS NULL) <> (legacy IS NULL)), UNIQUE(document,number))""")
    op.execute("""CREATE TABLE runs(
        batch INTEGER PRIMARY KEY REFERENCES batches(id), version INTEGER NOT NULL REFERENCES versions(id),
        revision INTEGER NOT NULL, starts TEXT, ends TEXT, partial INTEGER NOT NULL,
        extraction TEXT NOT NULL, UNIQUE(version,revision))""")
    op.execute("""CREATE TABLE observations(
        batch INTEGER NOT NULL REFERENCES runs(batch), source_row INTEGER NOT NULL,
        event INTEGER REFERENCES events(id), decision TEXT NOT NULL, evidence TEXT NOT NULL,
        PRIMARY KEY(batch,source_row), UNIQUE(batch,event))""")
    op.execute("CREATE INDEX observation_event ON observations(event)")
    op.execute("""CREATE TABLE withdrawals(
        batch INTEGER PRIMARY KEY REFERENCES runs(batch), reason TEXT NOT NULL,
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    op.execute("""INSERT INTO documents(id,account,title,category,created)
        SELECT id,account,filename,'Statement',created FROM batches""")
    op.execute("""INSERT INTO versions(id,document,number,filename,digest,legacy,created)
        SELECT id,id,1,filename,digest,id,created FROM batches""")
    op.execute("""INSERT INTO runs(batch,version,revision,partial,extraction)
        SELECT id,id,1,0,'{}' FROM batches""")
    op.execute(
        """INSERT INTO observations SELECT batch,source_row,id,'new',evidence FROM events WHERE batch IS NOT NULL"""
    )
    op.execute("""CREATE TABLE document_changes(
        id INTEGER PRIMARY KEY, document INTEGER NOT NULL REFERENCES documents(id),
        title TEXT NOT NULL, deleted INTEGER NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    op.execute("""CREATE VIEW vault AS SELECT d.id,d.account,d.category,
        coalesce(c.title,d.title) AS title,coalesce(c.deleted,0) AS deleted
        FROM documents d LEFT JOIN document_changes c ON c.id=(
        SELECT max(id) FROM document_changes WHERE document=d.id)""")
    op.execute("CREATE INDEX changes_document ON document_changes(document,id)")
    for table in (
        "document_changes",
        "documents",
        "versions",
        "runs",
        "observations",
        "withdrawals",
    ):
        for action in ("UPDATE", "DELETE"):
            op.execute(f"""CREATE TRIGGER {table}_{action} BEFORE {action} ON {table}
                BEGIN SELECT RAISE(ABORT,'Immutable document history'); END""")


def downgrade() -> None:
    raise RuntimeError("Restore the encrypted pre-upgrade snapshot instead.")
