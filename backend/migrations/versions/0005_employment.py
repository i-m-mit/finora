"""Employer histories, confirmed evidence and reversible payroll settlements."""

from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    op.execute("""CREATE TABLE employers(id INTEGER PRIMARY KEY)""")
    op.execute("""CREATE TABLE employer_revisions(
        id INTEGER PRIMARY KEY, employer INTEGER NOT NULL REFERENCES employers(id),
        name TEXT NOT NULL, tan TEXT NOT NULL, employee_id TEXT NOT NULL,
        starts TEXT NOT NULL, ends TEXT, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    op.execute("CREATE INDEX employer_history ON employer_revisions(employer,id)")
    op.execute("""CREATE VIEW current_employers AS SELECT * FROM employer_revisions
        WHERE id IN (SELECT max(id) FROM employer_revisions GROUP BY employer)""")
    op.execute("""CREATE TABLE pay_records(
        id INTEGER PRIMARY KEY, employer INTEGER NOT NULL REFERENCES employers(id),
        employer_revision INTEGER NOT NULL REFERENCES employer_revisions(id),
        day TEXT NOT NULL, period TEXT NOT NULL REFERENCES periods(id), kind TEXT NOT NULL,
        version INTEGER REFERENCES versions(id), replaces INTEGER UNIQUE REFERENCES pay_records(id),
        details TEXT NOT NULL, extraction TEXT NOT NULL,
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    op.execute("CREATE INDEX pay_period ON pay_records(period,employer,day)")
    op.execute("CREATE INDEX pay_version ON pay_records(version)")
    op.execute("""CREATE TABLE pay_components(
        record INTEGER NOT NULL REFERENCES pay_records(id), field TEXT NOT NULL,
        amount INTEGER NOT NULL CHECK(typeof(amount)='integer'), PRIMARY KEY(record,field))""")
    op.execute("""CREATE TABLE pay_withdrawals(
        record INTEGER PRIMARY KEY REFERENCES pay_records(id),reason TEXT NOT NULL,
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    op.execute("""CREATE VIEW active_pay AS SELECT p.* FROM pay_records p
        WHERE NOT EXISTS(SELECT 1 FROM pay_withdrawals w WHERE w.record=p.id)""")
    op.execute("""CREATE TABLE pay_links(
        id INTEGER PRIMARY KEY, slip INTEGER NOT NULL REFERENCES pay_records(id),
        event INTEGER NOT NULL REFERENCES events(id), original INTEGER NOT NULL REFERENCES journal(id),
        entry INTEGER NOT NULL UNIQUE REFERENCES journal(id), created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    op.execute("CREATE INDEX pay_event ON pay_links(event)")
    op.execute("CREATE INDEX pay_slip ON pay_links(slip)")
    op.execute("""CREATE TABLE pay_unlinks(
        link INTEGER PRIMARY KEY REFERENCES pay_links(id),reason TEXT NOT NULL,
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    op.execute("""CREATE VIEW active_pay_links AS SELECT l.*,p.day,p.period FROM pay_links l
        JOIN active_pay p ON p.id=l.slip WHERE NOT EXISTS(SELECT 1 FROM pay_unlinks u WHERE u.link=l.id)""")
    for table in (
        "employers",
        "employer_revisions",
        "pay_records",
        "pay_components",
        "pay_withdrawals",
        "pay_links",
        "pay_unlinks",
    ):
        for action in ("UPDATE", "DELETE"):
            op.execute(f"""CREATE TRIGGER {table}_{action} BEFORE {action} ON {table}
                BEGIN SELECT RAISE(ABORT,'Immutable employment evidence'); END""")


def downgrade() -> None:
    raise RuntimeError("Restore the encrypted pre-upgrade snapshot instead.")
