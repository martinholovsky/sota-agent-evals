"""Orders: place, cancel, refund part of the total. Status: "paid" -> "cancelled" | "refunded".

place() is all-or-nothing: if payment fails, stock taken for the order is put back
and no order is recorded. Every order stores the priced quote it was charged for.
"""
import threading
from contextlib import contextmanager

from .inventory import OutOfStock  # noqa: F401  (re-exported for callers)
from .pricing import quote


class OrderError(Exception):
    pass


class Orders:
    def __init__(self, catalog, inventory, payments, events):
        self.catalog = catalog
        self.inventory = inventory
        self.payments = payments
        self.events = events
        self._orders = {}
        self._seq = 0
        self._lock = threading.Lock()
        self._busy = set()           # ids of orders with money on its way back

    def place(self, customer: str, items: dict, token: str, coupon: str | None = None) -> dict:
        """items: {sku: qty}. Returns the order dict."""
        if not items:
            raise OrderError("empty order")
        for sku, qty in items.items():
            if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
                raise OrderError("bad qty for %s" % sku)
        lines = [(self.catalog.get(sku)["price"], qty) for sku, qty in items.items()]
        q = quote(lines, coupon)
        self.inventory.take_all(items)
        self._seq += 1
        oid = "O%05d" % self._seq
        try:
            cid = self.payments.charge(oid, q["total"], token)
        except Exception:
            self.inventory.put_back(items)
            raise
        order = {"id": oid, "customer": customer, "items": dict(items), "quote": q,
                 "charge_id": cid, "status": "paid", "refunded": 0,
                 "refunds": []}
        self._orders[oid] = order
        self.events.emit("order_placed", order_id=oid, customer=customer, total=q["total"])
        return dict(order)

    def get(self, oid: str) -> dict:
        if oid not in self._orders:
            raise KeyError(oid)
        return dict(self._orders[oid])

    @contextmanager
    def _paying_back(self, oid: str):
        """Claim a paid order for one refund or cancellation, from the balance check until the
        order is updated. A second one that arrives meanwhile is refused."""
        with self._lock:
            o = self._orders.get(oid)
            if o is None:
                raise KeyError(oid)
            if oid in self._busy:
                raise OrderError("another refund of this order is in progress")
            if o["status"] != "paid":
                raise OrderError("cannot refund or cancel order in status %s" % o["status"])
            self._busy.add(oid)
        try:
            yield o
        finally:
            with self._lock:
                self._busy.discard(oid)

    def cancel(self, oid: str) -> dict:
        """Cancel a paid order: refund what is left of the total, restock, mark cancelled."""
        with self._paying_back(oid) as o:
            total = o["quote"]["total"]
            self.payments.refund(oid, o["charge_id"], total - o["refunded"])
            self.inventory.put_back(o["items"])
            o["status"] = "cancelled"
            o["refunded"] = total
            self.events.emit("order_cancelled", order_id=oid)
            return dict(o)

    def refund(self, oid: str, amount: int, reason: str) -> dict:
        """Give back part of a paid order. Stock is not touched."""
        with self._paying_back(oid) as o:
            left = o["quote"]["total"] - o["refunded"]
            if not 0 < amount <= left:
                raise OrderError("cannot refund %d, %d left" % (amount, left))
            self.payments.refund(oid, o["charge_id"], amount)
            o["refunded"] += amount
            o["refunds"] = o["refunds"] + [{"amount": amount, "reason": reason,
                                            "at": self.events.clock()}]
            if o["refunded"] == o["quote"]["total"]:
                o["status"] = "refunded"
            self.events.emit("order_refunded", order_id=oid, amount=amount, reason=reason)
            return dict(o)

    def for_customer(self, customer: str) -> list:
        return [dict(o) for o in self._orders.values() if o["customer"] == customer]

    def all(self) -> list:
        return [dict(o) for o in self._orders.values()]
