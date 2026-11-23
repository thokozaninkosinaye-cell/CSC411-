"""Append-only audit trail (who checked whom, when, with what result)."""
import sqlite3
import threading
from datetime import datetime, timezone


class AuditLog:
    def __init__(self, path=":memory:"):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        self._db.execute("""CREATE TABLE IF NOT EXISTS audit(
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, officer TEXT, role TEXT,
            action TEXT, subject TEXT, result TEXT)""")

    def record(self, officer, role, action, subject, result):
        with self._lock:
            self._db.execute("INSERT INTO audit(ts,officer,role,action,subject,result) VALUES(?,?,?,?,?,?)",
                             (datetime.now(timezone.utc).isoformat(timespec="seconds"),
                              officer, role, action, subject, result))
            self._db.commit()

    def latest(self, limit=50):
        with self._lock:
            rows = self._db.execute(
                "SELECT ts,officer,role,action,subject,result FROM audit ORDER BY id DESC LIMIT ?",
                (limit,)).fetchall()
        return [dict(zip(("timestamp", "officer", "role", "action", "subject", "result"), r)) for r in rows]
