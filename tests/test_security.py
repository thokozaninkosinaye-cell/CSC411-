"""Security-focused unit tests: hashed keys, no hardcoded service key, validation, persistent audit."""
import os
import tempfile
import unittest
from unittest import mock

from common.security import hash_key, service_key, valid_identifier
from gateway.audit import AuditLog


class KeyHandling(unittest.TestCase):
    def test_hash_is_sha256_hex_and_deterministic(self):
        h = hash_key("abc")
        self.assertEqual(len(h), 64)
        self.assertEqual(h, hash_key("abc"))
        self.assertNotEqual(h, hash_key("abd"))

    def test_gateway_keeps_only_hashed_keys(self):
        from gateway.app import USERS
        self.assertEqual(len(USERS), 4)
        for k in USERS:
            self.assertEqual(len(k), 64)
            self.assertNotIn(k, ("key-admin", "key-police", "key-labour", "key-immigration"))
        self.assertIn(hash_key("key-admin") if not os.getenv("KEY_ADMIN") else hash_key(os.environ["KEY_ADMIN"]),
                      USERS)

    def test_no_hardcoded_service_key(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            for var in ("SERVICE_KEY", "POLICE_SERVICE_KEY"):
                os.environ.pop(var, None)
            self.assertNotEqual(service_key("police"), "dev-service-key")
            self.assertGreaterEqual(len(service_key("police")), 32)       # random per-process key
            self.assertEqual(service_key("police"), service_key("police"))  # stable within a process

    def test_each_ministry_has_its_own_key(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            for var in ("SERVICE_KEY", "HOME_AFFAIRS_SERVICE_KEY", "POLICE_SERVICE_KEY", "COMMERCE_SERVICE_KEY"):
                os.environ.pop(var, None)
            keys = {service_key(n) for n in ("home_affairs", "police", "commerce")}
            self.assertEqual(len(keys), 3)                      # a leaked key opens only one ministry

    def test_specific_env_key_beats_shared_fallback(self):
        env = {"SERVICE_KEY": "shared", "POLICE_SERVICE_KEY": "police-only"}
        with mock.patch.dict(os.environ, env):
            self.assertEqual(service_key("police"), "police-only")
            self.assertEqual(service_key("commerce"), "shared")

    def test_keys_come_from_environment(self):
        import importlib
        import gateway.app as gw
        env = {"KEY_ADMIN": "env-admin-secret", "KEY_POLICE": "p", "KEY_LABOUR": "l", "KEY_IMMIGRATION": "i"}
        with mock.patch.dict(os.environ, env):
            users = gw._load_users()
        self.assertEqual(users[hash_key("env-admin-secret")]["role"], "admin")
        self.assertNotIn(hash_key("key-admin"), users)

    def test_require_env_keys_refuses_demo_keys(self):
        import gateway.app as gw
        clean = {k: "" for k in ("KEY_ADMIN", "KEY_POLICE", "KEY_LABOUR", "KEY_IMMIGRATION")}
        with mock.patch.dict(os.environ, {**clean, "REQUIRE_ENV_KEYS": "1"}):
            with self.assertRaises(RuntimeError):
                gw._load_users()


class Validation(unittest.TestCase):
    def test_accepts_realistic_identifiers(self):
        for ok in ("8001015800081", "EG7788991", "C-2019-001", "abc"):
            self.assertTrue(valid_identifier(ok), ok)

    def test_rejects_bad_identifiers(self):
        for bad in ("", None, "ab", "x" * 31, "a b c", "abc;DROP", "../etc/passwd", "a'b'c", "<script>", "abc\n"):
            self.assertFalse(valid_identifier(bad), repr(bad))


class AuditPersistence(unittest.TestCase):
    def test_entries_survive_reopening_the_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "audit.db")
            AuditLog(path).record("Officer", "admin", "INDIVIDUAL_CHECK", "123", "COMPLIANT", "rid-1")
            reopened = AuditLog(path)                           # simulates a gateway restart
            rows = reopened.latest()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["request_id"], "rid-1")

    def test_old_database_without_request_id_is_upgraded(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "old.db")
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE audit(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, officer TEXT, role TEXT,"
                       " action TEXT, subject TEXT, result TEXT)")
            db.execute("INSERT INTO audit(ts,officer,role,action,subject,result) VALUES('t','o','r','a','s','x')")
            db.commit(); db.close()
            log = AuditLog(path)
            self.assertIsNone(log.latest()[0]["request_id"])
            log.record("o", "r", "a", "s", "y", "rid")
            self.assertEqual(log.count(), 2)

    def test_pagination_and_action_filter(self):
        log = AuditLog(":memory:")
        for i in range(5):
            log.record("o", "r", "A" if i % 2 == 0 else "B", f"s{i}", "ok")
        self.assertEqual(len(log.latest(limit=2)), 2)
        self.assertEqual(log.latest(limit=2, offset=0)[0]["subject"], "s4")     # newest first
        self.assertEqual(log.latest(limit=2, offset=2)[0]["subject"], "s2")
        self.assertEqual({r["action"] for r in log.latest(action="A")}, {"A"})


if __name__ == "__main__":
    unittest.main()
