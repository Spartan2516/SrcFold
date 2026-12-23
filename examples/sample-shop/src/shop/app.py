"""Application entry point: builds every service and the router."""

from shop.api.auth_routes import register_auth_routes
from shop.api.catalog_routes import register_catalog_routes
from shop.api.middleware import with_authentication, with_error_handling
from shop.api.payment_routes import register_payment_routes
from shop.api.rate_limit import RateLimiter
from shop.api.router import Router
from shop.api.user_routes import register_user_routes
from shop.auth.service import AuthService
from shop.config.settings import Settings, load_settings
from shop.database.connection import Database
from shop.database.migrations import migrate
from shop.payments.gateway import FakeGateway
from shop.payments.service import PaymentService


def create_app(settings: Settings | None = None) -> Router:
    settings = settings or load_settings()
    database = Database(settings.database_path)
    migrate(database)
    auth = AuthService(database, settings)
    payments = PaymentService(database, FakeGateway())
    router = Router(limiter=RateLimiter())
    router.use(with_error_handling)
    router.use(with_authentication(auth))
    register_auth_routes(router, auth)
    register_user_routes(router, database)
    register_catalog_routes(router, database)
    register_payment_routes(router, payments, settings)
    router.add("GET", "/health", lambda request: {"status": "ok"})
    return router
