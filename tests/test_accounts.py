"""Sign-up and password login: validation, hashing, no admin escalation, generic failures, RBAC on the token."""
import unittest

import jwt
import requests

from gateway.users import UserStore
from run_all import start_all

SECRET = "unit-test-secret-which-is-longer-than-32-bytes!!"
GOOD = {"full_name": "Nomsa Dube", "username": "nomsa.dube", "password": "Passw0rd123", "role": "labour"}


class UserStoreUnits(unittest.TestCase):
    def test_validation(self):
        v = UserStore.validate
        self.assertIsNone(v("nomsa", "Passw0rd1", "Nomsa D", "police"))
        self.assertIn("Username", v("a b", "Passw0rd1", "Nomsa D", "police"))
        self.assertIn("Password", v("nomsa", "short1", "Nomsa D", "police"))
        self.assertIn("letter and one digit", v("nomsa", "onlyletters", "Nomsa D", "police"))
        self.assertIn("Role", v("nomsa", "Passw0rd1", "Nomsa D", "admin"))

    def test_password_is_hashed_and_duplicates_rejected(self):
        s = UserStore()
        self.assertTrue(s.create("nomsa", "Passw0rd1", "Nomsa D", "police"))
        self.assertFalse(s.create("NOMSA", "Other1234", "Other", "labour"))      # case-insensitive unique
        stored = s._db.execute("SELECT password_hash FROM users").fetchone()[0]
        self.assertNotIn("Passw0rd1", stored)
        self.assertIsNotNone(s.authenticate("nomsa", "Passw0rd1"))
        self.assertIsNone(s.authenticate("nomsa", "wrong"))
        self.assertIsNone(s.authenticate("ghost", "Passw0rd1"))


class AccountApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = start_all(ports=(6601, 6602, 6603, 6600), JWT_SECRET=SECRET, RATE_LIMIT=1000)
        cls.gw = "http://127.0.0.1:6600"

    @classmethod
    def tearDownClass(cls):
        for s in cls.servers:
            s.shutdown()

    def post(self, path, body):
        return requests.post(self.gw + path, json=body, timeout=5)

    def test_signup_logs_in_and_token_works_with_role_limits(self):
        r = self.post("/api/v1/auth/register", {**GOOD, "username": "inspector1"})
        self.assertEqual(r.status_code, 201)
        token = r.json()["access_token"]
        claims = jwt.decode(token, SECRET, algorithms=["HS256"], issuer="legal-status-checker")
        self.assertEqual(claims["role"], "labour")
        h = {"Authorization": f"Bearer {token}"}
        self.assertEqual(requests.get(self.gw + "/api/v1/compliance/companies/C-2019-001", headers=h, timeout=5).status_code, 200)
        self.assertEqual(requests.get(self.gw + "/api/v1/audit", headers=h, timeout=5).status_code, 403)

    def test_login_with_created_account(self):
        self.post("/api/v1/auth/register", {**GOOD, "username": "officer2", "role": "police"})
        r = self.post("/api/v1/auth/login", {"username": "officer2", "password": GOOD["password"]})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["role"], "police")
        self.assertEqual(r.json()["token_type"], "Bearer")

    def test_bad_login_is_generic(self):
        self.post("/api/v1/auth/register", {**GOOD, "username": "officer3"})
        wrong_pw = self.post("/api/v1/auth/login", {"username": "officer3", "password": "nope12345"})
        no_user = self.post("/api/v1/auth/login", {"username": "nobody-here", "password": "nope12345"})
        self.assertEqual((wrong_pw.status_code, no_user.status_code), (401, 401))
        self.assertEqual(wrong_pw.json()["error"]["message"], no_user.json()["error"]["message"])
        self.assertEqual(self.post("/api/v1/auth/login", {"username": 5}).status_code, 400)

    def test_duplicate_and_invalid_signups(self):
        self.assertEqual(self.post("/api/v1/auth/register", {**GOOD, "username": "dupe1"}).status_code, 201)
        self.assertEqual(self.post("/api/v1/auth/register", {**GOOD, "username": "dupe1"}).status_code, 409)
        self.assertEqual(self.post("/api/v1/auth/register", {**GOOD, "username": "weakpw", "password": "abc"}).status_code, 400)

    def test_signup_cannot_create_an_administrator(self):
        r = self.post("/api/v1/auth/register", {**GOOD, "username": "sneaky", "role": "admin"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.post("/api/v1/auth/login", {"username": "sneaky", "password": GOOD["password"]}).status_code, 401)

    def test_api_key_login_still_works(self):
        r = requests.post(self.gw + "/api/v1/auth/token", headers={"X-API-Key": "key-admin"}, timeout=5)
        self.assertEqual(r.status_code, 200)


class SignupDisabled(unittest.TestCase):
    def test_closed_registration(self):
        servers = start_all(ports=(6611, 6612, 6613, 6610), ALLOW_SIGNUP=False)
        try:
            r = requests.post("http://127.0.0.1:6610/api/v1/auth/register", json=GOOD, timeout=5)
            self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "SIGNUP_DISABLED"))
        finally:
            for s in servers:
                s.shutdown()


if __name__ == "__main__":
    unittest.main()
