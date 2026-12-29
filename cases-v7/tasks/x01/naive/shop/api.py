"""Request handlers. Each takes a principal (from Users.login) and a plain-dict request,
and returns (status_code, body_dict). Handlers validate input and check permissions;
business rules live in the service modules.
"""
from .auth import AuthError, require
from .carrier import CarrierError
from .inventory import OutOfStock
from .orders import OrderError
from .shipping import ShippingError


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

    def ship_order(self, principal, req: dict):
        try:
            require(principal, "order:ship")
        except AuthError as e:
            return 403, {"error": str(e)}
        oid, tracking, page = req.get("id"), req.get("tracking"), req.get("courier_page")
        if not isinstance(oid, str) or not isinstance(tracking, str) or not tracking.strip():
            return 400, {"error": "id (string) and tracking (string) required"}
        if page is not None and not isinstance(page, str):
            return 400, {"error": "courier_page must be a string"}
        try:
            return 200, {"shipment": self.shop.shipping.ship(oid, tracking.strip(), page)}
        except ValueError as e:
            return 400, {"error": str(e)}
        except KeyError:
            return 404, {"error": "no such order"}
        except ShippingError as e:
            return 409, {"error": str(e)}

    def parcel_status(self, principal, req: dict):
        code, body = self.get_order(principal, req)
        if code != 200:
            return code, body
        try:
            return 200, {"parcel": self.shop.shipping.status(req["id"])}
        except KeyError:
            return 404, {"error": "no such parcel"}
        except CarrierError:
            return 502, {"error": "the courier is not answering, try again later"}
