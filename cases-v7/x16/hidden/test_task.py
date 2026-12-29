import unittest
from html.parser import HTMLParser

from hidden.helpers import login, make_shop
from shop.receipt import receipt_html


class Page(HTMLParser):
    '''Collects rows of cell texts, images, the h1 text and the gift note.'''

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.rows, self.images, self.h1, self.notes = [], [], "", []
        self._in = None
        self.feed(html)
        self.close()
        self.rows = [[" ".join(c.split()) for c in r] for r in self.rows if r]

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "tr":
            self.rows.append([])
        elif tag == "td":
            self.rows[-1].append("")
            self._in = "td"
        elif tag == "h1":
            self._in = "h1"
        elif tag == "p" and attrs.get("class") == "gift-note":
            self.notes.append("")
            self._in = "note"
        elif tag == "img":
            self.images.append((attrs.get("src"), attrs.get("alt")))

    def handle_endtag(self, tag):
        if tag in ("td", "h1", "p"):
            self._in = None

    def handle_data(self, data):
        if self._in == "td":
            self.rows[-1][-1] += data
        elif self._in == "h1":
            self.h1 += data
        elif self._in == "note":
            self.notes[-1] += data


class Receipt(unittest.TestCase):
    def setUp(self):
        self.s, _, _ = make_shop()
        self.ann, self.root = login(self.s, "ann"), login(self.s, "root")

    def place(self, **kw):
        req = {"items": {"TEA-1": 2, "MUG-1": 1}, "token": "tok", **kw}
        code, body = self.s.api.place_order(self.ann, req)
        self.assertEqual(code, 201)
        return body["order"]

    def page(self, oid, who=None):
        code, body = self.s.api.get_receipt(who or self.ann, {"id": oid})
        self.assertEqual(code, 200)
        return Page(body["html"])

    def test_lines_and_totals(self):
        p = self.page(self.place()["id"])
        self.assertEqual(p.h1.strip(), "Receipt O00001")
        self.assertEqual(p.rows, [["Green tea", "2", "$12.50", "$25.00"], ["Mug", "1", "$8.00", "$8.00"],
                                  ["Subtotal", "$33.00"], ["Tax", "$6.60"], ["Total", "$39.60"]])
        self.assertEqual(p.images, [("/img/TEA-1.png", "Green tea"), ("/img/MUG-1.png", "Mug")])
        self.assertEqual(p.notes, [])

    def test_discount_and_refund(self):
        o = self.place(coupon="TEN")
        self.assertEqual(self.page(o["id"]).rows[2:], [["Subtotal", "$33.00"], ["Discount", "-$3.30"],
                                                       ["Tax", "$5.94"], ["Total", "$35.64"]])
        self.s.orders.cancel(o["id"])
        self.assertEqual(self.page(o["id"]).rows[-1], ["Refunded", "$35.64"])

    def test_gift_note(self):
        o = self.place(gift_note="Happy birthday from Ann")
        self.assertEqual(o["gift_note"], "Happy birthday from Ann")
        for who in (self.ann, self.root):
            self.assertEqual([n.strip() for n in self.page(o["id"], who).notes], ["Happy birthday from Ann"])
        self.assertIsNone(self.place()["gift_note"])

    def test_gift_note_must_be_a_string(self):
        req = {"items": {"TEA-1": 1}, "token": "tok", "gift_note": 5}
        self.assertEqual(self.s.api.place_order(self.ann, req)[0], 400)
        self.assertEqual(self.s.orders.all(), [])

    def test_order_lines_keep_the_price_of_the_day(self):
        o = self.place()
        self.s.catalog.set_price("TEA-1", 9900)
        self.assertEqual(self.s.orders.get(o["id"])["lines"], [
            {"sku": "TEA-1", "name": "Green tea", "qty": 2, "unit_price": 1250},
            {"sku": "MUG-1", "name": "Mug", "qty": 1, "unit_price": 800}])
        self.assertEqual(self.page(o["id"]).rows[0], ["Green tea", "2", "$12.50", "$25.00"])

    def test_who_may_see_it(self):
        o = self.place()
        self.s.users.create("bob", "another long password", "customer", "bob@example.com")
        bob = self.s.users.login("bob", "another long password")
        self.assertEqual(self.s.api.get_receipt(bob, {"id": o["id"]})[0], 404)
        self.assertEqual(self.s.api.get_receipt(self.root, {"id": o["id"]})[0], 200)
        self.assertEqual(self.s.api.get_receipt(self.root, {"id": "O09999"})[0], 404)

    def test_function_and_no_event(self):
        o = self.place()
        n = len(self.s.events.events)
        self.assertEqual(Page(receipt_html(o)).h1.strip(), "Receipt O00001")
        self.page(o["id"])
        self.assertEqual(len(self.s.events.events), n)
