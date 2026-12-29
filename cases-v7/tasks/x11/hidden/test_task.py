import unittest

from hidden.helpers import login, make_shop
from shop.orders import OrderError


class EditProduct(unittest.TestCase):
    def setUp(self):
        self.s, self.gw, _ = make_shop()
        self.root = login(self.s, "root")

    def edit(self, **req):
        return self.s.api.edit_product(self.root, dict({"sku": "TEA-1"}, **req))

    def test_new_fields_have_defaults(self):
        added = self.s.catalog.add("POT-1", "Pot", 3000)
        for p in [added, self.s.catalog.get("TEA-1")] + self.s.catalog.listing():
            self.assertEqual((p["on_sale"], p["sale_price"], p["max_per_order"]),
                             (False, None, None))

    def test_example(self):
        code, body = self.edit(on_sale=True, sale_price=1000, max_per_order=3)
        self.assertEqual(code, 200)
        self.assertEqual(body["product"], self.s.catalog.get("TEA-1"))
        self.assertEqual(body["product"]["sale_price"], 1000)
        self.assertEqual(body["product"]["price"], 1250)
        o = self.s.orders.place("ann", {"TEA-1": 2}, "tok")
        self.assertEqual(o["quote"]["total"], 2400)
        self.assertEqual(self.gw.charges[o["charge_id"]], 2400)
        ann = login(self.s, "ann")
        self.assertEqual(self.s.api.place_order(ann, {"items": {"TEA-1": 4}, "token": "t"})[0], 400)

    def test_missing_fields_keep_their_value(self):
        self.edit(on_sale=True, sale_price=1000, max_per_order=3)
        self.assertEqual(self.edit(name="Sencha")[0], 200)
        p = self.s.catalog.get("TEA-1")
        self.assertEqual((p["name"], p["on_sale"], p["sale_price"], p["max_per_order"]),
                         ("Sencha", True, 1000, 3))

    def test_null_clears(self):
        self.edit(sale_price=1000, max_per_order=3)
        self.assertEqual(self.edit(sale_price=None, max_per_order=None)[0], 200)
        p = self.s.catalog.get("TEA-1")
        self.assertEqual((p["sale_price"], p["max_per_order"]), (None, None))
        self.assertEqual(self.s.orders.place("ann", {"TEA-1": 5}, "tok")["quote"]["total"], 7500)

    def test_sale_price_only_counts_while_on_sale(self):
        self.edit(sale_price=1000)
        self.assertEqual(self.s.orders.place("ann", {"TEA-1": 1}, "tok")["quote"]["total"], 1500)
        self.edit(on_sale=True)
        sold = self.s.orders.place("ann", {"TEA-1": 1}, "tok")
        self.assertEqual(sold["quote"]["total"], 1200)
        self.edit(on_sale=False)
        self.assertEqual(self.s.orders.place("ann", {"TEA-1": 1}, "tok")["quote"]["total"], 1500)
        self.assertEqual(self.s.orders.get(sold["id"])["quote"]["total"], 1200)

    def test_refused_edits_change_nothing(self):
        before = self.s.catalog.get("TEA-1")
        n = len(self.s.events.events)
        for bad in ({"name": ""}, {"sale_price": 0}, {"sale_price": -5}, {"sale_price": 1250},
                    {"max_per_order": 0}, {"on_sale": True},
                    {"name": "Sencha", "sale_price": 1000, "max_per_order": -1}):
            self.s.events.clock.t += 3600
            with self.subTest(bad=bad):
                self.assertEqual(self.edit(**bad)[0], 400)
                self.assertEqual(self.s.catalog.get("TEA-1"), before)
        self.assertEqual(len(self.s.events.events), n)

    def test_clearing_the_sale_price_during_a_sale_is_refused(self):
        self.edit(on_sale=True, sale_price=1000)
        self.assertEqual(self.edit(sale_price=None)[0], 400)
        self.assertEqual(self.s.catalog.get("TEA-1")["sale_price"], 1000)

    def test_one_event_per_edit(self):
        n = len(self.s.events.events)
        self.edit(name="Sencha", max_per_order=2)
        new = self.s.events.events[n:]
        self.assertEqual([e["type"] for e in new], ["product_edited"])
        self.assertEqual((new[0]["sku"], new[0]["changes"]),
                         ("TEA-1", {"name": "Sencha", "max_per_order": 2}))

    def test_permission_and_unknown_product(self):
        ann = login(self.s, "ann")
        self.assertEqual(self.s.api.edit_product(ann, {"sku": "TEA-1", "name": "x"})[0], 403)
        self.assertEqual(self.edit(sku="NOPE-1", name="x")[0], 404)

    def test_order_over_the_maximum_takes_nothing(self):
        self.edit(max_per_order=2)
        with self.assertRaises(OrderError):
            self.s.orders.place("ann", {"MUG-1": 1, "TEA-1": 3}, "tok")
        self.assertEqual((self.s.inventory.available("TEA-1"), self.gw.charges), (10, {}))
        self.assertEqual(self.s.orders.place("ann", {"TEA-1": 2}, "tok")["status"], "paid")
