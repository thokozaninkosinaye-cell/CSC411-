"""HTTP clients for the three ministry services, with timeout, one retry and a
tiny circuit breaker so one failing ministry never blocks the whole gateway."""
import threading
import time

import requests


class ServiceClient:
    def __init__(self, name, base_url, service_key, timeout=3.0):
        self.name, self.base_url, self.key, self.timeout = name, base_url.rstrip("/"), service_key, timeout
        self._fails, self._open_until, self._lock = 0, 0.0, threading.Lock()

    def get(self, path):
        """Returns (http_status, json). http_status 0 = service unavailable."""
        if time.time() < self._open_until:
            return 0, {"error": {"code": "CIRCUIT_OPEN", "message": f"{self.name} temporarily disabled"}}
        for attempt in (1, 2):
            try:
                r = requests.get(self.base_url + path, headers={"X-Service-Key": self.key}, timeout=self.timeout)
                with self._lock:
                    self._fails = 0
                return r.status_code, r.json()
            except (requests.RequestException, ValueError):
                continue
        with self._lock:
            self._fails += 1
            if self._fails >= 3:
                self._open_until = time.time() + 15
        return 0, {"error": {"code": "SERVICE_UNAVAILABLE", "message": f"{self.name} did not respond"}}

    def health(self):
        try:
            return requests.get(self.base_url + "/health", timeout=1.5).status_code == 200
        except requests.RequestException:
            return False
