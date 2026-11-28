"""User accounts for the web client: sign up once, then log in with username + password.

Passwords are never stored: only a salted, slow hash (werkzeug's scrypt/pbkdf2). Lookups are parameterised.
Self-service sign-up can never create an administrator - admin stays an API-key / operator-provisioned role."""
import re
import sqlite3
import threading
from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

SIGNUP_ROLES = {"immigration": "Immigration Officer", "police": "Police Officer", "labour": "Labour Inspector"}
USERNAME_RE = re.compile(r"[A-Za-z0-9_.\-]{3,30}")
MIN_PASSWORD = 8
# verified against when the username does not exist, so "unknown user" and "wrong password" take equal time
_DUMMY_HASH = generate_password_hash("not-a-real-password")


class UserStore:
    def __init__(self, path=":memory:"):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        self._db.execute("""CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            full_name TEXT NOT NULL, role TEXT NOT NULL, password_hash TEXT NOT NULL, created TEXT NOT NULL)""")
        self._db.commit()

    @staticmethod
    def validate(username, password, full_name, role):
        """Returns an error message, or None when the sign-up data is acceptable."""
        if not isinstance(username, str) or not USERNAME_RE.fullmatch(username):
            return "Username must be 3-30 letters, digits, dots, hyphens or underscores"
        if not isinstance(full_name, str) or not 2 <= len(full_name.strip()) <= 80:
            return "Full name must be 2-80 characters"
        if not isinstance(password, str) or len(password) < MIN_PASSWORD or len(password) > 128:
            return f"Password must be {MIN_PASSWORD}-128 characters"
        if not (any(c.isalpha() for c in password) and any(c.isdigit() for c in password)):
            return "Password must contain at least one letter and one digit"
        if role not in SIGNUP_ROLES:
            return "Role must be one of: " + ", ".join(SIGNUP_ROLES)
        return None

    def create(self, username, password, full_name, role):
        """Returns True, or False when the username is already taken."""
        try:
            with self._lock:
                self._db.execute(
                    "INSERT INTO users(username,full_name,role,password_hash,created) VALUES(?,?,?,?,?)",
                    (username, full_name.strip(), role, generate_password_hash(password),
                     datetime.now(timezone.utc).isoformat(timespec="seconds")))
                self._db.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def authenticate(self, username, password):
        """Returns {"username","full_name","role"} for valid credentials, else None."""
        with self._lock:
            row = self._db.execute("SELECT username,full_name,role,password_hash FROM users WHERE username = ?",
                                   (str(username),)).fetchone()
        ok = check_password_hash(row[3] if row else _DUMMY_HASH, str(password))
        if row and ok:
            return {"username": row[0], "full_name": row[1], "role": row[2]}
        return None
