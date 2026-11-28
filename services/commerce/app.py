"""Ministry of Commerce, Industry & Trade service - company registry, trading licences and
labour-law (inspection) standing. Owns its own SQLite database (COMMERCE_DB, default in-memory)."""
import os
import sqlite3

from flask import Flask, jsonify, request

from common.db import Database
from common.security import (api_error, attach_request_id, day, is_future, register_error_handlers,
                             require_service_key, valid_identifier)

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies(
    registration_no TEXT PRIMARY KEY, name TEXT NOT NULL, sector TEXT NOT NULL,
    licence_number TEXT NOT NULL, licence_expiry TEXT NOT NULL, licence_suspended INTEGER NOT NULL DEFAULT 0,
    tax_status TEXT NOT NULL CHECK(tax_status IN ('CLEAR','PENDING','DEFAULTER')),
    undeclared_workers_found INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS directors(
    registration_no TEXT NOT NULL REFERENCES companies(registration_no), id_number TEXT NOT NULL,
    PRIMARY KEY (registration_no, id_number));
CREATE TABLE IF NOT EXISTS employees(
    registration_no TEXT NOT NULL REFERENCES companies(registration_no), id_number TEXT NOT NULL,
    role TEXT NOT NULL, PRIMARY KEY (registration_no, id_number));
CREATE INDEX IF NOT EXISTS idx_employees_person ON employees(id_number);
CREATE TABLE IF NOT EXISTS violations(
    id INTEGER PRIMARY KEY AUTOINCREMENT, registration_no TEXT NOT NULL REFERENCES companies(registration_no),
    ref TEXT NOT NULL, description TEXT NOT NULL, opened TEXT NOT NULL, UNIQUE(registration_no, ref));
"""


def seed(db):
    if db.one("SELECT 1 FROM companies LIMIT 1"):      # already seeded
        return
    db.executemany("INSERT INTO companies VALUES (?,?,?,?,?,?,?,?)", [
        ("C-2019-001", "Swazi Tech (Pty) Ltd", "ICT", "TL-1001", day(300), 0, "CLEAR", 0),
        ("C-2020-014", "Kingdom Traders", "Retail", "TL-1014", day(-45), 0, "CLEAR", 0),
        ("C-2021-077", "Mbabane Logistics", "Transport", "TL-1077", day(120), 0, "PENDING", 3),
        ("C-2018-005", "Lubombo Farms", "Agriculture", "TL-0905", day(200), 0, "CLEAR", 0),
    ])
    db.executemany("INSERT INTO directors VALUES (?,?)", [
        ("C-2019-001", "8001015800081"), ("C-2020-014", "8505125800082"),
        ("C-2021-077", "8001015800081"), ("C-2018-005", "8505125800082")])
    db.executemany("INSERT INTO employees VALUES (?,?,?)", [
        ("C-2019-001", "8001015800081", "Managing Director"), ("C-2019-001", "EG7788991", "Software Engineer"),
        ("C-2019-001", "CN5566772", "Network Engineer"), ("C-2020-014", "PT9900114", "Store Manager"),
        ("C-2018-005", "ZM3344553", "Farm Hand")])
    db.execute("INSERT INTO violations(registration_no, ref, description, opened) VALUES (?,?,?,?)",
               ("C-2021-077", "LI-2026-031", "Employment of undeclared workers", day(-14)))


def _standing(db, reg):
    c = db.one("SELECT * FROM companies WHERE registration_no = ?", (reg,))
    if c is None:
        return None
    if c["licence_suspended"]:
        licence_status = "SUSPENDED"
    elif is_future(c["licence_expiry"]):
        licence_status = "VALID"
    else:
        licence_status = "EXPIRED"
    directors = [r["id_number"] for r in db.query(
        "SELECT id_number FROM directors WHERE registration_no = ? ORDER BY id_number", (reg,))]
    violations = db.query("SELECT ref, description, opened FROM violations WHERE registration_no = ? ORDER BY id", (reg,))
    n_emp = db.one("SELECT COUNT(*) AS n FROM employees WHERE registration_no = ?", (reg,))["n"]
    return {"registration_no": reg, "name": c["name"], "sector": c["sector"], "directors": directors,
            "licence": {"number": c["licence_number"], "expiry": c["licence_expiry"],
                        "suspended": bool(c["licence_suspended"]), "status": licence_status},
            "tax_status": c["tax_status"], "undeclared_workers_found": c["undeclared_workers_found"],
            "open_violations": violations, "employee_count": n_emp}


def create_app(db_path=None):
    app = Flask(__name__)
    app.config["SERVICE_NAME"] = "commerce"
    register_error_handlers(app)
    attach_request_id(app)
    db = Database(db_path or os.getenv("COMMERCE_DB", ":memory:"))
    db.script(SCHEMA)
    seed(db)
    app.config["DB"] = db

    def exists(reg):
        return db.one("SELECT 1 FROM companies WHERE registration_no = ?", (reg,)) is not None

    @app.get("/health")
    def health():
        return jsonify({"service": "commerce-industry", "status": "UP"})

    @app.get("/api/v1/companies/<reg>/standing")
    @require_service_key
    def standing(reg):
        result = _standing(db, reg)
        if result is None:
            return api_error(404, "COMPANY_NOT_FOUND", f"No company registered as {reg}")
        return jsonify(result)

    @app.get("/api/v1/companies/<reg>/employees")
    @require_service_key
    def employees(reg):
        if not exists(reg):
            return api_error(404, "COMPANY_NOT_FOUND", f"No company registered as {reg}")
        return jsonify(db.query("SELECT id_number, role FROM employees WHERE registration_no = ? ORDER BY rowid", (reg,)))

    @app.get("/api/v1/employees/<id_number>/employers")
    @require_service_key
    def employers(id_number):
        return jsonify(db.query(
            "SELECT c.registration_no AS registration_no, c.name AS name, e.role AS role "
            "FROM employees e JOIN companies c ON c.registration_no = e.registration_no "
            "WHERE e.id_number = ? ORDER BY c.registration_no", (id_number,)))

    @app.post("/api/v1/companies/<reg>/violations")
    @require_service_key
    def add_violation(reg):
        if not exists(reg):
            return api_error(404, "COMPANY_NOT_FOUND", f"No company registered as {reg}")
        body = request.get_json(silent=True) or {}
        if "ref" not in body or "description" not in body:
            return api_error(400, "VALIDATION_ERROR", "ref and description are required")
        if not valid_identifier(str(body["ref"])):
            return api_error(400, "VALIDATION_ERROR", "ref must be 3-30 letters, digits or hyphens")
        try:
            db.execute("INSERT INTO violations(registration_no, ref, description, opened) VALUES (?,?,?,?)",
                       (reg, body["ref"], str(body["description"]), day(0)))
        except sqlite3.IntegrityError:
            return api_error(409, "CONFLICT", "A violation with this ref already exists for the company")
        return jsonify(_standing(db, reg)), 201

    return app


if __name__ == "__main__":
    create_app(os.getenv("COMMERCE_DB", "data/commerce.db")).run(
        host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", 5003)))
