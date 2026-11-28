"""Compliance rules engine. Pure functions: easy to unit test and to change when
the law changes. Statuses are ordered COMPLIANT < REVIEW < NON_COMPLIANT.

Rules
  R1  no / expired permit                      -> NON_COMPLIANT
  R2  expired passport                         -> NON_COMPLIANT
  R3  permit without work authorisation        -> REVIEW
  R4  adverse police record                    -> NON_COMPLIANT
  R5  pending criminal case                    -> REVIEW
  R6-R8  company licence / tax / violations    -> NON_COMPLIANT (tax pending -> REVIEW)
  R9  foreign employee permit vs employer      -> NON_COMPLIANT
  R10 director findings inherited by company
  R11 any source unavailable                   -> REVIEW (never "compliant" on missing data)
  R12 permit or passport expiring soon         -> REVIEW (advisory: does not block lawful employment)
  R13 work permit that names no employer       -> REVIEW (cannot be matched to this employer)
"""
from datetime import date

RANK = {"COMPLIANT": 0, "REVIEW": 1, "NON_COMPLIANT": 2}
EXPIRY_WARNING_DAYS = 30


def worst(*statuses):
    return max(statuses, key=lambda s: RANK[s]) if statuses else "COMPLIANT"


def days_until(iso_date, today=None):
    """Whole days from today to an ISO date; None if the date is missing or malformed."""
    if not iso_date:
        return None
    try:
        return (date.fromisoformat(iso_date) - (today or date.today())).days
    except (TypeError, ValueError):
        return None


def expiry_warnings(imm, today=None, window=EXPIRY_WARNING_DAYS):
    """R12: messages for a still-valid permit or passport that expires within `window` days."""
    out = []
    if not imm or imm.get("citizen"):
        return out
    permit = imm.get("permit") or {}
    left = days_until(permit.get("expiry"), today)
    if imm.get("status") == "VALID" and left is not None and 0 <= left <= window:
        out.append(f"{permit.get('type', 'Permit')} permit expires in {left} day(s) - renewal needed")
    p_left = days_until(imm.get("passport_expiry"), today)
    if imm.get("passport_valid", True) and p_left is not None and 0 <= p_left <= window:
        out.append(f"Passport expires in {p_left} day(s)")
    return out


def _collector():
    state = {"status": "COMPLIANT", "findings": []}

    def add(level, text, advisory=False):
        f = {"level": level, "message": text}
        if advisory:
            f["advisory"] = True
        state["findings"].append(f)
        state["status"] = worst(state["status"], level)
    return state, add


def assess_individual(immigration, police, today=None):
    """immigration / police are dicts or None (None = source unavailable)."""
    state, add = _collector()

    if immigration is None:
        add("REVIEW", "Home Affairs unavailable - immigration status could not be verified")
    else:
        s = immigration.get("status")
        if s == "NONE":
            add("NON_COMPLIANT", "Foreign national without any valid permit on record")
        elif s == "EXPIRED":
            add("NON_COMPLIANT", "Immigration permit has expired")
        if not immigration.get("passport_valid", True):
            add("NON_COMPLIANT", "Passport has expired")
        if s == "VALID" and not immigration.get("work_authorised"):
            ptype = (immigration.get("permit") or {}).get("type", "UNKNOWN")
            add("REVIEW", f"Holds a {ptype} permit - no work authorisation")
        for msg in expiry_warnings(immigration, today):
            add("REVIEW", msg, advisory=True)
    if police is None:
        add("REVIEW", "Police service unavailable - clearance could not be verified")
    else:
        if police.get("status") == "ADVERSE":
            add("NON_COMPLIANT", "Adverse police record (conviction or outstanding warrant)")
        elif police.get("status") == "PENDING_CASE":
            add("REVIEW", "Pending criminal case - manual review required")
    if not state["findings"]:
        state["findings"].append({"level": "COMPLIANT", "message": "All checks passed"})
    return state


def _employer_finding(imm, reg, name):
    """R9 / R13: compare the employer named on a foreign worker's permit with this company.
    Returns (level, message) or None when the permit matches. Tolerates a missing employer field."""
    employer = imm.get("authorised_employer")
    if employer is None:
        return ("REVIEW", f"Work permit of {name} does not name an employer - verify manually")
    if employer != reg:
        return ("NON_COMPLIANT", f"{name} is permitted to work for {employer}, not this company")
    return None


def assess_company(standing, director_results, employee_results, today=None):
    """director_results: [(id, individual_assessment)], employee_results: [(emp, immigration)]"""
    state, add = _collector()

    if standing is None:
        return {"status": "REVIEW", "findings": [
            {"level": "REVIEW", "message": "Commerce & Industry unavailable - company not verified"}]}

    lic = standing["licence"]["status"]
    if lic != "VALID":
        add("NON_COMPLIANT", f"Trading licence is {lic}")
    if standing.get("tax_status") == "DEFAULTER":
        add("NON_COMPLIANT", "Tax defaulter")
    elif standing.get("tax_status") == "PENDING":
        add("REVIEW", "Tax clearance pending")
    for v in standing.get("open_violations", []):
        add("NON_COMPLIANT", f"Open labour violation {v['ref']}: {v['description']}")
    if standing.get("undeclared_workers_found"):
        add("NON_COMPLIANT", f"{standing['undeclared_workers_found']} undeclared worker(s) found by inspectors")

    for did, res in director_results:
        if res["status"] != "COMPLIANT":
            add(res["status"], f"Director {did}: " + "; ".join(f["message"] for f in res["findings"]))

    for emp, imm in employee_results:
        eid = emp.get("id_number", "?")
        if imm is None:
            add("REVIEW", f"Employee {eid}: immigration status unavailable")
        elif imm.get("citizen"):
            continue
        else:
            name = imm.get("full_name", eid)
            if not imm.get("work_authorised"):
                add("NON_COMPLIANT", f"Foreign employee {name} ({eid}) has no valid work permit")
            else:
                found = _employer_finding(imm, standing["registration_no"], f"Foreign employee {name}")
                if found:
                    add(*found)
                for msg in expiry_warnings(imm, today):
                    add("REVIEW", f"Employee {name}: {msg}", advisory=True)
    if not state["findings"]:
        state["findings"].append({"level": "COMPLIANT", "message": "All checks passed"})
    return state


def assess_employment(individual, company_standing, declared, immigration, today=None):
    state, add = _collector()
    blocking = False          # True once anything other than an advisory warning is found

    def add_b(level, text):
        nonlocal blocking
        blocking = True
        add(level, text)

    if not declared:
        add_b("NON_COMPLIANT", "Person is not on the company's declared employee register")
    if company_standing and company_standing["licence"]["status"] != "VALID":
        add_b("NON_COMPLIANT", f"Employer licence is {company_standing['licence']['status']}")
    if immigration and not immigration.get("citizen"):
        if not immigration.get("work_authorised"):
            add_b("NON_COMPLIANT", "No valid work permit")
        elif company_standing:
            found = _employer_finding(immigration, company_standing["registration_no"], "Worker")
            if found:
                add_b(*found)
        for msg in expiry_warnings(immigration, today):
            add("REVIEW", msg, advisory=True)
    relevant = [f for f in individual["findings"] if f["level"] != "COMPLIANT"]
    non_advisory = [f for f in relevant if not f.get("advisory")]
    if non_advisory:
        add_b(individual["status"], "Individual compliance: " + "; ".join(f["message"] for f in non_advisory))
    if company_standing is None or immigration is None:
        add_b("REVIEW", "A source system was unavailable - result incomplete")
    if not state["findings"]:
        state["findings"].append({"level": "COMPLIANT", "message": "Employment is lawful"})
    return {"status": state["status"], "employment_permitted": not blocking, "findings": state["findings"]}
