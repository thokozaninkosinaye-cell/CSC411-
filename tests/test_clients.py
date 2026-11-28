"""Unit tests for ServiceClient: timeout/retry, circuit breaker opening, half-open recovery.
requests.get is mocked, so these tests need no network and run instantly."""
import time
import unittest
from unittest import mock

import requests

from gateway.clients import ServiceClient


def ok_response(payload=None, status=200):
    r = mock.Mock()
    r.status_code = status
    r.json.return_value = payload or {"ok": True}
    return r


class CircuitBreakerTests(unittest.TestCase):
    def client(self):
        return ServiceClient("test-svc", "http://svc.invalid", "k", timeout=0.1)

    def test_success_returns_status_and_body(self):
        with mock.patch("requests.get", return_value=ok_response({"a": 1})) as g:
            code, body = self.client().get("/x")
        self.assertEqual((code, body), (200, {"a": 1}))
        self.assertEqual(g.call_args.kwargs["headers"]["X-Service-Key"], "k")

    def test_request_id_is_forwarded(self):
        with mock.patch("requests.get", return_value=ok_response()) as g:
            self.client().get("/x", request_id="trace-1")
        self.assertEqual(g.call_args.kwargs["headers"]["X-Request-ID"], "trace-1")

    def test_one_retry_then_give_up(self):
        with mock.patch("requests.get", side_effect=requests.ConnectionError) as g:
            code, body = self.client().get("/x")
        self.assertEqual(code, 0)
        self.assertEqual(body["error"]["code"], "SERVICE_UNAVAILABLE")
        self.assertEqual(g.call_count, 2)                      # first attempt + exactly one retry

    def test_retry_can_succeed(self):
        with mock.patch("requests.get", side_effect=[requests.Timeout, ok_response()]) as g:
            code, _ = self.client().get("/x")
        self.assertEqual(code, 200)
        self.assertEqual(g.call_count, 2)

    def test_circuit_opens_after_three_failed_calls(self):
        c = self.client()
        with mock.patch("requests.get", side_effect=requests.ConnectionError) as g:
            for _ in range(3):
                self.assertEqual(c.get("/x")[1]["error"]["code"], "SERVICE_UNAVAILABLE")
            self.assertEqual(g.call_count, 6)                  # 3 calls x (attempt + retry)
            code, body = c.get("/x")                           # circuit is now open
        self.assertEqual(code, 0)
        self.assertEqual(body["error"]["code"], "CIRCUIT_OPEN")
        self.assertEqual(g.call_count, 6)                      # fast-fail: no network call made

    def test_two_failures_do_not_open_circuit(self):
        c = self.client()
        with mock.patch("requests.get", side_effect=requests.ConnectionError):
            c.get("/x"); c.get("/x")
        with mock.patch("requests.get", return_value=ok_response()):
            self.assertEqual(c.get("/x")[0], 200)

    def test_success_resets_failure_count(self):
        c = self.client()
        with mock.patch("requests.get", side_effect=requests.ConnectionError):
            c.get("/x"); c.get("/x")
        with mock.patch("requests.get", return_value=ok_response()):
            c.get("/x")                                        # success -> counter back to zero
        with mock.patch("requests.get", side_effect=requests.ConnectionError):
            c.get("/x"); c.get("/x")                           # two more failures: still closed
            self.assertEqual(c.get("/x")[1]["error"]["code"], "SERVICE_UNAVAILABLE")

    def test_circuit_recovers_after_cool_down(self):
        c = self.client()
        with mock.patch("requests.get", side_effect=requests.ConnectionError):
            for _ in range(3):
                c.get("/x")
            self.assertEqual(c.get("/x")[1]["error"]["code"], "CIRCUIT_OPEN")
        c._open_until = time.time() - 1                        # simulate the 15 s cool-down elapsing
        with mock.patch("requests.get", return_value=ok_response()):
            self.assertEqual(c.get("/x")[0], 200)

    def test_non_json_body_counts_as_failure(self):
        bad = mock.Mock(status_code=200)
        bad.json.side_effect = ValueError
        with mock.patch("requests.get", return_value=bad):
            code, body = self.client().get("/x")
        self.assertEqual(code, 0)

    def test_http_error_statuses_are_passed_through_not_failures(self):
        c = self.client()
        with mock.patch("requests.get", return_value=ok_response({"error": {}}, status=404)):
            for _ in range(5):
                self.assertEqual(c.get("/x")[0], 404)          # a 404 is a valid answer: breaker stays closed

    def test_write_sends_json_once_and_is_never_retried(self):
        c = self.client()
        with mock.patch("requests.request", side_effect=requests.Timeout) as m:
            code, body = c.write("POST", "/x", "rid-1", {"a": 1})
        self.assertEqual((code, body["error"]["code"]), (0, "SERVICE_UNAVAILABLE"))
        self.assertEqual(m.call_count, 1)                       # a retry could apply the change twice
        self.assertEqual(m.call_args.kwargs["json"], {"a": 1})
        self.assertEqual(m.call_args.kwargs["headers"]["X-Request-ID"], "rid-1")

    def test_write_success_and_passthrough_of_error_statuses(self):
        c = self.client()
        with mock.patch("requests.request", return_value=ok_response({"made": True}, status=201)):
            self.assertEqual(c.write("POST", "/x", None, {}), (201, {"made": True}))
        with mock.patch("requests.request", return_value=ok_response({"error": {}}, status=409)):
            self.assertEqual(c.write("DELETE", "/x")[0], 409)

    def test_failed_writes_also_open_the_circuit(self):
        c = self.client()
        with mock.patch("requests.request", side_effect=requests.ConnectionError):
            for _ in range(3):
                c.write("POST", "/x", None, {})
            self.assertEqual(c.write("POST", "/x", None, {})[1]["error"]["code"], "CIRCUIT_OPEN")
        with mock.patch("requests.get", return_value=ok_response()) as g:
            self.assertEqual(c.get("/y")[1]["error"]["code"], "CIRCUIT_OPEN")   # reads share the same breaker
            g.assert_not_called()

    def test_tls_verify_option_is_passed_to_requests(self):
        c = ServiceClient("svc", "https://svc.invalid", "k", verify="/certs/cert.pem")
        with mock.patch("requests.get", return_value=ok_response()) as g:
            c.get("/x")
        self.assertEqual(g.call_args.kwargs["verify"], "/certs/cert.pem")
        with mock.patch("requests.request", return_value=ok_response()) as r:
            c.write("POST", "/x")
        self.assertEqual(r.call_args.kwargs["verify"], "/certs/cert.pem")

    def test_health_true_false(self):
        c = self.client()
        with mock.patch("requests.get", return_value=mock.Mock(status_code=200)):
            self.assertTrue(c.health())
        with mock.patch("requests.get", side_effect=requests.ConnectionError):
            self.assertFalse(c.health())


if __name__ == "__main__":
    unittest.main()
