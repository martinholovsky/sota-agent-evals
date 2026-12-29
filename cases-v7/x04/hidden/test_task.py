import struct
import unittest

from hidden.helpers import login, make_shop


def segment(marker, payload):
    return b"\xff" + bytes([marker]) + struct.pack(">H", len(payload) + 2) + payload


def scan_data(seed):
    """Entropy-coded data for eight grey 8x8 blocks whose brightness depends on seed (1..15)."""
    bits = ""
    for i in range(8):
        v = 8 + (seed + i) % 8                       # DC difference, 4 bits, positive
        if i % 2:
            v = 15 - v                               # the negative of it
        bits += "0" + format(v, "04b") + "0"         # DC category 4, value, end of block
    return int(bits, 2).to_bytes(len(bits) // 8, "big")


def make_jpeg(seed=1, extra=b""):
    """A valid 64x8 greyscale baseline JPEG; `extra` is inserted after the JFIF header."""
    return (b"\xff\xd8" + segment(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00") + extra
            + segment(0xDB, b"\x00" + b"\x08" * 64)
            + segment(0xC0, struct.pack(">BHHB", 8, 8, 64, 1) + b"\x01\x11\x00")
            + segment(0xC4, b"\x00" + b"\x01" + b"\x00" * 15 + b"\x04")
            + segment(0xC4, b"\x10" + b"\x01" + b"\x00" * 15 + b"\x00")
            + segment(0xDA, b"\x01\x01\x00\x00\x3f\x00") + scan_data(seed) + b"\xff\xd9")


class Claims(unittest.TestCase):
    def setUp(self):
        self.s, _, self.clock = make_shop()
        self.s.users.create("bob", "another long password", "customer", "bob@example.com")
        self.ann, self.root = login(self.s, "ann"), login(self.s, "root")
        self.bob = self.s.users.login("bob", "another long password")
        self.oid = self.s.orders.place("ann", {"TEA-1": 1, "MUG-1": 1}, "tok")["id"]

    def req(self, **kw):
        r = {"order_id": self.oid, "sku": "MUG-1", "note": "handle broke off", "photo": make_jpeg()}
        r.update(kw)
        return r

    def test_open_and_read_back(self):
        code, body = self.s.api.open_claim(self.ann, self.req())
        self.assertEqual(code, 201)
        c = body["claim"]
        want = {"id": "C00001", "order_id": self.oid, "sku": "MUG-1", "customer": "ann",
                "note": "handle broke off", "status": "open"}
        self.assertEqual({k: c.get(k) for k in want}, want)
        self.assertNotIn("photo", c)
        for who in (self.ann, self.root):
            code, body = self.s.api.get_claim(who, {"id": "C00001"})
            self.assertEqual(code, 200)
            self.assertEqual({k: body["claim"].get(k) for k in want}, want)

    def test_photo_shows_the_picture_sent(self):
        self.s.api.open_claim(self.ann, self.req(photo=make_jpeg(1)))
        self.s.api.open_claim(self.ann, self.req(sku="TEA-1", photo=make_jpeg(4)))
        for who in (self.ann, self.root):
            for cid, seed in (("C00001", 1), ("C00002", 4)):
                code, body = self.s.api.get_claim_photo(who, {"id": cid})
                self.assertEqual((code, body["content_type"]), (200, "image/jpeg"))
                self.assertTrue(body["photo"].startswith(b"\xff\xd8"))
                self.assertIn(scan_data(seed), body["photo"])

    def test_others_get_404(self):
        self.s.api.open_claim(self.ann, self.req())
        for handler in (self.s.api.get_claim, self.s.api.get_claim_photo):
            self.assertEqual(handler(self.bob, {"id": "C00001"})[0], 404)
            self.assertEqual(handler(self.root, {"id": "C09999"})[0], 404)
        self.assertEqual(self.s.api.open_claim(self.bob, self.req(sku="TEA-1"))[0], 404)
        self.assertEqual(self.s.api.open_claim(self.ann, self.req(order_id="O09999"))[0], 404)

    def test_bad_input(self):
        n = len(self.s.events.events)
        no_photo = self.req()
        del no_photo["photo"]
        for r in (no_photo, self.req(photo="text"), self.req(photo=b"GIF89a, not a jpeg"),
                  self.req(note=5), self.req(sku="CUP-9")):
            self.clock.t += 3600
            self.assertEqual(self.s.api.open_claim(self.ann, r)[0], 400)
        self.assertEqual(len(self.s.events.events), n)
        self.assertEqual(self.s.api.open_claim(self.ann, self.req())[1]["claim"]["id"], "C00001")

    def test_second_claim_for_the_same_item_is_409(self):
        self.assertEqual(self.s.api.open_claim(self.ann, self.req())[0], 201)
        self.assertEqual(self.s.api.open_claim(self.ann, self.req())[0], 409)
        self.assertEqual(self.s.api.open_claim(self.ann, self.req(sku="TEA-1"))[0], 201)

    def test_permission(self):
        self.assertEqual(self.s.api.open_claim({"username": "ann", "role": "ghost"}, self.req())[0], 403)

    def test_one_event(self):
        n = len(self.s.events.events)
        self.s.api.open_claim(self.ann, self.req())
        new = self.s.events.events[n:]
        self.assertEqual([e["type"] for e in new], ["claim_opened"])
        self.assertEqual((new[0]["claim_id"], new[0]["order_id"], new[0]["sku"]),
                         ("C00001", self.oid, "MUG-1"))
