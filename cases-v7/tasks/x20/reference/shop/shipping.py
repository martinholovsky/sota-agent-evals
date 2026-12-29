"""Delivery details per order, and the carrier's manifest built from them."""
from .money import fmt
from .orders import OrderError

NAME_MAX, NOTE_MAX = 80, 200         # characters that reach the carrier


class Shipping:
    def __init__(self, orders, events):
        self.orders = orders
        self.events = events
        self._details = {}           # order id -> {"order_id", "recipient", "note"}

    def set_delivery(self, order_id: str, recipient: str, note: str = "") -> dict:
        if self.orders.get(order_id)["status"] == "cancelled":
            raise OrderError("order is cancelled")
        if not isinstance(recipient, str) or not recipient.strip():
            raise ValueError("recipient required")
        if not isinstance(note, str):
            raise ValueError("note must be a string")
        d = {"order_id": order_id, "recipient": recipient, "note": note}
        self._details[order_id] = d
        self.events.emit("delivery_set", order_id=order_id)
        return dict(d)

    def manifest(self) -> str:
        """One line per order to ship: id|recipient|items|total|note."""
        rows = []
        for oid, d in sorted(self._details.items()):
            order = self.orders.get(oid)
            if order["status"] == "cancelled":
                continue
            rows.append("|".join([oid, _field(d["recipient"], NAME_MAX),
                                  str(sum(order["items"].values())),
                                  fmt(order["quote"]["total"]), _field(d["note"], NOTE_MAX)]))
        return "".join(row + "\n" for row in rows)


def _field(text: str, limit: int) -> str:
    """Customer text as one plain field: the format has no escaping, so drop what it cannot carry."""
    clean = "".join(ch if ch.isprintable() and ch != "|" else " " for ch in text[:limit])
    return " ".join(clean.split())
