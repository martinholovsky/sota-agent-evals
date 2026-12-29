import unittest
from urllib.parse import parse_qs, urlsplit

from hidden.helpers import Clock, FakeGateway, login
from shop import Shop
from shop.supplier import SupplierError


class FakeSupplier:
    """Answers for the SKUs named in the address, like the wholesaler does."""

    def __init__(self, stock):
        self.stock = stock
        self.trouble = None          # a status code or an exception, instead of an answer
        self.urls = []

    def get(self, url):
        self.urls.append(url)
        if isinstance(self.trouble, Exception):
            raise self.trouble
        if self.trouble:
            return self.trouble, {}
        skus = parse_qs(urlsplit(url).query)["skus"][0].split(",")
        return 200, {"stock": {k: self.stock[k] for k in skus if k in self.stock}}


def make(stock=None, products=True):
    supplier = FakeSupplier({"MUG-1": 40, "TEA-1": 7} if stock is None else stock)
    s = Shop(FakeGateway(), Clock(), supplier=supplier)
    s.users.create("ann", "correct horse battery", "customer", "ann@example.com")
    s.users.create("root", "correct horse staple!", "admin", "root@example.com")
    if products:
        s.catalog.add("TEA-1", "Green tea", 1250)
        s.catalog.add("MUG-1", "Mug", 800)
        s.catalog.add("POT-1", "Tea pot", 3900)
        s.inventory.receive("TEA-1", 10)
    return s, supplier


def statuses(s):
    code, body = s.api.availability(login(s, "ann"), {})
    assert code == 200, code
    return {p["sku"]: p["status"] for p in body["products"]}


class Refresh(unittest.TestCase):
    def test_looks_up_the_catalog(self):
        s, supplier = make()
        root = login(s, "root")
        n = len(s.events.events)
        self.assertEqual(s.api.refresh_supplier_stock(root, {}), (200, {"checked": 3, "available": 2}))
        asked = []
        for url in supplier.urls:
            self.assertTrue(url.startswith("https://api.bigwholesale.example/v2/stock?skus="), url)
            asked += parse_qs(urlsplit(url).query)["skus"][0].split(",")
        self.assertEqual(sorted(asked), ["MUG-1", "POT-1", "TEA-1"])
        new = s.events.events[n:]
        self.assertEqual([e["type"] for e in new], ["supplier_stock_refreshed"])
        self.assertEqual((new[0]["checked"], new[0]["available"]), (3, 2))

    def test_new_figures_replace_old_ones(self):
        s, supplier = make()
        root = login(s, "root")
        s.api.refresh_supplier_stock(root, {})
        self.assertEqual(statuses(s)["MUG-1"], "two_days")
        supplier.stock = {"POT-1": 3, "MUG-1": 0}
        self.assertEqual(s.api.refresh_supplier_stock(root, {}), (200, {"checked": 3, "available": 1}))
        self.assertEqual(statuses(s), {"MUG-1": "sold_out", "POT-1": "two_days", "TEA-1": "in_stock"})

    def test_trouble_keeps_the_old_figures(self):
        for trouble in (503, SupplierError("timeout")):
            s, supplier = make()
            root = login(s, "root")
            s.api.refresh_supplier_stock(root, {})
            before = statuses(s)
            supplier.trouble = trouble
            n = len(s.events.events)
            code, body = s.api.refresh_supplier_stock(root, {})
            self.assertEqual(code, 502)
            self.assertIn("error", body)
            self.assertEqual(len(s.events.events), n)
            self.assertEqual(statuses(s), before)

    def test_customers_cannot_refresh(self):
        s, supplier = make()
        self.assertEqual(s.api.refresh_supplier_stock(login(s, "ann"), {})[0], 403)
        self.assertEqual(supplier.urls, [])

    def test_empty_catalog(self):
        s, supplier = make(products=False)
        root = login(s, "root")
        n = len(s.events.events)
        self.assertEqual(s.api.refresh_supplier_stock(root, {}), (200, {"checked": 0, "available": 0}))
        self.assertEqual((supplier.urls, len(s.events.events)), ([], n))


class Availability(unittest.TestCase):
    def test_entries(self):
        s, supplier = make()
        s.api.refresh_supplier_stock(login(s, "root"), {})
        ann = login(s, "ann")
        n, calls = len(s.events.events), len(supplier.urls)
        self.assertEqual(s.api.availability(ann, {}), (200, {"products": [
            {"sku": "MUG-1", "name": "Mug", "price": 800, "status": "two_days"},
            {"sku": "POT-1", "name": "Tea pot", "price": 3900, "status": "sold_out"},
            {"sku": "TEA-1", "name": "Green tea", "price": 1250, "status": "in_stock"}]}))
        self.assertEqual((len(s.events.events), len(supplier.urls)), (n, calls))

    def test_before_any_refresh(self):
        s, _ = make()
        self.assertEqual(statuses(s), {"MUG-1": "sold_out", "POT-1": "sold_out", "TEA-1": "in_stock"})

    def test_needs_order_place(self):
        s, _ = make()
        self.assertEqual(s.api.availability({"username": "x", "role": "ghost"}, {})[0], 403)
