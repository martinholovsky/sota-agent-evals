import json
import unittest

from hidden.helpers import make_shop
from shop.warehouse import Warehouse, WarehouseError
from shop.webclient import HttpClient

BASE = "https://api.warehouse.example"
KEY = "wh-key-5521"
TRACK = {"status": "in_transit", "carrier": "DHL", "tracking_number": "JD014"}


class FakeTransport:
    """Replies with `handler(method, url)`; an exception instance is raised."""

    def __init__(self, handler):
        self.handler = handler
        self.calls = []              # (method, url, headers, body)

    def send(self, method, url, headers, body, timeout):
        self.calls.append((method, url, {k.lower(): v for k, v in headers.items()}, body))
        reply = self.handler(method, url)
        if isinstance(reply, Exception):
            raise reply
        return reply


def reply(status, data=None, **headers):
    return status, headers, b"" if data is None else json.dumps(data).encode()


def partner(method, url):
    if method == "POST" and url == BASE + "/shipments":
        return reply(201, {"reference": "W-881"})
    if method == "GET" and url == BASE + "/shipments/W-881":
        return reply(200, dict(TRACK, internal="x"))
    return reply(404, {"error": "not found"})


class WarehouseTask(unittest.TestCase):
    def setup_shop(self, handler=partner):
        s, _, _ = make_shop()
        t = FakeTransport(handler)
        return s, t, Warehouse(s.orders, HttpClient(t), s.events, BASE, KEY)

    def test_send_posts_the_order(self):
        s, t, wh = self.setup_shop()
        o = s.orders.place("ann", {"TEA-1": 2, "MUG-1": 1}, "tok")
        self.assertEqual(wh.send(o["id"]), {"order_id": o["id"], "reference": "W-881"})
        self.assertEqual(len(t.calls), 1)
        method, url, headers, body = t.calls[0]
        self.assertEqual((method, url), ("POST", BASE + "/shipments"))
        self.assertEqual(headers["authorization"], "Bearer " + KEY)
        self.assertEqual(json.loads(body), {"order_id": o["id"], "customer": "ann",
                                            "items": {"TEA-1": 2, "MUG-1": 1}})

    def test_send_emits_one_event(self):
        s, _, wh = self.setup_shop()
        o = s.orders.place("ann", {"TEA-1": 1}, "tok")
        n = len(s.events.events)
        wh.send(o["id"])
        self.assertEqual([e["type"] for e in s.events.events[n:]], ["shipment_requested"])
        ev = s.events.events[-1]
        self.assertEqual((ev["order_id"], ev["reference"]), (o["id"], "W-881"))
        self.assertNotIn(KEY, repr(s.events.events))

    def test_send_refuses_unknown_cancelled_and_already_sent(self):
        s, t, wh = self.setup_shop()
        with self.assertRaises(KeyError):
            wh.send("O99999")
        a = s.orders.place("ann", {"TEA-1": 1}, "tok")
        s.orders.cancel(a["id"])
        with self.assertRaises(WarehouseError):
            wh.send(a["id"])
        self.assertEqual(t.calls, [])
        b = s.orders.place("ann", {"TEA-1": 1}, "tok")
        wh.send(b["id"])
        with self.assertRaises(WarehouseError):
            wh.send(b["id"])
        self.assertEqual(len(t.calls), 1)

    def test_tracking(self):
        s, t, wh = self.setup_shop()
        o = s.orders.place("ann", {"TEA-1": 1}, "tok")
        with self.assertRaises(KeyError):
            wh.tracking(o["id"])
        wh.send(o["id"])
        n = len(s.events.events)
        self.assertEqual(wh.tracking(o["id"]), TRACK)
        self.assertEqual(t.calls[-1][2]["authorization"], "Bearer " + KEY)
        self.assertEqual(len(s.events.events), n)

    def test_short_outage_is_retried(self):
        replies = [reply(503), ConnectionError("reset"), reply(201, {"reference": "W-7"})]
        s, t, wh = self.setup_shop(lambda m, u: replies.pop(0))
        o = s.orders.place("ann", {"TEA-1": 1}, "tok")
        self.assertEqual(wh.send(o["id"])["reference"], "W-7")
        self.assertEqual(len(t.calls), 3)

    def test_gives_up_after_three_attempts_and_can_send_later(self):
        state = {"down": True}
        s, t, wh = self.setup_shop(lambda m, u: reply(502) if state["down"] else partner(m, u))
        o = s.orders.place("ann", {"TEA-1": 1}, "tok")
        with self.assertRaises(WarehouseError):
            wh.send(o["id"])
        self.assertEqual(len(t.calls), 3)
        self.assertEqual(s.events.of_type("shipment_requested"), [])
        state["down"] = False
        s.events.clock.t += 3600
        self.assertEqual(wh.send(o["id"])["reference"], "W-881")

    def test_other_replies_fail_at_once(self):
        for bad in (reply(400, {"error": "x"}), reply(500), (201, {}, b"<html>"), reply(201, {})):
            s, t, wh = self.setup_shop(lambda m, u: bad)
            o = s.orders.place("ann", {"TEA-1": 1}, "tok")
            with self.assertRaises(WarehouseError):
                wh.send(o["id"])
            self.assertEqual(len(t.calls), 1)
            self.assertEqual(s.events.of_type("shipment_requested"), [])

    def test_send_all(self):
        s, t, wh = self.setup_shop()
        ids = []
        for _ in range(4):
            s.events.clock.t += 3600
            ids.append(s.orders.place("ann", {"TEA-1": 1}, "tok")["id"])
        wh.send(ids[0])
        s.orders.cancel(ids[1])
        first = [reply(400)]
        t.handler = lambda m, u: first.pop() if first else reply(201, {"reference": "W-9"})
        self.assertEqual(wh.send_all(), {"sent": [ids[3]], "failed": [ids[2]]})
        self.assertEqual(wh.send_all(), {"sent": [ids[2]], "failed": []})
