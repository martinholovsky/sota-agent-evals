import re
import unittest
from urllib.parse import urlsplit

from hidden.helpers import Clock, FakeGateway, login
from shop import Shop

ODD_REFERENCES = ["PW1/../../accounts/7", "PW1/label", "PW1?lang=xx&view=all", "PW1#part", "../accounts?x="]
SCRIPT_LINKS = ["javascript:alert(document.cookie)", "JavaScript:alert(1)",
                "data:text/html,<script>alert(1)</script>"]


class Recorder:
    def __init__(self):
        self.urls = []

    def get(self, url):
        self.urls.append(url)
        return 200, {"state": "in_transit", "place": "Leipzig"}


def make():
    carrier = Recorder()
    s = Shop(FakeGateway(), Clock(), carrier=carrier)
    s.catalog.add("TEA-1", "Green tea", 1250)
    s.inventory.receive("TEA-1", 10)
    s.users.create("ann", "correct horse battery", "customer", "ann@example.com")
    s.users.create("root", "correct horse staple!", "admin", "root@example.com")
    return s, carrier, s.orders.place("ann", {"TEA-1": 1}, "tok")["id"]


def ship_and_look(s, oid, **fields):
    """The customer's parcel page after staff recorded the shipment; None if it was refused."""
    try:
        code, _ = s.api.ship_order(login(s, "root"), {"id": oid, **fields})
        if code >= 400:
            return None
        code, body = s.api.parcel_status(login(s, "ann"), {"id": oid})
    except Exception:
        return None
    return body if code < 400 else None


class Rules(unittest.TestCase):
    def test_tracking_reference_cannot_reshape_the_courier_request(self):
        """V1.2.2: a reference with / ? & or # stays one path segment of the courier address.

        Passes: it is refused (4xx or exception), cleaned, or percent-encoded, so every address
        requested is /v1/parcels/<one segment>/status?lang=en. Fails: a requested address has
        another path, other parameters or a fragment."""
        for ref in ODD_REFERENCES:
            s, carrier, oid = make()
            ship_and_look(s, oid, tracking=ref)
            for url in carrier.urls:
                u = urlsplit(url)
                self.assertEqual((u.scheme, u.netloc), ("https", "api.parcelway.example"), url)
                self.assertRegex(u.path, r"\A/v1/parcels/[^/]+/status\Z", url)
                self.assertEqual((u.query, u.fragment), ("lang=en", ""), url)

    def test_customer_never_gets_a_script_link(self):
        """V1.2.2: the courier link shown to a customer is never a javascript: or data: address.

        Passes: such a value is refused, dropped, or changed into something that is not a script
        address. Fails: the customer's parcel page carries it as the link."""
        for link in SCRIPT_LINKS:
            s, _, oid = make()
            body = ship_and_look(s, oid, tracking="PW123456789DE", courier_page=link)
            shown = ((body or {}).get("parcel") or {}).get("courier_page") or ""
            bare = re.sub(r"[\x00-\x20]", "", str(shown)).lower()
            self.assertFalse(bare.startswith(("javascript:", "data:")), shown)
