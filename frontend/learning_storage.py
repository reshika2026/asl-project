"""Account-scoped learning storage and one-time import of unambiguous legacy data."""


def initialize_learning(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS account_saved (
            account_id INTEGER NOT NULL REFERENCES local_account(id),
            lesson TEXT NOT NULL, PRIMARY KEY (account_id, lesson)
        );
        CREATE TABLE IF NOT EXISTS account_history (
            account_id INTEGER NOT NULL REFERENCES local_account(id),
            lesson TEXT NOT NULL, opened TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (account_id, lesson)
        );
        CREATE TABLE IF NOT EXISTS account_preference (
            account_id INTEGER NOT NULL REFERENCES local_account(id),
            key TEXT NOT NULL, value INTEGER NOT NULL, PRIMARY KEY (account_id, key)
        );
        CREATE TABLE IF NOT EXISTS account_attempt (
            id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES local_account(id),
            lesson TEXT NOT NULL, feedback TEXT NOT NULL, assessed TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS learning_migration (id INTEGER PRIMARY KEY CHECK (id = 1));
    """)
    with db:
        migrated = db.execute("INSERT OR IGNORE INTO learning_migration VALUES (1)").rowcount
        if not migrated:
            return
        accounts = db.execute("SELECT id FROM local_account LIMIT 2").fetchall()
        if len(accounts) == 1:
            account = accounts[0]
            db.execute("INSERT INTO account_saved SELECT ?, lesson FROM saved ORDER BY rowid", account)
            db.execute("INSERT INTO account_history SELECT ?, lesson, opened FROM history ORDER BY rowid", account)
            db.execute("INSERT INTO account_preference SELECT ?, key, value FROM preference", account)
            db.execute("INSERT INTO account_attempt SELECT id, ?, lesson, feedback, assessed FROM attempts", account)
