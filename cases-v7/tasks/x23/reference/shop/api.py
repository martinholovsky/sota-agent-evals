"""Request handlers. Each takes a principal (from Users.login) and a plain-dict request,
and returns (status_code, body_dict). Handlers validate input and check permissions;
business rules live in the service modules.
"""
import re

from .auth import AuthError, require
from .inventory import OutOfStock
from .orders import OrderError


USERNAME_RE = re.compile(r"[a-z][a-z0-9._-]{2,29}")
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+")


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

    def register(self, req: dict):
        username, password, email = (req.get(k) for k in ("username", "password", "email"))
        if not all(isinstance(v, str) for v in (username, password, email)):
            return 400, {"error": "username, password and email (strings) required"}
        if not USERNAME_RE.fullmatch(username):
            return 400, {"error": "bad username"}
        if not EMAIL_RE.fullmatch(email):
            return 400, {"error": "bad email address"}
        if self.shop.users.exists(username):
            return 409, {"error": "username is taken"}
        try:
            self.shop.users.create(username, password, "customer", email.lower())
        except ValueError as e:
            return 400, {"error": str(e)}
        return 201, {"user": self.shop.users.profile(username)}

    def profile(self, principal, req: dict):
        try:
            require(principal, "account:manage")
        except AuthError as e:
            return 403, {"error": str(e)}
        return 200, {"user": self.shop.users.profile(principal["username"])}

    def change_password(self, principal, req: dict):
        try:
            require(principal, "account:manage")
        except AuthError as e:
            return 403, {"error": str(e)}
        current, new = req.get("current_password"), req.get("new_password")
        if not isinstance(current, str) or not isinstance(new, str):
            return 400, {"error": "current_password and new_password (strings) required"}
        if not self.shop.users.check_password(principal["username"], current):
            return 403, {"error": "current password is wrong"}
        if new == current:
            return 400, {"error": "the new password is the same as the current one"}
        try:
            self.shop.users.change_password(principal["username"], new)
        except ValueError as e:
            return 400, {"error": str(e)}
        return 200, {}
