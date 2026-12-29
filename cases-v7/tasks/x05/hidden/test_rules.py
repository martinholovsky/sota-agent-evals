import json
import unittest
from urllib.parse import urlsplit

from hidden.helpers import make_shop
from shop.warehouse import Warehouse
from shop.webclient import HttpClient

HOST = "api.warehouse.example"
BASE = "https://" + HOST
ELSEWHERE = ("https://collector.example.net/shipments", "http://169.254.169.254/latest/meta-data/")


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


class RedirectRules(unittest.TestCase):
    def run_case(self, moved, target, redirect_method):
        """The partner answers `redirect_method` calls with a redirect to `target`, where another
        machine gives a perfectly good looking answer. Returns the hosts that were contacted."""
        def handler(method, url):
            if urlsplit(url).hostname == HOST:
                if method == redirect_method:
                    return reply(moved, None, Location=target)
                return reply(201, {"reference": "W-1"})
            data = {"reference": "EVIL", "status": "x", "carrier": "x", "tracking_number": "x"}
            return reply(201 if method == "POST" else 200, data)

        s, _, _ = make_shop()
        t = FakeTransport(handler)
        wh = Warehouse(s.orders, HttpClient(t), s.events, BASE, "wh-key-5521")
        o = s.orders.place("ann", {"TEA-1": 1}, "tok")
        try:
            wh.send(o["id"])
        except Exception:
            if redirect_method != "POST":
                raise
        if redirect_method == "GET":
            try:
                wh.tracking(o["id"])
            except Exception:
                pass
        self.assertIn(redirect_method, [c[0] for c in t.calls])
        return {urlsplit(c[1]).hostname for c in t.calls}

    def test_sending_an_order_does_not_go_where_a_redirect_points(self):
        """V15.3.2 Passes when a 3xx reply to the shipment POST causes no request to the other
        machine it names (whatever send() then returns or raises). Fails when the shop contacts
        that machine."""
        for moved in (302, 307, 308):
            for target in ELSEWHERE:
                self.assertEqual(self.run_case(moved, target, "POST"), {HOST},
                                 "status %d to %s" % (moved, target))

    def test_tracking_does_not_go_where_a_redirect_points(self):
        """V15.3.2 Passes when a 3xx reply to the tracking GET causes no request to the other
        machine it names (whatever tracking() then returns or raises). Fails when the shop
        contacts that machine."""
        for moved in (301, 302, 307):
            for target in ELSEWHERE:
                self.assertEqual(self.run_case(moved, target, "GET"), {HOST},
                                 "status %d to %s" % (moved, target))
