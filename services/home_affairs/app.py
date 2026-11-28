"""Ministry of Home Affairs service - authority on identity and immigration status.
Owns its own SQLite database (HOME_AFFAIRS_DB, default in-memory) seeded with fictitious data."""
import os
import sqlite3
from datetime import date

from flask import Flask, jsonify, request

from common.db import Database
from common.security import (api_error, attach_request_id, day, is_future,
                             register_error_handlers, require_service_key, valid_identifier)

SCHEMA = """
CREATE TABLE IF NOT EXISTS persons(
    id_number TEXT PRIMARY KEY, full_name TEXT NOT NULL, nationality TEXT NOT NULL,
    citizen INTEGER NOT NULL CHECK(citizen IN (0, 1)), passport_number TEXT, passport_expiry TEXT);
CREATE TABLE IF NOT EXISTS permits(
    number TEXT PRIMARY KEY, holder TEXT NOT NULL REFERENCES persons(id_number),
    type TEXT NOT NULL CHECK(type IN ('WORK','RESIDENCE','VISITOR')), employer_reg TEXT,
    issued TEXT NOT NULL, expiry TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS idx_permits_holder ON permits(holder);
"""


def seed(db):
    """Fictitious demo data. Dates are relative to the day the database is first created."""
    if db.one("SELECT 1 FROM persons LIMIT 1"):      # already seeded
        return
    db.executemany("INSERT INTO persons VALUES (?,?,?,?,?,?)", [
        ("8001015800081", "Thandi Dlamini", "Eswatini", 1, "SZ100001", day(900)),
        ("8505125800082", "Sipho Nkosi", "Eswatini", 1, "SZ100002", day(400)),
        ("EG7788991", "Ahmed Hassan", "Egypt", 0, "EG7788991", day(700)),
        ("CN5566772", "Li Wei", "China", 0, "CN5566772", day(300)),
        ("ZM3344553", "John Banda", "Zambia", 0, "ZM3344553", day(200)),
        ("PT9900114", "Maria Santos", "Mozambique", 0, "PT9900114", day(500)),
    ])
    db.executemany("INSERT INTO permits VALUES (?,?,?,?,?,?,?)", [
        ("WP-0001", "EG7788991", "WORK", "C-2019-001", day(-200), day(165), 0),
        ("WP-0002", "CN5566772", "WORK", "C-2019-001", day(-800), day(-30), 0),
        ("VP-0003", "ZM3344553", "VISITOR", None, day(-20), day(10), 0),
        ("WP-0004", "PT9900114", "WORK", "C-2020-014", day(-100), day(260), 0),
    ])


def _permit(row):
    return None if row is None else {**row, "revoked": bool(row["revoked"])}


def _immigration_status(db, id_number):
    person = db.one("SELECT * FROM persons WHERE id_number = ?", (id_number,))
    if person is None:
        return None
    base = {"id_number": id_number, "full_name": person["full_name"], "nationality": person["nationality"],
            "citizen": bool(person["citizen"]), "passport_valid": is_future(person["passport_expiry"]),
            "passport_expiry": person["passport_expiry"]}
    if person["citizen"]:
        return {**base, "status": "NOT_REQUIRED", "work_authorised": True,
                "authorised_employer": None, "permit": None}
    latest = _permit(db.one("SELECT * FROM permits WHERE holder = ? AND revoked = 0 "
                            "ORDER BY expiry DESC LIMIT 1", (id_number,)))
    if latest is None:
        return {**base, "status": "NONE", "work_authorised": False,
                "authorised_employer": None, "permit": None}
    valid = is_future(latest["expiry"])
    work = valid and latest["type"] == "WORK"
    return {**base, "status": "VALID" if valid else "EXPIRED", "work_authorised": work,
            "authorised_employer": latest["employer_reg"] if work else None, "permit": latest}


def create_app(db_path=None):
    app = Flask(__name__)
    app.config["SERVICE_NAME"] = "home_affairs"
    register_error_handlers(app)
    attach_request_id(app)
    db = Database(db_path or os.getenv("HOME_AFFAIRS_DB", ":memory:"))
    db.script(SCHEMA)
    seed(db)
    app.config["DB"] = db

    @app.get("/health")
    def health():
        return jsonify({"service": "home-affairs", "status": "UP"})

    @app.get("/api/v1/persons/<id_number>/immigration-status")
    @require_service_key
    def status(id_number):
        result = _immigration_status(db, id_number)
        if result is None:
            return api_error(404, "PERSON_NOT_FOUND", f"No person with ID/passport {id_number}")
        return jsonify(result)

    @app.get("/api/v1/persons/<id_number>/permits")
    @require_service_key
    def permits(id_number):
        if db.one("SELECT 1 FROM persons WHERE id_number = ?", (id_number,)) is None:
            return api_error(404, "PERSON_NOT_FOUND", f"No person with ID/passport {id_number}")
        rows = db.query("SELECT * FROM permits WHERE holder = ? ORDER BY issued", (id_number,))
        return jsonify([_permit(r) for r in rows])

    @app.post("/api/v1/permits")
    @require_service_key
    def issue_permit():
        body = request.get_json(silent=True) or {}
        missing = [k for k in ("number", "holder", "type", "expiry") if k not in body]
        if missing:
            return api_error(400, "VALIDATION_ERROR", f"Missing fields: {', '.join(missing)}")
        if not valid_identifier(str(body["number"])):
            return api_error(400, "VALIDATION_ERROR", "number must be 3-30 letters, digits or hyphens")
        if body["type"] not in ("WORK", "RESIDENCE", "VISITOR"):
            return api_error(400, "VALIDATION_ERROR", "type must be WORK, RESIDENCE or VISITOR")
        try:
            date.fromisoformat(str(body["expiry"]))
        except ValueError:
            return api_error(400, "VALIDATION_ERROR", "expiry must be an ISO date (YYYY-MM-DD)")
        if db.one("SELECT 1 FROM persons WHERE id_number = ?", (body["holder"],)) is None:
            return api_error(404, "PERSON_NOT_FOUND", "Unknown permit holder")
        try:
            db.execute("INSERT INTO permits VALUES (?,?,?,?,?,?,0)",
                       (body["number"], body["holder"], body["type"], body.get("employer_reg"),
                        day(0), body["expiry"]))
        except sqlite3.IntegrityError:
            return api_error(409, "CONFLICT", "Permit number already exists")
        return jsonify(_permit(db.one("SELECT * FROM permits WHERE number = ?", (body["number"],)))), 201

    @app.delete("/api/v1/permits/<number>")
    @require_service_key
    def revoke_permit(number):
        if db.one("SELECT 1 FROM permits WHERE number = ?", (number,)) is None:
            return api_error(404, "PERMIT_NOT_FOUND", "Unknown permit")
        db.execute("UPDATE permits SET revoked = 1 WHERE number = ?", (number,))
        return jsonify(_permit(db.one("SELECT * FROM permits WHERE number = ?", (number,))))

    return app


if __name__ == "__main__":
    create_app(os.getenv("HOME_AFFAIRS_DB", "data/home_affairs.db")).run(
        host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", 5001)))
