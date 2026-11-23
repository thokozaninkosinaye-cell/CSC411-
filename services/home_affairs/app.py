"""Ministry of Home Affairs service - authority on identity and immigration status."""
from flask import Flask, jsonify, request

from common.security import (api_error, day, is_future,
                             register_error_handlers, require_service_key)

# ---- seed data (fictitious) -------------------------------------------------
PERSONS = {
    "8001015800081": {"full_name": "Thandi Dlamini", "nationality": "Eswatini", "citizen": True,
                      "passport": {"number": "SZ100001", "expiry": day(900)}},
    "8505125800082": {"full_name": "Sipho Nkosi", "nationality": "Eswatini", "citizen": True,
                      "passport": {"number": "SZ100002", "expiry": day(400)}},
    "EG7788991": {"full_name": "Ahmed Hassan", "nationality": "Egypt", "citizen": False,
                  "passport": {"number": "EG7788991", "expiry": day(700)}},
    "CN5566772": {"full_name": "Li Wei", "nationality": "China", "citizen": False,
                  "passport": {"number": "CN5566772", "expiry": day(300)}},
    "ZM3344553": {"full_name": "John Banda", "nationality": "Zambia", "citizen": False,
                  "passport": {"number": "ZM3344553", "expiry": day(200)}},
    "PT9900114": {"full_name": "Maria Santos", "nationality": "Mozambique", "citizen": False,
                  "passport": {"number": "PT9900114", "expiry": day(500)}},
}

PERMITS = {
    "WP-0001": {"number": "WP-0001", "holder": "EG7788991", "type": "WORK", "employer_reg": "C-2019-001",
                "issued": day(-200), "expiry": day(165), "revoked": False},
    "WP-0002": {"number": "WP-0002", "holder": "CN5566772", "type": "WORK", "employer_reg": "C-2019-001",
                "issued": day(-800), "expiry": day(-30), "revoked": False},
    "VP-0003": {"number": "VP-0003", "holder": "ZM3344553", "type": "VISITOR", "employer_reg": None,
                "issued": day(-20), "expiry": day(10), "revoked": False},
    "WP-0004": {"number": "WP-0004", "holder": "PT9900114", "type": "WORK", "employer_reg": "C-2020-014",
                "issued": day(-100), "expiry": day(260), "revoked": False},
}


def _immigration_status(id_number):
    person = PERSONS.get(id_number)
    if person is None:
        return None
    base = {"id_number": id_number, "full_name": person["full_name"],
            "nationality": person["nationality"], "citizen": person["citizen"],
            "passport_valid": is_future(person["passport"]["expiry"]),
            "passport_expiry": person["passport"]["expiry"]}
    if person["citizen"]:
        return {**base, "status": "NOT_REQUIRED", "work_authorised": True,
                "authorised_employer": None, "permit": None}
    permits = [p for p in PERMITS.values() if p["holder"] == id_number and not p["revoked"]]
    if not permits:
        return {**base, "status": "NONE", "work_authorised": False,
                "authorised_employer": None, "permit": None}
    latest = max(permits, key=lambda p: p["expiry"])
    valid = is_future(latest["expiry"])
    work = valid and latest["type"] == "WORK"
    return {**base, "status": "VALID" if valid else "EXPIRED", "work_authorised": work,
            "authorised_employer": latest["employer_reg"] if work else None, "permit": latest}


def create_app():
    app = Flask(__name__)
    register_error_handlers(app)

    @app.get("/health")
    def health():
        return jsonify({"service": "home-affairs", "status": "UP"})

    @app.get("/api/v1/persons/<id_number>/immigration-status")
    @require_service_key
    def status(id_number):
        result = _immigration_status(id_number)
        if result is None:
            return api_error(404, "PERSON_NOT_FOUND", f"No person with ID/passport {id_number}")
        return jsonify(result)

    @app.get("/api/v1/persons/<id_number>/permits")
    @require_service_key
    def permits(id_number):
        if id_number not in PERSONS:
            return api_error(404, "PERSON_NOT_FOUND", f"No person with ID/passport {id_number}")
        return jsonify([p for p in PERMITS.values() if p["holder"] == id_number])

    @app.post("/api/v1/permits")
    @require_service_key
    def issue_permit():
        body = request.get_json(silent=True) or {}
        missing = [k for k in ("number", "holder", "type", "expiry") if k not in body]
        if missing:
            return api_error(400, "VALIDATION_ERROR", f"Missing fields: {', '.join(missing)}")
        if body["holder"] not in PERSONS:
            return api_error(404, "PERSON_NOT_FOUND", "Unknown permit holder")
        if body["type"] not in ("WORK", "RESIDENCE", "VISITOR"):
            return api_error(400, "VALIDATION_ERROR", "type must be WORK, RESIDENCE or VISITOR")
        if body["number"] in PERMITS:
            return api_error(409, "CONFLICT", "Permit number already exists")
        PERMITS[body["number"]] = {"number": body["number"], "holder": body["holder"], "type": body["type"],
                                   "employer_reg": body.get("employer_reg"), "issued": day(0),
                                   "expiry": body["expiry"], "revoked": False}
        return jsonify(PERMITS[body["number"]]), 201

    @app.delete("/api/v1/permits/<number>")
    @require_service_key
    def revoke_permit(number):
        permit = PERMITS.get(number)
        if permit is None:
            return api_error(404, "PERMIT_NOT_FOUND", "Unknown permit")
        permit["revoked"] = True
        return jsonify(permit)

    return app


if __name__ == "__main__":
    import os
    create_app().run(port=int(os.getenv("PORT", 5001)))
