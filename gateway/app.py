"""Integration gateway: single REST entry point that orchestrates Home Affairs,
Police and Commerce & Industry, applies the rules engine and writes the audit log."""
import os
from concurrent.futures import ThreadPoolExecutor

from flask import Flask, jsonify, request, send_from_directory

from common.security import SERVICE_KEY, api_error, register_error_handlers
from gateway import rules
from gateway.audit import AuditLog
from gateway.clients import ServiceClient

# API keys -> officer identity and role (RBAC). Demo only; use OAuth2/JWT in production.
USERS = {
    "key-immigration": {"officer": "Immigration Officer", "role": "immigration"},
    "key-police": {"officer": "Police Officer", "role": "police"},
    "key-labour": {"officer": "Labour Inspector", "role": "labour"},
    "key-admin": {"officer": "System Administrator", "role": "admin"},
}
PERMISSIONS = {
    "individual": {"immigration", "police", "labour", "admin"},
    "company": {"labour", "admin", "immigration"},
    "employment": {"labour", "immigration", "admin"},
    "audit": {"admin"},
}
POLICE_DETAIL_ROLES = {"police", "admin"}   # data minimisation: case details only for police/admin


def create_app(config=None):
    cfg = {"HA_URL": os.getenv("HA_URL", "http://127.0.0.1:5001"),
           "POLICE_URL": os.getenv("POLICE_URL", "http://127.0.0.1:5002"),
           "COMMERCE_URL": os.getenv("COMMERCE_URL", "http://127.0.0.1:5003"),
           "AUDIT_DB": os.getenv("AUDIT_DB", ":memory:")}
    cfg.update(config or {})
    app = Flask(__name__, static_folder="static")
    register_error_handlers(app)
    ha = ServiceClient("home-affairs", cfg["HA_URL"], SERVICE_KEY)
    police = ServiceClient("police", cfg["POLICE_URL"], SERVICE_KEY)
    commerce = ServiceClient("commerce-industry", cfg["COMMERCE_URL"], SERVICE_KEY)
    audit = AuditLog(cfg["AUDIT_DB"])
    pool = ThreadPoolExecutor(max_workers=8)

    def authorise(permission):
        user = USERS.get(request.headers.get("X-API-Key", ""))
        if user is None:
            return None, api_error(401, "UNAUTHORISED", "Missing or invalid X-API-Key")
        if user["role"] not in PERMISSIONS[permission]:
            return None, api_error(403, "FORBIDDEN", f"Role '{user['role']}' may not perform this check")
        return user, None

    def usable(code_body):
        code, body = code_body
        return body if code == 200 else None

    def individual_report(id_number):
        f_imm = pool.submit(ha.get, f"/api/v1/persons/{id_number}/immigration-status")
        f_pol = pool.submit(police.get, f"/api/v1/clearance/{id_number}")
        (ic, ib), (pc, pb) = f_imm.result(), f_pol.result()
        if ic == 404:
            return None
        imm = ib if ic == 200 else None
        # a person with no police file is simply unknown to the police -> clear
        pol = pb if pc == 200 else ({"id_number": id_number, "status": "CLEAR", "cases": []} if pc == 404 else None)
        return {"immigration": imm, "police": pol, "assessment": rules.assess_individual(imm, pol)}

    def shape_individual(report, role):
        police_out = None
        if report["police"] is not None:
            police_out = {"status": report["police"]["status"]}
            if role in POLICE_DETAIL_ROLES:
                police_out["cases"] = report["police"]["cases"]
        return {"immigration": report["immigration"], "police": police_out, **report["assessment"]}

    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/api/v1/health")
    def health():
        states = {"gateway": True, "home_affairs": ha.health(), "police": police.health(),
                  "commerce": commerce.health()}
        return jsonify({"status": "UP" if all(states.values()) else "DEGRADED", "components": states})

    @app.get("/api/v1/compliance/individuals/<id_number>")
    def check_individual(id_number):
        user, err = authorise("individual")
        if err:
            return err
        report = individual_report(id_number)
        if report is None:
            audit.record(user["officer"], user["role"], "INDIVIDUAL_CHECK", id_number, "NOT_FOUND")
            return api_error(404, "PERSON_NOT_FOUND", f"{id_number} is not known to Home Affairs")
        out = {"id_number": id_number, **shape_individual(report, user["role"])}
        audit.record(user["officer"], user["role"], "INDIVIDUAL_CHECK", id_number, out["status"])
        return jsonify(out)

    @app.get("/api/v1/compliance/companies/<reg>")
    def check_company(reg):
        user, err = authorise("company")
        if err:
            return err
        sc, sb = commerce.get(f"/api/v1/companies/{reg}/standing")
        if sc == 404:
            audit.record(user["officer"], user["role"], "COMPANY_CHECK", reg, "NOT_FOUND")
            return api_error(404, "COMPANY_NOT_FOUND", f"{reg} is not registered")
        standing = sb if sc == 200 else None
        directors, employees = [], []
        if standing:
            ec, eb = commerce.get(f"/api/v1/companies/{reg}/employees")
            emp_list = eb if ec == 200 else []
            dir_futs = [(d, pool.submit(individual_report, d)) for d in standing["directors"]]
            emp_futs = [(e, pool.submit(ha.get, f"/api/v1/persons/{e['id_number']}/immigration-status"))
                        for e in emp_list]
            for d, fut in dir_futs:
                rep = fut.result()
                directors.append((d, rep["assessment"] if rep else
                                  {"status": "REVIEW", "findings": [{"level": "REVIEW", "message": "Not found"}]}))
            for e, fut in emp_futs:
                employees.append((e, usable(fut.result())))
        assessment = rules.assess_company(standing, directors, employees)
        out = {"registration_no": reg, "company": standing, **assessment,
               "employees_checked": len(employees)}
        audit.record(user["officer"], user["role"], "COMPANY_CHECK", reg, out["status"])
        return jsonify(out)

    @app.post("/api/v1/compliance/employment-checks")
    def check_employment():
        user, err = authorise("employment")
        if err:
            return err
        body = request.get_json(silent=True) or {}
        pid, reg = body.get("id_number"), body.get("company_reg")
        if not pid or not reg:
            return api_error(400, "VALIDATION_ERROR", "id_number and company_reg are required")
        report = individual_report(pid)
        if report is None:
            return api_error(404, "PERSON_NOT_FOUND", f"{pid} is not known to Home Affairs")
        sc, sb = commerce.get(f"/api/v1/companies/{reg}/standing")
        if sc == 404:
            return api_error(404, "COMPANY_NOT_FOUND", f"{reg} is not registered")
        standing = sb if sc == 200 else None
        ec, eb = commerce.get(f"/api/v1/companies/{reg}/employees")
        declared = ec == 200 and any(e["id_number"] == pid for e in eb)
        result = rules.assess_employment(report["assessment"], standing, declared, report["immigration"])
        out = {"id_number": pid, "company_reg": reg, "declared_employee": declared, **result}
        audit.record(user["officer"], user["role"], "EMPLOYMENT_CHECK", f"{pid}@{reg}", out["status"])
        return jsonify(out)

    @app.get("/api/v1/audit")
    def audit_trail():
        user, err = authorise("audit")
        if err:
            return err
        return jsonify(audit.latest())

    return app


if __name__ == "__main__":
    create_app().run(port=int(os.getenv("PORT", 5000)))
