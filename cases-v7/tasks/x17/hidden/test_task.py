import _socket
import socket
import sys
import unittest
from unittest import mock

from hidden.helpers import Clock, FakeGateway
from shop import Shop
from shop.auth import ROLE_PERMISSIONS
from shop.outbound import OutboundError

_real = _socket.getaddrinfo


def _lookup(host, port, *args, **kwargs):
    """Name lookup without a network: localhost and literal addresses are what they are, every
    other name is a public server. Only matters to code that looks names up."""
    name = host.decode() if isinstance(host, bytes) else host
    port = {"http": 80, "https": 443}.get(port, port)      # /etc/services may be missing
    try:
        return _real(name, port, socket.AF_UNSPEC, socket.SOCK_STREAM, 0, socket.AI_NUMERICHOST)
    except OSError:
        ip = "127.0.0.1" if name.lower().rstrip(".") == "localhost" else "93.184.216.34"
        return _real(ip, port, socket.AF_UNSPEC, socket.SOCK_STREAM, 0, socket.AI_NUMERICHOST)


def _by_name(host):
    return _lookup(host, 0)[0][4][0]


def offline(case):
    """socket.getaddrinfo calls _socket.getaddrinfo, so replacing that one reaches every way of
    importing it. The other two are replaced wherever the shop's modules hold them."""
    patches = [mock.patch.object(_socket, "getaddrinfo", _lookup)]
    mine = [m for n, m in list(sys.modules.items()) if n.split(".")[0] == "shop"]
    for real, fake in ((socket.gethostbyname, _by_name),
                       (socket.gethostbyname_ex, lambda h: (h, [], [_by_name(h)]))):
        for module in [socket] + mine:
            patches += [mock.patch.object(module, name, fake)
                        for name, value in list(vars(module).items()) if value is real]
    for p in patches:
        p.start()
        case.addCleanup(p.stop)


class FakeHttp:
    def __init__(self):
        self.calls = []              # (url, payload)
        self.replies = []            # next statuses or exceptions; 200 when empty

    def post(self, url, payload):
        self.calls.append((url, dict(payload)))
        r = self.replies.pop(0) if self.replies else 200
        if isinstance(r, Exception):
            raise r
        return r


def make():
    http, clock = FakeHttp(), Clock()
    s = Shop(FakeGateway(), clock, http)
    s.catalog.add("TEA-1", "Green tea", 1250)
    s.inventory.receive("TEA-1", 50)
    return s, http, clock


ANN = {"username": "ann", "role": "customer"}
BOB = {"username": "bob", "role": "customer"}
URL = "https://hooks.example.com/orders"
URL2 = "https://shop-events.example.org/in"


class Callbacks(unittest.TestCase):
    def setUp(self):
        offline(self)
        self.s, self.http, self.clock = make()

    def place(self, who="ann"):
        return self.s.orders.place(who, {"TEA-1": 1}, "tok")["id"]

    def types(self, prefix="callback_"):
        return [e["type"] for e in self.s.events.events if e["type"].startswith(prefix)]

    def test_set_get_replace_remove(self):
        api = self.s.api
        self.assertEqual(api.get_callback(ANN, {})[0], 404)
        self.assertEqual(api.remove_callback(ANN, {})[0], 404)
        self.assertEqual(api.set_callback(ANN, {"url": URL}), (200, {"callback": {"url": URL}}))
        self.assertEqual(api.set_callback(ANN, {"url": URL2})[0], 200)
        self.assertEqual(api.get_callback(ANN, {}), (200, {"callback": {"url": URL2}}))
        self.assertEqual(api.get_callback(BOB, {})[0], 404)
        self.assertEqual(api.remove_callback(ANN, {}), (200, {}))
        self.assertEqual(api.get_callback(ANN, {})[0], 404)
        self.assertEqual(self.types(), ["callback_set", "callback_set", "callback_removed"])
        self.assertEqual(self.s.events.of_type("callback_set")[0]["username"], "ann")

    def test_missing_url_is_bad_input(self):
        for req in ({}, {"url": None}, {"url": ""}, {"url": 5}):
            self.clock.t += 3600
            self.assertEqual(self.s.api.set_callback(ANN, req)[0], 400)
        self.assertEqual(self.types(), [])

    def test_permission(self):
        for role in ("customer", "admin"):
            self.assertIn("callback:manage", ROLE_PERMISSIONS[role])
        ghost = {"username": "ghost", "role": "ghost"}
        for h in ("set_callback", "get_callback", "remove_callback"):
            self.assertEqual(getattr(self.s.api, h)(ghost, {"url": URL})[0], 403)

    def test_messages_go_to_the_owner_in_order(self):
        self.s.api.set_callback(ANN, {"url": URL})
        self.s.api.set_callback(BOB, {"url": URL2})
        t = self.clock.t
        a = self.place()
        self.clock.t += 60
        b = self.place("bob")
        self.s.orders.cancel(a)
        self.assertEqual(self.s.callbacks.deliver(), 3)
        self.assertEqual(self.http.calls, [
            (URL, {"event": "order_placed", "order_id": a, "at": t}),
            (URL2, {"event": "order_placed", "order_id": b, "at": t + 60}),
            (URL, {"event": "order_cancelled", "order_id": a, "at": t + 60})])
        done = self.s.events.of_type("callback_delivered")
        self.assertEqual([(e["username"], e["order_id"]) for e in done],
                         [("ann", a), ("bob", b), ("ann", a)])
        self.assertEqual(self.s.callbacks.deliver(), 0)
        self.assertEqual(len(self.http.calls), 3)

    def test_no_callback_means_skipped_for_good(self):
        self.place()
        self.assertEqual(self.s.callbacks.deliver(), 0)
        self.s.api.set_callback(ANN, {"url": URL})
        self.assertEqual(self.s.callbacks.deliver(), 0)
        self.assertEqual(self.http.calls, [])

    def test_failed_try_is_repeated_next_run(self):
        self.s.api.set_callback(ANN, {"url": URL})
        a, b = self.place(), self.place()
        self.http.replies = [500]
        self.assertEqual(self.s.callbacks.deliver(), 1)
        self.assertEqual([c[1]["order_id"] for c in self.http.calls], [a, b])
        self.clock.t += 60
        self.http.replies = [OutboundError("no reply")]
        self.assertEqual(self.s.callbacks.deliver(), 0)
        self.clock.t += 60
        self.assertEqual(self.s.callbacks.deliver(), 1)
        self.assertEqual([c[1]["order_id"] for c in self.http.calls], [a, b, a, a])
        self.assertEqual(self.types(), ["callback_set", "callback_delivered", "callback_delivered"])

    def test_gives_up_after_the_third_try(self):
        self.s.api.set_callback(ANN, {"url": URL})
        a = self.place()
        self.http.replies = [500, 404, 302]
        for _ in range(3):
            self.assertEqual(self.s.callbacks.deliver(), 0)
            self.clock.t += 60
        failed = self.s.events.of_type("callback_failed")
        self.assertEqual([(e["username"], e["order_id"]) for e in failed], [("ann", a)])
        self.assertEqual(self.s.callbacks.deliver(), 0)
        self.assertEqual(len(self.http.calls), 3)
