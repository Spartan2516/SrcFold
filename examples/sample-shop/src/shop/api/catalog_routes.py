"""Endpoints for browsing products."""

from shop.api.router import Request, Router
from shop.catalog.search import search_products
from shop.database.connection import Database
from shop.database.pagination import fetch_page


def register_catalog_routes(router: Router, database: Database) -> None:
    def browse(request: Request) -> dict:
        after = int(request.body.get("after", 0))
        return fetch_page(database, "products", after, int(request.body.get("limit", 20)))

    def search(request: Request) -> list[dict]:
        return search_products(database, request.body.get("q", ""))

    router.add("GET", "/products", browse)
    router.add("GET", "/products/search", search)
