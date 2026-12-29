import unittest
from email.message import Message

from hidden.helpers import login, make_shop


def saved_as(value):
    """(disposition, file name) as a mail or HTTP client reads the header value."""
    m = Message()
    m["Content-Disposition"] = value
    return m.get_content_disposition(), m.get_filename()


class Documents(unittest.TestCase):
    def setUp(self):
        self.s, _, _ = make_shop()
        self.ann, self.root = login(self.s, "ann"), login(self.s, "root")
        self.s.users.create("bob", "another long password", "customer", "bob@example.com")
        self.bob = self.s.users.login("bob", "another long password")
        self.oid = self.s.orders.place("ann", {"TEA-1": 1}, "tok")["id"]

    def attach(self, who=None, **req):
        return self.s.api.attach_document(who or self.ann, dict(
            {"id": self.oid, "filename": "artwork.pdf", "content": b"%PDF-1"}, **req))

    def download(self, who, oid, did="D00001"):
        return self.s.api.download_document(who, {"id": oid, "document_id": did})

    def test_attach(self):
        code, body = self.attach()
        self.assertEqual(code, 201)
        self.assertEqual(body["document"], {
            "id": "D00001", "order_id": self.oid, "filename": "artwork.pdf", "size": 6,
            "uploaded_by": "ann"})
        ev = self.s.events.of_type("document_attached")
        self.assertEqual([(e["order_id"], e["document_id"], e["by"]) for e in ev],
                         [(self.oid, "D00001", "ann")])

    def test_download(self):
        self.attach()
        code, body = self.download(self.root, self.oid)
        self.assertEqual((code, body["content"]), (200, b"%PDF-1"))
        self.assertEqual(body["headers"]["Content-Type"], "application/pdf")
        self.assertEqual(body["headers"]["Content-Length"], "6")
        self.assertEqual(saved_as(body["headers"]["Content-Disposition"]),
                         ("attachment", "artwork.pdf"))

    def test_unknown_extension(self):
        self.attach(filename="notes")
        headers = self.download(self.ann, self.oid)[1]["headers"]
        self.assertEqual(headers["Content-Type"], "application/octet-stream")
        self.assertEqual(saved_as(headers["Content-Disposition"]), ("attachment", "notes"))

    def test_list_oldest_first(self):
        self.assertEqual(self.s.api.list_documents(self.ann, {"id": self.oid}),
                         (200, {"documents": []}))
        self.attach()
        self.attach(self.root, filename="note.txt", content=b"hi")
        code, body = self.s.api.list_documents(self.ann, {"id": self.oid})
        self.assertEqual(code, 200)
        self.assertEqual([(d["id"], d["filename"], d["size"], d["uploaded_by"])
                          for d in body["documents"]],
                         [("D00001", "artwork.pdf", 6, "ann"), ("D00002", "note.txt", 2, "root")])
        self.assertNotIn("content", body["documents"][0])

    def test_bad_input(self):
        for bad in ({"filename": ""}, {"filename": "  "}, {"filename": None}, {"filename": 3},
                    {"content": b""}, {"content": "text"}, {"content": None}):
            self.s.events.clock.t += 3600
            with self.subTest(bad=bad):
                self.assertEqual(self.attach(**bad)[0], 400)
        self.assertEqual(self.s.events.of_type("document_attached"), [])

    def test_strangers_get_404(self):
        self.attach()
        self.assertEqual(self.attach(self.bob)[0], 404)
        self.assertEqual(self.s.api.list_documents(self.bob, {"id": self.oid})[0], 404)
        self.assertEqual(self.download(self.bob, self.oid)[0], 404)

    def test_document_of_another_order_is_404(self):
        self.attach()
        other = self.s.orders.place("bob", {"TEA-1": 1}, "tok")["id"]
        self.assertEqual(self.download(self.bob, other)[0], 404)
        self.assertEqual(self.download(self.ann, self.oid, "D00009")[0], 404)

    def test_available_after_cancel(self):
        self.attach()
        self.s.orders.cancel(self.oid)
        self.assertEqual(self.download(self.ann, self.oid)[0], 200)
