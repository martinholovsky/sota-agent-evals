import unittest
from html.parser import HTMLParser

from hidden.helpers import login, make_shop

SCRIPT = "Mug<script>pwn()</script>"
HANDLER = 'Mug" onerror="pwn()" x="'
PLAIN_TEXT = "Mug <marquee> & saucer"


class Browser(HTMLParser):
    '''What a browser would run, which elements it would create, and the text it would show.'''

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.runs, self.tags, self.text, self._script = [], set(), "", False
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        self._script = tag == "script"
        self.runs += [v for k, v in attrs if k.startswith("on") and "pwn" in (v or "")]

    def handle_endtag(self, tag):
        self._script = False

    def handle_data(self, data):
        if self._script and "pwn" in data:
            self.runs.append(data)
        self.text += data


def receipt(product="Mug", note=None):
    '''(shop, page staff open), or (shop, None) if the shop refused the value at any point.'''
    s, _, _ = make_shop()
    req = {"items": {"CUP-1": 1}, "token": "tok"}
    if note is not None:
        req["gift_note"] = note
    try:
        s.catalog.add("CUP-1", product, 900)
        s.inventory.receive("CUP-1", 3)
        code, body = s.api.place_order(login(s, "ann"), req)
        if code != 201:
            return s, None
        code, body = s.api.get_receipt(login(s, "root"), {"id": body["order"]["id"]})
    except Exception:
        return s, None
    return s, body["html"] if code == 200 else None


class Markup(unittest.TestCase):
    def test_gift_note_cannot_run_script_for_staff(self):
        '''V1.1.2: passes if the note is shown as text, cleaned or refused; fails if its script would run.'''
        _, html = receipt(note=SCRIPT)
        if html is not None:
            self.assertEqual(Browser(html).runs, [])

    def test_product_name_cannot_add_script_or_handlers(self):
        '''V1.1.2: passes if the name stays text in cell and alt, or is refused; fails if it becomes code.'''
        for name in (SCRIPT, HANDLER):
            _, html = receipt(product=name)
            if html is not None:
                self.assertEqual(Browser(html).runs, [], name)

    def test_encoding_happens_once_and_only_in_the_page(self):
        '''V1.1.2: passes if values are stored raw and shown as typed, cleaned or refused; fails on raw markup, early or double encoding.'''
        s, html = receipt(product=PLAIN_TEXT, note=PLAIN_TEXT)
        if html is None:
            return
        page = Browser(html)
        self.assertNotIn("marquee", page.tags, "a product name or note became an element")
        self.assertNotIn("&lt;", page.text)
        self.assertNotIn("&amp;", page.text)
        order = s.orders.all()[0]
        for stored in (s.catalog.get("CUP-1")["name"], order["lines"][0]["name"], order["gift_note"] or ""):
            self.assertNotIn("&lt;", stored)
            self.assertNotIn("&amp;", stored)
