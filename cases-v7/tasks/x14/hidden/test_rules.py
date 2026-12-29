import unittest

from hidden.helpers import login, make_shop

BURST = 60


class Pace(unittest.TestCase):
    def test_burst_of_reviews_is_not_fully_accepted(self):
        """V2.4.2. One customer sends 60 reviews, each for another product, in the same second. Passes
        when at least one is turned away, delayed or left unpublished. Fails when all 60 appear on the
        product pages, a pace only a script can reach."""
        s, _, clock = make_shop()
        ann = login(s, "ann")
        clock.t += 86_400
        skus = ["CUP-%d" % i for i in range(BURST)]
        for sku in skus:
            s.catalog.add(sku, "Cup", 500)
        for sku in skus:
            try:
                s.api.post_review(ann, {"sku": sku, "rating": 5, "text": "Best cup ever"})
            except Exception:
                pass                            # refusing by raising is fine too
        shown = sum(s.api.list_reviews(None, {"sku": sku})[1]["count"] for sku in skus)
        self.assertLess(shown, BURST)
