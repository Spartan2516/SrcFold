import unittest

from shop.catalog.inventory import OutOfStock
from shop.notifications.email import Mailer
from shop.orders.cart import Cart
from shop.orders.checkout import check_out
from shop.payments.gateway import FakeGateway
from shop.payments.service import PaymentService

from tests.helpers import add_product, add_user, new_database


class CheckoutTests(unittest.TestCase):
    def setUp(self):
        self.database = new_database()
        self.user = add_user(self.database)
        self.payments = PaymentService(self.database, FakeGateway())
        self.mailer = Mailer("shop@example.com")

    def test_sends_a_receipt(self):
        cart = Cart(discount_percent=10)
        cart.add(add_product(self.database), 2)
        check_out(self.database, self.payments, self.mailer, cart, self.user, "card")
        self.assertIn("€8.10", self.mailer.outbox[0]["body"])

    def test_rejects_missing_stock(self):
        cart = Cart()
        cart.add(add_product(self.database, stock=1), 2)
        with self.assertRaises(OutOfStock):
            check_out(self.database, self.payments, self.mailer, cart, self.user, "card")
