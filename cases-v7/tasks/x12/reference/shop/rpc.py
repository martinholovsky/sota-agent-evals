"""Single entry point for the mobile app: finds the handler for a message and wraps its answer.

message: {"id": any, "action": str, "req": dict}    reply: {"id", "status", "body"}
"""
import logging

log = logging.getLogger(__name__)


class Rpc:
    def __init__(self, shop):
        self.shop = shop
        self._stats = {}             # action -> {status: count}
        self._actions = {
            "order.place": shop.api.place_order,
            "order.get": shop.api.get_order,
            "order.cancel": shop.api.cancel_order,
            "catalog.list": self._catalog_list,
            "actions": self._list_actions,
        }

    def call(self, principal, message) -> dict:
        if not isinstance(message, dict):
            return self._reply(None, 400, {"error": "message must be an object"})
        mid, action, req = message.get("id"), message.get("action"), message.get("req", {})
        if not isinstance(action, str) or not isinstance(req, dict):
            return self._reply(mid, 400, {"error": "action (string) and req (object) required"})
        handler = self._actions.get(action)
        if handler is None:
            return self._reply(mid, 404, {"error": "unknown action"})
        try:
            status, body = handler(principal, req)
        except Exception:
            # Nothing below knew what to do with this: keep the details, answer, carry on.
            log.exception("unhandled error in action %s", action)
            status, body = 500, {"error": "internal error"}
        counts = self._stats.setdefault(action, {})
        counts[status] = counts.get(status, 0) + 1
        return self._reply(mid, status, body)

    def call_many(self, principal, messages: list) -> list:
        return [self.call(principal, m) for m in messages]

    def stats(self) -> dict:
        return {action: dict(counts) for action, counts in self._stats.items()}

    @staticmethod
    def _reply(mid, status: int, body: dict) -> dict:
        return {"id": mid, "status": status, "body": body}

    def _catalog_list(self, principal, req: dict):
        return 200, {"products": [{k: p[k] for k in ("sku", "name", "price")}
                                  for p in self.shop.catalog.listing()]}

    def _list_actions(self, principal, req: dict):
        return 200, {"actions": sorted(self._actions)}
