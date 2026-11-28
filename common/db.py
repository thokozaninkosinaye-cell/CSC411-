"""Tiny SQLite wrapper used by each ministry service. Every service owns a separate database file
(database-per-service): no schema or file is shared between institutions. All statements are parameterised."""
import os
import sqlite3
import threading


class Database:
    def __init__(self, path=":memory:"):
        self.path = path
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        if path != ":memory:":
            self._db.execute("PRAGMA journal_mode = WAL")
        self._lock = threading.RLock()

    def script(self, sql):
        with self._lock:
            self._db.executescript(sql)
            self._db.commit()

    def query(self, sql, args=()):
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, args).fetchall()]

    def one(self, sql, args=()):
        rows = self.query(sql, args)
        return rows[0] if rows else None

    def execute(self, sql, args=()):
        with self._lock:
            cur = self._db.execute(sql, args)
            self._db.commit()
            return cur.lastrowid

    def executemany(self, sql, rows):
        with self._lock:
            self._db.executemany(sql, rows)
            self._db.commit()
