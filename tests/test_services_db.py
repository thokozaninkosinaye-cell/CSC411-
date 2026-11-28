"""Ministry services backed by their own SQLite databases: persistence, isolation, constraints."""
import os
import tempfile
import unittest

from common.security import service_key
from services.commerce.app import create_app as commerce_app
from services.home_affairs.app import create_app as ha_app
from services.police.app import create_app as police_app


def hdr(name):
    return {"X-Service-Key": service_key(name)}


class Persistence(unittest.TestCase):
    def test_each_ministry_gets_its_own_database_file(self):
        with tempfile.TemporaryDirectory() as d:
            for factory, name in ((ha_app, "home_affairs.db"), (police_app, "police.db"), (commerce_app, "commerce.db")):
                factory(os.path.join(d, name))
            self.assertEqual(sorted(f for f in os.listdir(d) if f.endswith(".db")),
                             ["commerce.db", "home_affairs.db", "police.db"])

    def test_data_survives_a_restart_and_seed_is_not_repeated(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "ha.db")
            c = ha_app(path).test_client()
            r = c.post("/api/v1/permits", headers=hdr("home_affairs"), json={
                "number": "WP-KEEP", "holder": "PT9900114", "type": "WORK", "employer_reg": "C-2020-014",
                "expiry": "2099-12-31"})
            self.assertEqual(r.status_code, 201)
            c2 = ha_app(path).test_client()                        # "restart": new app, same file
            permits = c2.get("/api/v1/persons/PT9900114/permits", headers=hdr("home_affairs")).get_json()
            self.assertEqual({p["number"] for p in permits}, {"WP-0004", "WP-KEEP"})
            people = ha_app(path).config["DB"].query("SELECT COUNT(*) AS n FROM persons")[0]["n"]
            self.assertEqual(people, 6)                            # reseeding would have failed / duplicated

    def test_in_memory_instances_are_isolated(self):
        a, b = ha_app(":memory:").test_client(), ha_app(":memory:").test_client()
        a.delete("/api/v1/permits/WP-0001", headers=hdr("home_affairs"))
        status_a = a.get("/api/v1/persons/EG7788991/immigration-status", headers=hdr("home_affairs")).get_json()
        status_b = b.get("/api/v1/persons/EG7788991/immigration-status", headers=hdr("home_affairs")).get_json()
        self.assertEqual(status_a["status"], "NONE")
        self.assertEqual(status_b["status"], "VALID")               # untouched by the other instance

    def test_police_case_can_be_closed(self):
        c = police_app().test_client()
        h = hdr("police")
        c.post("/api/v1/cases", headers=h, json={"id_number": "PT9900114", "case_no": "CR-T-1",
                                                 "offence": "Theft", "state": "PENDING"})
        self.assertEqual(c.get("/api/v1/clearance/PT9900114", headers=h).get_json()["status"], "PENDING_CASE")
        r = c.post("/api/v1/cases", headers=h, json={"id_number": "PT9900114", "case_no": "CR-T-1",
                                                     "offence": "Theft", "state": "CLOSED"})
        self.assertEqual(r.status_code, 200)                        # update, not create
        self.assertEqual(r.get_json()["status"], "CLEAR")
        self.assertEqual(len(r.get_json()["cases"]), 1)

    def test_police_case_number_cannot_move_to_another_person(self):
        c = police_app().test_client()
        r = c.post("/api/v1/cases", headers=hdr("police"), json={
            "id_number": "EG7788991", "case_no": "CR-2026-0412", "offence": "x", "state": "PENDING"})
        self.assertEqual(r.status_code, 409)

    def test_police_unknown_person_has_no_file(self):
        c = police_app().test_client()
        self.assertEqual(c.get("/api/v1/clearance/NOBODY1", headers=hdr("police")).status_code, 404)

    def test_new_person_gets_a_file_when_first_case_registered(self):
        c = police_app().test_client()
        r = c.post("/api/v1/cases", headers=hdr("police"), json={
            "id_number": "NEW-PERSON-1", "case_no": "CR-N-1", "offence": "x", "state": "CONVICTED"})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.get_json()["status"], "ADVERSE")

    def test_duplicate_violation_ref_is_a_conflict(self):
        c = commerce_app().test_client()
        h = hdr("commerce")
        ok = c.post("/api/v1/companies/C-2018-005/violations", headers=h, json={"ref": "LI-D-1", "description": "d"})
        dup = c.post("/api/v1/companies/C-2018-005/violations", headers=h, json={"ref": "LI-D-1", "description": "d"})
        self.assertEqual((ok.status_code, dup.status_code), (201, 409))

    def test_bad_expiry_date_rejected(self):
        c = ha_app().test_client()
        r = c.post("/api/v1/permits", headers=hdr("home_affairs"), json={
            "number": "WP-BAD", "holder": "PT9900114", "type": "WORK", "expiry": "not-a-date"})
        self.assertEqual(r.status_code, 400)


class SqlInjectionSafety(unittest.TestCase):
    """All statements are parameterised: hostile identifiers are just unknown identifiers."""
    PAYLOADS = ["' OR '1'='1", "x'; DROP TABLE persons;--", "1 UNION SELECT * FROM permits"]

    def test_hostile_identifiers_do_not_break_or_leak(self):
        ha, pol, com = ha_app().test_client(), police_app().test_client(), commerce_app().test_client()
        for p in self.PAYLOADS:
            self.assertEqual(ha.get(f"/api/v1/persons/{p}/immigration-status", headers=hdr("home_affairs")).status_code, 404)
            self.assertEqual(pol.get(f"/api/v1/clearance/{p}", headers=hdr("police")).status_code, 404)
            self.assertEqual(com.get(f"/api/v1/companies/{p}/standing", headers=hdr("commerce")).status_code, 404)
            self.assertEqual(com.get(f"/api/v1/employees/{p}/employers", headers=hdr("commerce")).get_json(), [])
        # tables still intact
        self.assertEqual(ha.get("/api/v1/persons/EG7788991/immigration-status", headers=hdr("home_affairs")).status_code, 200)


class ServiceAuth(unittest.TestCase):
    def test_a_ministry_key_does_not_open_another_ministry(self):
        env = {"HOME_AFFAIRS_SERVICE_KEY": "ha-secret-key", "POLICE_SERVICE_KEY": "police-secret-key"}
        from unittest import mock
        with mock.patch.dict(os.environ, env):
            ha, pol = ha_app().test_client(), police_app().test_client()
            self.assertEqual(ha.get("/api/v1/persons/EG7788991/immigration-status",
                                    headers={"X-Service-Key": "ha-secret-key"}).status_code, 200)
            self.assertEqual(pol.get("/api/v1/clearance/EG7788991",
                                     headers={"X-Service-Key": "ha-secret-key"}).status_code, 401)
            self.assertEqual(pol.get("/api/v1/clearance/EG7788991",
                                     headers={"X-Service-Key": "police-secret-key"}).status_code, 200)

    def test_health_is_open_and_other_routes_need_a_key(self):
        c = police_app().test_client()
        self.assertEqual(c.get("/health").status_code, 200)
        self.assertEqual(c.get("/api/v1/clearance/EG7788991").status_code, 401)
        self.assertEqual(c.get("/api/v1/clearance/EG7788991", headers={"X-Service-Key": ""}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
