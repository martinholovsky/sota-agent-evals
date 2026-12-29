"""Callbacks: a customer's own address that gets a message for each of their order events."""
from urllib.parse import urlsplit

from .outbound import OutboundError

EVENTS = ("order_placed", "order_cancelled")
MAX_TRIES = 3


class Callbacks:
    def __init__(self, orders, events, http):
        self.orders = orders
        self.events = events
        self.http = http
        self._urls = {}              # username -> url
        self._seen = 0               # how much of the event log was handled
        self._waiting = []           # [event, failed tries], oldest first

    def set(self, username: str, url: str) -> dict:
        if not isinstance(url, str):
            raise ValueError("url (string) required")
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("url must be a web address")
        self._urls[username] = url
        self.events.emit("callback_set", username=username)
        return {"url": url}

    def get(self, username: str) -> dict:
        return {"url": self._urls[username]}

    def remove(self, username: str) -> None:
        del self._urls[username]
        self.events.emit("callback_removed", username=username)

    def deliver(self) -> int:
        """Send everything that is waiting, one try each. Returns how many were delivered."""
        new = self.events.events[self._seen:]
        self._seen += len(new)
        queue = self._waiting + [[e, 0] for e in new if e["type"] in EVENTS]
        self._waiting = []
        delivered = 0
        for event, tries in queue:
            oid = event["order_id"]
            username = self.orders.get(oid)["customer"]
            url = self._urls.get(username)
            if url is None:
                continue
            if self._post(url, event):
                delivered += 1
                self.events.emit("callback_delivered", username=username, order_id=oid)
            elif tries + 1 < MAX_TRIES:
                self._waiting.append([event, tries + 1])
            else:
                self.events.emit("callback_failed", username=username, order_id=oid)
        return delivered

    def _post(self, url: str, event: dict) -> bool:
        try:
            status = self.http.post(url, {"event": event["type"], "order_id": event["order_id"],
                                          "at": event["at"]})
        except OutboundError:
            return False
        return 200 <= status < 300
