"""Police service - authority on criminal records and police clearance.
Owns its own SQLite database (POLICE_DB, default in-memory) seeded with fictitious data."""
import os

from flask import Flask, jsonify, request

from common.db import Database
from common.security import (api_error, attach_request_id, day, register_error_handlers,
                             require_service_key, valid_identifier)

STATES = ("PENDING", "CONVICTED", "WARRANT", "CLOSED")
SCHEMA = """
CREATE TABLE IF NOT EXISTS files(id_number TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS cases(
    id INTEGER PRIMARY KEY AUTOINCREMENT, id_number TEXT NOT NULL REFERENCES files(id_number),
    case_no TEXT NOT NULL UNIQUE, offence TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('PENDING','CONVICTED','WARRANT','CLOSED')), date TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_cases_person ON cases(id_number);
"""


def seed(db):
    if db.one("SELECT 1 FROM files LIMIT 1"):      # already seeded
        return
    db.executemany("INSERT INTO files VALUES (?)", [
        ("8505125800082",), ("8001015800081",), ("EG7788991",), ("CN5566772",), ("PT9900114",), ("ZM3344553",)])
    db.executemany("INSERT INTO cases(id_number, case_no, offence, state, date) VALUES (?,?,?,?,?)", [
        ("8505125800082", "CR-2026-0188", "Fraud (under investigation)", "PENDING", day(-60)),
        ("ZM3344553", "CR-2026-0412", "Immigration offence - overstay notice", "WARRANT", day(-5)),
    ])


def _clearance(db, id_number):
    if db.one("SELECT 1 FROM files WHERE id_number = ?", (id_number,)) is None:
        return None
    cases = db.query("SELECT case_no, offence, state, date FROM cases WHERE id_number = ? ORDER BY id", (id_number,))
    states = {c["state"] for c in cases}
    if states & {"CONVICTED", "WARRANT"}:
        status = "ADVERSE"
    elif "PENDING" in states:
        status = "PENDING_CASE"
    else:
        status = "CLEAR"
    return {"id_number": id_number, "status": status, "cases": cases, "checked_on": day(0)}


def create_app(db_path=None):
    app = Flask(__name__)
    app.config["SERVICE_NAME"] = "police"
    register_error_handlers(app)
    attach_request_id(app)
    db = Database(db_path or os.getenv("POLICE_DB", ":memory:"))
    db.script(SCHEMA)
    seed(db)
    app.config["DB"] = db

    @app.get("/health")
    def health():
        return jsonify({"service": "police", "status": "UP"})

    @app.get("/api/v1/clearance/<id_number>")
    @require_service_key
    def clearance(id_number):
        result = _clearance(db, id_number)
        if result is None:
            return api_error(404, "NO_RECORD", f"No police file for {id_number}")
        return jsonify(result)

    @app.post("/api/v1/cases")
    @require_service_key
    def register_case():
        """Create a case (201) or, if the case number already exists, update its offence/state (200),
        which is how a case is closed."""
        body = request.get_json(silent=True) or {}
        missing = [k for k in ("id_number", "case_no", "offence", "state") if k not in body]
        if missing:
            return api_error(400, "VALIDATION_ERROR", f"Missing fields: {', '.join(missing)}")
        if body["state"] not in STATES:
            return api_error(400, "VALIDATION_ERROR", "state must be PENDING, CONVICTED, WARRANT or CLOSED")
        if not valid_identifier(str(body["id_number"])) or not valid_identifier(str(body["case_no"])):
            return api_error(400, "VALIDATION_ERROR", "id_number and case_no must be 3-30 letters, digits or hyphens")
        existing = db.one("SELECT id_number FROM cases WHERE case_no = ?", (body["case_no"],))
        if existing is not None:
            if existing["id_number"] != body["id_number"]:
                return api_error(409, "CONFLICT", "case_no already belongs to another person")
            db.execute("UPDATE cases SET offence = ?, state = ? WHERE case_no = ?",
                       (str(body["offence"]), body["state"], body["case_no"]))
            return jsonify(_clearance(db, body["id_number"])), 200
        db.execute("INSERT OR IGNORE INTO files VALUES (?)", (body["id_number"],))
        db.execute("INSERT INTO cases(id_number, case_no, offence, state, date) VALUES (?,?,?,?,?)",
                   (body["id_number"], body["case_no"], str(body["offence"]), body["state"], day(0)))
        return jsonify(_clearance(db, body["id_number"])), 201

    return app


if __name__ == "__main__":
    create_app(os.getenv("POLICE_DB", "data/police.db")).run(
        host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", 5002)))
