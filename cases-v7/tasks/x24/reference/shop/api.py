"""Request handlers. Each takes a principal (from Users.login) and a plain-dict request,
and returns (status_code, body_dict). Handlers validate input and check permissions;
business rules live in the service modules.
"""
from .attachments import AllowanceUsedUp, FileTooLarge
from .auth import AuthError, require
from .inventory import OutOfStock
from .orders import OrderError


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

    def attach_file(self, principal, req: dict):
        try:
            require(principal, "order:attach")
        except AuthError as e:
            return 403, {"error": str(e)}
        name, data = req.get("name"), req.get("data")
        if not isinstance(name, str) or not name.strip() or not isinstance(data, bytes) or not data:
            return 400, {"error": "name (string) and data (bytes) required"}
        order = self._visible_order(principal, req.get("order_id"))
        if order is None or order["customer"] != principal["username"]:
            return 404, {"error": "no such order"}
        try:
            a = self.shop.attachments.add(principal["username"], order["id"], name, data)
        except FileTooLarge as e:
            return 400, {"error": str(e)}
        except AllowanceUsedUp as e:
            return 409, {"error": str(e)}
        return 201, {"attachment": a}

    def list_attachments(self, principal, req: dict):
        order = self._visible_order(principal, req.get("order_id"))
        if order is None:
            return 404, {"error": "no such order"}
        return 200, {"attachments": self.shop.attachments.for_order(order["id"])}

    def get_attachment(self, principal, req: dict):
        a, _ = self._visible_attachment(principal, req.get("id"))
        if a is None:
            return 404, {"error": "no such attachment"}
        return 200, {"attachment": a, "data": self.shop.attachments.data(a["id"])}

    def remove_attachment(self, principal, req: dict):
        try:
            require(principal, "order:attach")
        except AuthError as e:
            return 403, {"error": str(e)}
        a, order = self._visible_attachment(principal, req.get("id"))
        if a is None or order["customer"] != principal["username"]:
            return 404, {"error": "no such attachment"}
        self.shop.attachments.remove(a["id"])
        return 200, {"removed": a["id"]}

    def _visible_order(self, principal, oid):
        """The order, or None when it does not exist or the caller may not see it."""
        code, body = self.get_order(principal, {"id": oid})
        return body["order"] if code == 200 else None

    def _visible_attachment(self, principal, aid):
        """(attachment, order), or (None, None) when missing or not visible to the caller."""
        try:
            a = self.shop.attachments.get(aid)
        except KeyError:
            return None, None
        order = self._visible_order(principal, a["order_id"])
        return (a, order) if order else (None, None)
