"""Request handlers. Each takes a principal (from Users.login) and a plain-dict request,
and returns (status_code, body_dict). Handlers validate input and check permissions;
business rules live in the service modules.
"""
from .auth import AuthError, can, require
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

    def _profile_owner(self, principal, req: dict):
        """Whose profile the request is about; None if the caller may not see it."""
        username = req.get("username", principal["username"])
        own = username == principal["username"]
        if not can(principal, "profile:own" if own else "profile:any"):
            return None
        return username if self.shop.users.exists(username) else None

    def get_profile(self, principal, req: dict):
        username = self._profile_owner(principal, req)
        if username is None:
            return 404, {"error": "no such user"}
        return 200, {"profile": self.shop.users.profile(username)}

    def update_profile(self, principal, req: dict):
        username = self._profile_owner(principal, req)
        if username is None:
            return 404, {"error": "no such user"}
        changes = req.get("changes")
        if not isinstance(changes, dict) or not changes:
            return 400, {"error": "changes (object) required"}
        try:
            return 200, {"profile": self.shop.users.update_profile(username, changes)}
        except ValueError as e:
            return 400, {"error": str(e)}
