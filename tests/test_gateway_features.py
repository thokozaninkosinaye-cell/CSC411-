"""Gateway features: JWT login, maintenance operations with RBAC, thread-pool deadlock regression,
security headers, and TLS to the ministry services."""
import base64
import json
import os
import shutil
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

import jwt
import requests
from werkzeug.serving import make_server

from gateway.clients import ServiceClient
from run_all import start_all

SECRET = "unit-test-secret-which-is-longer-than-32-bytes!!"


def H(key):
    return {"X-API-Key": key}


def B(token):
    return {"Authorization": f"Bearer {token}"}


class JwtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = start_all(ports=(6501, 6502, 6503, 6500), JWT_SECRET=SECRET, JWT_TTL=2)
        cls.gw = "http://127.0.0.1:6500"

    @classmethod
    def tearDownClass(cls):
        for s in cls.servers:
            s.shutdown()

    def login(self, key="key-admin"):
        return requests.post(self.gw + "/api/v1/auth/token", headers=H(key), timeout=5)

    def test_token_issued_for_valid_key(self):
        r = self.login()
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual((body["token_type"], body["role"], body["expires_in"]), ("Bearer", "admin", 2))
        claims = jwt.decode(body["access_token"], SECRET, algorithms=["HS256"], issuer="legal-status-checker")
        self.assertEqual(claims["role"], "admin")
        self.assertIn("jti", claims)

    def test_bad_or_missing_key_gets_no_token(self):
        self.assertEqual(self.login("wrong").status_code, 401)
        self.assertEqual(requests.post(self.gw + "/api/v1/auth/token", timeout=5).status_code, 401)

    def test_bearer_token_authenticates_and_is_role_limited(self):
        token = self.login("key-police").json()["access_token"]
        ok = requests.get(self.gw + "/api/v1/compliance/individuals/ZM3344553", headers=B(token), timeout=5)
        self.assertEqual(ok.status_code, 200)
        self.assertIn("cases", ok.json()["police"])                       # police role keeps case detail
        self.assertEqual(requests.get(self.gw + "/api/v1/compliance/companies/C-2019-001",
                                      headers=B(token), timeout=5).status_code, 403)
        self.assertEqual(requests.get(self.gw + "/api/v1/audit", headers=B(token), timeout=5).status_code, 403)

    def test_expired_token_rejected(self):
        token = self.login().json()["access_token"]
        time.sleep(3.2)
        r = requests.get(self.gw + "/api/v1/compliance/individuals/8001015800081", headers=B(token), timeout=5)
        self.assertEqual(r.status_code, 401)

    def test_tampered_token_rejected(self):
        token = self.login("key-police").json()["access_token"]
        head, payload, sig = token.split(".")
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        claims["role"] = "admin"                                           # attempted privilege escalation
        forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
        r = requests.get(self.gw + "/api/v1/audit", headers=B(f"{head}.{forged}.{sig}"), timeout=5)
        self.assertEqual(r.status_code, 401)

    def test_token_signed_with_another_secret_rejected(self):
        now = int(time.time())
        forged = jwt.encode({"iss": "legal-status-checker", "sub": "evil", "role": "admin", "iat": now,
                             "exp": now + 600}, "x" * 40, algorithm="HS256")
        self.assertEqual(requests.get(self.gw + "/api/v1/audit", headers=B(forged), timeout=5).status_code, 401)

    def test_alg_none_token_rejected(self):
        now = int(time.time())
        unsigned = jwt.encode({"iss": "legal-status-checker", "sub": "evil", "role": "admin", "iat": now,
                               "exp": now + 600}, key=None, algorithm="none")
        self.assertEqual(requests.get(self.gw + "/api/v1/audit", headers=B(unsigned), timeout=5).status_code, 401)

    def test_unknown_role_in_validly_signed_token_rejected(self):
        now = int(time.time())
        token = jwt.encode({"iss": "legal-status-checker", "sub": "x", "role": "superuser", "iat": now,
                            "exp": now + 600}, SECRET, algorithm="HS256")
        self.assertEqual(requests.get(self.gw + "/api/v1/audit", headers=B(token), timeout=5).status_code, 401)

    def test_token_without_expiry_rejected(self):
        token = jwt.encode({"iss": "legal-status-checker", "sub": "x", "role": "admin",
                            "iat": int(time.time())}, SECRET, algorithm="HS256")
        self.assertEqual(requests.get(self.gw + "/api/v1/audit", headers=B(token), timeout=5).status_code, 401)

    def test_garbage_bearer_rejected_and_api_key_still_works(self):
        self.assertEqual(requests.get(self.gw + "/api/v1/audit", headers=B("not.a.jwt"), timeout=5).status_code, 401)
        self.assertEqual(requests.get(self.gw + "/api/v1/audit", headers=H("key-admin"), timeout=5).status_code, 200)

    def test_token_issue_and_failures_are_audited(self):
        self.login()
        self.login("bad-key")
        rows = requests.get(self.gw + "/api/v1/audit?limit=100", headers=H("key-admin"), timeout=5).json()
        actions = {(a["action"], a["result"]) for a in rows}
        self.assertIn(("TOKEN_ISSUED", "OK"), actions)
        self.assertIn(("AUTH_FAILED", "DENIED_401"), actions)
        self.assertNotIn(SECRET, json.dumps(rows))


class MaintenanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = start_all(ports=(6601, 6602, 6603, 6600), CACHE_TTL=30)
        cls.gw = "http://127.0.0.1:6600"

    @classmethod
    def tearDownClass(cls):
        for s in cls.servers:
            s.shutdown()

    def post(self, path, key, body):
        return requests.post(self.gw + path, headers=H(key), json=body, timeout=5)

    def status(self, pid, key="key-admin"):
        return requests.get(f"{self.gw}/api/v1/compliance/individuals/{pid}", headers=H(key), timeout=5).json()

    def test_01_revoke_permit_updates_verdict_even_with_cache_on(self):
        self.assertEqual(self.status("EG7788991")["status"], "COMPLIANT")      # warms the cache
        r = requests.delete(self.gw + "/api/v1/maintenance/permits/WP-0001", headers=H("key-immigration"), timeout=5)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["revoked"])
        self.assertEqual(self.status("EG7788991")["status"], "NON_COMPLIANT")  # cache was invalidated by the write

    def test_02_issue_permit_restores_compliance(self):
        r = self.post("/api/v1/maintenance/permits", "key-immigration", {
            "number": "WP-9001", "holder": "EG7788991", "type": "WORK", "employer_reg": "C-2019-001",
            "expiry": "2099-01-01"})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.status("EG7788991")["status"], "COMPLIANT")
        self.assertEqual(self.post("/api/v1/maintenance/permits", "key-immigration", {
            "number": "WP-9001", "holder": "EG7788991", "type": "WORK", "expiry": "2099-01-01"}).status_code, 409)

    def test_permit_validation(self):
        base = {"number": "WP-9100", "holder": "EG7788991", "type": "WORK", "expiry": "2099-01-01"}
        for bad in ({**base, "type": "BOGUS"}, {**base, "expiry": "tomorrow"}, {**base, "number": "x y"},
                    {**base, "holder": "a;b"}, {k: v for k, v in base.items() if k != "expiry"}):
            self.assertEqual(self.post("/api/v1/maintenance/permits", "key-admin", bad).status_code, 400, bad)
        self.assertEqual(self.post("/api/v1/maintenance/permits", "key-admin", {**base, "holder": "NOBODY1"}).status_code, 404)
        self.assertEqual(requests.delete(self.gw + "/api/v1/maintenance/permits/NOPE", headers=H("key-admin"),
                                         timeout=5).status_code, 404)

    def test_police_case_register_and_close(self):
        body = {"id_number": "PT9900114", "case_no": "CR-M-1", "offence": "Test", "state": "PENDING"}
        self.assertEqual(self.post("/api/v1/maintenance/police-cases", "key-police", body).status_code, 201)
        self.assertEqual(self.status("PT9900114")["status"], "REVIEW")
        r = self.post("/api/v1/maintenance/police-cases", "key-police", {**body, "state": "CLOSED"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.status("PT9900114")["status"], "COMPLIANT")
        self.assertEqual(self.post("/api/v1/maintenance/police-cases", "key-police", {**body, "state": "X"}).status_code, 400)

    def test_violation_record(self):
        r = self.post("/api/v1/maintenance/companies/C-2018-005/violations", "key-labour",
                      {"ref": "LI-M-1", "description": "Test violation"})
        self.assertEqual(r.status_code, 201)
        co = requests.get(self.gw + "/api/v1/compliance/companies/C-2018-005", headers=H("key-labour"), timeout=5).json()
        self.assertTrue(any("LI-M-1" in f["message"] for f in co["findings"]))
        self.assertEqual(self.post("/api/v1/maintenance/companies/NOPE-1/violations", "key-labour",
                                   {"ref": "LI-M-2", "description": "x"}).status_code, 404)
        self.assertEqual(self.post("/api/v1/maintenance/companies/C-2018-005/violations", "key-labour",
                                   {"ref": "LI-M-1", "description": "x"}).status_code, 409)
        self.assertEqual(self.post("/api/v1/maintenance/companies/C-2018-005/violations", "key-labour",
                                   {"ref": "LI-M-3"}).status_code, 400)

    def test_more_validation_paths(self):
        case = {"id_number": "PT9900114", "case_no": "CR-V-1", "offence": "x", "state": "PENDING"}
        self.assertEqual(self.post("/api/v1/maintenance/police-cases", "key-police", {"id_number": "PT9900114"}).status_code, 400)
        self.assertEqual(self.post("/api/v1/maintenance/police-cases", "key-police", {**case, "case_no": "bad no!"}).status_code, 400)
        self.assertEqual(self.post("/api/v1/maintenance/police-cases", "key-police", {**case, "offence": "x" * 201}).status_code, 400)
        v = "/api/v1/maintenance/companies/C-2018-005/violations"
        self.assertEqual(self.post("/api/v1/maintenance/companies/bad%20reg/violations", "key-labour",
                                   {"ref": "LI-V-1", "description": "d"}).status_code, 400)
        self.assertEqual(self.post(v, "key-labour", {"ref": "bad ref!", "description": "d"}).status_code, 400)
        self.assertEqual(self.post(v, "key-labour", {"ref": "LI-V-2", "description": "d" * 301}).status_code, 400)
        self.assertEqual(requests.delete(self.gw + "/api/v1/maintenance/permits/bad%20no", headers=H("key-admin"),
                                         timeout=5).status_code, 400)
        self.assertEqual(self.post("/api/v1/maintenance/permits", "key-admin", {
            "number": "WP-9300", "holder": "EG7788991", "type": "WORK", "expiry": "2099-01-01",
            "employer_reg": "bad employer"}).status_code, 400)

    def test_each_officer_may_only_change_their_own_ministry(self):
        permit = {"number": "WP-9200", "holder": "EG7788991", "type": "WORK", "expiry": "2099-01-01"}
        case = {"id_number": "PT9900114", "case_no": "CR-X-1", "offence": "x", "state": "PENDING"}
        viol = {"ref": "LI-X-1", "description": "x"}
        denied = [("key-police", "/api/v1/maintenance/permits", permit),
                  ("key-labour", "/api/v1/maintenance/permits", permit),
                  ("key-immigration", "/api/v1/maintenance/police-cases", case),
                  ("key-labour", "/api/v1/maintenance/police-cases", case),
                  ("key-police", "/api/v1/maintenance/companies/C-2018-005/violations", viol),
                  ("key-immigration", "/api/v1/maintenance/companies/C-2018-005/violations", viol)]
        for key, path, body in denied:
            self.assertEqual(self.post(path, key, body).status_code, 403, f"{key} {path}")
        self.assertEqual(requests.delete(self.gw + "/api/v1/maintenance/permits/WP-0004", headers=H("key-police"),
                                         timeout=5).status_code, 403)

    def test_maintenance_requires_authentication(self):
        for method, path in (("POST", "/api/v1/maintenance/permits"), ("DELETE", "/api/v1/maintenance/permits/WP-1234"),
                             ("POST", "/api/v1/maintenance/police-cases"),
                             ("POST", "/api/v1/maintenance/companies/C-2018-005/violations")):
            self.assertEqual(requests.request(method, self.gw + path, json={}, timeout=5).status_code, 401)

    def test_zz_maintenance_actions_are_audited(self):
        rows = requests.get(self.gw + "/api/v1/audit?limit=200", headers=H("key-admin"), timeout=5).json()
        actions = {a["action"] for a in rows}
        self.assertTrue({"PERMIT_REVOKED", "PERMIT_ISSUED", "CASE_REGISTERED", "VIOLATION_RECORDED"} <= actions)
        self.assertTrue(any(a["action"] == "PERMIT_REVOKED" and a["result"] == "HTTP_200" for a in rows))


class MaintenanceWhenMinistryDown(unittest.TestCase):
    def test_503_and_no_retry_storm(self):
        servers = start_all(ports=(6611, 6612, 6613, 6610))
        try:
            servers[1].shutdown()                                           # police goes down
            r = requests.post("http://127.0.0.1:6610/api/v1/maintenance/police-cases", headers=H("key-police"),
                              json={"id_number": "PT9900114", "case_no": "CR-D-1", "offence": "x", "state": "PENDING"},
                              timeout=10)
            self.assertEqual(r.status_code, 503)
            self.assertEqual(r.json()["error"]["code"], "SERVICE_UNAVAILABLE")
            rows = requests.get("http://127.0.0.1:6610/api/v1/audit?action=CASE_REGISTERED", headers=H("key-admin"),
                                timeout=5).json()
            self.assertEqual(rows[0]["result"], "UNAVAILABLE")
        finally:
            for i, s in enumerate(servers):
                if i != 1:
                    s.shutdown()


class DeadlockRegression(unittest.TestCase):
    """With tiny pools, nested submit-and-wait on one shared pool hangs forever. The layered pools must not."""

    def test_concurrent_company_and_bulk_checks_with_tiny_pools(self):
        servers = start_all(ports=(6621, 6622, 6623, 6620), IO_WORKERS=2, TASK_WORKERS=2, RATE_LIMIT=10000)
        gw = "http://127.0.0.1:6620"
        try:
            def company(_):
                return requests.get(gw + "/api/v1/compliance/companies/C-2019-001", headers=H("key-admin"), timeout=20).status_code

            def bulk(_):
                ids = ["8001015800081", "8505125800082", "EG7788991", "CN5566772", "ZM3344553", "PT9900114"]
                return requests.post(gw + "/api/v1/compliance/individuals/bulk-checks", headers=H("key-admin"),
                                     json={"id_numbers": ids}, timeout=20).status_code
            start = time.time()
            with ThreadPoolExecutor(max_workers=16) as ex:
                results = list(ex.map(lambda i: company(i) if i % 2 else bulk(i), range(32)))
            self.assertEqual(set(results), {200})
            self.assertLess(time.time() - start, 30)
        finally:
            for s in servers:
                s.shutdown()


class SecurityHeaders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = start_all(ports=(6631, 6632, 6633, 6630))
        cls.gw = "http://127.0.0.1:6630"

    @classmethod
    def tearDownClass(cls):
        for s in cls.servers:
            s.shutdown()

    def test_headers_on_api_and_page(self):
        for path in ("/", "/api/v1/health"):
            h = requests.get(self.gw + path, timeout=5).headers
            self.assertEqual(h["X-Content-Type-Options"], "nosniff")
            self.assertEqual(h["X-Frame-Options"], "DENY")
            self.assertIn("default-src 'self'", h["Content-Security-Policy"])
            self.assertNotIn("Strict-Transport-Security", h)                 # plain HTTP: no HSTS
        self.assertEqual(requests.get(self.gw + "/api/v1/health", timeout=5).headers["Cache-Control"], "no-store")

    def test_hsts_when_behind_https_proxy(self):
        h = requests.get(self.gw + "/api/v1/health", headers={"X-Forwarded-Proto": "https"}, timeout=5).headers
        self.assertIn("max-age", h["Strict-Transport-Security"])

    def test_page_uses_no_inline_script_so_csp_can_stay_strict(self):
        html = requests.get(self.gw + "/", timeout=5).text
        self.assertNotIn("onclick=", html)
        self.assertIn("/static/app.js", html)
        self.assertEqual(requests.get(self.gw + "/static/app.js", timeout=5).status_code, 200)
        self.assertEqual(requests.get(self.gw + "/static/style.css", timeout=5).status_code, 200)


@unittest.skipUnless(shutil.which("openssl"), "openssl not available")
class TlsToMinistryServices(unittest.TestCase):
    """The gateway can talk to a ministry over HTTPS and verifies its certificate."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.cert, cls.key = os.path.join(cls.tmp, "cert.pem"), os.path.join(cls.tmp, "key.pem")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-keyout", cls.key,
                        "-out", cls.cert, "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"],
                       check=True, capture_output=True)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cls.cert, cls.key)
        from services.police.app import create_app
        cls.server = make_server("127.0.0.1", 6641, create_app(), ssl_context=ctx, threaded=True)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def client(self, verify):
        from common.security import service_key
        return ServiceClient("police", "https://127.0.0.1:6641", service_key("police"), timeout=3, verify=verify)

    def test_trusted_certificate_works(self):
        code, body = self.client(self.cert).get("/api/v1/clearance/EG7788991")
        self.assertEqual((code, body["status"]), (200, "CLEAR"))
        self.assertTrue(self.client(self.cert).health())

    def test_untrusted_certificate_is_refused(self):
        code, body = self.client(True).get("/api/v1/clearance/EG7788991")      # system CAs do not know our cert
        self.assertEqual(code, 0)
        self.assertEqual(body["error"]["code"], "SERVICE_UNAVAILABLE")
        self.assertFalse(self.client(True).health())

    def test_plain_http_to_tls_port_fails_safely(self):
        from common.security import service_key
        c = ServiceClient("police", "http://127.0.0.1:6641", service_key("police"), timeout=2)
        self.assertEqual(c.get("/api/v1/clearance/EG7788991")[0], 0)


if __name__ == "__main__":
    unittest.main()
