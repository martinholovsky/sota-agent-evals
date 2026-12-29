"""Request handlers. Each takes a principal (from Users.login) and a plain-dict request,
and returns (status_code, body_dict). Handlers validate input and check permissions;
business rules live in the service modules.
"""
import re

from .auth import AuthError, require
from .inventory import OutOfStock
from .orders import OrderError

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

    def get_account(self, principal, req: dict):
        try:
            require(principal, "account:edit")
        except AuthError as e:
            return 403, {"error": str(e)}
        return 200, {"account": self.shop.users.account(principal["username"])}

    def update_account(self, principal, req: dict):
        try:
            require(principal, "account:edit")
        except AuthError as e:
            return 403, {"error": str(e)}
        users, username = self.shop.users, principal["username"]
        old = users.account(username)
        name = req.get("display_name", old["display_name"])
        email = req.get("email", old["email"])
        current, new_password = req.get("current_password", ""), req.get("new_password", "")
        if not all(isinstance(v, str) for v in (name, email, current, new_password)):
            return 400, {"error": "all fields must be strings"}
        name = name.strip()
        if not 1 <= len(name) <= 60:
            return 400, {"error": "display_name must be 1 to 60 characters"}
        if email != old["email"] and not EMAIL_RE.fullmatch(email):
            return 400, {"error": "email is not valid"}
        # a new password or mailbox hands over the account: ask who is there again
        if (new_password or email != old["email"]) and not users.password_ok(username, current):
            return 403, {"error": "current password is wrong"}
        try:
            return 200, {"account": users.update(username, name, email, new_password)}
        except ValueError as e:
            return 400, {"error": str(e)}
