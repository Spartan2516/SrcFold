"""Request routing."""

from collections.abc import Callable
from dataclasses import dataclass, field

from shop.api.rate_limit import RateLimiter

Handler = Callable[["Request"], object]


@dataclass
class Request:
    method: str
    path: str
    body: dict = field(default_factory=dict)
    raw: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)
    user: dict | None = None
    client: str = "local"


@dataclass
class Response:
    status: int
    body: object


class Router:
    def __init__(self, limiter: RateLimiter) -> None:
        self._routes: dict[tuple[str, str], Handler] = {}
        self._middleware: list[Callable[[Handler], Handler]] = []
        self._limiter = limiter

    def add(self, method: str, path: str, handler: Handler) -> None:
        self._routes[method, path] = handler

    def use(self, middleware: Callable[[Handler], Handler]) -> None:
        self._middleware.append(middleware)

    def dispatch(self, request: Request) -> Response:
        handler = self._routes.get((request.method, request.path))
        if handler is None:
            return Response(404, {"error": "not found"})
        if not self._limiter.allow(request.client, request.path):
            return Response(429, {"error": "too many requests"})
        for middleware in reversed(self._middleware):
            handler = middleware(handler)
        result = handler(request)
        return result if isinstance(result, Response) else Response(200, result)
