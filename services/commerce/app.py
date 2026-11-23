"""Ministry of Commerce, Industry & Trade service - company registry, trading
licences and labour-law (inspection) standing."""
from flask import Flask, jsonify, request

from common.security import (api_error, day, is_future,
                             register_error_handlers, require_service_key)

COMPANIES = {
    "C-2019-001": {"name": "Swazi Tech (Pty) Ltd", "sector": "ICT", "directors": ["8001015800081"],
                   "licence": {"number": "TL-1001", "expiry": day(300), "suspended": False},
                   "tax_status": "CLEAR", "undeclared_workers_found": 0, "open_violations": [],
                   "employees": [{"id_number": "8001015800081", "role": "Managing Director"},
                                 {"id_number": "EG7788991", "role": "Software Engineer"},
                                 {"id_number": "CN5566772", "role": "Network Engineer"}]},
    "C-2020-014": {"name": "Kingdom Traders", "sector": "Retail", "directors": ["8505125800082"],
                   "licence": {"number": "TL-1014", "expiry": day(-45), "suspended": False},
                   "tax_status": "CLEAR", "undeclared_workers_found": 0, "open_violations": [],
                   "employees": [{"id_number": "PT9900114", "role": "Store Manager"}]},
    "C-2021-077": {"name": "Mbabane Logistics", "sector": "Transport", "directors": ["8001015800081"],
                   "licence": {"number": "TL-1077", "expiry": day(120), "suspended": False},
                   "tax_status": "PENDING", "undeclared_workers_found": 3,
                   "open_violations": [{"ref": "LI-2026-031", "description": "Employment of undeclared workers",
                                        "opened": day(-14)}],
                   "employees": []},
    "C-2018-005": {"name": "Lubombo Farms", "sector": "Agriculture", "directors": ["8505125800082"],
                   "licence": {"number": "TL-0905", "expiry": day(200), "suspended": False},
                   "tax_status": "CLEAR", "undeclared_workers_found": 0, "open_violations": [],
                   "employees": [{"id_number": "ZM3344553", "role": "Farm Hand"}]},
}


def _standing(reg):
    c = COMPANIES.get(reg)
    if c is None:
        return None
    if c["licence"]["suspended"]:
        licence_status = "SUSPENDED"
    elif is_future(c["licence"]["expiry"]):
        licence_status = "VALID"
    else:
        licence_status = "EXPIRED"
    return {"registration_no": reg, "name": c["name"], "sector": c["sector"], "directors": c["directors"],
            "licence": {**c["licence"], "status": licence_status}, "tax_status": c["tax_status"],
            "undeclared_workers_found": c["undeclared_workers_found"],
            "open_violations": c["open_violations"], "employee_count": len(c["employees"])}


def create_app():
    app = Flask(__name__)
    register_error_handlers(app)

    @app.get("/health")
    def health():
        return jsonify({"service": "commerce-industry", "status": "UP"})

    @app.get("/api/v1/companies/<reg>/standing")
    @require_service_key
    def standing(reg):
        result = _standing(reg)
        if result is None:
            return api_error(404, "COMPANY_NOT_FOUND", f"No company registered as {reg}")
        return jsonify(result)

    @app.get("/api/v1/companies/<reg>/employees")
    @require_service_key
    def employees(reg):
        if reg not in COMPANIES:
            return api_error(404, "COMPANY_NOT_FOUND", f"No company registered as {reg}")
        return jsonify(COMPANIES[reg]["employees"])

    @app.get("/api/v1/employees/<id_number>/employers")
    @require_service_key
    def employers(id_number):
        found = [{"registration_no": r, "name": c["name"], "role": e["role"]}
                 for r, c in COMPANIES.items() for e in c["employees"] if e["id_number"] == id_number]
        return jsonify(found)

    @app.post("/api/v1/companies/<reg>/violations")
    @require_service_key
    def add_violation(reg):
        if reg not in COMPANIES:
            return api_error(404, "COMPANY_NOT_FOUND", f"No company registered as {reg}")
        body = request.get_json(silent=True) or {}
        if "ref" not in body or "description" not in body:
            return api_error(400, "VALIDATION_ERROR", "ref and description are required")
        COMPANIES[reg]["open_violations"].append({"ref": body["ref"], "description": body["description"],
                                                  "opened": day(0)})
        return jsonify(_standing(reg)), 201

    return app


if __name__ == "__main__":
    import os
    create_app().run(port=int(os.getenv("PORT", 5003)))
