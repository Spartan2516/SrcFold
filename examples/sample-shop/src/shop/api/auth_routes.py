"""Endpoints for signing in and out."""

from shop.api.router import Request, Router
from shop.auth import AuthService


def register_auth_routes(router: Router, auth: AuthService) -> None:
    def bearer(request: Request) -> str:
        return request.headers.get("Authorization", "").removeprefix("Bearer ")

    def register(request: Request) -> dict:
        return {"id": auth.register(request.body["email"], request.body["password"])}

    def login(request: Request) -> dict:
        return {"token": auth.login(request.body["email"], request.body["password"])}

    router.add("POST", "/register", register)
    router.add("POST", "/login", login)
    router.add("POST", "/token/refresh", lambda request: {"token": auth.refresh(bearer(request))})
    router.add("POST", "/logout", lambda request: auth.logout(bearer(request)))
