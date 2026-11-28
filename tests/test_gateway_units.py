"""Unit tests for the gateway's small building blocks (no servers)."""
import time
import unittest

from gateway.app import RateLimiter, TTLCache


class TTLCacheTests(unittest.TestCase):
    def test_hit_then_expiry(self):
        c = TTLCache(ttl=0.05)
        c.put("k", 1)
        self.assertEqual(c.get("k"), 1)
        time.sleep(0.08)
        self.assertIsNone(c.get("k"))

    def test_zero_ttl_disables_caching(self):
        c = TTLCache(ttl=0)
        c.put("k", 1)
        self.assertIsNone(c.get("k"))

    def test_clear(self):
        c = TTLCache(ttl=30)
        c.put("a", 1); c.put("b", 2)
        c.clear()
        self.assertIsNone(c.get("a"))
        self.assertIsNone(c.get("b"))


class RateLimiterTests(unittest.TestCase):
    def test_blocks_after_limit_and_is_per_caller(self):
        r = RateLimiter(limit=2, window=60)
        self.assertTrue(r.allow("a")); self.assertTrue(r.allow("a"))
        self.assertFalse(r.allow("a"))
        self.assertTrue(r.allow("b"))                            # another caller is unaffected

    def test_window_slides(self):
        r = RateLimiter(limit=1, window=0.1)
        self.assertTrue(r.allow("a"))
        self.assertFalse(r.allow("a"))
        time.sleep(0.15)
        self.assertTrue(r.allow("a"))


if __name__ == "__main__":
    unittest.main()
