"""Integration gateway: single REST entry point that orchestrates Home Affairs,
Police and Commerce & Industry, applies the rules engine and writes the audit log."""
import json
import os
import secrets
import threading
import time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import jwt
from flask import Flask, g, jsonify, request, send_from_directory

from common.security import (api_error, attach_request_id, hash_key, log,
                             register_error_handlers, service_key, valid_identifier)
from gateway import rules, tokens
from gateway.audit import AuditLog
from gateway.clients import ServiceClient
from gateway.users import SIGNUP_ROLES, UserStore

# API keys -> officer identity and role (RBAC). Keys come from the environment (KEY_IMMIGRATION, KEY_POLICE,
# KEY_LABOUR, KEY_ADMIN) and only their SHA-256 hashes are kept in memory. The demo keys below are used only
# when the variables are absent; set REQUIRE_ENV_KEYS=1 to refuse to start with them.
_DEMO_KEYS = {"KEY_IMMIGRATION": ("key-immigration", "Immigration Officer", "immigration"),
              "KEY_POLICE": ("key-police", "Police Officer", "police"),
              "KEY_LABOUR": ("key-labour", "Labour Inspector", "labour"),
              "KEY_ADMIN": ("key-admin", "System Administrator", "admin")}


def _load_users():
    users, using_demo = {}, []
    for env, (demo_key, officer, role) in _DEMO_KEYS.items():
        key = os.getenv(env)
        if not key:
            key = demo_key
            using_demo.append(env)
        users[hash_key(key)] = {"officer": officer, "role": role}
    if using_demo:
        if os.getenv("REQUIRE_ENV_KEYS") == "1":
            raise RuntimeError("REQUIRE_ENV_KEYS=1 but these keys are not set: " + ", ".join(using_demo))
        log.warning("Demo API keys in use for %s - set them in the environment for real use", ", ".join(using_demo))
    return users


USERS = _load_users()      # {sha256(api_key): {"officer", "role"}}
ROLES = {u["role"] for u in USERS.values()}
MAX_BULK = 25
PERMISSIONS = {
    "individual": {"immigration", "police", "labour", "admin"},
    "company": {"labour", "admin", "immigration"},
    "employment": {"labour", "immigration", "admin"},
    "audit": {"admin"},
    # maintenance operations: each officer type may only change its own ministry's data
    "permit_admin": {"immigration", "admin"},
    "police_admin": {"police", "admin"},
    "violation_admin": {"labour", "admin"},
}
POLICE_DETAIL_ROLES = {"police", "admin"}   # data minimisation: case details only for police/admin
PERMIT_TYPES = ("WORK", "RESIDENCE", "VISITOR")
CASE_STATES = ("PENDING", "CONVICTED", "WARRANT", "CLOSED")


class RateLimiter:
    """Sliding-window limiter per credential (or client address when none is sent)."""

    def __init__(self, limit, window=60):
        self.limit, self.window, self._hits, self._lock = limit, window, defaultdict(deque), threading.Lock()

    def allow(self, ident):
        now = time.time()
        with self._lock:
            q = self._hits[ident]
            while q and q[0] <= now - self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True


class TTLCache:
    """Tiny time-to-live cache for upstream lookups (read-through)."""

    def __init__(self, ttl):
        self.ttl, self._data, self._lock = ttl, {}, threading.Lock()

    def get(self, key):
        with self._lock:
            hit = self._data.get(key)
            if hit and hit[0] > time.time():
                return hit[1]
            self._data.pop(key, None)
        return None

    def put(self, key, value):
        if self.ttl > 0:
            with self._lock:
                self._data[key] = (time.time() + self.ttl, value)

    def clear(self):
        with self._lock:
            self._data.clear()


def _is_iso_date(value):
    try:
        date.fromisoformat(str(value))
        return True
    except ValueError:
        return False


def create_app(config=None):
    cfg = {"HA_URL": os.getenv("HA_URL", "http://127.0.0.1:5001"),
           "POLICE_URL": os.getenv("POLICE_URL", "http://127.0.0.1:5002"),
           "COMMERCE_URL": os.getenv("COMMERCE_URL", "http://127.0.0.1:5003"),
           "AUDIT_DB": os.getenv("AUDIT_DB", "audit.db"),            # persistent file by default
           "USERS_DB": os.getenv("USERS_DB", "users.db"),            # accounts created through sign-up
           "ALLOW_SIGNUP": os.getenv("ALLOW_SIGNUP", "1") != "0",    # set ALLOW_SIGNUP=0 to close self-registration
           "RATE_LIMIT": int(os.getenv("RATE_LIMIT", "120")),        # requests per minute per caller
           "CACHE_TTL": float(os.getenv("CACHE_TTL", "0")),          # seconds; 0 = caching off
           "IO_WORKERS": int(os.getenv("IO_WORKERS", "16")),         # threads for upstream HTTP calls
           "TASK_WORKERS": int(os.getenv("TASK_WORKERS", "8")),      # threads for per-subject orchestration
           "JWT_SECRET": os.getenv("JWT_SECRET") or secrets.token_urlsafe(48),
           "JWT_TTL": int(os.getenv("JWT_TTL", "900")),              # token lifetime in seconds
           "SERVICE_CA_BUNDLE": os.getenv("SERVICE_CA_BUNDLE") or None,   # CA/cert used to verify https services
           "ENABLE_HSTS": os.getenv("ENABLE_HSTS") == "1"}
    cfg.update(config or {})
    verify = cfg["SERVICE_CA_BUNDLE"] or True

    app = Flask(__name__, static_folder="static")
    register_error_handlers(app)
    attach_request_id(app)
    limiter = RateLimiter(cfg["RATE_LIMIT"])
    cache = TTLCache(cfg["CACHE_TTL"])
    ha = ServiceClient("home-affairs", cfg["HA_URL"], service_key("home_affairs"), verify=verify)
    police = ServiceClient("police", cfg["POLICE_URL"], service_key("police"), verify=verify)
    commerce = ServiceClient("commerce-industry", cfg["COMMERCE_URL"], service_key("commerce"), verify=verify)
    audit = AuditLog(cfg["AUDIT_DB"])
    accounts = UserStore(cfg["USERS_DB"])
    # Two pools, layered so that no task ever waits on a task of its own pool (that is what deadlocks):
    #   io_pool   - leaf tasks only: one upstream HTTP call each, they wait on nothing.
    #   task_pool - per-subject orchestration (individual_report); these wait on io_pool tasks only.
    # The request thread itself is the only one that waits on task_pool.
    io_pool = ThreadPoolExecutor(max_workers=cfg["IO_WORKERS"], thread_name_prefix="io")
    task_pool = ThreadPoolExecutor(max_workers=cfg["TASK_WORKERS"], thread_name_prefix="task")

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("Content-Security-Policy",
                                "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        if cfg["ENABLE_HSTS"] or request.is_secure or request.headers.get("X-Forwarded-Proto") == "https":
            resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return resp

    # ---------------------------------------------------------------- authentication
    def user_from_token(token):
        try:
            claims = tokens.verify(cfg["JWT_SECRET"], token)
        except jwt.PyJWTError:
            return None
        if claims.get("role") not in ROLES:           # never trust a role string we do not know
            return None
        return {"officer": str(claims["sub"]), "role": claims["role"]}

    def authorise(permission, subject="-"):
        """Accepts `Authorization: Bearer <jwt>` or `X-API-Key`. Every denial is audited."""
        auth = request.headers.get("Authorization", "")
        key = request.headers.get("X-API-Key", "")
        presented = auth or key
        if not limiter.allow(hash_key(presented) if presented else (request.remote_addr or "anon")):
            return None, api_error(429, "RATE_LIMITED", "Too many requests - slow down and retry shortly")
        user = None
        if auth.lower().startswith("bearer "):
            user = user_from_token(auth[7:].strip())
        elif key:
            user = USERS.get(hash_key(key))
        if user is None:
            audit.record("anonymous", "none", "AUTH_FAILED", f"{permission}:{subject}", "DENIED_401", g.request_id)
            return None, api_error(401, "UNAUTHORISED", "Missing or invalid API key or bearer token")
        if user["role"] not in PERMISSIONS[permission]:
            audit.record(user["officer"], user["role"], "ACCESS_DENIED", f"{permission}:{subject}",
                         "DENIED_403", g.request_id)
            return None, api_error(403, "FORBIDDEN", f"Role '{user['role']}' may not perform this operation")
        return user, None

    # ---------------------------------------------------------------- orchestration helpers
    def usable(code_body):
        code, body = code_body
        return body if code == 200 else None

    def cached_get(client, path, rid):
        """Only successful answers are cached, so an outage is never remembered."""
        hit = cache.get((client.name, path))
        if hit is not None:
            return hit
        code, body = client.get(path, rid)
        if code in (200, 404):
            cache.put((client.name, path), (code, body))
        return code, body

    def individual_report(id_number, rid=None):
        f_imm = io_pool.submit(cached_get, ha, f"/api/v1/persons/{id_number}/immigration-status", rid)
        f_pol = io_pool.submit(cached_get, police, f"/api/v1/clearance/{id_number}", rid)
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

    # ---------------------------------------------------------------- static client, health, docs
    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/api/v1/health")
    def health():
        states = {"gateway": True, "home_affairs": ha.health(), "police": police.health(),
                  "commerce": commerce.health()}
        return jsonify({"status": "UP" if all(states.values()) else "DEGRADED", "components": states})

    @app.get("/api/v1/openapi.json")
    def openapi():
        spec_path = os.path.join(os.path.dirname(__file__), "openapi.json")
        with open(spec_path, encoding="utf-8") as fh:
            return jsonify(json.load(fh))

    # ---------------------------------------------------------------- token endpoint
    @app.post("/api/v1/auth/token")
    def issue_token():
        """Exchange an API key (X-API-Key header) for a short-lived bearer token."""
        key = request.headers.get("X-API-Key", "")
        if not limiter.allow(hash_key(key) if key else (request.remote_addr or "anon")):
            return api_error(429, "RATE_LIMITED", "Too many requests - slow down and retry shortly")
        user = USERS.get(hash_key(key)) if key else None
        if user is None:
            audit.record("anonymous", "none", "AUTH_FAILED", "token", "DENIED_401", g.request_id)
            return api_error(401, "UNAUTHORISED", "Missing or invalid X-API-Key")
        token = tokens.issue(cfg["JWT_SECRET"], user["officer"], user["role"], cfg["JWT_TTL"])
        audit.record(user["officer"], user["role"], "TOKEN_ISSUED", "-", "OK", g.request_id)
        return jsonify({"access_token": token, "token_type": "Bearer",  # nosec B105 - OAuth token-type label, not a secret
                        "expires_in": cfg["JWT_TTL"],
                        "officer": user["officer"], "role": user["role"]})

    def json_body():
        body = request.get_json(silent=True)
        return body if isinstance(body, dict) else {}

    # ---------------------------------------------------------------- accounts: sign up / log in
    def session_response(user):
        token = tokens.issue(cfg["JWT_SECRET"], user["officer"], user["role"], cfg["JWT_TTL"])
        return jsonify({"access_token": token, "token_type": "Bearer",  # nosec B105 - OAuth token-type label
                        "expires_in": cfg["JWT_TTL"], "officer": user["officer"], "role": user["role"]})

    @app.post("/api/v1/auth/register")
    def register():
        """Create an account (never an administrator) and sign the new user straight in."""
        if not cfg["ALLOW_SIGNUP"]:
            return api_error(403, "SIGNUP_DISABLED", "Self-registration is disabled - ask an administrator")
        if not limiter.allow("register:" + (request.remote_addr or "anon")):
            return api_error(429, "RATE_LIMITED", "Too many requests - slow down and retry shortly")
        body = json_body()
        username, password = body.get("username"), body.get("password")
        full_name, role = body.get("full_name"), body.get("role")
        problem = UserStore.validate(username, password, full_name, role)
        if problem:
            return api_error(400, "VALIDATION_ERROR", problem)
        if not accounts.create(username, password, full_name, role):
            return api_error(409, "USERNAME_TAKEN", "That username is already taken")
        label = f"{full_name.strip()} ({SIGNUP_ROLES[role]})"
        audit.record(username, role, "ACCOUNT_CREATED", "-", "OK", g.request_id)
        resp = session_response({"officer": label, "role": role})
        resp.status_code = 201
        return resp

    @app.post("/api/v1/auth/login")
    def login():
        """Username + password -> short-lived bearer token. Failures give one generic message."""
        body = json_body()
        username, password = body.get("username"), body.get("password")
        # limit per client address AND per username, so one account cannot be brute-forced from many addresses
        if not (limiter.allow("login-ip:" + (request.remote_addr or "anon"))
                and limiter.allow("login-user:" + str(username).lower())):
            return api_error(429, "RATE_LIMITED", "Too many sign-in attempts - wait a minute and retry")
        if not isinstance(username, str) or not isinstance(password, str):
            return api_error(400, "VALIDATION_ERROR", "username and password are required")
        user = accounts.authenticate(username, password)
        if user is None:
            audit.record("anonymous", "none", "AUTH_FAILED", f"login:{username[:30]}", "DENIED_401", g.request_id)
            return api_error(401, "UNAUTHORISED", "Incorrect username or password")
        label = f"{user['full_name']} ({SIGNUP_ROLES[user['role']]})"
        audit.record(user["username"], user["role"], "LOGIN", "-", "OK", g.request_id)
        return session_response({"officer": label, "role": user["role"]})

    # ---------------------------------------------------------------- compliance checks
    @app.get("/api/v1/compliance/individuals/<id_number>")
    def check_individual(id_number):
        user, err = authorise("individual", id_number)
        if err:
            return err
        if not valid_identifier(id_number):
            return api_error(400, "VALIDATION_ERROR", "Identifier must be 3-30 letters, digits or hyphens")
        report = individual_report(id_number, g.request_id)
        if report is None:
            audit.record(user["officer"], user["role"], "INDIVIDUAL_CHECK", id_number, "NOT_FOUND", g.request_id)
            return api_error(404, "PERSON_NOT_FOUND", f"{id_number} is not known to Home Affairs")
        out = {"id_number": id_number, **shape_individual(report, user["role"])}
        audit.record(user["officer"], user["role"], "INDIVIDUAL_CHECK", id_number, out["status"], g.request_id)
        return jsonify(out)

    @app.post("/api/v1/compliance/individuals/bulk-checks")
    def bulk_individuals():
        """Check up to MAX_BULK people in one call. One bad identifier never fails the whole batch."""
        user, err = authorise("individual", "bulk")
        if err:
            return err
        rid = g.request_id
        body = request.get_json(silent=True) or {}
        ids = body.get("id_numbers")
        if not isinstance(ids, list) or not ids:
            return api_error(400, "VALIDATION_ERROR", "id_numbers must be a non-empty list")
        if len(ids) > MAX_BULK:
            return api_error(400, "VALIDATION_ERROR", f"At most {MAX_BULK} identifiers per bulk check")
        ids = list(dict.fromkeys(str(i) for i in ids))          # de-duplicate, keep order

        def one(pid):
            if not valid_identifier(pid):
                audit.record(user["officer"], user["role"], "BULK_CHECK", pid, "INVALID", rid)
                return {"id_number": pid, "error": {"code": "VALIDATION_ERROR",
                                                    "message": "Identifier must be 3-30 letters, digits or hyphens"}}
            report = individual_report(pid, rid)
            if report is None:
                audit.record(user["officer"], user["role"], "BULK_CHECK", pid, "NOT_FOUND", rid)
                return {"id_number": pid, "error": {"code": "PERSON_NOT_FOUND",
                                                    "message": f"{pid} is not known to Home Affairs"}}
            out = {"id_number": pid, **shape_individual(report, user["role"])}
            audit.record(user["officer"], user["role"], "BULK_CHECK", pid, out["status"], rid)
            return out

        results = list(task_pool.map(one, ids))
        summary = {"COMPLIANT": 0, "REVIEW": 0, "NON_COMPLIANT": 0, "ERROR": 0}
        for r in results:
            summary["ERROR" if "error" in r else r["status"]] += 1
        return jsonify({"count": len(results), "summary": summary, "results": results})

    @app.get("/api/v1/compliance/companies/<reg>")
    def check_company(reg):
        user, err = authorise("company", reg)
        if err:
            return err
        if not valid_identifier(reg):
            return api_error(400, "VALIDATION_ERROR", "Registration number must be 3-30 letters, digits or hyphens")
        rid = g.request_id
        sc, sb = commerce.get(f"/api/v1/companies/{reg}/standing", rid)
        if sc == 404:
            audit.record(user["officer"], user["role"], "COMPANY_CHECK", reg, "NOT_FOUND", rid)
            return api_error(404, "COMPANY_NOT_FOUND", f"{reg} is not registered")
        standing = sb if sc == 200 else None
        directors, employees = [], []
        if standing:
            ec, eb = commerce.get(f"/api/v1/companies/{reg}/employees", rid)
            emp_list = eb if ec == 200 else []
            dir_futs = [(d, task_pool.submit(individual_report, d, rid)) for d in standing["directors"]]
            emp_futs = [(e, io_pool.submit(cached_get, ha, f"/api/v1/persons/{e['id_number']}/immigration-status", rid))
                        for e in emp_list]
            for d, fut in dir_futs:
                rep = fut.result()
                directors.append((d, rep["assessment"] if rep else
                                  {"status": "REVIEW", "findings": [{"level": "REVIEW", "message": "Not found"}]}))
            for e, fut in emp_futs:
                employees.append((e, usable(fut.result())))
        assessment = rules.assess_company(standing, directors, employees)
        out = {"registration_no": reg, "company": standing, **assessment, "employees_checked": len(employees)}
        audit.record(user["officer"], user["role"], "COMPANY_CHECK", reg, out["status"], rid)
        return jsonify(out)

    @app.post("/api/v1/compliance/employment-checks")
    def check_employment():
        user, err = authorise("employment", "-")
        if err:
            return err
        rid = g.request_id
        body = request.get_json(silent=True) or {}
        pid, reg = body.get("id_number"), body.get("company_reg")
        if not pid or not reg:
            return api_error(400, "VALIDATION_ERROR", "id_number and company_reg are required")
        if not (valid_identifier(str(pid)) and valid_identifier(str(reg))):
            return api_error(400, "VALIDATION_ERROR", "Identifiers must be 3-30 letters, digits or hyphens")
        report = individual_report(pid, rid)
        if report is None:
            audit.record(user["officer"], user["role"], "EMPLOYMENT_CHECK", f"{pid}@{reg}", "NOT_FOUND", rid)
            return api_error(404, "PERSON_NOT_FOUND", f"{pid} is not known to Home Affairs")
        sc, sb = commerce.get(f"/api/v1/companies/{reg}/standing", rid)
        if sc == 404:
            audit.record(user["officer"], user["role"], "EMPLOYMENT_CHECK", f"{pid}@{reg}", "NOT_FOUND", rid)
            return api_error(404, "COMPANY_NOT_FOUND", f"{reg} is not registered")
        standing = sb if sc == 200 else None
        ec, eb = commerce.get(f"/api/v1/companies/{reg}/employees", rid)
        declared = ec == 200 and any(e["id_number"] == pid for e in eb)
        result = rules.assess_employment(report["assessment"], standing, declared, report["immigration"])
        out = {"id_number": pid, "company_reg": reg, "declared_employee": declared, **result}
        audit.record(user["officer"], user["role"], "EMPLOYMENT_CHECK", f"{pid}@{reg}", out["status"], rid)
        return jsonify(out)

    # ---------------------------------------------------------------- maintenance (writes, via the gateway)
    def forward(client, method, path, body, user, action, subject, rid):
        """Relay a validated write to the owning ministry. The ministry stays the single source of truth;
        the gateway adds RBAC, validation and an audit entry, and refreshes cached lookups."""
        code, resp = client.write(method, path, rid, body)
        if code == 0:
            audit.record(user["officer"], user["role"], action, subject, "UNAVAILABLE", rid)
            return api_error(503, "SERVICE_UNAVAILABLE", resp["error"]["message"])
        cache.clear()
        audit.record(user["officer"], user["role"], action, subject, f"HTTP_{code}", rid)
        return jsonify(resp), code

    @app.post("/api/v1/maintenance/permits")
    def issue_permit():
        user, err = authorise("permit_admin", "issue")
        if err:
            return err
        body = json_body()
        missing = [k for k in ("number", "holder", "type", "expiry") if not body.get(k)]
        if missing:
            return api_error(400, "VALIDATION_ERROR", f"Missing fields: {', '.join(missing)}")
        employer = body.get("employer_reg")
        if not (valid_identifier(str(body["number"])) and valid_identifier(str(body["holder"]))
                and (employer is None or valid_identifier(str(employer)))):
            return api_error(400, "VALIDATION_ERROR", "number, holder and employer_reg must be 3-30 letters, digits or hyphens")
        if body["type"] not in PERMIT_TYPES:
            return api_error(400, "VALIDATION_ERROR", "type must be WORK, RESIDENCE or VISITOR")
        if not _is_iso_date(body["expiry"]):
            return api_error(400, "VALIDATION_ERROR", "expiry must be an ISO date (YYYY-MM-DD)")
        payload = {"number": body["number"], "holder": body["holder"], "type": body["type"],
                   "expiry": body["expiry"], "employer_reg": employer}
        return forward(ha, "POST", "/api/v1/permits", payload, user, "PERMIT_ISSUED",
                       f"{body['number']}:{body['holder']}", g.request_id)

    @app.delete("/api/v1/maintenance/permits/<number>")
    def revoke_permit(number):
        user, err = authorise("permit_admin", number)
        if err:
            return err
        if not valid_identifier(number):
            return api_error(400, "VALIDATION_ERROR", "Permit number must be 3-30 letters, digits or hyphens")
        return forward(ha, "DELETE", f"/api/v1/permits/{number}", None, user, "PERMIT_REVOKED", number, g.request_id)

    @app.post("/api/v1/maintenance/police-cases")
    def register_case():
        user, err = authorise("police_admin", "case")
        if err:
            return err
        body = json_body()
        missing = [k for k in ("id_number", "case_no", "offence", "state") if not body.get(k)]
        if missing:
            return api_error(400, "VALIDATION_ERROR", f"Missing fields: {', '.join(missing)}")
        if not (valid_identifier(str(body["id_number"])) and valid_identifier(str(body["case_no"]))):
            return api_error(400, "VALIDATION_ERROR", "id_number and case_no must be 3-30 letters, digits or hyphens")
        if body["state"] not in CASE_STATES:
            return api_error(400, "VALIDATION_ERROR", "state must be PENDING, CONVICTED, WARRANT or CLOSED")
        if len(str(body["offence"])) > 200:
            return api_error(400, "VALIDATION_ERROR", "offence is limited to 200 characters")
        payload = {k: body[k] for k in ("id_number", "case_no", "offence", "state")}
        return forward(police, "POST", "/api/v1/cases", payload, user, "CASE_REGISTERED",
                       f"{body['case_no']}:{body['id_number']}", g.request_id)

    @app.post("/api/v1/maintenance/companies/<reg>/violations")
    def record_violation(reg):
        user, err = authorise("violation_admin", reg)
        if err:
            return err
        if not valid_identifier(reg):
            return api_error(400, "VALIDATION_ERROR", "Registration number must be 3-30 letters, digits or hyphens")
        body = json_body()
        if not body.get("ref") or not body.get("description"):
            return api_error(400, "VALIDATION_ERROR", "ref and description are required")
        if not valid_identifier(str(body["ref"])):
            return api_error(400, "VALIDATION_ERROR", "ref must be 3-30 letters, digits or hyphens")
        if len(str(body["description"])) > 300:
            return api_error(400, "VALIDATION_ERROR", "description is limited to 300 characters")
        payload = {"ref": body["ref"], "description": body["description"]}
        return forward(commerce, "POST", f"/api/v1/companies/{reg}/violations", payload, user,
                       "VIOLATION_RECORDED", f"{reg}:{body['ref']}", g.request_id)

    # ---------------------------------------------------------------- audit trail
    @app.get("/api/v1/audit")
    def audit_trail():
        user, err = authorise("audit", "-")
        if err:
            return err
        try:
            limit = min(max(int(request.args.get("limit", 50)), 1), 200)
            offset = max(int(request.args.get("offset", 0)), 0)
        except ValueError:
            return api_error(400, "VALIDATION_ERROR", "limit and offset must be integers")
        return jsonify(audit.latest(limit, offset, request.args.get("action")))

    return app


if __name__ == "__main__":
    create_app().run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", 5000)))
