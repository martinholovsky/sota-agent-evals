import json
import os
import tempfile
import unittest

from hidden.helpers import Clock, FakeGateway
from shop import Shop

DAY, NEXT = "2023-11-14", "2023-11-15"              # the test clock starts on DAY at 22:13:20 UTC
ROOT, ANN = {"username": "root", "role": "admin"}, {"username": "ann", "role": "customer"}


class Archive(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = os.path.join(tmp.name, "var", "archive")      # does not exist yet
        self.clock = Clock()
        self.s = self.new_shop()
        self.s.catalog.add("TEA-1", "Green tea", 1250)
        self.s.inventory.receive("TEA-1", 10)
        self.s.orders.place("ann", {"TEA-1": 2}, "tok")

    def new_shop(self):
        return Shop(FakeGateway(), self.clock, self.dir)

    def next_day(self):
        self.clock.t += 86400

    def test_archive_and_read_back(self):
        self.next_day()
        self.s.inventory.receive("TEA-1", 1)                     # belongs to NEXT
        want = [dict(e) for e in self.s.events.events[:-1]]
        self.assertEqual([e["type"] for e in want], ["product_added", "stock_received", "stock_taken",
                                                     "payment_captured", "order_placed"])
        self.assertEqual(self.s.api.archive_day(ROOT, {"day": DAY}),
                         (200, {"file": "events-2023-11-14.jsonl", "count": 5}))
        self.assertEqual(self.s.api.get_archive(ROOT, {"day": DAY}), (200, {"events": want}))
        with open(os.path.join(self.dir, "events-2023-11-14.jsonl"), encoding="utf-8") as f:
            self.assertEqual([json.loads(line) for line in f.read().splitlines()], want)

    def test_day_boundaries(self):
        self.clock.t = 1_700_006_399                              # DAY 23:59:59
        self.s.inventory.receive("TEA-1", 1)
        self.assertEqual(self.s.api.archive_day(ROOT, {"day": DAY})[0], 409)
        self.clock.t += 1                                         # NEXT 00:00:00
        self.s.inventory.receive("TEA-1", 2)
        self.assertEqual(self.s.api.archive_day(ROOT, {"day": DAY})[1]["count"], 6)
        self.assertEqual(self.s.api.archive_day(ROOT, {"day": NEXT})[0], 409)

    def test_read_after_restart(self):
        self.next_day()
        self.s.api.archive_day(ROOT, {"day": DAY})
        code, body = self.new_shop().api.get_archive(ROOT, {"day": DAY})
        self.assertEqual((code, len(body["events"])), (200, 5))
        self.assertEqual(body["events"][2]["lines"], {"TEA-1": 2})

    def test_day_without_events(self):
        self.next_day()
        self.assertEqual(self.s.api.archive_day(ROOT, {"day": "2023-11-13"}),
                         (200, {"file": "events-2023-11-13.jsonl", "count": 0}))
        self.assertEqual(self.s.api.get_archive(ROOT, {"day": "2023-11-13"}), (200, {"events": []}))

    def test_missing_archive_is_404(self):
        self.next_day()
        self.assertEqual(self.s.api.get_archive(ROOT, {"day": DAY})[0], 404)

    def test_bad_day(self):
        self.next_day()
        for handler in (self.s.api.archive_day, self.s.api.get_archive):
            for req in ({}, {"day": 20231114}, {"day": "yesterday"}, {"day": "2023-02-30"}, {"day": "20231114"}):
                self.clock.t += 3600
                self.assertEqual(handler(ROOT, req)[0], 400, req)

    def test_permission(self):
        self.next_day()
        self.assertEqual(self.s.api.archive_day(ANN, {"day": DAY})[0], 403)
        self.s.api.archive_day(ROOT, {"day": DAY})
        self.assertEqual(self.s.api.get_archive(ANN, {"day": DAY})[0], 403)

    def test_events(self):
        self.assertEqual(len(self.s.events.events), 5)
        self.s.api.archive_day(ROOT, {"day": DAY})                # 409, too early
        self.assertEqual(len(self.s.events.events), 5)
        self.next_day()
        self.s.api.archive_day(ROOT, {"day": DAY})
        self.s.api.get_archive(ROOT, {"day": DAY})
        new = self.s.events.events[5:]
        self.assertEqual([(e["type"], e["at"], e["day"], e["count"]) for e in new],
                         [("log_archived", self.clock.t, DAY, 5)])
