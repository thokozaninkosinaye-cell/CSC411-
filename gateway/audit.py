"""Append-only audit trail (who checked whom, when, with what result).
Denied attempts (401/403) are recorded too, so misuse is visible to auditors."""
import sqlite3
import threading
from datetime import datetime, timezone


class AuditLog:
    def __init__(self, path=":memory:"):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        self._db.execute("""CREATE TABLE IF NOT EXISTS audit(
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, officer TEXT, role TEXT,
            action TEXT, subject TEXT, result TEXT, request_id TEXT)""")
        cols = {r[1] for r in self._db.execute("PRAGMA table_info(audit)")}
        if "request_id" not in cols:                      # upgrade an older audit.db in place
            self._db.execute("ALTER TABLE audit ADD COLUMN request_id TEXT")
        self._db.commit()

    def record(self, officer, role, action, subject, result, request_id=None):
        with self._lock:
            self._db.execute(
                "INSERT INTO audit(ts,officer,role,action,subject,result,request_id) VALUES(?,?,?,?,?,?,?)",
                (datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 officer, role, action, subject, result, request_id))
            self._db.commit()

    def latest(self, limit=50, offset=0, action=None):
        sql = "SELECT ts,officer,role,action,subject,result,request_id FROM audit"
        args = []
        if action:
            sql += " WHERE action = ?"
            args.append(action)
        sql += " ORDER BY id DESC LIMIT ? OFFSET ?"
        args += [limit, offset]
        with self._lock:
            rows = self._db.execute(sql, args).fetchall()
        keys = ("timestamp", "officer", "role", "action", "subject", "result", "request_id")
        return [dict(zip(keys, r)) for r in rows]

    def count(self):
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM audit").fetchone()[0]
