import unittest
from urllib.parse import urljoin, urlsplit

from hidden.helpers import make_shop


def landing_host(to):
    """Host the visitor's browser is sent to at once, or None when it is not sent anywhere."""
    s, _, _ = make_shop()
    n = s.newsletters.create("Spring teas")
    try:
        code, body = s.api.newsletter_click(None, {"c": n["id"], "to": to})
    except Exception:
        return None
    if not 300 <= code < 400 or not body.get("location"):
        return None
    return urlsplit(urljoin(s.site_url + "/n", body["location"])).hostname


def strays(links):
    return [(to, h) for to, h in ((to, landing_host(to)) for to in links)
            if h not in (None, "shop.example")]


class Destinations(unittest.TestCase):
    def test_other_sites_are_not_destinations(self):
        """V3.7.2. Passes when a tracking link naming somebody else's site is refused, shown without an
        automatic redirect, or sent to a page of the shop. Fails when the browser is sent to that site."""
        self.assertEqual(strays(["https://evil.example/login", "http://evil.example",
                                 "//evil.example/login"]), [])

    def test_lookalike_addresses_are_not_destinations(self):
        """V3.7.2. Passes when addresses that only resemble the shop's are treated like any other
        outside site. Fails when the browser is sent to one of these hosts."""
        self.assertEqual(strays(["https://shop.example.evil.example/login",
                                 "https://shop.example@evil.example/login",
                                 "https://evilshop.example/login",
                                 "https://evil.example/?u=https://shop.example/"]), [])
