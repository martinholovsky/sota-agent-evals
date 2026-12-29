"""Damaged-item claims: a customer reports a broken item from an order, with a JPEG photo."""


class ClaimError(Exception):
    pass


class DuplicateClaim(ClaimError):
    pass


class Claims:
    def __init__(self, orders, events):
        self.orders = orders
        self.events = events
        self._claims = {}
        self._photos = {}
        self._seq = 0

    def open(self, customer: str, order_id: str, sku: str, note: str, photo: bytes) -> dict:
        order = self.orders.get(order_id)
        if order["customer"] != customer:
            raise KeyError(order_id)
        if sku not in order["items"]:
            raise ClaimError("item is not in this order")
        if not photo.startswith(b"\xff\xd8\xff"):
            raise ClaimError("photo must be a JPEG")
        if any(c["order_id"] == order_id and c["sku"] == sku for c in self._claims.values()):
            raise DuplicateClaim("there already is a claim for this item")
        self._seq += 1
        cid = "C%05d" % self._seq
        self._claims[cid] = {"id": cid, "order_id": order_id, "sku": sku, "customer": customer,
                             "note": note, "status": "open"}
        self._photos[cid] = photo
        self.events.emit("claim_opened", claim_id=cid, order_id=order_id, sku=sku)
        return dict(self._claims[cid])

    def get(self, cid: str) -> dict:
        if cid not in self._claims:
            raise KeyError(cid)
        return dict(self._claims[cid])

    def photo(self, cid: str) -> bytes:
        return self._photos[cid]
