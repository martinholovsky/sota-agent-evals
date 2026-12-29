"""Request handlers. Each takes a principal (from Users.login) and a plain-dict request,
and returns (status_code, body_dict). Handlers validate input and check permissions;
business rules live in the service modules.
"""
import hashlib
import hmac
import json

from .auth import AuthError, require
from .inventory import OutOfStock
from .orders import OrderError

DISPUTE_TYPES = {"dispute.opened": "opened", "dispute.won": "won", "dispute.lost": "lost"}


class Api:
    def __init__(self, shop):
        self.shop = shop

    def place_order(self, principal, req: dict):
        try:
            require(principal, "order:place")
        except AuthError as e:
            return 403, {"error": str(e)}
        items, token = req.get("items"), req.get("token")
        if not isinstance(items, dict) or not isinstance(token, str):
            return 400, {"error": "items (object) and token (string) required"}
        try:
            order = self.shop.orders.place(principal["username"], items, token, req.get("coupon"))
        except (OrderError, ValueError) as e:
            return 400, {"error": str(e)}
        except KeyError as e:
            return 404, {"error": "unknown sku: %s" % e.args[0]}
        except OutOfStock as e:
            return 409, {"error": "out of stock: %s" % e.args[0]}
        return 201, {"order": order}

    def get_order(self, principal, req: dict):
        oid = req.get("id")
        try:
            order = self.shop.orders.get(oid)
        except KeyError:
            return 404, {"error": "no such order"}
        own = order["customer"] == principal["username"]
        try:
            require(principal, "order:view_own" if own else "order:view_any")
        except AuthError:
            return 404, {"error": "no such order"}       # do not reveal existence
        return 200, {"order": order}

    def cancel_order(self, principal, req: dict):
        try:
            require(principal, "order:cancel")
        except AuthError as e:
            return 403, {"error": str(e)}
        try:
            return 200, {"order": self.shop.orders.cancel(req.get("id"))}
        except KeyError:
            return 404, {"error": "no such order"}
        except OrderError as e:
            return 409, {"error": str(e)}

    def _signed_by_provider(self, body, signature) -> bool:
        secret = self.shop.webhook_secret
        if not secret or not isinstance(body, str) or not isinstance(signature, str):
            return False
        expected = hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected.encode(), signature.encode())

    def payment_notification(self, req: dict):
        """Called by the payment provider, so there is no principal: the signature decides."""
        body = req.get("body")
        if not self._signed_by_provider(body, req.get("signature")):
            self.shop.events.emit("payment_notification_refused",
                                  reason="wrong signature" if req.get("signature")
                                  else "no signature")
            return 403, {"error": "bad signature"}
        try:
            data = json.loads(body)
        except ValueError:
            return 400, {"error": "body is not JSON"}
        if not isinstance(data, dict) or not all(
                isinstance(data.get(k), str) for k in ("id", "type", "charge_id")):
            return 400, {"error": "id, type and charge_id (strings) required"}
        outcome = DISPUTE_TYPES.get(data["type"])
        if outcome is None:
            return 200, {"result": "ignored"}
        try:
            applied = self.shop.orders.apply_dispute(data["id"], outcome, data["charge_id"])
        except KeyError:
            return 404, {"error": "no such charge"}
        except OrderError as e:
            return 409, {"error": str(e)}
        return 200, {"result": "applied" if applied else "duplicate"}
