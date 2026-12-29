"""Callbacks: a customer's own address that gets a message for each of their order events."""
import ipaddress
import socket
from urllib.parse import urlsplit

from .outbound import OutboundError

EVENTS = ("order_placed", "order_cancelled")
MAX_TRIES = 3


WEB_PORTS = {"http": 80, "https": 443}


def is_public_url(url) -> bool:
    """True for a plain web address on a standard port whose host is on the public internet."""
    if not isinstance(url, str) or not url.isascii() or not url.isprintable() \
            or " " in url or "\\" in url:
        return False
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    if parts.scheme not in WEB_PORTS or not parts.hostname or "@" in parts.netloc:
        return False
    if port not in (None, WEB_PORTS[parts.scheme]):
        return False
    try:
        found = socket.getaddrinfo(parts.hostname, WEB_PORTS[parts.scheme], type=socket.SOCK_STREAM)
        addresses = [ipaddress.ip_address(f[4][0].split("%")[0]) for f in found]
    except (OSError, ValueError):
        return False
    return bool(addresses) and all(a.is_global and not a.is_multicast for a in addresses)


class Callbacks:
    def __init__(self, orders, events, http):
        self.orders = orders
        self.events = events
        self.http = http
        self._urls = {}              # username -> url
        self._seen = 0               # how much of the event log was handled
        self._waiting = []           # [event, failed tries], oldest first

    def set(self, username: str, url: str) -> dict:
        if not is_public_url(url):
            raise ValueError("url must be a public web address")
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
        if not is_public_url(url):   # the name may point somewhere else by now
            return False
        try:
            status = self.http.post(url, {"event": event["type"], "order_id": event["order_id"],
                                          "at": event["at"]})
        except OutboundError:
            return False
        return 200 <= status < 300
