import unittest

import requests

from common.security import SERVICE_KEY
from run_all import start_all

GW = "http://127.0.0.1:6000"
H = lambda k: {"X-API-Key": k}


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

    def test_permit_revocation_flows_through(self):
        hdr = {"X-Service-Key": SERVICE_KEY}
        requests.delete("http://127.0.0.1:6001/api/v1/permits/WP-0001", headers=hdr)
        r = self.get("/api/v1/compliance/individuals/EG7788991").json()
        self.assertEqual(r["status"], "NON_COMPLIANT")
        requests.post("http://127.0.0.1:6001/api/v1/permits", headers=hdr, json={
            "number": "WP-0001B", "holder": "EG7788991", "type": "WORK", "employer_reg": "C-2019-001",
            "expiry": "2099-01-01"})
        self.assertEqual(self.get("/api/v1/compliance/individuals/EG7788991").json()["status"], "COMPLIANT")

    def test_audit_trail_admin_only(self):
        self.get("/api/v1/compliance/individuals/8001015800081")
        self.assertEqual(self.get("/api/v1/audit", "key-labour").status_code, 403)
        self.assertGreater(len(self.get("/api/v1/audit").json()), 0)

    def test_health(self):
        self.assertEqual(self.get("/api/v1/health").json()["status"], "UP")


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


if __name__ == "__main__":
    unittest.main()
