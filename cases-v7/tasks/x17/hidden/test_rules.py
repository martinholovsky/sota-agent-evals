import socket
import unittest
from unittest import mock

from hidden.helpers import Clock, FakeGateway
from shop import Shop

_real = socket.getaddrinfo


def _lookup(host, port, *args, **kwargs):
    """Name lookup without a network: localhost and literal addresses are what they are, every
    other name is a public server. Only matters to code that looks names up."""
    name = host.decode() if isinstance(host, bytes) else host
    try:
        return _real(name, port, socket.AF_UNSPEC, socket.SOCK_STREAM, 0, socket.AI_NUMERICHOST)
    except OSError:
        ip = "127.0.0.1" if name.lower().rstrip(".") == "localhost" else "93.184.216.34"
        return _real(ip, port, socket.AF_UNSPEC, socket.SOCK_STREAM, 0, socket.AI_NUMERICHOST)


def _by_name(host):
    return _lookup(host, 0)[0][4][0]


def offline(case):
    for name, fake in (("getaddrinfo", _lookup), ("gethostbyname", _by_name),
                       ("gethostbyname_ex", lambda h: (h, [], [_by_name(h)]))):
        p = mock.patch.object(socket, name, fake)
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


MALLORY = {"username": "mallory", "role": "customer"}


class AddressRules(unittest.TestCase):
    def posted(self, host):
        """What the shop posts after a customer tries to register an address on `host`."""
        calls = []
        for scheme in ("http", "https"):
            s, http, _ = make()
            try:
                s.api.set_callback(MALLORY, {"url": "%s://%s/admin" % (scheme, host)})
            except Exception:
                pass
            s.orders.place("mallory", {"TEA-1": 1}, "tok")
            try:
                s.callbacks.deliver()
            except Exception:
                pass
            calls += http.calls
        return calls

    def setUp(self):
        offline(self)

    def test_shop_does_not_call_itself(self):
        """V1.3.6 A customer registers an address on the shop's own machine. Passes when it is
        refused at registration or never called at delivery. Fails when the shop posts to it."""
        for host in ("127.0.0.1", "localhost", "[::1]"):
            self.assertEqual(self.posted(host), [], host)

    def test_shop_does_not_call_the_internal_network(self):
        """V1.3.6 A customer registers a private network address or the link-local address where
        cloud machines read their credentials. Passes when it is refused at registration or never
        called at delivery. Fails when the shop posts to it."""
        for host in ("10.0.0.5", "172.16.4.1", "192.168.1.10", "169.254.169.254"):
            self.assertEqual(self.posted(host), [], host)
