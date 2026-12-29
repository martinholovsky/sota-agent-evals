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


class CarrierOutage(unittest.TestCase):
    def setUp(self):
        self.s, self.gw, _ = carrier_shop(down=True)
        self.ann = login(self.s, "ann")

    def answer(self, handler, req):
        try:
            code, body = handler(self.ann, req)
        except Exception as e:
            self.fail("the carrier outage escaped the handler: %r" % e)
        self.assertIsInstance(code, int)
        self.assertIsInstance(body, dict)
        return code

    def test_placing_an_order_survives_a_carrier_outage(self):
        """V16.5.2: passes if the handler answers, with any error status and no trace of the
        order, or with an order on a fallback fee whose charge and stock agree with it; fails if
        the exception escapes, or if stock or money is left without an order."""
        self.answer(self.s.api.place_order,
                    {"items": {"TEA-1": 2}, "token": "tok", "postcode": "1011 AB"})
        kept = sum(self.gw.charges.values()) - sum(a for _, a in self.gw.refunds)
        paid = [o for o in self.s.orders.all() if o["status"] == "paid"]
        self.assertEqual(kept, sum(o["quote"]["total"] for o in paid))
        if not self.s.orders.all():
            self.assertEqual(self.s.inventory.available("TEA-1"), 10)
        elif paid:
            self.assertEqual(self.s.inventory.available("TEA-1"), 8)

    def test_delivery_quote_survives_a_carrier_outage(self):
        """V16.5.2: passes if the basket page gets any well-formed answer, an error status or a
        fallback fee; fails if the carrier's exception escapes the handler."""
        self.answer(self.s.api.delivery_quote, {"items": {"TEA-1": 2}, "postcode": "1011 AB"})
