import unittest

from hidden.helpers import Clock, FakeGateway, login
from shop import Shop
from shop.carrier import CarrierError


class FakeCarrier:
    """300 cents plus 50 per unit."""
    def __init__(self, down=False):
        self.down = down
        self.calls = []

    def rate(self, postcode, units):
        self.calls.append((postcode, units))
        if self.down:
            raise CarrierError("carrier unreachable")
        return 300 + 50 * units


def carrier_shop(down=False):
    gateway, carrier = FakeGateway(), FakeCarrier(down)
    s = Shop(gateway, Clock(), carrier)
    s.catalog.add("TEA-1", "Green tea", 1250)
    s.catalog.add("MUG-1", "Mug", 800)
    s.inventory.receive("TEA-1", 10)
    s.inventory.receive("MUG-1", 5)
    s.users.create("ann", "correct horse battery", "customer", "ann@example.com")
    return s, gateway, carrier


class Delivery(unittest.TestCase):
    def setUp(self):
        self.s, self.gw, self.carrier = carrier_shop()
        self.ann = login(self.s, "ann")

    def place(self, **req):
        return self.s.api.place_order(self.ann, dict({"items": {"TEA-1": 2, "MUG-1": 1},
                                                      "token": "tok"}, **req))

    def test_delivery_fee_is_added_after_tax(self):
        code, body = self.place(postcode="1011 AB")
        self.assertEqual(code, 201)
        o = body["order"]
        self.assertEqual(o["quote"], {"subtotal": 3300, "discount": 0, "tax": 660,
                                      "delivery": 450, "total": 4410})
        self.assertEqual(o["postcode"], "1011 AB")
        self.assertEqual(self.gw.charges, {o["charge_id"]: 4410})
        self.assertIn(("1011 AB", 3), self.carrier.calls)

    def test_coupon_does_not_touch_the_fee(self):
        q = self.place(postcode="1011 AB", coupon="TEN")[1]["order"]["quote"]
        self.assertEqual(q, {"subtotal": 3300, "discount": 330, "tax": 594,
                             "delivery": 450, "total": 4014})

    def test_pickup_is_unchanged(self):
        for req in ({}, {"postcode": None}):
            code, body = self.place(**req)
            self.assertEqual(code, 201)
            self.assertEqual(body["order"]["quote"], {"subtotal": 3300, "discount": 0,
                                                      "tax": 660, "total": 3960})
            self.assertNotIn("postcode", body["order"])

    def test_cancel_refunds_delivery_too(self):
        o = self.s.orders.place("ann", {"TEA-1": 1}, "tok", postcode="1011 AB")
        self.s.orders.cancel(o["id"])
        self.assertEqual(self.gw.refunds, [(o["charge_id"], 1500 + 350)])

    def test_place_bad_input(self):
        for bad in ("", "  ", 1011, ["1011"]):
            self.s.events.clock.t += 3600
            self.assertEqual(self.place(postcode=bad)[0], 400)
        self.s.events.clock.t += 3600
        self.assertEqual(self.place(items={"NOPE-1": 1}, postcode="1011 AB")[0], 404)
        self.assertEqual(self.place(items={"MUG-1": 50}, postcode="1011 AB")[0], 409)
        self.assertEqual((self.gw.charges, self.s.inventory.available("MUG-1")), ({}, 5))

    def test_delivery_quote(self):
        n = len(self.s.events.of_type("stock_taken"))
        code, body = self.s.api.delivery_quote(self.ann, {"items": {"TEA-1": 4},
                                                          "postcode": "1011 AB"})
        self.assertEqual((code, body["fee"]), (200, 500))
        self.assertEqual(len(self.s.events.of_type("stock_taken")), n)
        self.assertEqual(self.s.orders.all(), [])
        # more than there is in stock
        self.assertEqual(self.s.api.delivery_quote(
            self.ann, {"items": {"MUG-1": 50}, "postcode": "1011 AB"})[0], 200)

    def test_delivery_quote_bad_input(self):
        def code(items, postcode="1011 AB"):
            self.s.events.clock.t += 3600
            return self.s.api.delivery_quote(self.ann, {"items": items, "postcode": postcode})[0]
        for items in ("x", None, {}, {"TEA-1": 0}, {"TEA-1": True}):
            self.assertEqual(code(items), 400)
        for postcode in (None, "", " ", 5):
            self.assertEqual(code({"TEA-1": 1}, postcode), 400)
        self.assertEqual(code({"NOPE-1": 1}), 404)

    def test_delivery_quote_needs_permission(self):
        ghost = {"username": "ghost", "role": "ghost"}
        self.assertEqual(self.s.api.delivery_quote(
            ghost, {"items": {"TEA-1": 1}, "postcode": "1011 AB"})[0], 403)
