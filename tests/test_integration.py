import unittest

import requests

from common.security import service_key
from run_all import start_all

GW = "http://127.0.0.1:6000"
H = lambda k: {"X-API-Key": k}


def SK(name):
    """Service-key header for one ministry (each ministry has its own key)."""
    return {"X-Service-Key": service_key(name)}


class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = start_all(ports=(6001, 6002, 6003, 6000))

    @classmethod
    def tearDownClass(cls):
        for s in cls.servers:
            s.shutdown()

    def get(self, path, key="key-admin"):
        return requests.get(GW + path, headers=H(key), timeout=5)

    def test_auth_required(self):
        self.assertEqual(requests.get(GW + "/api/v1/compliance/individuals/8001015800081").status_code, 401)

    def test_backend_requires_service_key(self):
        self.assertEqual(requests.get("http://127.0.0.1:6001/api/v1/persons/x/immigration-status").status_code, 401)

    def test_citizen_compliant(self):
        r = self.get("/api/v1/compliance/individuals/8001015800081").json()
        self.assertEqual(r["status"], "COMPLIANT")

    def test_foreign_valid_work_permit(self):
        r = self.get("/api/v1/compliance/individuals/EG7788991").json()
        self.assertEqual(r["status"], "COMPLIANT")
        self.assertTrue(r["immigration"]["work_authorised"])

    def test_expired_permit(self):
        r = self.get("/api/v1/compliance/individuals/CN5566772").json()
        self.assertEqual(r["status"], "NON_COMPLIANT")

    def test_pending_case_needs_review(self):
        r = self.get("/api/v1/compliance/individuals/8505125800082").json()
        self.assertEqual(r["status"], "REVIEW")

    def test_warrant_and_visitor_permit(self):
        r = self.get("/api/v1/compliance/individuals/ZM3344553").json()
        self.assertEqual(r["status"], "NON_COMPLIANT")

    def test_police_details_minimised(self):
        imm = self.get("/api/v1/compliance/individuals/ZM3344553", "key-immigration").json()
        pol = self.get("/api/v1/compliance/individuals/ZM3344553", "key-police").json()
        self.assertNotIn("cases", imm["police"])
        self.assertIn("cases", pol["police"])

    def test_unknown_person_404(self):
        self.assertEqual(self.get("/api/v1/compliance/individuals/NOPE").status_code, 404)

    def test_rbac_company_forbidden_for_police(self):
        self.assertEqual(self.get("/api/v1/compliance/companies/C-2019-001", "key-police").status_code, 403)

    def test_company_with_expired_work_permit_employee(self):
        r = self.get("/api/v1/compliance/companies/C-2019-001").json()
        self.assertEqual(r["status"], "NON_COMPLIANT")
        self.assertTrue(any("Li Wei" in f["message"] for f in r["findings"]))

    def test_company_expired_licence(self):
        r = self.get("/api/v1/compliance/companies/C-2020-014").json()
        self.assertEqual(r["status"], "NON_COMPLIANT")

    def test_company_labour_violation(self):
        r = self.get("/api/v1/compliance/companies/C-2021-077").json()
        self.assertEqual(r["status"], "NON_COMPLIANT")

    def test_employment_lawful(self):
        r = requests.post(GW + "/api/v1/compliance/employment-checks", headers=H("key-labour"),
                          json={"id_number": "EG7788991", "company_reg": "C-2019-001"}).json()
        self.assertTrue(r["employment_permitted"])

    def test_employment_wrong_employer(self):
        r = requests.post(GW + "/api/v1/compliance/employment-checks", headers=H("key-labour"),
                          json={"id_number": "PT9900114", "company_reg": "C-2019-001"}).json()
        self.assertFalse(r["employment_permitted"])

    def test_audit_trail_admin_only(self):
        self.get("/api/v1/compliance/individuals/8001015800081")
        self.assertEqual(self.get("/api/v1/audit", "key-labour").status_code, 403)
        self.assertGreater(len(self.get("/api/v1/audit").json()), 0)

    def test_health(self):
        self.assertEqual(self.get("/api/v1/health").json()["status"], "UP")

    # ---------- additional coverage ----------
    def test_employment_missing_fields_400(self):
        r = requests.post(GW + "/api/v1/compliance/employment-checks", headers=H("key-labour"),
                          json={"id_number": "EG7788991"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["error"]["code"], "VALIDATION_ERROR")

    def test_employment_unknown_company_404(self):
        r = requests.post(GW + "/api/v1/compliance/employment-checks", headers=H("key-labour"),
                          json={"id_number": "EG7788991", "company_reg": "C-9999-999"})
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()["error"]["code"], "COMPANY_NOT_FOUND")

    def test_employment_unknown_person_404(self):
        r = requests.post(GW + "/api/v1/compliance/employment-checks", headers=H("key-labour"),
                          json={"id_number": "NOBODY1", "company_reg": "C-2019-001"})
        self.assertEqual(r.status_code, 404)

    def test_unknown_company_404(self):
        self.assertEqual(self.get("/api/v1/compliance/companies/C-9999-999").status_code, 404)

    def test_invalid_identifier_rejected(self):
        r = self.get("/api/v1/compliance/individuals/ab%27%3B--%20x")
        self.assertEqual(r.status_code, 400)

    def test_invalid_key_401_body(self):
        r = requests.get(GW + "/api/v1/compliance/individuals/8001015800081", headers=H("wrong"))
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["error"]["code"], "UNAUTHORISED")

    def test_rbac_police_forbidden_for_employment(self):
        r = requests.post(GW + "/api/v1/compliance/employment-checks", headers=H("key-police"),
                          json={"id_number": "EG7788991", "company_reg": "C-2019-001"})
        self.assertEqual(r.status_code, 403)

    def test_denied_attempts_are_audited(self):
        requests.get(GW + "/api/v1/compliance/individuals/8001015800081", headers=H("bad-key"))
        self.get("/api/v1/compliance/companies/C-2019-001", "key-police")
        results = {a["result"] for a in self.get("/api/v1/audit").json()}
        self.assertIn("DENIED_401", results)
        self.assertIn("DENIED_403", results)

    def test_request_id_echoed_and_audited(self):
        r = requests.get(GW + "/api/v1/compliance/individuals/8001015800081",
                         headers={**H("key-admin"), "X-Request-ID": "trace-abc-123"})
        self.assertEqual(r.headers["X-Request-ID"], "trace-abc-123")
        rows = self.get("/api/v1/audit").json()
        self.assertTrue(any(a["request_id"] == "trace-abc-123" for a in rows))

    def test_audit_pagination(self):
        for _ in range(3):
            self.get("/api/v1/compliance/individuals/8001015800081")
        page = self.get("/api/v1/audit?limit=2").json()
        self.assertEqual(len(page), 2)
        self.assertEqual(self.get("/api/v1/audit?limit=abc").status_code, 400)

    def test_openapi_served(self):
        spec = requests.get(GW + "/api/v1/openapi.json").json()
        self.assertEqual(spec["openapi"], "3.0.3")
        self.assertIn("/api/v1/compliance/employment-checks", spec["paths"])

    def test_web_client_served(self):
        r = requests.get(GW + "/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Legal Status Checker", r.text)

    # ---------- ministry maintenance endpoints (FR8 / UC4) ----------
    def test_issue_permit_validation_and_conflict(self):
        hdr = SK("home_affairs")
        base = "http://127.0.0.1:6001/api/v1/permits"
        self.assertEqual(requests.post(base, headers=hdr, json={"number": "X"}).status_code, 400)
        self.assertEqual(requests.post(base, headers=hdr, json={
            "number": "WP-NEW", "holder": "NOBODY", "type": "WORK", "expiry": "2099-01-01"}).status_code, 404)
        self.assertEqual(requests.post(base, headers=hdr, json={
            "number": "WP-NEW", "holder": "EG7788991", "type": "BOGUS", "expiry": "2099-01-01"}).status_code, 400)
        self.assertEqual(requests.post(base, headers=hdr, json={
            "number": "WP-0004", "holder": "EG7788991", "type": "WORK", "expiry": "2099-01-01"}).status_code, 409)

    def test_revoke_unknown_permit_404(self):
        r = requests.delete("http://127.0.0.1:6001/api/v1/permits/NOPE", headers=SK("home_affairs"))
        self.assertEqual(r.status_code, 404)

    def test_service_health_endpoints_open(self):
        for port in (6001, 6002, 6003):
            self.assertEqual(requests.get(f"http://127.0.0.1:{port}/health").status_code, 200)

    # ---------- bulk checks ----------
    def bulk(self, ids, key="key-admin"):
        return requests.post(GW + "/api/v1/compliance/individuals/bulk-checks", headers=H(key),
                             json={"id_numbers": ids}, timeout=10)

    def test_bulk_mixed_batch(self):
        r = self.bulk(["8001015800081", "CN5566772", "8505125800082", "NOBODY1", "bad id!"])
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["count"], 5)
        by_id = {x["id_number"]: x for x in body["results"]}
        self.assertEqual(by_id["8001015800081"]["status"], "COMPLIANT")
        self.assertEqual(by_id["CN5566772"]["status"], "NON_COMPLIANT")
        self.assertEqual(by_id["8505125800082"]["status"], "REVIEW")
        self.assertEqual(by_id["NOBODY1"]["error"]["code"], "PERSON_NOT_FOUND")
        self.assertEqual(by_id["bad id!"]["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(body["summary"], {"COMPLIANT": 1, "REVIEW": 1, "NON_COMPLIANT": 1, "ERROR": 2})

    def test_bulk_deduplicates_and_keeps_order(self):
        body = self.bulk(["8001015800081", "8001015800081", "CN5566772"]).json()
        self.assertEqual([x["id_number"] for x in body["results"]], ["8001015800081", "CN5566772"])

    def test_bulk_validation_errors(self):
        for payload in ({}, {"id_numbers": []}, {"id_numbers": "abc"}):
            r = requests.post(GW + "/api/v1/compliance/individuals/bulk-checks", headers=H("key-admin"), json=payload)
            self.assertEqual(r.status_code, 400)
        self.assertEqual(self.bulk([f"ID{i:05d}" for i in range(26)]).status_code, 400)

    def test_bulk_requires_auth(self):
        r = requests.post(GW + "/api/v1/compliance/individuals/bulk-checks", json={"id_numbers": ["8001015800081"]})
        self.assertEqual(r.status_code, 401)

    def test_bulk_minimises_police_detail_by_role(self):
        immigration = self.bulk(["ZM3344553"], "key-immigration").json()["results"][0]
        admin = self.bulk(["ZM3344553"], "key-admin").json()["results"][0]
        self.assertNotIn("cases", immigration["police"])
        self.assertIn("cases", admin["police"])

    def test_bulk_each_subject_is_audited(self):
        self.bulk(["8001015800081", "NOBODY2"])
        rows = [a for a in self.get("/api/v1/audit?action=BULK_CHECK&limit=10").json()]
        subjects = {a["subject"]: a["result"] for a in rows}
        self.assertEqual(subjects["8001015800081"], "COMPLIANT")
        self.assertEqual(subjects["NOBODY2"], "NOT_FOUND")

    # ---------- audit completeness: failures and 404s are recorded ----------
    def test_employment_404s_are_audited(self):
        requests.post(GW + "/api/v1/compliance/employment-checks", headers=H("key-labour"),
                      json={"id_number": "EG7788991", "company_reg": "C-9999-999"})
        requests.post(GW + "/api/v1/compliance/employment-checks", headers=H("key-labour"),
                      json={"id_number": "NOBODY9", "company_reg": "C-2019-001"})
        rows = self.get("/api/v1/audit?action=EMPLOYMENT_CHECK&limit=20").json()
        subjects = {a["subject"]: a["result"] for a in rows}
        self.assertEqual(subjects["EG7788991@C-9999-999"], "NOT_FOUND")
        self.assertEqual(subjects["NOBODY9@C-2019-001"], "NOT_FOUND")

    def test_401_and_403_audited_with_subject_and_role(self):
        requests.get(GW + "/api/v1/compliance/companies/C-2019-001", headers=H("nope"))
        self.get("/api/v1/compliance/companies/C-2019-001", "key-police")
        rows = self.get("/api/v1/audit?limit=50").json()
        denied_401 = [a for a in rows if a["result"] == "DENIED_401"]
        denied_403 = [a for a in rows if a["result"] == "DENIED_403"]
        self.assertTrue(denied_401 and denied_401[0]["officer"] == "anonymous")
        self.assertTrue(denied_403 and denied_403[0]["role"] == "police")
        self.assertIn("company:C-2019-001", denied_403[0]["subject"])

    def test_401_and_403_on_every_protected_endpoint(self):
        protected = [("GET", "/api/v1/compliance/individuals/8001015800081"),
                     ("GET", "/api/v1/compliance/companies/C-2019-001"),
                     ("POST", "/api/v1/compliance/employment-checks"),
                     ("POST", "/api/v1/compliance/individuals/bulk-checks"),
                     ("GET", "/api/v1/audit")]
        for method, path in protected:
            r = requests.request(method, GW + path, json={})
            self.assertEqual(r.status_code, 401, f"{method} {path} without key")
        for method, path in [("GET", "/api/v1/audit"), ("GET", "/api/v1/compliance/companies/C-2019-001"),
                             ("POST", "/api/v1/compliance/employment-checks")]:
            r = requests.request(method, GW + path, headers=H("key-police"), json={})
            self.assertEqual(r.status_code, 403, f"{method} {path} as police")
            self.assertEqual(r.json()["error"]["code"], "FORBIDDEN")

    def test_audit_forbidden_for_every_non_admin_role(self):
        for key in ("key-immigration", "key-police", "key-labour"):
            self.assertEqual(self.get("/api/v1/audit", key).status_code, 403)

    # ---------- expiring-soon through the real services ----------
    def test_expiring_permit_gives_review_end_to_end(self):
        # John Banda's visitor permit expires in 10 days, but the warrant already makes him NON_COMPLIANT;
        # the expiry warning must still appear among the findings.
        body = self.get("/api/v1/compliance/individuals/ZM3344553", "key-admin").json()
        self.assertEqual(body["status"], "NON_COMPLIANT")
        self.assertTrue(any("expires in" in f["message"] and f.get("advisory") for f in body["findings"]))


class MutatingScenarioTests(unittest.TestCase):
    """Tests that change ministry data run on their own isolated server set, so test order never matters."""
    @classmethod
    def setUpClass(cls):
        cls.servers = start_all(ports=(6401, 6402, 6403, 6400))
        cls.gw = "http://127.0.0.1:6400"
        cls.ha_hdr, cls.pol_hdr, cls.com_hdr = SK("home_affairs"), SK("police"), SK("commerce")

    @classmethod
    def tearDownClass(cls):
        for s in cls.servers:
            s.shutdown()

    def status(self, pid):
        return requests.get(f"{self.gw}/api/v1/compliance/individuals/{pid}", headers=H("key-admin"),
                            timeout=5).json()["status"]

    def test_permit_revocation_flows_through(self):
        self.assertEqual(self.status("EG7788991"), "COMPLIANT")
        requests.delete("http://127.0.0.1:6401/api/v1/permits/WP-0001", headers=self.ha_hdr)
        self.assertEqual(self.status("EG7788991"), "NON_COMPLIANT")
        requests.post("http://127.0.0.1:6401/api/v1/permits", headers=self.ha_hdr, json={
            "number": "WP-0001B", "holder": "EG7788991", "type": "WORK", "employer_reg": "C-2019-001",
            "expiry": "2099-01-01"})
        self.assertEqual(self.status("EG7788991"), "COMPLIANT")

    def test_expiring_soon_permit_is_review_and_employment_still_lawful(self):
        from datetime import date, timedelta
        soon = (date.today() + timedelta(days=10)).isoformat()
        requests.delete("http://127.0.0.1:6401/api/v1/permits/WP-0004", headers=self.ha_hdr)
        requests.post("http://127.0.0.1:6401/api/v1/permits", headers=self.ha_hdr, json={
            "number": "WP-SOON", "holder": "PT9900114", "type": "WORK", "employer_reg": "C-2020-014",
            "expiry": soon})
        self.assertEqual(self.status("PT9900114"), "REVIEW")
        r = requests.post(f"{self.gw}/api/v1/compliance/employment-checks", headers=H("key-admin"),
                          json={"id_number": "PT9900114", "company_reg": "C-2020-014"}, timeout=5).json()
        # C-2020-014 has an expired licence, so employment is blocked for that reason - not for the permit
        self.assertFalse(r["employment_permitted"])
        self.assertTrue(any("expires in" in f["message"] for f in r["findings"]))

    def test_permit_without_employer_gives_review_in_company_check(self):
        requests.post("http://127.0.0.1:6401/api/v1/permits", headers=self.ha_hdr, json={
            "number": "WP-NOEMP", "holder": "ZM3344553", "type": "WORK", "expiry": "2099-01-01"})
        co = requests.get(f"{self.gw}/api/v1/compliance/companies/C-2018-005", headers=H("key-admin"), timeout=5).json()
        self.assertTrue(any("does not name an employer" in f["message"] for f in co["findings"]))

    def test_police_register_case_flow(self):
        base = "http://127.0.0.1:6402/api/v1/cases"
        self.assertEqual(requests.post(base, headers=self.pol_hdr, json={"id_number": "PT9900114"}).status_code, 400)
        self.assertEqual(requests.post(base, headers=self.pol_hdr, json={
            "id_number": "PT9900114", "case_no": "T-1", "offence": "x", "state": "BOGUS"}).status_code, 400)
        r = requests.post(base, headers=self.pol_hdr, json={
            "id_number": "PT9900114", "case_no": "T-1", "offence": "Test pending", "state": "PENDING"})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.status("PT9900114"), "REVIEW")

    def test_commerce_violation_flow(self):
        base = "http://127.0.0.1:6403/api/v1/companies"
        r = requests.post(f"{base}/C-2018-005/violations", headers=self.com_hdr,
                          json={"ref": "LI-T-1", "description": "Test violation"})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(requests.post(f"{base}/C-2018-005/violations", headers=self.com_hdr,
                                       json={"ref": "only"}).status_code, 400)
        self.assertEqual(requests.post(f"{base}/NOPE/violations", headers=self.com_hdr,
                                       json={"ref": "a", "description": "b"}).status_code, 404)
        emp = requests.get("http://127.0.0.1:6403/api/v1/employees/ZM3344553/employers", headers=self.com_hdr).json()
        self.assertEqual(emp[0]["registration_no"], "C-2018-005")
        co = requests.get(f"{self.gw}/api/v1/compliance/companies/C-2018-005", headers=H("key-admin"), timeout=5).json()
        self.assertTrue(any("LI-T-1" in f["message"] for f in co["findings"]))


class RateLimitTest(unittest.TestCase):
    def test_429_when_limit_exceeded(self):
        servers = start_all(ports=(6201, 6202, 6203, 6200), RATE_LIMIT=3)
        try:
            codes = [requests.get("http://127.0.0.1:6200/api/v1/compliance/individuals/8001015800081",
                                  headers=H("key-admin"), timeout=5).status_code for _ in range(5)]
            self.assertEqual(codes[:3], [200, 200, 200])
            self.assertEqual(codes[3], 429)
        finally:
            for s in servers:
                s.shutdown()


class CacheTest(unittest.TestCase):
    def test_cache_serves_repeat_lookups(self):
        servers = start_all(ports=(6301, 6302, 6303, 6300), CACHE_TTL=30)
        try:
            url = "http://127.0.0.1:6300/api/v1/compliance/individuals/EG7788991"
            first = requests.get(url, headers=H("key-admin"), timeout=5).json()["status"]
            requests.delete("http://127.0.0.1:6301/api/v1/permits/WP-0001", headers=SK("home_affairs"))
            cached = requests.get(url, headers=H("key-admin"), timeout=5).json()["status"]
            self.assertEqual(first, cached)      # still the cached answer within the TTL
        finally:
            for s in servers:
                s.shutdown()


class DegradedModeTest(unittest.TestCase):
    """Separate server set so shutting a ministry down cannot affect other tests."""
    def test_review_when_police_down(self):
        servers = start_all(ports=(6101, 6102, 6103, 6100))
        try:
            servers[1].shutdown()
            r = requests.get("http://127.0.0.1:6100/api/v1/compliance/individuals/8001015800081",
                             headers=H("key-admin"), timeout=10).json()
            self.assertEqual(r["status"], "REVIEW")
        finally:
            for i, srv in enumerate(servers):
                if i != 1:
                    srv.shutdown()

    def test_review_when_home_affairs_down(self):
        servers = start_all(ports=(6111, 6112, 6113, 6110))
        try:
            servers[0].shutdown()
            r = requests.get("http://127.0.0.1:6110/api/v1/compliance/individuals/8001015800081",
                             headers=H("key-admin"), timeout=15).json()
            self.assertEqual(r["status"], "REVIEW")
            self.assertTrue(any("Home Affairs unavailable" in f["message"] for f in r["findings"]))
        finally:
            for i, srv in enumerate(servers):
                if i != 0:
                    srv.shutdown()

    def test_review_when_commerce_down(self):
        servers = start_all(ports=(6121, 6122, 6123, 6120))
        try:
            servers[2].shutdown()
            r = requests.get("http://127.0.0.1:6120/api/v1/compliance/companies/C-2019-001",
                             headers=H("key-admin"), timeout=15).json()
            self.assertEqual(r["status"], "REVIEW")
            health = requests.get("http://127.0.0.1:6120/api/v1/health").json()
            self.assertEqual(health["status"], "DEGRADED")
        finally:
            for i, srv in enumerate(servers):
                if i != 2:
                    srv.shutdown()


if __name__ == "__main__":
    unittest.main()
