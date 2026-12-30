"""Initial single-person schema."""

from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.execute("""CREATE TABLE periods (
        id TEXT PRIMARY KEY NOT NULL, label TEXT UNIQUE NOT NULL,
        starts DATE UNIQUE NOT NULL, ends DATE UNIQUE NOT NULL CHECK (ends>=starts))""")
    op.execute("""INSERT INTO periods VALUES ('FY_2025_26','FY 2025–26','2025-04-01','2026-03-31'),
        ('TY_2026_27','Tax Year 2026–27','2026-04-01','2027-03-31')""")
    op.execute("""CREATE TABLE person (
        id INTEGER PRIMARY KEY CHECK (id=1), name TEXT NOT NULL, dob DATE, pan TEXT NOT NULL)""")
    op.execute("""CREATE TABLE preferences (
        owner INTEGER PRIMARY KEY REFERENCES person(id), period TEXT NOT NULL REFERENCES periods(id),
        minutes INTEGER NOT NULL CHECK (minutes IN (1,5,15,30,60)),
        theme TEXT NOT NULL CHECK (theme IN ('light','dark')), private INTEGER NOT NULL CHECK (private IN (0,1)))""")
    op.execute("""CREATE TABLE tax_profiles (
        period TEXT PRIMARY KEY NOT NULL REFERENCES periods(id), residency TEXT NOT NULL)""")
    op.execute("INSERT INTO tax_profiles SELECT id,'Not specified' FROM periods")
    op.execute("""CREATE TABLE income_sources (
        period TEXT NOT NULL REFERENCES tax_profiles(period), source TEXT NOT NULL, PRIMARY KEY(period,source))""")
    op.execute("""CREATE TABLE audit_log (
        id INTEGER PRIMARY KEY, occurred_utc TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        action TEXT NOT NULL, period TEXT REFERENCES periods(id), snapshot TEXT)""")


def downgrade() -> None:
    raise RuntimeError(
        "Restore an encrypted snapshot instead of dropping personal data"
    )
