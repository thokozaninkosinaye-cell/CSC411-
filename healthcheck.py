"""Container health probe: exit 0 when the local listener answers 200. Used by docker compose."""
import os
import ssl
import sys
import urllib.request

tls = bool(os.environ.get("TLS_CERT"))
url = f"{'https' if tls else 'http'}://127.0.0.1:{os.environ['PORT']}{os.environ.get('HEALTH_PATH', '/health')}"
# probing our own listener on loopback, so certificate hostname checking adds nothing here
ctx = ssl._create_unverified_context() if tls else None
try:
    sys.exit(0 if urllib.request.urlopen(url, timeout=3, context=ctx).status == 200 else 1)
except Exception:
    sys.exit(1)
