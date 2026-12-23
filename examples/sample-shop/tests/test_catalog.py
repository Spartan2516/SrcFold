import unittest

from shop.catalog.search import search_products
from shop.database.pagination import fetch_page

from tests.helpers import add_product, new_database


class CatalogTests(unittest.TestCase):
    def test_search_needs_every_word(self):
        database = new_database()
        add_product(database, "Green tea")
        add_product(database, "Black tea")
        self.assertEqual([p["name"] for p in search_products(database, "tea green")], ["Green tea"])

    def test_pages_follow_each_other(self):
        database = new_database()
        for number in range(3):
            add_product(database, f"Item {number}")
        first = fetch_page(database, "products", limit=2)
        second = fetch_page(database, "products", after=first["next"], limit=2)
        self.assertEqual(len(first["items"]), 2)
        self.assertEqual([p["name"] for p in second["items"]], ["Item 2"])
