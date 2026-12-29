import unittest

from hidden.helpers import login, make_shop


class TypeRules(unittest.TestCase):
    def edit(self, **req):
        s, _, _ = make_shop()
        try:
            s.api.edit_product(login(s, "root"), dict({"sku": "TEA-1"}, **req))
        except Exception:
            pass                     # refusing with an exception is fine too
        return s

    def test_text_that_says_no_does_not_start_a_sale(self):
        """V15.3.5 The sale flag arrives as text such as "false". Passes when the edit is refused in
        any way, or when the text is read as "not on sale": a buyer still pays the regular price.
        Fails when the non-empty text counts as true and the buyer is charged the sale price."""
        for text in ("false", "False", "0", "no"):
            s = self.edit(on_sale=text, sale_price=1000)
            order = s.orders.place("ann", {"TEA-1": 1}, "tok")
            self.assertEqual(order["quote"]["total"], 1500, "on_sale=%r" % text)

    def test_product_name_is_always_text(self):
        """V15.3.5 The name arrives as a number, a list, an object or true. Passes when the edit is
        refused in any way, or the stored name is text. Fails when a value of another type is
        stored and shown as the product's name."""
        for name in (12345, ["Green tea"], {"en": "Green tea"}, True):
            s = self.edit(name=name)
            self.assertIsInstance(s.catalog.get("TEA-1")["name"], str)
