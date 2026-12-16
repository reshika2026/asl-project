"""Local account storage in the Signroom profile database."""
import hashlib
import hmac
import re
import secrets
import sqlite3

from .session_protection import protect


class Accounts:
    def __init__(self, db):
        self.db = db
        self.active = None
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS local_account (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
                salt BLOB NOT NULL, password_hash BLOB NOT NULL
            );
            DROP TABLE IF EXISTS remembered_account;
            CREATE TABLE IF NOT EXISTS remembered_session (
                slot INTEGER PRIMARY KEY CHECK (slot = 1),
                credential BLOB NOT NULL
            );
        """)
        row = db.execute("SELECT credential FROM remembered_session WHERE slot = 1").fetchone()
        if row:
            try:
                identity = protect(row[0], decrypt=True)
                self.active = db.execute("SELECT id, name FROM local_account WHERE salt = ?",
                                         (identity,)).fetchone()
            except (OSError, TypeError):
                pass
            if not self.active:
                self.sign_out()

    @staticmethod
    def _hash(password, salt):
        return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=32768, r=8, p=1,
                              maxmem=64 * 1024 * 1024, dklen=32)

    def _persist(self, salt, remember):
        if remember:
            self.db.execute("INSERT OR REPLACE INTO remembered_session VALUES (1, ?)",
                            (protect(salt),))
        else:
            self.db.execute("DELETE FROM remembered_session WHERE slot = 1")

    def sign_up(self, name, email, password, confirmation, remember):
        name = name.strip()
        email = email.strip().casefold()
        if not name or len(name) > 80:
            return "Enter a display name of 1 to 80 characters."
        if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            return "Enter a valid email address."
        if not 8 <= len(password) <= 256:
            return "Use a password of 8 to 256 characters."
        if password != confirmation:
            return "The passwords do not match."
        salt = secrets.token_bytes(16)
        try:
            with self.db:
                account = self.db.execute(
                    "INSERT INTO local_account (name, email, salt, password_hash) VALUES (?, ?, ?, ?)",
                    (name, email, salt, self._hash(password, salt))
                )
                self._persist(salt, remember)
        except sqlite3.IntegrityError:
            return "An account already uses this email. Choose Sign in."
        self.active = (account.lastrowid, name)
        return ""

    def sign_in(self, email, password, remember):
        email = email.strip().casefold()
        if not email or not password:
            return "Enter your email and password."
        if len(password) > 256 or len(email) > 254:
            return "The email or password is incorrect."
        account = self.db.execute(
            "SELECT id, salt, password_hash, name FROM local_account WHERE email = ?", (email,)
        ).fetchone()
        salt = account[1] if account else bytes(16)
        candidate = self._hash(password, salt)
        if not account or not hmac.compare_digest(account[2], candidate):
            return "The email or password is incorrect."
        with self.db:
            self._persist(salt, remember)
        self.active = (account[0], account[3])
        return ""

    def sign_out(self):
        with self.db:
            self.db.execute("DELETE FROM remembered_session WHERE slot = 1")
        self.active = None
