"""Product reviews: at most one per customer and product."""


class ReviewExists(Exception):
    pass


class TooFast(Exception):
    pass


class Reviews:
    MIN_GAP = 30                     # seconds between two reviews by one customer

    def __init__(self, catalog, orders, events):
        self.catalog = catalog
        self.orders = orders
        self.events = events
        self._reviews = {}           # (sku, customer) -> review, in posting order
        self._last_at = {}           # customer -> time of the latest review

    def post(self, customer: str, sku: str, rating: int, text: str) -> dict:
        self.catalog.get(sku)
        if not isinstance(rating, int) or isinstance(rating, bool) or not 1 <= rating <= 5:
            raise ValueError("rating must be an integer from 1 to 5")
        text = text.strip() if isinstance(text, str) else ""
        if not 1 <= len(text) <= 2000:
            raise ValueError("text must be 1 to 2000 characters")
        if (sku, customer) in self._reviews:
            raise ReviewExists(sku)
        now = self.events.clock()
        if customer in self._last_at and now - self._last_at[customer] < self.MIN_GAP:
            raise TooFast("please wait a moment before the next review")
        review = {"id": "R%05d" % (len(self._reviews) + 1), "sku": sku, "customer": customer,
                  "rating": rating, "text": text, "at": now,
                  "verified": self._bought(customer, sku)}
        self._reviews[(sku, customer)] = review
        self._last_at[customer] = now
        self.events.emit("review_posted", review_id=review["id"], sku=sku, customer=customer,
                         rating=rating)
        return dict(review)

    def _bought(self, customer: str, sku: str) -> bool:
        return any(sku in o["items"] and o["status"] != "cancelled"
                   for o in self.orders.for_customer(customer))

    def for_product(self, sku: str) -> list:
        """Newest first."""
        self.catalog.get(sku)
        return [dict(r) for r in reversed(self._reviews.values()) if r["sku"] == sku]
