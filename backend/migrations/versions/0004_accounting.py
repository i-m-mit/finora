"""Versioned local rules and reversible reconciliation decisions."""

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    op.execute("""CREATE TABLE rule_versions(
        id INTEGER PRIMARY KEY, rule INTEGER NOT NULL, pattern TEXT NOT NULL,
        mode TEXT NOT NULL, direction TEXT NOT NULL, treatment TEXT NOT NULL,
        category TEXT NOT NULL, automatic INTEGER NOT NULL, enabled INTEGER NOT NULL,
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    op.execute("CREATE INDEX rule_history ON rule_versions(rule,id)")
    op.execute("""INSERT INTO rule_versions(rule,pattern,mode,direction,treatment,category,automatic,enabled) VALUES
        (1,'SWIGGY','Merchant','Debit','Expense','Dining',1,1),
        (2,'ZOMATO','Merchant','Debit','Expense','Dining',1,1),
        (3,'UBER','Merchant','Debit','Expense','Travel',1,1),
        (4,'NETFLIX','Merchant','Debit','Expense','Subscriptions',1,1),
        (5,'SALARY','Merchant','Credit','Income','Potential salary',0,1),
        (6,'INT.PD','Contains','Credit','Income','Potential interest',0,1)""")
    op.execute("""CREATE TABLE review_flags(
        id INTEGER PRIMARY KEY, entry INTEGER NOT NULL REFERENCES journal(id),
        flagged INTEGER NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    op.execute("CREATE INDEX latest_flag ON review_flags(entry,id)")
    op.execute("""CREATE TABLE matches(
        id INTEGER PRIMARY KEY, kind TEXT NOT NULL,
        debit INTEGER NOT NULL REFERENCES events(id), credit INTEGER NOT NULL REFERENCES events(id),
        debit_before INTEGER NOT NULL REFERENCES journal(id), credit_before INTEGER NOT NULL REFERENCES journal(id),
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, CHECK(debit<>credit))""")
    op.execute("CREATE INDEX match_debit ON matches(debit)")
    op.execute("CREATE INDEX match_credit ON matches(credit)")
    op.execute("""CREATE TABLE unlinks(
        id INTEGER PRIMARY KEY REFERENCES matches(id), reason TEXT NOT NULL,
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    op.execute("""CREATE VIEW active_matches AS SELECT * FROM matches m
        WHERE NOT EXISTS (SELECT 1 FROM unlinks u WHERE u.id=m.id)""")
    for table in ("matches", "unlinks", "rule_versions", "review_flags"):
        for action in ("UPDATE", "DELETE"):
            op.execute(f"""CREATE TRIGGER {table}_{action} BEFORE {action} ON {table}
                BEGIN SELECT RAISE(ABORT,'Immutable accounting history'); END""")


def downgrade() -> None:
    raise RuntimeError("Restore the encrypted pre-upgrade snapshot instead.")
