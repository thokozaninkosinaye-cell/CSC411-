"""Unit tests for the pure-function rules engine (no servers needed)."""
import unittest
from datetime import date, timedelta

from gateway import rules

IMM_OK = {"status": "VALID", "passport_valid": True, "work_authorised": True, "citizen": False,
          "permit": {"type": "WORK"}, "full_name": "A B", "authorised_employer": "C-1"}
CITIZEN = {"status": "NOT_REQUIRED", "passport_valid": True, "work_authorised": True, "citizen": True,
           "permit": None, "full_name": "C D", "authorised_employer": None}
POL_CLEAR = {"status": "CLEAR", "cases": []}
STANDING = {"registration_no": "C-1", "licence": {"status": "VALID"}, "tax_status": "CLEAR",
            "open_violations": [], "undeclared_workers_found": 0, "directors": []}


class IndividualRules(unittest.TestCase):
    def test_all_clear(self):
        self.assertEqual(rules.assess_individual(CITIZEN, POL_CLEAR)["status"], "COMPLIANT")

    def test_r1_no_permit(self):
        r = rules.assess_individual({**IMM_OK, "status": "NONE", "work_authorised": False}, POL_CLEAR)
        self.assertEqual(r["status"], "NON_COMPLIANT")

    def test_r1_expired_permit(self):
        r = rules.assess_individual({**IMM_OK, "status": "EXPIRED", "work_authorised": False}, POL_CLEAR)
        self.assertEqual(r["status"], "NON_COMPLIANT")

    def test_r2_expired_passport(self):
        self.assertEqual(rules.assess_individual({**IMM_OK, "passport_valid": False}, POL_CLEAR)["status"],
                         "NON_COMPLIANT")

    def test_r3_visitor_permit_is_review(self):
        r = rules.assess_individual({**IMM_OK, "work_authorised": False, "permit": {"type": "VISITOR"}}, POL_CLEAR)
        self.assertEqual(r["status"], "REVIEW")

    def test_r4_adverse_police(self):
        self.assertEqual(rules.assess_individual(CITIZEN, {"status": "ADVERSE", "cases": []})["status"],
                         "NON_COMPLIANT")

    def test_r5_pending_case(self):
        self.assertEqual(rules.assess_individual(CITIZEN, {"status": "PENDING_CASE", "cases": []})["status"],
                         "REVIEW")

    def test_r11_sources_down_never_compliant(self):
        self.assertEqual(rules.assess_individual(None, POL_CLEAR)["status"], "REVIEW")
        self.assertEqual(rules.assess_individual(CITIZEN, None)["status"], "REVIEW")

    def test_worst_status_wins(self):
        r = rules.assess_individual({**IMM_OK, "status": "EXPIRED", "work_authorised": False},
                                    {"status": "PENDING_CASE", "cases": []})
        self.assertEqual(r["status"], "NON_COMPLIANT")
        self.assertEqual(len(r["findings"]), 2)


class CompanyRules(unittest.TestCase):
    def test_clean_company(self):
        self.assertEqual(rules.assess_company(STANDING, [], [])["status"], "COMPLIANT")

    def test_r6_expired_licence(self):
        s = {**STANDING, "licence": {"status": "EXPIRED"}}
        self.assertEqual(rules.assess_company(s, [], [])["status"], "NON_COMPLIANT")

    def test_r7_tax(self):
        self.assertEqual(rules.assess_company({**STANDING, "tax_status": "DEFAULTER"}, [], [])["status"],
                         "NON_COMPLIANT")
        self.assertEqual(rules.assess_company({**STANDING, "tax_status": "PENDING"}, [], [])["status"], "REVIEW")

    def test_r8_violation_and_undeclared(self):
        s = {**STANDING, "open_violations": [{"ref": "X", "description": "d"}], "undeclared_workers_found": 2}
        self.assertEqual(len(rules.assess_company(s, [], [])["findings"]), 2)

    def test_r9_employee_wrong_employer(self):
        emp = ({"id_number": "E1"}, {**IMM_OK, "authorised_employer": "C-OTHER"})
        self.assertEqual(rules.assess_company(STANDING, [], [emp])["status"], "NON_COMPLIANT")

    def test_r9_citizen_employee_ok(self):
        self.assertEqual(rules.assess_company(STANDING, [], [({"id_number": "E1"}, CITIZEN)])["status"],
                         "COMPLIANT")

    def test_r10_director_inherits(self):
        d = [("D1", {"status": "NON_COMPLIANT", "findings": [{"level": "NON_COMPLIANT", "message": "x"}]})]
        self.assertEqual(rules.assess_company(STANDING, d, [])["status"], "NON_COMPLIANT")

    def test_r11_commerce_down(self):
        self.assertEqual(rules.assess_company(None, [], [])["status"], "REVIEW")

    def test_employee_immigration_unavailable(self):
        self.assertEqual(rules.assess_company(STANDING, [], [({"id_number": "E1"}, None)])["status"], "REVIEW")


class EmploymentRules(unittest.TestCase):
    def test_lawful(self):
        ind = rules.assess_individual(IMM_OK, POL_CLEAR)
        r = rules.assess_employment(ind, STANDING, True, IMM_OK)
        self.assertTrue(r["employment_permitted"])

    def test_not_declared(self):
        ind = rules.assess_individual(IMM_OK, POL_CLEAR)
        self.assertFalse(rules.assess_employment(ind, STANDING, False, IMM_OK)["employment_permitted"])

    def test_source_unavailable_is_not_permitted(self):
        ind = rules.assess_individual(IMM_OK, POL_CLEAR)
        r = rules.assess_employment(ind, None, True, IMM_OK)
        self.assertFalse(r["employment_permitted"])
        self.assertEqual(r["status"], "REVIEW")


def _in(days):
    return (date.today() + timedelta(days=days)).isoformat()


class ExpiringSoonAndMissingFields(unittest.TestCase):
    """R12 (expiring soon -> REVIEW, advisory) and R13 / safe handling of missing fields."""

    def imm(self, **kw):
        return {**IMM_OK, "permit": {"type": "WORK", "expiry": _in(10)}, "passport_expiry": _in(900), **kw}

    def test_permit_expiring_soon_is_review(self):
        r = rules.assess_individual(self.imm(), POL_CLEAR)
        self.assertEqual(r["status"], "REVIEW")
        self.assertIn("expires in 10 day", r["findings"][0]["message"])
        self.assertTrue(r["findings"][0]["advisory"])

    def test_permit_far_from_expiry_is_compliant(self):
        r = rules.assess_individual(self.imm(permit={"type": "WORK", "expiry": _in(200)}), POL_CLEAR)
        self.assertEqual(r["status"], "COMPLIANT")

    def test_boundary_30_days_warns_31_does_not(self):
        self.assertEqual(rules.assess_individual(self.imm(permit={"type": "WORK", "expiry": _in(30)}),
                                                 POL_CLEAR)["status"], "REVIEW")
        self.assertEqual(rules.assess_individual(self.imm(permit={"type": "WORK", "expiry": _in(31)}),
                                                 POL_CLEAR)["status"], "COMPLIANT")

    def test_passport_expiring_soon_is_review(self):
        r = rules.assess_individual(self.imm(permit={"type": "WORK", "expiry": _in(200)},
                                             passport_expiry=_in(5)), POL_CLEAR)
        self.assertEqual(r["status"], "REVIEW")

    def test_citizen_never_gets_permit_warning(self):
        self.assertEqual(rules.assess_individual({**CITIZEN, "passport_expiry": _in(3)}, POL_CLEAR)["status"],
                         "COMPLIANT")

    def test_explicit_today_makes_rule_deterministic(self):
        imm = self.imm(permit={"type": "WORK", "expiry": "2030-01-20"}, passport_expiry="2040-01-01")
        self.assertEqual(rules.assess_individual(imm, POL_CLEAR, today=date(2030, 1, 1))["status"], "REVIEW")
        self.assertEqual(rules.assess_individual(imm, POL_CLEAR, today=date(2029, 6, 1))["status"], "COMPLIANT")

    def test_expiring_permit_does_not_block_employment(self):
        imm = self.imm()
        ind = rules.assess_individual(imm, POL_CLEAR)
        r = rules.assess_employment(ind, STANDING, True, imm)
        self.assertEqual(r["status"], "REVIEW")
        self.assertTrue(r["employment_permitted"])          # still lawful today, just flagged

    def test_expiring_permit_flagged_in_company_check(self):
        r = rules.assess_company(STANDING, [], [({"id_number": "E1"}, self.imm())])
        self.assertEqual(r["status"], "REVIEW")

    def test_missing_employer_on_work_permit_is_review_not_crash(self):
        imm = {**IMM_OK, "authorised_employer": None}
        r = rules.assess_company(STANDING, [], [({"id_number": "E1"}, imm)])
        self.assertEqual(r["status"], "REVIEW")
        self.assertIn("does not name an employer", r["findings"][0]["message"])

    def test_missing_employer_key_entirely(self):
        imm = {k: v for k, v in IMM_OK.items() if k != "authorised_employer"}
        r = rules.assess_company(STANDING, [], [({"id_number": "E1"}, imm)])
        self.assertEqual(r["status"], "REVIEW")

    def test_missing_employer_in_employment_check_is_not_permitted(self):
        imm = {**IMM_OK, "authorised_employer": None}
        ind = rules.assess_individual(imm, POL_CLEAR)
        r = rules.assess_employment(ind, STANDING, True, imm)
        self.assertFalse(r["employment_permitted"])
        self.assertEqual(r["status"], "REVIEW")

    def test_missing_permit_object_does_not_crash(self):
        imm = {**IMM_OK, "work_authorised": False, "permit": None}
        r = rules.assess_individual(imm, POL_CLEAR)
        self.assertEqual(r["status"], "REVIEW")

    def test_missing_optional_fields_do_not_crash(self):
        sparse = {"status": "VALID", "work_authorised": True}
        self.assertEqual(rules.assess_individual(sparse, {"status": "CLEAR"})["status"], "COMPLIANT")
        s = {"registration_no": "C-1", "licence": {"status": "VALID"}}
        self.assertEqual(rules.assess_company(s, [], [])["status"], "COMPLIANT")

    def test_wrong_employer_is_still_non_compliant(self):
        imm = {**IMM_OK, "authorised_employer": "C-OTHER"}
        ind = rules.assess_individual(imm, POL_CLEAR)
        self.assertEqual(rules.assess_employment(ind, STANDING, True, imm)["status"], "NON_COMPLIANT")


class DateHelpers(unittest.TestCase):
    def test_days_until_handles_bad_input(self):
        self.assertIsNone(rules.days_until(None))
        self.assertIsNone(rules.days_until(""))
        self.assertIsNone(rules.days_until("not-a-date"))
        self.assertIsNone(rules.days_until(12345))
        self.assertEqual(rules.days_until("2030-01-11", today=date(2030, 1, 1)), 10)

    def test_expiry_warnings_for_missing_person(self):
        self.assertEqual(rules.expiry_warnings(None), [])

    def test_malformed_permit_date_does_not_crash_or_warn(self):
        imm = {**IMM_OK, "permit": {"type": "WORK", "expiry": "garbage"}}
        self.assertEqual(rules.assess_individual(imm, POL_CLEAR)["status"], "COMPLIANT")


class WorstHelper(unittest.TestCase):
    def test_worst(self):
        self.assertEqual(rules.worst("COMPLIANT", "REVIEW"), "REVIEW")
        self.assertEqual(rules.worst("REVIEW", "NON_COMPLIANT", "COMPLIANT"), "NON_COMPLIANT")
        self.assertEqual(rules.worst(), "COMPLIANT")


if __name__ == "__main__":
    unittest.main()
