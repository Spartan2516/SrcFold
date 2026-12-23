"""Endpoints for the signed-in user."""

from shop.api.router import Request, Router
from shop.auth.permissions import require
from shop.auth.tokens import TokenError
from shop.database.connection import Database
from shop.users.profile import ProfileService


def register_user_routes(router: Router, database: Database) -> None:
    profiles = ProfileService(database)

    def current_user(request: Request) -> dict:
        if request.user is None:
            raise TokenError("sign in first")
        return request.user

    def show(request: Request) -> dict:
        return profiles.get(current_user(request)["sub"])

    def rename(request: Request) -> dict:
        user = current_user(request)
        require(user["role"], "profile:write")
        return profiles.rename(user["sub"], request.body["display_name"])

    router.add("GET", "/profile", show)
    router.add("PATCH", "/profile", rename)
