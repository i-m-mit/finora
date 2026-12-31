"""Financial observations, append-only accounting and statement evidence."""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.execute("""CREATE TABLE accounts(
        id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
        institution TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('Bank','Card')),
        suffix TEXT NOT NULL, opened DATE NOT NULL, details TEXT NOT NULL,
        archived INTEGER NOT NULL DEFAULT 0, version INTEGER NOT NULL DEFAULT 1)""")
    op.execute("""CREATE TABLE batches(
        id INTEGER PRIMARY KEY, account INTEGER NOT NULL REFERENCES accounts(id),
        digest TEXT NOT NULL UNIQUE, filename TEXT NOT NULL, original BLOB NOT NULL,
        mapping TEXT NOT NULL, parser TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    op.execute("""CREATE TABLE mappings(
        account INTEGER NOT NULL REFERENCES accounts(id), signature TEXT NOT NULL,
        mapping TEXT NOT NULL, PRIMARY KEY(account, signature))""")
    op.execute("""CREATE TABLE events(
        id INTEGER PRIMARY KEY, account INTEGER NOT NULL REFERENCES accounts(id),
        batch INTEGER REFERENCES batches(id), source_row INTEGER, evidence TEXT NOT NULL,
        request_id TEXT UNIQUE, UNIQUE(batch,source_row))""")
    op.execute("CREATE INDEX events_account ON events(account)")
    op.execute("""CREATE TABLE journal(
        id INTEGER PRIMARY KEY, event INTEGER NOT NULL REFERENCES events(id),
        day DATE NOT NULL, period TEXT NOT NULL REFERENCES periods(id),
        description TEXT NOT NULL, reference TEXT NOT NULL, notes TEXT NOT NULL,
        treatment TEXT NOT NULL, reversal_of INTEGER UNIQUE REFERENCES journal(id),
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, posted INTEGER NOT NULL DEFAULT 0)""")
    op.execute("CREATE INDEX journal_period ON journal(period,day)")
    op.execute("CREATE INDEX journal_event ON journal(event,id)")
    op.execute("""CREATE TABLE lines(
        id INTEGER PRIMARY KEY, entry INTEGER NOT NULL REFERENCES journal(id),
        ledger TEXT NOT NULL, category TEXT, amount INTEGER NOT NULL
        CHECK(typeof(amount)='integer' AND amount<>0))""")
    op.execute("CREATE INDEX lines_entry ON lines(entry)")
    op.execute("CREATE INDEX lines_ledger ON lines(ledger,entry)")
    op.execute("""CREATE TRIGGER balanced BEFORE UPDATE OF posted ON journal WHEN NEW.posted=1
        BEGIN
        SELECT CASE WHEN (SELECT COUNT(*) FROM lines WHERE entry=NEW.id)<2 OR
        (SELECT SUM(amount) FROM lines WHERE entry=NEW.id)<>0 OR
        (SELECT COUNT(*) FROM lines WHERE entry=NEW.id AND category IS NULL)<>1
        THEN RAISE(ABORT,'Unbalanced journal') END;
        SELECT CASE WHEN NOT EXISTS(SELECT 1 FROM periods WHERE id=NEW.period AND NEW.day BETWEEN starts AND ends)
        THEN RAISE(ABORT,'Invalid period') END;
        END""")
    op.execute("""CREATE TRIGGER draft_only BEFORE INSERT ON journal WHEN NEW.posted<>0
        BEGIN SELECT RAISE(ABORT,'Post after balancing'); END""")
    for action in ("UPDATE", "DELETE"):
        op.execute(f"""CREATE TRIGGER journal_{action} BEFORE {action} ON journal WHEN OLD.posted=1
            BEGIN SELECT RAISE(ABORT,'Immutable journal'); END""")
        for table in ("lines", "events", "batches"):
            op.execute(f"""CREATE TRIGGER {table}_{action} BEFORE {action} ON {table}
            BEGIN SELECT RAISE(ABORT,'Immutable evidence or line'); END""")
    op.execute("""CREATE TRIGGER closed_entry BEFORE INSERT ON lines
        WHEN (SELECT posted FROM journal WHERE id=NEW.entry)=1
        BEGIN SELECT RAISE(ABORT,'Already posted'); END""")
    op.execute("""CREATE VIEW current_entries AS
        SELECT j.*,e.account,e.batch,e.source_row,l.amount FROM journal j
        JOIN events e ON j.event=e.id JOIN lines l ON l.entry=j.id AND l.category IS NULL
        WHERE j.posted=1 AND j.reversal_of IS NULL AND NOT EXISTS
        (SELECT 1 FROM journal r WHERE r.reversal_of=j.id AND r.posted=1)""")


def downgrade() -> None:
    raise RuntimeError("Restore the encrypted pre-upgrade snapshot instead.")
