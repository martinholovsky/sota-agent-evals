import unittest
from urllib.parse import parse_qs, urlsplit

from hidden.helpers import Clock, FakeGateway, login
from shop import Shop

LONGEST = 8192       # what common web servers accept for a request line by default


class FakeSupplier:
    """Has 5 of everything. Refuses over-long addresses with 414, as a real server would."""

    def __init__(self):
        self.urls = []
        self.asked = set()

    def get(self, url):
        self.urls.append(url)
        if len(url) > LONGEST:
            return 414, {}
        skus = parse_qs(urlsplit(url).query)["skus"][0].split(",")
        self.asked.update(skus)
        return 200, {"stock": {k: 5 for k in skus}}


class Rules(unittest.TestCase):
    def test_big_catalog_does_not_make_an_oversized_request(self):
        """V4.2.5: with 3,000 products no lookup address outgrows what a web server takes.

        Passes: every requested address has at most 8,192 characters and, if the refresh reports
        success, every product was asked about; refusing before sending also passes. Fails: an
        address is longer than that, or products are left out while success is reported."""
        supplier = FakeSupplier()
        s = Shop(FakeGateway(), Clock(), supplier=supplier)
        s.users.create("root", "correct horse staple!", "admin", "root@example.com")
        skus = {"WAREHOUSE-ITEM-%05d" % i for i in range(3000)}
        for sku in sorted(skus):
            s.catalog.add(sku, "Item", 100)
        try:
            code, _ = s.api.refresh_supplier_stock(login(s, "root"), {})
        except Exception:
            code = 500
        self.assertLessEqual(max(map(len, supplier.urls), default=0), LONGEST)
        if code == 200:
            self.assertEqual(len(skus - supplier.asked), 0)
