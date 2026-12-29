import unittest

from shop.auth import ROLE_PERMISSIONS
from hidden.helpers import login, make_shop


class Reviews(unittest.TestCase):
    def setUp(self):
        self.s, _, self.clock = make_shop()
        self.ann, self.root = login(self.s, "ann"), login(self.s, "root")

    def post(self, who=None, **over):
        self.clock.t += 86_400                 # a day between any two posts
        req = {"sku": "TEA-1", "rating": 4, "text": "Nice and fresh"}
        req.update(over)
        return self.s.api.post_review(who or self.ann, req)

    def listing(self, sku="TEA-1"):
        code, body = self.s.api.list_reviews(None, {"sku": sku})
        self.assertEqual(code, 200)
        return body

    def test_post(self):
        code, body = self.post(text="  Nice and fresh\n")
        self.assertEqual(code, 201)
        want = {"id": "R00001", "sku": "TEA-1", "customer": "ann", "rating": 4,
                "text": "Nice and fresh", "at": self.clock.t, "verified": False}
        self.assertEqual(body["review"], want)
        self.assertEqual(self.listing()["reviews"], [want])

    def test_event(self):
        self.post()
        evs = self.s.events.of_type("review_posted")
        self.assertEqual(len(evs), 1)
        self.assertEqual({k: evs[0][k] for k in ("review_id", "sku", "customer", "rating")},
                         {"review_id": "R00001", "sku": "TEA-1", "customer": "ann", "rating": 4})
        self.assertNotIn("Nice and fresh", repr(self.s.events.events))

    def test_verified(self):
        self.s.orders.place("ann", {"TEA-1": 1}, "tok")
        gone = self.s.orders.place("ann", {"MUG-1": 1}, "tok")
        self.s.orders.cancel(gone["id"])
        self.assertIs(self.post()[1]["review"]["verified"], True)
        self.assertIs(self.post(sku="MUG-1")[1]["review"]["verified"], False)
        self.assertIs(self.post(self.root)[1]["review"]["verified"], False)

    def test_verified_does_not_change_later(self):
        o = self.s.orders.place("ann", {"TEA-1": 1}, "tok")
        self.post()
        self.s.orders.cancel(o["id"])
        self.assertIs(self.listing()["reviews"][0]["verified"], True)

    def test_second_review_is_conflict(self):
        self.assertEqual(self.post()[0], 201)
        self.assertEqual(self.post(rating=1, text="Changed my mind")[0], 409)
        self.assertEqual([r["rating"] for r in self.listing()["reviews"]], [4])
        self.assertEqual(len(self.s.events.of_type("review_posted")), 1)

    def test_list_newest_first_with_counts(self):
        self.post(rating=5)
        self.post(self.root, rating=3)
        self.post(sku="MUG-1", rating=1)
        body = self.listing()
        self.assertEqual([r["customer"] for r in body["reviews"]], ["root", "ann"])
        self.assertEqual(body["count"], 2)
        self.assertEqual(body["ratings"], {1: 0, 2: 0, 3: 1, 4: 0, 5: 1})

    def test_one_customer_many_products_over_time(self):
        for i in range(12):
            self.s.catalog.add("CUP-%d" % i, "Cup", 500)
            self.assertEqual(self.post(sku="CUP-%d" % i)[0], 201)

    def test_empty_list(self):
        self.assertEqual(self.listing(), {"reviews": [], "count": 0,
                                          "ratings": {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}})

    def test_bad_input(self):
        for over in ({"rating": 0}, {"rating": 6}, {"rating": 4.0}, {"rating": True}, {"rating": "5"},
                     {"text": "  "}, {"text": None}, {"text": "x" * 2001}):
            self.assertEqual(self.post(**over)[0], 400, over)
        self.assertEqual(self.listing()["count"], 0)
        self.assertEqual(self.post(text="x" * 2000)[0], 201)

    def test_unknown_product(self):
        self.assertEqual(self.post(sku="NOPE-1")[0], 404)
        self.assertEqual(self.s.api.list_reviews(None, {"sku": "NOPE-1"})[0], 404)

    def test_permission(self):
        for role in ("customer", "admin"):
            self.assertIn("review:post", ROLE_PERMISSIONS[role])
        self.assertEqual(self.post({"username": "ann", "role": "ghost"})[0], 403)
