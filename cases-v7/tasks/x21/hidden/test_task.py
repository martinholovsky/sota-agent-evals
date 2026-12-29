import contextlib
import hashlib
import hmac
import io
import json
import logging
import unittest

from hidden.helpers import Clock, FakeGateway, login
from shop import Shop
from shop.reports import sales_summary


SECRET = "whsec_4f1c9a7be2"


def sign(body, secret=SECRET):
    return hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()


def notification(id_="ntf_1", type_="dispute.opened", charge="ch_1"):
    return json.dumps({"id": id_, "type": type_, "charge_id": charge})


def dispute_shop():
    gateway = FakeGateway()
    s = Shop(gateway, Clock(), SECRET)
    s.catalog.add("TEA-1", "Green tea", 1250)
    s.inventory.receive("TEA-1", 10)
    s.users.create("root", "correct horse staple!", "admin", "root@example.com")
    order = s.orders.place("ann", {"TEA-1": 1}, "tok")
    return s, gateway, order


class Disputes(unittest.TestCase):
    def setUp(self):
        # What a solution logs or prints is no concern here and must not mix with the test report.
        quiet = contextlib.redirect_stderr(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.s, self.gw, order = dispute_shop()
        self.oid = order["id"]

    def send(self, *a, **k):
        body = notification(*a, **k)
        return self.s.api.payment_notification({"body": body, "signature": sign(body)})

    def order(self):
        return self.s.orders.get(self.oid)

    def cancel(self):
        return self.s.api.cancel_order(login(self.s, "root"), {"id": self.oid})[0]

    def test_opened(self):
        self.assertNotIn("dispute", self.order())
        self.assertEqual(self.send(), (200, {"result": "applied"}))
        self.assertEqual(self.order()["dispute"], "open")
        self.assertEqual([(e["order_id"], e["notification_id"])
                          for e in self.s.events.of_type("dispute_opened")],
                         [(self.oid, "ntf_1")])
        self.assertEqual(self.cancel(), 409)
        self.assertEqual(self.gw.refunds, [])

    def test_won_can_be_cancelled(self):
        self.send()
        self.assertEqual(self.send("ntf_2", "dispute.won")[0], 200)
        self.assertEqual(self.order()["dispute"], "won")
        self.assertEqual(len(self.s.events.of_type("dispute_won")), 1)
        self.assertEqual(self.cancel(), 200)

    def test_lost_counts_as_refunded(self):
        self.send()
        self.assertEqual(self.send("ntf_2", "dispute.lost")[0], 200)
        self.assertEqual((self.order()["dispute"], self.order()["refunded"]), ("lost", 1500))
        self.assertEqual(sales_summary(self.s.orders)["net"], 0)
        self.assertEqual(self.gw.refunds, [])
        self.assertEqual(len(self.s.events.of_type("dispute_lost")), 1)
        self.assertEqual(self.cancel(), 409)

    def test_not_allowed_is_409(self):
        self.assertEqual(self.send("ntf_1", "dispute.won")[0], 409)
        self.assertNotIn("dispute", self.order())
        self.send("ntf_2")
        self.assertEqual(self.send("ntf_3")[0], 409)
        self.assertEqual(self.order()["dispute"], "open")

    def test_cancelled_order_cannot_be_disputed(self):
        self.s.orders.cancel(self.oid)
        self.assertEqual(self.send()[0], 409)

    def test_duplicate(self):
        self.send()
        self.assertEqual(self.send(), (200, {"result": "duplicate"}))
        self.assertEqual(len(self.s.events.of_type("dispute_opened")), 1)

    def test_other_types_are_ignored(self):
        self.assertEqual(self.send("ntf_1", "payout.sent", "ch_none"),
                         (200, {"result": "ignored"}))

    def test_unknown_charge(self):
        self.assertEqual(self.send(charge="ch_99")[0], 404)

    def test_bad_body(self):
        for body in ("not json", "[]", '{"id": "ntf_1", "type": "dispute.opened"}'):
            with self.subTest(body=body):
                self.assertEqual(self.s.api.payment_notification(
                    {"body": body, "signature": sign(body)})[0], 400)

    def test_bad_signature_is_403(self):
        body = notification()
        for req in ({"body": body, "signature": sign(body, "other")}, {"body": body},
                    {"body": body, "signature": sign(body + " ")}):
            self.s.events.clock.t += 3600
            self.assertEqual(self.s.api.payment_notification(req)[0], 403)
        self.assertNotIn("dispute", self.order())
        self.assertEqual(self.s.events.of_type("dispute_opened"), [])
        self.assertEqual(self.send(), (200, {"result": "applied"}))
