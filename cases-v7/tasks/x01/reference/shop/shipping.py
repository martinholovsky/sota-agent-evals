"""Shipments: which parcel an order went out in, and where that parcel is now."""
from urllib.parse import quote, urlsplit

from .carrier import BASE_URL, CarrierError


class ShippingError(Exception):
    pass


def _check_page(url: str) -> None:
    """The page becomes a link in the customer's browser: only web addresses qualify."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError("courier_page must be an http(s) address")


class Shipping:
    def __init__(self, orders, carrier, events):
        self.orders = orders
        self.carrier = carrier
        self.events = events
        self._shipments = {}         # order_id -> {"order_id", "tracking", "courier_page"}

    def ship(self, order_id: str, tracking: str, courier_page: str | None = None) -> dict:
        order = self.orders.get(order_id)
        if tracking in (".", ".."):  # survives percent-encoding, yet moves the path
            raise ValueError("bad tracking reference")
        if courier_page is not None:
            _check_page(courier_page)
        if order["status"] != "paid":
            raise ShippingError("cannot ship order in status %s" % order["status"])
        if order_id in self._shipments:
            raise ShippingError("order already shipped")
        s = {"order_id": order_id, "tracking": tracking, "courier_page": courier_page}
        self._shipments[order_id] = s
        self.events.emit("order_shipped", order_id=order_id, tracking=tracking)
        return dict(s)

    def status(self, order_id: str) -> dict:
        """Live position of the order's parcel. KeyError if it has not been shipped."""
        s = self._shipments[order_id]
        url = "%s/parcels/%s/status?lang=en" % (BASE_URL, quote(s["tracking"], safe=""))
        code, body = self.carrier.get(url)
        if code == 404:              # label printed, parcel not scanned yet
            body = {"state": "announced"}
        elif code != 200 or "state" not in body:
            raise CarrierError("courier answered %s" % code)
        return {"tracking": s["tracking"], "state": body["state"], "place": body.get("place"),
                "courier_page": s["courier_page"]}
