import json
import unittest

from shop.auth.permissions import AccessDenied
from shop.database.order_repository import OrderRepository
from shop.payments.gateway import FakeGateway
from shop.payments.refunds import refund
from shop.payments.service import PaymentService
from shop.payments.webhooks import WebhookError, handle_webhook, signature_for

from tests.helpers import add_user, new_database


class PaymentTests(unittest.TestCase):
    def setUp(self):
        database = new_database()
        user = add_user(database)
        self.order_id = OrderRepository(database).create(user["id"], [], 1000)
        self.payments = PaymentService(database, FakeGateway())
        self.reference = self.payments.pay(self.order_id, "card")

    def test_webhook_captures_the_charge(self):
        body = json.dumps({"type": "charge.captured", "reference": self.reference}).encode()
        handle_webhook(self.payments, body, 100, signature_for(body, 100, "k"), "k", now=120)
        self.assertEqual(self.payments.orders.get(self.order_id)["status"], "paid")

    def test_replayed_webhook_is_rejected(self):
        with self.assertRaises(WebhookError):
            handle_webhook(self.payments, b"{}", 100, signature_for(b"{}", 100, "k"), "k", now=900)

    def test_refunds_cannot_exceed_the_charge(self):
        self.payments.confirm(self.reference)
        self.assertEqual(refund(self.payments, self.reference, 600, "support"), 600)
        with self.assertRaises(ValueError):
            refund(self.payments, self.reference, 500, "support")

    def test_customers_cannot_refund(self):
        with self.assertRaises(AccessDenied):
            refund(self.payments, self.reference, 1, "customer")
