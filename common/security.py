"""Shared helpers: service-to-service authentication and uniform JSON errors."""
import os
from datetime import date, timedelta
from functools import wraps

from flask import jsonify, request

SERVICE_KEY = os.getenv("SERVICE_KEY", "dev-service-key")


def api_error(status, code, message):
    """Uniform error envelope used by every service."""
    return jsonify({"error": {"code": code, "message": message}}), status


def require_service_key(view):
    """Backend services only accept calls that carry the shared service key
    (in production this would be mutual TLS / OAuth2 client credentials)."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if request.headers.get("X-Service-Key") != SERVICE_KEY:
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
