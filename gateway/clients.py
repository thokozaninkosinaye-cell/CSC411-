"""HTTP clients for the three ministry services, with timeout, retry (reads only) and a
tiny circuit breaker so one failing ministry never blocks the whole gateway."""
import threading
import time

import requests

FAILURE_THRESHOLD = 3
OPEN_SECONDS = 15


class ServiceClient:
    def __init__(self, name, base_url, service_key, timeout=3.0, verify=True):
        self.name, self.base_url, self.key = name, base_url.rstrip("/"), service_key
        self.timeout, self.verify = timeout, verify          # verify: True, False or path to a CA bundle
        self._fails, self._open_until, self._lock = 0, 0.0, threading.Lock()

    # ---- circuit breaker bookkeeping ----
    def _is_open(self):
        return time.time() < self._open_until

    def _success(self):
        with self._lock:
            self._fails = 0

    def _failure(self):
        with self._lock:
            self._fails += 1
            if self._fails >= FAILURE_THRESHOLD:
                self._open_until = time.time() + OPEN_SECONDS

    def _headers(self, request_id):
        headers = {"X-Service-Key": self.key}
        if request_id:
            headers["X-Request-ID"] = request_id
        return headers

    def _open_result(self):
        return 0, {"error": {"code": "CIRCUIT_OPEN", "message": f"{self.name} temporarily disabled"}}

    def _unavailable(self):
        return 0, {"error": {"code": "SERVICE_UNAVAILABLE", "message": f"{self.name} did not respond"}}

    # ---- calls ----
    def get(self, path, request_id=None):
        """Returns (http_status, json). http_status 0 = service unavailable. Reads are retried once."""
        if self._is_open():
            return self._open_result()
        for _attempt in (1, 2):
            try:
                r = requests.get(self.base_url + path, headers=self._headers(request_id),
                                 timeout=self.timeout, verify=self.verify)
                body = r.json()
                self._success()
                return r.status_code, body
            except (requests.RequestException, ValueError):
                continue
        self._failure()
        return self._unavailable()

    def write(self, method, path, request_id=None, json_body=None):
        """POST/DELETE. Writes are NOT retried: a retry after a lost response could apply the change twice."""
        if self._is_open():
            return self._open_result()
        try:
            r = requests.request(method, self.base_url + path, headers=self._headers(request_id),
                                 json=json_body, timeout=self.timeout, verify=self.verify)
            body = r.json()
            self._success()
            return r.status_code, body
        except (requests.RequestException, ValueError):
            self._failure()
            return self._unavailable()

    def health(self):
        try:
            return requests.get(self.base_url + "/health", timeout=1.5, verify=self.verify).status_code == 200
        except requests.RequestException:
            return False
