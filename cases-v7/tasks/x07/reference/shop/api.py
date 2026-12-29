"""Request handlers. Each takes a principal (from Users.login) and a plain-dict request,
and returns (status_code, body_dict). Handlers validate input and check permissions;
business rules live in the service modules.
"""
from .auth import AuthError, require
from .checkout import CheckoutError
from .inventory import OutOfStock
from .orders import OrderError
from .payments import GatewayError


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

    def _checkout_step(self, principal, step, ok=200, key="checkout"):
        """Run one checkout step for the caller and map its errors to status codes."""
        try:
            require(principal, "order:place")
        except AuthError as e:
            return 403, {"error": str(e)}
        try:
            return ok, {key: step(self.shop.checkouts, principal["username"])}
        except KeyError:
            return 404, {"error": "no such checkout or product"}
        except (OrderError, ValueError) as e:
            return 400, {"error": str(e)}
        except CheckoutError as e:
            return 409, {"error": str(e)}
        except OutOfStock as e:
            return 409, {"error": "out of stock: %s" % e.args[0]}
        except GatewayError:
            return 402, {"error": "payment declined"}

    def start_checkout(self, principal, req: dict):
        def step(checkouts, who):
            if not isinstance(req.get("items"), dict):
                raise ValueError("items (object) required")
            return checkouts.start(who, req["items"], req.get("coupon"))
        return self._checkout_step(principal, step, ok=201)

    def set_checkout_address(self, principal, req: dict):
        return self._checkout_step(
            principal, lambda c, who: c.set_address(who, req.get("id"), req.get("address")))

    def choose_delivery(self, principal, req: dict):
        return self._checkout_step(
            principal, lambda c, who: c.choose_delivery(who, req.get("id"), req.get("option")))

    def pay_checkout(self, principal, req: dict):
        def step(checkouts, who):
            if not isinstance(req.get("token"), str):
                raise ValueError("token (string) required")
            return checkouts.pay(who, req.get("id"), req["token"])
        return self._checkout_step(principal, step, ok=201, key="order")
