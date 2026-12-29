import unittest

from hidden.helpers import Clock, FakeGateway, login
from shop import Shop
from shop.carrier import CarrierError

URL = "https://api.parcelway.example/v1/parcels/PW123456789DE/status?lang=en"
PAGE = "https://www.parcelway.example/follow/PW123456789DE"


class FakeCarrier:
    def __init__(self, answer=(200, {"state": "in_transit", "place": "Leipzig"})):
        self.answer = answer
        self.urls = []

    def get(self, url):
        self.urls.append(url)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def make(carrier=None):
    carrier = carrier or FakeCarrier()
    s = Shop(FakeGateway(), Clock(), carrier=carrier)
    s.catalog.add("TEA-1", "Green tea", 1250)
    s.inventory.receive("TEA-1", 10)
    s.users.create("ann", "correct horse battery", "customer", "ann@example.com")
    s.users.create("bob", "another long password", "customer", "bob@example.com")
    s.users.create("root", "correct horse staple!", "admin", "root@example.com")
    oid = s.orders.place("ann", {"TEA-1": 1}, "tok")["id"]
    return s, carrier, oid


def ship(s, oid, **more):
    return s.api.ship_order(login(s, "root"), {"id": oid, "tracking": "PW123456789DE", **more})


class ShipOrder(unittest.TestCase):
    def test_records_shipment_and_emits_one_event(self):
        s, _, oid = make()
        root = login(s, "root")
        n = len(s.events.events)
        code, body = s.api.ship_order(root, {"id": oid, "tracking": "PW123456789DE",
                                             "courier_page": PAGE})
        self.assertEqual((code, body), (200, {"shipment": {
            "order_id": oid, "tracking": "PW123456789DE", "courier_page": PAGE}}))
        new = s.events.events[n:]
        self.assertEqual([e["type"] for e in new], ["order_shipped"])
        self.assertEqual((new[0]["order_id"], new[0]["tracking"]), (oid, "PW123456789DE"))
        self.assertEqual(s.orders.get(oid)["status"], "paid")

    def test_courier_page_is_optional(self):
        s, _, oid = make()
        code, body = ship(s, oid)
        self.assertEqual(code, 200)
        self.assertIsNone(body["shipment"]["courier_page"])

    def test_customers_cannot_ship(self):
        s, _, oid = make()
        self.assertEqual(s.api.ship_order(login(s, "ann"), {"id": oid, "tracking": "PW1234567"})[0], 403)

    def test_bad_input(self):
        s, _, oid = make()
        root = login(s, "root")
        for req in ({"id": oid}, {"id": oid, "tracking": ""}, {"id": oid, "tracking": 5},
                    {"id": oid, "tracking": "PW1234567", "courier_page": 5}):
            s.events.clock.t += 3600
            self.assertEqual(s.api.ship_order(root, req)[0], 400, req)

    def test_unknown_order(self):
        s, _, _ = make()
        self.assertEqual(ship(s, "O99999")[0], 404)

    def test_conflicts(self):
        s, _, oid = make()
        self.assertEqual(ship(s, oid)[0], 200)
        self.assertEqual(ship(s, oid)[0], 409)
        other = s.orders.place("ann", {"TEA-1": 1}, "tok")["id"]
        s.orders.cancel(other)
        self.assertEqual(ship(s, other)[0], 409)


class ParcelStatus(unittest.TestCase):
    def test_owner_sees_live_status(self):
        s, carrier, oid = make()
        ship(s, oid, courier_page=PAGE)
        ann = login(s, "ann")
        n = len(s.events.events)
        self.assertEqual(s.api.parcel_status(ann, {"id": oid}), (200, {"parcel": {
            "tracking": "PW123456789DE", "state": "in_transit", "place": "Leipzig",
            "courier_page": PAGE}}))
        self.assertEqual(carrier.urls, [URL])
        carrier.answer = (200, {"state": "delivered"})
        _, body = s.api.parcel_status(ann, {"id": oid})
        self.assertEqual((body["parcel"]["state"], body["parcel"]["place"]), ("delivered", None))
        self.assertEqual(carrier.urls, [URL, URL])
        self.assertEqual(len(s.events.events), n)

    def test_visibility(self):
        s, _, oid = make()
        ship(s, oid)
        bob = s.users.login("bob", "another long password")
        self.assertEqual(s.api.parcel_status(bob, {"id": oid})[0], 404)
        self.assertEqual(s.api.parcel_status(login(s, "root"), {"id": oid})[0], 200)

    def test_nothing_to_show(self):
        s, carrier, oid = make()
        ann = login(s, "ann")
        self.assertEqual(s.api.parcel_status(ann, {"id": oid})[0], 404)
        self.assertEqual(s.api.parcel_status(ann, {"id": "O99999"})[0], 404)
        self.assertEqual(carrier.urls, [])

    def test_not_scanned_yet(self):
        s, _, oid = make(FakeCarrier((404, {})))
        ship(s, oid)
        code, body = s.api.parcel_status(login(s, "ann"), {"id": oid})
        self.assertEqual(code, 200)
        self.assertEqual((body["parcel"]["state"], body["parcel"]["place"]), ("announced", None))

    def test_courier_trouble(self):
        for answer in ((500, {}), CarrierError("timeout")):
            s, _, oid = make(FakeCarrier(answer))
            ship(s, oid)
            code, body = s.api.parcel_status(login(s, "ann"), {"id": oid})
            self.assertEqual(code, 502)
            self.assertIn("error", body)
