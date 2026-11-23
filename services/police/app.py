"""Police service - authority on criminal records and police clearance."""
from flask import Flask, jsonify, request

from common.security import (api_error, day, register_error_handlers,
                             require_service_key)

CASES = {
    "8505125800082": [],
    "8001015800081": [],
    "EG7788991": [],
    "CN5566772": [],
    "PT9900114": [],
    "ZM3344553": [{"case_no": "CR-2026-0412", "offence": "Immigration offence - overstay notice",
                   "state": "WARRANT", "date": day(-5)}],
}
CASES["8505125800082"] = [{"case_no": "CR-2026-0188", "offence": "Fraud (under investigation)",
                           "state": "PENDING", "date": day(-60)}]

# Directors / owners may also be checked by company ID
CASES["8001015800081"] = []


def _clearance(id_number):
    if id_number not in CASES:
        return None
    cases = CASES[id_number]
    states = {c["state"] for c in cases}
    if states & {"CONVICTED", "WARRANT"}:
        status = "ADVERSE"
    elif "PENDING" in states:
        status = "PENDING_CASE"
    else:
        status = "CLEAR"
    return {"id_number": id_number, "status": status, "cases": cases, "checked_on": day(0)}


def create_app():
    app = Flask(__name__)
    register_error_handlers(app)

    @app.get("/health")
    def health():
        return jsonify({"service": "police", "status": "UP"})

    @app.get("/api/v1/clearance/<id_number>")
    @require_service_key
    def clearance(id_number):
        result = _clearance(id_number)
        if result is None:
            return api_error(404, "NO_RECORD", f"No police file for {id_number}")
        return jsonify(result)

    @app.post("/api/v1/cases")
    @require_service_key
    def register_case():
        body = request.get_json(silent=True) or {}
        missing = [k for k in ("id_number", "case_no", "offence", "state") if k not in body]
        if missing:
            return api_error(400, "VALIDATION_ERROR", f"Missing fields: {', '.join(missing)}")
        if body["state"] not in ("PENDING", "CONVICTED", "WARRANT", "CLOSED"):
            return api_error(400, "VALIDATION_ERROR", "state must be PENDING, CONVICTED, WARRANT or CLOSED")
        CASES.setdefault(body["id_number"], []).append(
            {"case_no": body["case_no"], "offence": body["offence"], "state": body["state"], "date": day(0)})
        return jsonify(_clearance(body["id_number"])), 201

    return app


if __name__ == "__main__":
    import os
    create_app().run(port=int(os.getenv("PORT", 5002)))
