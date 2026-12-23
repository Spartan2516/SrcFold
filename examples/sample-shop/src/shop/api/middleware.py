"""Code that runs around every handler."""

from shop.api.errors import to_response
from shop.api.router import Handler, Request
from shop.auth.service import AuthService


def with_authentication(auth: AuthService):
    """Attach the user when a bearer token is present; reject invalid tokens."""

    def middleware(handler: Handler) -> Handler:
        def wrapped(request: Request) -> object:
            scheme, _, token = request.headers.get("Authorization", "").partition(" ")
            if scheme == "Bearer":
                request.user = auth.authenticate(token)
            return handler(request)

        return wrapped

    return middleware


def with_error_handling(handler: Handler) -> Handler:
    def wrapped(request: Request) -> object:
        try:
            return handler(request)
        except Exception as error:
            return to_response(error)

    return wrapped
