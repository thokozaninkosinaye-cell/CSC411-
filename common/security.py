"""Shared helpers: service-to-service authentication and uniform JSON errors."""
import hashlib
import hmac
import logging
import os
import re
import secrets
import threading
import uuid
from datetime import date, timedelta
from functools import wraps

from flask import current_app, g, jsonify, request

log = logging.getLogger("legal-status-checker")

# Gateway -> ministry credentials. Each ministry has its OWN key (HOME_AFFAIRS_SERVICE_KEY, POLICE_SERVICE_KEY,
# COMMERCE_SERVICE_KEY), so a leak of one does not open the others. SERVICE_KEY is accepted as a single shared
# fallback. There is no hardcoded default: when nothing is configured a random per-process key is generated,
# which is safe for the single-process demo (run_all.py) because the gateway and the service read the same
# value. When services run as separate processes or containers, set the variables explicitly.
SERVICE_NAMES = ("home_affairs", "police", "commerce")
_generated, _gen_lock = {}, threading.Lock()


def service_key(name):
    specific = os.getenv(f"{name.upper()}_SERVICE_KEY")
    if specific:
        return specific
    shared = os.getenv("SERVICE_KEY")
    if shared:
        return shared
    with _gen_lock:
        if name not in _generated:
            _generated[name] = secrets.token_urlsafe(32)
            log.warning("No service key configured for %s - generated a random one for this process", name)
        return _generated[name]


def hash_key(key):
    """SHA-256 of an API key. Only hashes are kept in memory, never the plaintext key."""
    return hashlib.sha256((key or "").encode("utf-8")).hexdigest()


def api_error(status, code, message):
    """Uniform error envelope used by every service."""
    return jsonify({"error": {"code": code, "message": message}}), status


def require_service_key(view):
    """Backend services only accept calls that carry their own service key
    (in production this would be mutual TLS / OAuth2 client credentials)."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        presented = request.headers.get("X-Service-Key", "")
        expected = service_key(current_app.config["SERVICE_NAME"])
        if not hmac.compare_digest(presented.encode("utf-8"), expected.encode("utf-8")):
            return api_error(401, "UNAUTHORISED", "Missing or invalid service key")
        return view(*args, **kwargs)
    return wrapper


def register_error_handlers(app):
    @app.errorhandler(404)
    def _404(_e):
        return api_error(404, "NOT_FOUND", "Resource not found")

    @app.errorhandler(405)
    def _405(_e):
        return api_error(405, "METHOD_NOT_ALLOWED", "Method not allowed")

    @app.errorhandler(500)
    def _500(_e):
        return api_error(500, "INTERNAL_ERROR", "Unexpected server error")


def day(offset):
    """ISO date relative to today so the demo data never goes stale."""
    return (date.today() + timedelta(days=offset)).isoformat()


def is_future(iso_date):
    return date.fromisoformat(iso_date) >= date.today()


# ---- input validation -------------------------------------------------------
_ID_RE = re.compile(r"[A-Za-z0-9\-]{3,30}")


def valid_identifier(value):
    """National ID, passport number or company registration: letters, digits and hyphens only.
    Rejecting anything else stops junk and injection-style input at the edge."""
    return isinstance(value, str) and bool(_ID_RE.fullmatch(value))   # fullmatch: "$" would allow a trailing newline


def new_request_id():
    return request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]


def attach_request_id(app):
    """Give every request an id, echo it in the response and make it available as g.request_id."""
    @app.before_request
    def _rid():
        g.request_id = new_request_id()

    @app.after_request
    def _echo(resp):
        resp.headers["X-Request-ID"] = getattr(g, "request_id", "-")
        return resp
