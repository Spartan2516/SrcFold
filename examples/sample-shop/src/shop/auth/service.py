"""Sign-in, token refresh and sign-out."""

import secrets

from shop.auth.passwords import check_password, hash_password
from shop.auth.tokens import TokenError, issue_token, verify_token
from shop.config.settings import Settings
from shop.database.connection import Database
from shop.database.user_repository import UserRepository


class AuthService:
    def __init__(self, database: Database, settings: Settings) -> None:
        self._users = UserRepository(database)
        self._settings = settings

    def register(self, email: str, password: str) -> int:
        return self._users.create(email.strip().lower(), hash_password(password))

    def login(self, email: str, password: str) -> str:
        user = self._users.by_email(email.strip().lower())
        if user is None or not check_password(password, user["password_hash"]):
            raise TokenError("unknown email or wrong password")
        return self._start_session(user["id"], user["role"])

    def authenticate(self, token: str) -> dict:
        claims = verify_token(token, self._settings.signing_key)
        if self._users.session_revoked(claims["sid"]):
            raise TokenError("session revoked")
        return claims

    def refresh(self, token: str) -> str:
        claims = self.authenticate(token)
        self._users.revoke_session(claims["sid"])
        return self._start_session(claims["sub"], claims["role"])

    def logout(self, token: str) -> None:
        self._users.revoke_session(self.authenticate(token)["sid"])

    def _start_session(self, user_id: int, role: str) -> str:
        session_id = secrets.token_hex(8)
        self._users.add_session(session_id, user_id)
        claims = {"sub": user_id, "role": role, "sid": session_id}
        lifetime = self._settings.token_lifetime_seconds
        return issue_token(claims, self._settings.signing_key, lifetime)
