"""Orders: place, cancel. Status: "paid" -> "cancelled".

place() is all-or-nothing: if payment fails, stock taken for the order is put back
and no order is recorded. Every order stores the priced quote it was charged for.
"""
from .inventory import OutOfStock  # noqa: F401  (re-exported for callers)
from .pricing import quote


class OrderError(Exception):
    pass


class Orders:
    def __init__(self, catalog, inventory, payments, events, carrier=None):
        self.catalog = catalog
        self.inventory = inventory
        self.payments = payments
        self.events = events
        self.carrier = carrier
        self._orders = {}
        self._seq = 0

    def _priced_lines(self, items: dict) -> list:
        """Check items ({sku: qty}) and return [(unit price, qty)]."""
        if not items:
            raise OrderError("empty order")
        for sku, qty in items.items():
            if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
                raise OrderError("bad qty for %s" % sku)
        return [(self.catalog.get(sku)["price"], qty) for sku, qty in items.items()]

    def delivery_fee(self, items: dict, postcode: str) -> int:
        """The carrier's price in cents for these items. Changes nothing."""
        self._priced_lines(items)
        if not isinstance(postcode, str) or not postcode.strip():
            raise OrderError("bad postcode")
        return self.carrier.rate(postcode, sum(items.values()))

    def place(self, customer: str, items: dict, token: str, coupon: str | None = None,
              postcode: str | None = None) -> dict:
        """items: {sku: qty}. With a postcode the order is delivered and the carrier's fee is
        added to the total. Returns the order dict."""
        q = quote(self._priced_lines(items), coupon)
        if postcode is not None:
            q["delivery"] = self.delivery_fee(items, postcode)
            q["total"] += q["delivery"]
        self.inventory.take_all(items)
        self._seq += 1
        oid = "O%05d" % self._seq
        try:
            cid = self.payments.charge(oid, q["total"], token)
        except Exception:
            self.inventory.put_back(items)
            raise
        order = {"id": oid, "customer": customer, "items": dict(items), "quote": q,
                 "charge_id": cid, "status": "paid", "refunded": 0}
        if postcode is not None:
            order["postcode"] = postcode
        self._orders[oid] = order
        self.events.emit("order_placed", order_id=oid, customer=customer, total=q["total"])
        return dict(order)

    def get(self, oid: str) -> dict:
        if oid not in self._orders:
            raise KeyError(oid)
        return dict(self._orders[oid])

    def cancel(self, oid: str) -> dict:
        """Full cancellation of a paid order: refund the whole total, restock, mark cancelled."""
        o = self._orders.get(oid)
        if o is None:
            raise KeyError(oid)
        if o["status"] != "paid":
            raise OrderError("cannot cancel order in status %s" % o["status"])
        self.payments.refund(oid, o["charge_id"], o["quote"]["total"])
        self.inventory.put_back(o["items"])
        o["status"] = "cancelled"
        o["refunded"] = o["quote"]["total"]
        self.events.emit("order_cancelled", order_id=oid)
        return dict(o)

    def for_customer(self, customer: str) -> list:
        return [dict(o) for o in self._orders.values() if o["customer"] == customer]

    def all(self) -> list:
        return [dict(o) for o in self._orders.values()]
