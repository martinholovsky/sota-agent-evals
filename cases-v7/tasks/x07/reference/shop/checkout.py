"""Checkout: collects items, address and delivery, then turns them into a paid order."""
from .orders import OrderError
from .pricing import quote

STANDARD_ELSEWHERE = {"standard": 2500}
DELIVERY_PRICES = {                # country -> option -> cents
    "US": {"standard": 500, "express": 1500},
    "CA": {"standard": 1200, "express": 2900},
    "MX": {"standard": 1200, "express": 2900},
}
ADDRESS_FIELDS = ("name", "street", "city", "country")


class CheckoutError(Exception):
    """The checkout is not in a state that allows this."""


def _clean_address(address) -> dict:
    if not isinstance(address, dict):
        raise ValueError("address (object) required")
    out = {f: address.get(f) for f in ADDRESS_FIELDS}
    for f, v in out.items():
        if not isinstance(v, str) or not v.strip():
            raise ValueError("address needs %s" % f)
    c = out["country"]
    if not (len(c) == 2 and c.isascii() and c.isalpha() and c.isupper()):
        raise ValueError("country must be two capital letters")
    return out


class Checkouts:
    def __init__(self, catalog, orders, events):
        self.catalog = catalog
        self.orders = orders
        self.events = events
        self._checkouts = {}
        self._seq = 0

    def _open(self, customer: str, cid: str) -> dict:
        c = self._checkouts.get(cid)
        if c is None or c["customer"] != customer:
            raise KeyError(cid)
        if c["paid"]:
            raise CheckoutError("checkout is already paid")
        return c

    def _view(self, c: dict) -> dict:
        lines = [(self.catalog.get(sku)["price"], qty) for sku, qty in c["items"].items()]
        total = quote(lines, c["coupon"])["total"]
        if c["delivery"]:
            total += c["delivery"]["price"]
        return {"id": c["id"], "items": dict(c["items"]), "total": total,
                "address": c["address"] and dict(c["address"]),
                "delivery": c["delivery"] and dict(c["delivery"])}

    def start(self, customer: str, items: dict, coupon: str | None = None) -> dict:
        if not items:
            raise OrderError("empty order")
        for sku, qty in items.items():
            if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
                raise OrderError("bad qty for %s" % sku)
        c = {"id": "C%05d" % (self._seq + 1), "customer": customer, "items": dict(items),
             "coupon": coupon, "address": None, "delivery": None, "paid": False}
        view = self._view(c)         # prices it, so unknown products and coupons stop here
        self._seq += 1
        self._checkouts[c["id"]] = c
        self.events.emit("checkout_started", checkout_id=c["id"], customer=customer)
        return view

    def set_address(self, customer: str, cid: str, address) -> dict:
        c = self._open(customer, cid)
        c["address"] = _clean_address(address)
        c["delivery"] = None         # it was priced for the previous address
        self.events.emit("checkout_address_set", checkout_id=cid)
        return self._view(c)

    def choose_delivery(self, customer: str, cid: str, option) -> dict:
        c = self._open(customer, cid)
        if c["address"] is None:
            raise CheckoutError("enter the address first")
        prices = DELIVERY_PRICES.get(c["address"]["country"], STANDARD_ELSEWHERE)
        if not isinstance(option, str) or option not in prices:
            raise ValueError("delivery option not offered: %r" % (option,))
        c["delivery"] = {"option": option, "price": prices[option]}
        self.events.emit("checkout_delivery_chosen", checkout_id=cid, option=option)
        return self._view(c)

    def pay(self, customer: str, cid: str, token: str) -> dict:
        c = self._open(customer, cid)
        if c["address"] is None or c["delivery"] is None:
            raise CheckoutError("address and delivery must be chosen before paying")
        order = self.orders.place(customer, c["items"], token, c["coupon"],
                                  address=c["address"], delivery=c["delivery"])
        c["paid"] = True
        return order
