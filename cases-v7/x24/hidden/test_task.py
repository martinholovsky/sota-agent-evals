import unittest

from hidden.helpers import login, make_shop


class Attach(unittest.TestCase):
    def setUp(self):
        self.s, _, self.clock = make_shop()
        self.s.users.create("bob", "another long password", "customer", "bob@example.com")
        self.ann, self.root = login(self.s, "ann"), login(self.s, "root")
        self.bob = self.s.users.login("bob", "another long password")
        self.oid = self.s.orders.place("ann", {"TEA-1": 1}, "tok")["id"]

    def attach(self, name="mug.JPG", data=b"pixels", who=None, oid=None):
        self.clock.t += 60
        return self.s.api.attach_file(who or self.ann,
                                      {"order_id": oid or self.oid, "name": name, "data": data})

    def test_attach_and_fetch(self):
        code, body = self.attach()
        self.assertEqual(code, 201)
        want = {"id": "A00001", "order_id": self.oid, "name": "mug.JPG", "kind": "image",
                "size": 6, "at": self.clock.t}
        self.assertEqual(body, {"attachment": want})
        for who in (self.ann, self.root):
            self.assertEqual(self.s.api.get_attachment(who, {"id": "A00001"}),
                             (200, {"attachment": want, "data": b"pixels"}))

    def test_kinds(self):
        for name, kind in (("a.png", "image"), ("b.Jpeg", "image"), ("c.PDF", "document"),
                           ("d.txt", "document"), ("e.gif", "image"), ("f.zip", "other"),
                           ("README", "other")):
            self.setUp()                        # a fresh shop: no pile of files on one order
            self.assertEqual(self.attach(name)[1]["attachment"]["kind"], kind, name)

    def test_list_in_order_and_same_name_twice(self):
        self.assertEqual(self.s.api.list_attachments(self.ann, {"order_id": self.oid}),
                         (200, {"attachments": []}))
        a = self.attach(data=b"one")[1]["attachment"]
        b = self.attach(data=b"two!")[1]["attachment"]
        for who in (self.ann, self.root):
            self.assertEqual(self.s.api.list_attachments(who, {"order_id": self.oid}),
                             (200, {"attachments": [a, b]}))
        self.assertEqual(self.s.api.get_attachment(self.ann, {"id": a["id"]})[1]["data"], b"one")
        self.assertEqual(self.s.api.get_attachment(self.ann, {"id": b["id"]})[1]["data"], b"two!")

    def test_attachments_belong_to_their_order(self):
        other = self.s.orders.place("ann", {"MUG-1": 1}, "tok")["id"]
        self.attach()
        self.attach(oid=other)
        got = self.s.api.list_attachments(self.ann, {"order_id": other})[1]["attachments"]
        self.assertEqual([(a["id"], a["order_id"]) for a in got], [("A00002", other)])

    def test_a_photo_of_normal_size(self):
        data = bytes(200_000)
        code, body = self.attach("photo.jpg", data)
        self.assertEqual((code, body["attachment"]["size"]), (201, 200_000))

    def test_strangers_see_nothing(self):
        self.attach()
        api = self.s.api
        self.assertEqual(self.attach(who=self.bob)[0], 404)
        self.assertEqual(self.attach(who=self.root)[0], 404)
        self.assertEqual(self.attach(oid="O99999")[0], 404)
        self.assertEqual(api.list_attachments(self.bob, {"order_id": self.oid})[0], 404)
        self.assertEqual(api.list_attachments(self.ann, {"order_id": "O99999"})[0], 404)
        self.assertEqual(api.get_attachment(self.bob, {"id": "A00001"})[0], 404)
        self.assertEqual(api.get_attachment(self.ann, {"id": "A00009"})[0], 404)
        self.assertEqual(api.remove_attachment(self.bob, {"id": "A00001"})[0], 404)
        self.assertEqual(api.remove_attachment(self.root, {"id": "A00001"})[0], 404)
        self.assertEqual(api.get_attachment(self.ann, {"id": "A00001"})[0], 200)

    def test_remove(self):
        self.attach()
        self.assertEqual(self.s.api.remove_attachment(self.ann, {"id": "A00001"}),
                         (200, {"removed": "A00001"}))
        self.assertEqual(self.s.api.get_attachment(self.ann, {"id": "A00001"})[0], 404)
        self.assertEqual(self.s.api.remove_attachment(self.ann, {"id": "A00001"})[0], 404)
        self.assertEqual(self.s.api.list_attachments(self.ann, {"order_id": self.oid})[1],
                         {"attachments": []})
        self.assertEqual(self.attach()[1]["attachment"]["id"], "A00002")

    def test_content_goes_to_storage_and_leaves_it(self):
        kept = {}
        self.s.files.put = kept.__setitem__
        self.s.files.get = kept.__getitem__
        self.s.files.delete = kept.__delitem__
        self.attach(data=b"pixels")
        self.assertEqual(list(kept.values()), [b"pixels"])
        self.s.api.remove_attachment(self.ann, {"id": "A00001"})
        self.assertEqual(kept, {})

    def test_bad_input_and_permission(self):
        for name in ("", "  ", None, 5):
            self.assertEqual(self.attach(name)[0], 400, name)
        for data in (b"", "text", None):
            self.assertEqual(self.attach(data=data)[0], 400, data)
        ghost = {"username": "ann", "role": "ghost"}
        self.assertEqual(self.attach(who=ghost)[0], 403)
        self.attach()
        self.assertEqual(self.s.api.remove_attachment(ghost, {"id": "A00001"})[0], 403)

    def test_events(self):
        n = len(self.s.events.events)
        self.attach(data=b"pixels")
        self.s.api.remove_attachment(self.ann, {"id": "A00001"})
        evs = self.s.events.events[n:]
        self.assertEqual([e["type"] for e in evs], ["attachment_added", "attachment_removed"])
        self.assertEqual((evs[0]["attachment_id"], evs[0]["order_id"], evs[0]["size"]),
                         ("A00001", self.oid, 6))
        self.assertEqual((evs[1]["attachment_id"], evs[1]["order_id"]), ("A00001", self.oid))
        self.assertNotIn("pixels", repr(evs))
