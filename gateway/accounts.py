"""User accounts for the web login: salted password hashes, brute-force lockout and a revocation list so that
logging out really ends a session (a signed JWT would otherwise stay valid until it expires).

Passwords are hashed with Werkzeug's scrypt implementation (random salt per password, never stored in clear).
Accounts are created by an administrator - there is deliberately no self-registration, because a government
compliance system must not let anyone pick their own role."""
import re
import sqlite3
import threading
import time
from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

ROLE_CHOICES = ("immigration", "police", "labour", "admin")
MIN_PASSWORD = 8
MAX_PASSWORD = 128                  # bounds the work an attacker can force the hash function to do
MAX_FAILED = 5                      # failed attempts before the account is locked
LOCK_SECONDS = 300
_USERNAME_RE = re.compile(r"[a-z0-9][a-z0-9._-]{2,31}")
# Verified against when the username does not exist, so "unknown user" and "wrong password" take equally long.
_DUMMY_HASH = generate_password_hash("not-a-real-password")


def valid_username(value):
    return isinstance(value, str) and bool(_USERNAME_RE.fullmatch(value))


def password_problem(password):
    """Returns a human-readable reason the password is not acceptable, or None."""
    if not isinstance(password, str) or len(password) < MIN_PASSWORD:
        return f"Password must be at least {MIN_PASSWORD} characters"
    if len(password) > MAX_PASSWORD:
        return f"Password must be at most {MAX_PASSWORD} characters"
    if password.isdigit() or password.isalpha():
        return "Password must mix letters with digits or symbols"
    return None


class AccountStore:
    def __init__(self, path=":memory:"):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.RLock()
        with self._lock:
            self._db.execute("""CREATE TABLE IF NOT EXISTS accounts(
                username TEXT PRIMARY KEY, display_name TEXT NOT NULL, role TEXT NOT NULL,
                pw_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
                failed INTEGER NOT NULL DEFAULT 0, locked_until REAL NOT NULL DEFAULT 0,
                created TEXT NOT NULL, last_login TEXT)""")
            self._db.execute("CREATE TABLE IF NOT EXISTS revoked(jti TEXT PRIMARY KEY, exp REAL NOT NULL)")
            self._db.commit()

    # ------------------------------------------------------------------ management
    def count(self):
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]

    def create(self, username, display_name, role, password):
        """Returns None on success or an error code: INVALID / EXISTS."""
        username = (username or "").strip().lower()
        display_name = (display_name or "").strip()
        if (not valid_username(username) or role not in ROLE_CHOICES or password_problem(password)
                or not 1 <= len(display_name) <= 80):
            return "INVALID"
        try:
            with self._lock:
                self._db.execute(
                    "INSERT INTO accounts(username,display_name,role,pw_hash,created) VALUES(?,?,?,?,?)",
                    (username, display_name, role, generate_password_hash(password),
                     datetime.now(timezone.utc).isoformat(timespec="seconds")))
                self._db.commit()
        except sqlite3.IntegrityError:
            return "EXISTS"
        return None

    def get(self, username):
        with self._lock:
            row = self._db.execute(
                "SELECT username,display_name,role,active FROM accounts WHERE username=?",
                ((username or "").lower(),)).fetchone()
        return {"username": row[0], "name": row[1], "role": row[2], "active": bool(row[3])} if row else None

    def listing(self):
        with self._lock:
            rows = self._db.execute(
                "SELECT username,display_name,role,active,created,last_login FROM accounts ORDER BY username").fetchall()
        keys = ("username", "name", "role", "active", "created", "last_login")
        return [dict(zip(keys, r), active=bool(r[3])) for r in rows]

    def set_active(self, username, active):
        with self._lock:
            cur = self._db.execute("UPDATE accounts SET active=?, failed=0, locked_until=0 WHERE username=?",
                                   (1 if active else 0, username))
            self._db.commit()
            return cur.rowcount == 1

    def active_admins(self):
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM accounts WHERE role='admin' AND active=1").fetchone()[0]

    # ------------------------------------------------------------------ login
    def authenticate(self, username, password):
        """Returns (account, None) on success, or (None, reason) with reason BAD_CREDENTIALS / LOCKED / DISABLED."""
        username = (username or "").strip().lower() if isinstance(username, str) else ""
        password = password if isinstance(password, str) and len(password) <= MAX_PASSWORD else ""
        with self._lock:
            row = self._db.execute(
                "SELECT username,display_name,role,pw_hash,active,failed,locked_until FROM accounts WHERE username=?",
                (username,)).fetchone()
        if row is None:
            check_password_hash(_DUMMY_HASH, password)          # equalise timing, then refuse
            return None, "BAD_CREDENTIALS"
        name, display, role, pw_hash, active, failed, locked_until = row
        if locked_until > time.time():
            return None, "LOCKED"
        if not check_password_hash(pw_hash, password):
            with self._lock:
                failed += 1
                if failed >= MAX_FAILED:
                    self._db.execute("UPDATE accounts SET failed=0, locked_until=? WHERE username=?",
                                     (time.time() + LOCK_SECONDS, name))
                else:
                    self._db.execute("UPDATE accounts SET failed=? WHERE username=?", (failed, name))
                self._db.commit()
            return None, "BAD_CREDENTIALS"
        if not active:
            return None, "DISABLED"
        with self._lock:
            self._db.execute("UPDATE accounts SET failed=0, locked_until=0, last_login=? WHERE username=?",
                             (datetime.now(timezone.utc).isoformat(timespec="seconds"), name))
            self._db.commit()
        return {"username": name, "name": display, "role": role}, None

    # ------------------------------------------------------------------ logout / revocation
    def revoke(self, jti, exp):
        with self._lock:
            self._db.execute("DELETE FROM revoked WHERE exp < ?", (time.time(),))     # forget expired entries
            self._db.execute("INSERT OR REPLACE INTO revoked(jti,exp) VALUES(?,?)", (jti, float(exp)))
            self._db.commit()

    def is_revoked(self, jti):
        with self._lock:
            return self._db.execute("SELECT 1 FROM revoked WHERE jti=?", (jti,)).fetchone() is not None
