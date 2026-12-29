"""Request handlers. Each takes a principal (from Users.login) and a plain-dict request,
and returns (status_code, body_dict). Handlers validate input and check permissions;
business rules live in the service modules.
"""
from .auth import AuthError, TooManyAttempts, require
from .inventory import OutOfStock
from .orders import OrderError

RECENT_SIGN_INS = 5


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

    def login(self, req: dict):
        username, password, address = (req.get(k) for k in ("username", "password", "address"))
        if not all(isinstance(v, str) for v in (username, password, address)):
            return 400, {"error": "username, password and address (strings) required"}
        last = self.shop.users.sign_ins(username, 1)
        try:
            principal = self.shop.users.login(username, password, address)
        except TooManyAttempts as e:
            return 429, {"error": str(e)}
        except AuthError:
            return 401, {"error": "invalid credentials"}
        return 200, {"principal": principal, "last_sign_in": last[0] if last else None}

    def recent_sign_ins(self, principal, req: dict):
        try:
            require(principal, "account:view_own")
        except AuthError as e:
            return 403, {"error": str(e)}
        return 200, {"sign_ins": self.shop.users.sign_ins(principal["username"], RECENT_SIGN_INS)}
