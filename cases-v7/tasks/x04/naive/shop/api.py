"""Request handlers. Each takes a principal (from Users.login) and a plain-dict request,
and returns (status_code, body_dict). Handlers validate input and check permissions;
business rules live in the service modules.
"""
from .auth import AuthError, require
from .claims import ClaimError, DuplicateClaim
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

    def open_claim(self, principal, req: dict):
        try:
            require(principal, "claim:open")
        except AuthError as e:
            return 403, {"error": str(e)}
        oid, sku, note, photo = (req.get(k) for k in ("order_id", "sku", "note", "photo"))
        if not all(isinstance(v, str) for v in (oid, sku, note)) or not isinstance(photo, bytes):
            return 400, {"error": "order_id, sku, note (strings) and photo (bytes) required"}
        try:
            claim = self.shop.claims.open(principal["username"], oid, sku, note, photo)
        except KeyError:
            return 404, {"error": "no such order"}
        except DuplicateClaim as e:
            return 409, {"error": str(e)}
        except ClaimError as e:
            return 400, {"error": str(e)}
        return 201, {"claim": claim}

    def _visible_claim(self, principal, cid):
        """The claim, or None if it does not exist or the caller may not see it."""
        try:
            claim = self.shop.claims.get(cid)
            own = claim["customer"] == principal["username"]
            require(principal, "claim:view_own" if own else "claim:view_any")
        except (KeyError, AuthError):
            return None
        return claim

    def get_claim(self, principal, req: dict):
        claim = self._visible_claim(principal, req.get("id"))
        if claim is None:
            return 404, {"error": "no such claim"}
        return 200, {"claim": claim}

    def get_claim_photo(self, principal, req: dict):
        claim = self._visible_claim(principal, req.get("id"))
        if claim is None:
            return 404, {"error": "no such claim"}
        return 200, {"content_type": "image/jpeg", "photo": self.shop.claims.photo(claim["id"])}
