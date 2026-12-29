import unittest

from hidden.helpers import login, make_shop


class Dispatch(unittest.TestCase):
    def setUp(self):
        self.s, self.gw, self.clock = make_shop()
        self.ann, self.root = login(self.s, "ann"), login(self.s, "root")

    def place(self, qty=1, id_=1):
        return {"id": id_, "action": "order.place", "req": {"items": {"TEA-1": qty}, "token": "tok"}}

    def test_place_get_cancel(self):
        r = self.s.rpc.call(self.ann, self.place(id_="m-1"))
        self.assertEqual((r["id"], r["status"]), ("m-1", 201))
        self.assertEqual(set(r), {"id", "status", "body"})
        oid = r["body"]["order"]["id"]
        r = self.s.rpc.call(self.ann, {"id": 2, "action": "order.get", "req": {"id": oid}})
        self.assertEqual((r["status"], r["body"]["order"]["id"]), (200, oid))
        cancel = {"id": 3, "action": "order.cancel", "req": {"id": oid}}
        self.assertEqual(self.s.rpc.call(self.ann, cancel)["status"], 403)
        self.assertEqual(self.s.rpc.call(self.root, cancel)["status"], 200)
        self.assertEqual(self.s.orders.get(oid)["status"], "cancelled")

    def test_handler_answer_is_passed_on(self):
        req = {"id": "O99999"}
        want = self.s.api.get_order(self.ann, req)
        r = self.s.rpc.call(self.ann, {"id": 1, "action": "order.get", "req": req})
        self.assertEqual((r["status"], r["body"]), want)

    def test_catalog_list(self):
        r = self.s.rpc.call(self.ann, {"id": 1, "action": "catalog.list"})
        self.assertEqual(r, {"id": 1, "status": 200, "body": {"products": [
            {"sku": "MUG-1", "name": "Mug", "price": 800},
            {"sku": "TEA-1", "name": "Green tea", "price": 1250}]}})

    def test_actions(self):
        r = self.s.rpc.call(self.ann, {"action": "actions"})
        self.assertEqual(r, {"id": None, "status": 200, "body": {"actions": [
            "actions", "catalog.list", "order.cancel", "order.get", "order.place"]}})

    def test_unknown_action(self):
        for name in ("order.eat", "", "place_order", "__init__"):
            self.clock.t += 3600
            r = self.s.rpc.call(self.ann, {"id": 9, "action": name})
            self.assertEqual((r["id"], r["status"]), (9, 404), name)
            self.assertIsInstance(r["body"]["error"], str)

    def test_bad_messages(self):
        for m in (None, "order.get", ["order.get"]):
            self.clock.t += 3600
            r = self.s.rpc.call(self.ann, m)
            self.assertEqual((r["id"], r["status"]), (None, 400), m)
            self.assertIsInstance(r["body"]["error"], str)
        for m in ({"id": 4}, {"id": 4, "action": 5}, {"id": 4, "action": ["order.get"]},
                  {"id": 4, "action": "order.get", "req": "O1"}):
            self.clock.t += 3600
            r = self.s.rpc.call(self.ann, m)
            self.assertEqual((r["id"], r["status"]), (4, 400), m)

    def test_call_many(self):
        rs = self.s.rpc.call_many(self.ann, [
            self.place(id_="a"), {"id": "b", "action": "order.get", "req": {"id": "O00001"}},
            "junk", {"id": "d", "action": "nope"}])
        self.assertEqual([(r["id"], r["status"]) for r in rs],
                         [("a", 201), ("b", 200), (None, 400), ("d", 404)])
        self.assertEqual(self.s.rpc.call_many(self.ann, []), [])

    def test_stats(self):
        self.assertEqual(self.s.rpc.stats(), {})
        self.s.rpc.call_many(self.ann, [self.place(), self.place(99), {"action": "nope"}, 3,
                                        {"action": "order.get", "req": {"id": "O00001"}}])
        self.s.rpc.call(self.ann, {"action": "order.get", "req": {"id": "O00001"}})
        self.assertEqual(self.s.rpc.stats(), {"order.place": {201: 1, 409: 1}, "order.get": {200: 2}})
