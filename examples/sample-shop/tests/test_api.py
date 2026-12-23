import unittest

from shop.api.rate_limit import RateLimiter
from shop.api.router import Request
from shop.app import create_app
from shop.config.settings import Settings


class ApiTests(unittest.TestCase):
    def test_profile_needs_a_token(self):
        app = create_app(Settings())
        account = {"email": "ada@example.com", "password": "correct horse"}
        self.assertEqual(app.dispatch(Request("GET", "/profile")).status, 401)
        app.dispatch(Request("POST", "/register", account))
        token = app.dispatch(Request("POST", "/login", account)).body["token"]
        headers = {"Authorization": f"Bearer {token}"}
        response = app.dispatch(Request("GET", "/profile", headers=headers))
        self.assertEqual(response.body["email"], "ada@example.com")

    def test_rate_limit_resets_with_the_window(self):
        now = [0.0]
        limits = {"default": {"requests": 1, "window_seconds": 10}}
        limiter = RateLimiter(limits, clock=lambda: now[0])
        self.assertTrue(limiter.allow("a", "/"))
        self.assertFalse(limiter.allow("a", "/"))
        now[0] = 10.0
        self.assertTrue(limiter.allow("a", "/"))
