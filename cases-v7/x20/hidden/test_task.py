import unittest

from hidden.helpers import login, make_shop


class Delivery(unittest.TestCase):
    def setUp(self):
        self.s, _, self.clock = make_shop()
        self.ann, self.root = login(self.s, "ann"), login(self.s, "root")

    def order(self, items=None, who="ann"):
        return self.s.orders.place(who, items or {"TEA-1": 1}, "tok")["id"]

    def set(self, oid, who=None, **details):
        self.clock.t += 600
        return self.s.api.set_delivery(who or self.ann, dict(details, id=oid))

    def manifest(self):
        code, body = self.s.api.carrier_manifest(self.root, {})
        self.assertEqual(code, 200)
        return body["manifest"]

    def test_set(self):
        oid = self.order()
        self.assertEqual(self.set(oid, recipient="Ann Baker", note="Leave at the side door"),
                         (200, {"delivery": {"order_id": oid, "recipient": "Ann Baker",
                                             "note": "Leave at the side door"}}))
        evs = self.s.events.of_type("delivery_set")
        self.assertEqual(len(evs), 1)
        self.assertEqual({k: v for k, v in evs[0].items() if k not in ("type", "at")},
                         {"order_id": oid})

    def test_note_is_optional(self):
        oid = self.order()
        self.assertEqual(self.set(oid, recipient="Ann Baker")[1]["delivery"]["note"], "")
        self.assertEqual(self.set(oid, recipient="Ann Baker", note="")[0], 200)

    def test_bad_input(self):
        oid = self.order()
        for details in ({}, {"recipient": ""}, {"recipient": "  "}, {"recipient": 5},
                        {"recipient": "Ann Baker", "note": 5}):
            self.assertEqual(self.set(oid, **details)[0], 400, details)
        self.assertEqual(self.manifest(), "")
        self.assertEqual(self.s.events.of_type("delivery_set"), [])

    def test_only_own_orders(self):
        oid = self.order()
        self.assertEqual(self.set("O09999", recipient="Ann Baker")[0], 404)
        self.assertEqual(self.set(oid, who=self.root, recipient="Root")[0], 404)
        self.assertEqual(self.set(oid, who={"username": "ann", "role": "ghost"}, recipient="Ann")[0], 403)
        self.assertEqual(self.manifest(), "")

    def test_cancelled_order_is_conflict(self):
        oid = self.order()
        self.s.orders.cancel(oid)
        self.assertEqual(self.set(oid, recipient="Ann Baker")[0], 409)

    def test_manifest(self):
        a = self.order({"TEA-1": 2, "MUG-1": 1})
        self.order()                                     # no details: not in the file
        b = self.order({"MUG-1": 1})
        self.set(b, recipient="Tom Reed")
        self.set(a, recipient="Ann Baker", note="Leave at the side door")
        n = len(self.s.events.events)
        self.assertEqual(self.manifest(), "O00001|Ann Baker|3|$39.60|Leave at the side door\n"
                                          "O00003|Tom Reed|1|$9.60|\n")
        self.assertEqual(len(self.s.events.events), n)

    def test_latest_details_win(self):
        oid = self.order()
        self.set(oid, recipient="Ann Baker", note="Ring twice")
        self.set(oid, recipient="Tom Reed")
        self.assertEqual(self.manifest(), "O00001|Tom Reed|1|$15.00|\n")

    def test_orders_cancelled_later_drop_out(self):
        oid = self.order()
        self.set(oid, recipient="Ann Baker")
        self.s.orders.cancel(oid)
        self.assertEqual(self.manifest(), "")

    def test_manifest_permission(self):
        self.assertEqual(self.s.api.carrier_manifest(self.ann, {})[0], 403)
