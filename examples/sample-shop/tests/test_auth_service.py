import unittest

from shop.auth.service import AuthService
from shop.auth.tokens import TokenError
from shop.config.settings import Settings

from tests.helpers import new_database


class AuthServiceTests(unittest.TestCase):
    def setUp(self):
        self.auth = AuthService(new_database(), Settings())
        self.auth.register("Ada@example.com", "correct horse")

    def test_login_ignores_case_of_email(self):
        token = self.auth.login("ada@example.com", "correct horse")
        self.assertEqual(self.auth.authenticate(token)["role"], "customer")

    def test_refresh_revokes_the_old_token(self):
        old = self.auth.login("ada@example.com", "correct horse")
        self.auth.authenticate(self.auth.refresh(old))
        with self.assertRaises(TokenError):
            self.auth.authenticate(old)
