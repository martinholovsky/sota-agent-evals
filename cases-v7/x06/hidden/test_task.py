import unittest

from hidden.helpers import login, make_shop
from shop.orders import OrderError
from shop.payments import GatewayError
from shop.reports import sales_summary


class PartialRefund(unittest.TestCase):
    def setUp(self):
        self.s, self.gw, self.clock = make_shop()
        self.root = login(self.s, "root")
        self.o = self.s.orders.place("ann", {"TEA-1": 2}, "tok")       # total 3000
        self.oid = self.o["id"]

    def refund(self, amount, reason="chipped", who=None):
        return self.s.api.refund_order(who or self.root,
                                       {"id": self.oid, "amount": amount, "reason": reason})

    def test_new_order_has_no_refunds(self):
        self.assertEqual(self.o["refunds"], [])
        self.assertEqual(self.o["refunded"], 0)

    def test_partial_refund(self):
        self.clock.t += 60
        code, body = self.refund(1000)
        self.assertEqual(code, 200)
        o = body["order"]
        self.assertEqual((o["status"], o["refunded"]), ("paid", 1000))
        self.assertEqual(o["refunds"], [{"amount": 1000, "reason": "chipped", "at": self.clock.t}])
        self.assertEqual(self.gw.refunds, [(self.o["charge_id"], 1000)])
        self.assertEqual(self.s.inventory.available("TEA-1"), 8)
        self.assertEqual(self.s.orders.get(self.oid)["refunded"], 1000)

    def test_refund_down_to_zero(self):
        self.s.orders.refund(self.oid, 1000, "late")
        self.clock.t += 3600
        o = self.s.orders.refund(self.oid, 2000, "never came")
        self.assertEqual((o["status"], o["refunded"]), ("refunded", 3000))
        self.assertEqual([r["amount"] for r in o["refunds"]], [1000, 2000])
        with self.assertRaises(OrderError):
            self.s.orders.refund(self.oid, 1, "more")
        self.assertEqual(self.s.api.cancel_order(self.root, {"id": self.oid})[0], 409)

    def test_more_than_what_is_left(self):
        self.assertEqual(self.refund(3001)[0], 409)
        self.assertEqual(self.refund(2500)[0], 200)
        self.clock.t += 3600
        self.assertEqual(self.refund(501)[0], 409)
        self.assertEqual(self.s.orders.get(self.oid)["refunded"], 2500)
        self.assertEqual(self.gw.refunds, [(self.o["charge_id"], 2500)])

    def test_events(self):
        n = len(self.s.events.events)
        self.refund(700, "late")
        evs = self.s.events.events[n:]
        self.assertEqual([e["type"] for e in evs], ["payment_refunded", "order_refunded"])
        self.assertEqual((evs[1]["order_id"], evs[1]["amount"], evs[1]["reason"]),
                         (self.oid, 700, "late"))

    def test_cancel_after_partial_refund(self):
        self.refund(1000)
        self.clock.t += 3600
        code, body = self.s.api.cancel_order(self.root, {"id": self.oid})
        self.assertEqual(code, 200)
        o = body["order"]
        self.assertEqual((o["status"], o["refunded"]), ("cancelled", 3000))
        self.assertEqual([r["amount"] for r in o["refunds"]], [1000])
        self.assertEqual([a for _, a in self.gw.refunds], [1000, 2000])
        self.assertEqual(self.s.inventory.available("TEA-1"), 10)
        self.assertEqual(self.refund(1)[0], 409)

    def test_provider_turns_it_down(self):
        real = self.gw.refund

        def down(charge_id, amount):
            raise GatewayError("try later")
        self.gw.refund = down
        before, n = self.s.orders.get(self.oid), len(self.s.events.events)
        self.assertEqual(self.refund(1000)[0], 409)
        self.assertEqual(self.s.orders.get(self.oid), before)
        self.assertEqual([e for e in self.s.events.events[n:]
                          if e["type"] in ("payment_refunded", "order_refunded")], [])
        self.gw.refund = real
        self.clock.t += 3600
        self.assertEqual(self.refund(3000)[0], 200)

    def test_permission(self):
        self.assertEqual(self.refund(100, who=login(self.s, "ann"))[0], 403)
        self.assertEqual(self.gw.refunds, [])

    def test_bad_input(self):
        for amount in (0, -5, 1.5, "100", True, None):
            self.clock.t += 3600
            self.assertEqual(self.refund(amount)[0], 400, amount)
        for reason in ("", "   ", None, 7):
            self.clock.t += 3600
            self.assertEqual(self.refund(100, reason)[0], 400, reason)
        self.assertEqual(self.gw.refunds, [])

    def test_unknown_order(self):
        self.assertEqual(self.s.api.refund_order(
            self.root, {"id": "O99999", "amount": 1, "reason": "x"})[0], 404)
        with self.assertRaises(KeyError):
            self.s.orders.refund("O99999", 1, "x")

    def test_summary(self):
        self.refund(1000)
        self.assertEqual(sales_summary(self.s.orders),
                         {"orders": 1, "gross": 3000, "refunded": 1000, "net": 2000})
