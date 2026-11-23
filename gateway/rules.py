"""Compliance rules engine. Pure functions: easy to unit test and to change when
the law changes. Statuses are ordered COMPLIANT < REVIEW < NON_COMPLIANT."""

RANK = {"COMPLIANT": 0, "REVIEW": 1, "NON_COMPLIANT": 2}


def worst(*statuses):
    return max(statuses, key=lambda s: RANK[s]) if statuses else "COMPLIANT"


def assess_individual(immigration, police):
    """immigration / police are dicts or None (None = source unavailable)."""
    findings, status = [], "COMPLIANT"

    def add(level, text):
        nonlocal status
        findings.append({"level": level, "message": text})
        status = worst(status, level)

    if immigration is None:
        add("REVIEW", "Home Affairs unavailable - immigration status could not be verified")
    else:
        s = immigration["status"]
        if s == "NONE":
            add("NON_COMPLIANT", "Foreign national without any valid permit on record")
        elif s == "EXPIRED":
            add("NON_COMPLIANT", "Immigration permit has expired")
        if not immigration["passport_valid"]:
            add("NON_COMPLIANT", "Passport has expired")
        if s == "VALID" and not immigration["work_authorised"]:
            add("REVIEW", f"Holds a {immigration['permit']['type']} permit - no work authorisation")
    if police is None:
        add("REVIEW", "Police service unavailable - clearance could not be verified")
    else:
        if police["status"] == "ADVERSE":
            add("NON_COMPLIANT", "Adverse police record (conviction or outstanding warrant)")
        elif police["status"] == "PENDING_CASE":
            add("REVIEW", "Pending criminal case - manual review required")
    if not findings:
        findings.append({"level": "COMPLIANT", "message": "All checks passed"})
    return {"status": status, "findings": findings}


def assess_company(standing, director_results, employee_results):
    """director_results: [(id, individual_assessment)], employee_results: [(emp, immigration)]"""
    findings, status = [], "COMPLIANT"

    def add(level, text):
        nonlocal status
        findings.append({"level": level, "message": text})
        status = worst(status, level)

    if standing is None:
        return {"status": "REVIEW", "findings": [
            {"level": "REVIEW", "message": "Commerce & Industry unavailable - company not verified"}]}

    lic = standing["licence"]["status"]
    if lic != "VALID":
        add("NON_COMPLIANT", f"Trading licence is {lic}")
    if standing["tax_status"] == "DEFAULTER":
        add("NON_COMPLIANT", "Tax defaulter")
    elif standing["tax_status"] == "PENDING":
        add("REVIEW", "Tax clearance pending")
    for v in standing["open_violations"]:
        add("NON_COMPLIANT", f"Open labour violation {v['ref']}: {v['description']}")
    if standing["undeclared_workers_found"]:
        add("NON_COMPLIANT", f"{standing['undeclared_workers_found']} undeclared worker(s) found by inspectors")

    for did, res in director_results:
        if res["status"] != "COMPLIANT":
            add(res["status"], f"Director {did}: " + "; ".join(f["message"] for f in res["findings"]))

    for emp, imm in employee_results:
        if imm is None:
            add("REVIEW", f"Employee {emp['id_number']}: immigration status unavailable")
        elif imm["citizen"]:
            continue
        elif not imm["work_authorised"]:
            add("NON_COMPLIANT", f"Foreign employee {imm['full_name']} ({emp['id_number']}) has no valid work permit")
        elif imm["authorised_employer"] != standing["registration_no"]:
            add("NON_COMPLIANT", f"Foreign employee {imm['full_name']} is permitted to work for "
                                 f"{imm['authorised_employer']}, not this company")
    if not findings:
        findings.append({"level": "COMPLIANT", "message": "All checks passed"})
    return {"status": status, "findings": findings}


def assess_employment(individual, company_standing, declared, immigration):
    findings, status = [], "COMPLIANT"

    def add(level, text):
        nonlocal status
        findings.append({"level": level, "message": text})
        status = worst(status, level)

    if not declared:
        add("NON_COMPLIANT", "Person is not on the company's declared employee register")
    if company_standing and company_standing["licence"]["status"] != "VALID":
        add("NON_COMPLIANT", f"Employer licence is {company_standing['licence']['status']}")
    if immigration and not immigration["citizen"]:
        if not immigration["work_authorised"]:
            add("NON_COMPLIANT", "No valid work permit")
        elif company_standing and immigration["authorised_employer"] != company_standing["registration_no"]:
            add("NON_COMPLIANT", "Work permit is tied to a different employer")
    if individual["status"] != "COMPLIANT":
        add(individual["status"], "Individual compliance: " +
            "; ".join(f["message"] for f in individual["findings"]))
    if company_standing is None or immigration is None:
        add("REVIEW", "A source system was unavailable - result incomplete")
    if not findings:
        findings.append({"level": "COMPLIANT", "message": "Employment is lawful"})
    return {"status": status, "employment_permitted": status == "COMPLIANT", "findings": findings}
