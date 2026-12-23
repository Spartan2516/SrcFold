import unittest

from shop.auth.tokens import TokenError, issue_token, verify_token


class TokenTests(unittest.TestCase):
    def test_round_trip(self):
        token = issue_token({"sub": 7}, "k", lifetime=60, now=1000)
        self.assertEqual(verify_token(token, "k", now=1059)["sub"], 7)

    def test_expired_token_is_rejected(self):
        token = issue_token({"sub": 7}, "k", lifetime=60, now=1000)
        with self.assertRaises(TokenError):
            verify_token(token, "k", now=1060)

    def test_forged_token_is_rejected(self):
        with self.assertRaises(TokenError):
            verify_token(issue_token({"sub": 7}, "other", lifetime=60), "k")
