"""Products. A SKU is uppercase letters/digits/hyphens, 3-20 chars."""
import re

SKU_RE = re.compile(r"[A-Z0-9-]{3,20}")
EDITABLE = ("name", "on_sale", "sale_price", "max_per_order")


class Catalog:
    def __init__(self, events):
        self.events = events
        self._products = {}          # sku -> {"sku", "name", "price", "active",
                                     #         "on_sale", "sale_price", "max_per_order"}

    def add(self, sku: str, name: str, price: int) -> dict:
        if not SKU_RE.fullmatch(sku):
            raise ValueError("bad sku: %r" % sku)
        if sku in self._products:
            raise ValueError("duplicate sku: %s" % sku)
        if not isinstance(price, int) or isinstance(price, bool) or price <= 0:
            raise ValueError("price must be positive int cents")
        p = {"sku": sku, "name": name, "price": price, "active": True,
             "on_sale": False, "sale_price": None, "max_per_order": None}
        self._products[sku] = p
        self.events.emit("product_added", sku=sku, price=price)
        return dict(p)

    def get(self, sku: str) -> dict:
        if sku not in self._products:
            raise KeyError(sku)
        return dict(self._products[sku])

    def set_price(self, sku: str, price: int) -> None:
        if sku not in self._products:
            raise KeyError(sku)
        if not isinstance(price, int) or isinstance(price, bool) or price <= 0:
            raise ValueError("price must be positive int cents")
        old = self._products[sku]["price"]
        self._products[sku]["price"] = price
        self.events.emit("price_changed", sku=sku, old=old, new=price)

    def edit(self, sku: str, changes: dict) -> dict:
        """Change any of EDITABLE. Checks the product as it would be, then applies all or nothing."""
        if sku not in self._products:
            raise KeyError(sku)
        new = {**self._products[sku], **changes}
        if not isinstance(new["name"], str) or not new["name"].strip():
            raise ValueError("name must be non-empty text")
        if not isinstance(new["on_sale"], bool):
            raise ValueError("on_sale must be true or false")
        for field in ("sale_price", "max_per_order"):
            v = new[field]
            if v is not None and (not isinstance(v, int) or isinstance(v, bool) or v <= 0):
                raise ValueError("%s must be a positive int or null" % field)
        if new["sale_price"] is not None and new["sale_price"] >= new["price"]:
            raise ValueError("sale_price must be below the regular price")
        if new["on_sale"] and new["sale_price"] is None:
            raise ValueError("a product on sale needs a sale_price")
        self._products[sku] = new
        self.events.emit("product_edited", sku=sku, changes=dict(changes))
        return dict(new)

    def unit_price(self, sku: str) -> int:
        """What one unit costs right now, in cents."""
        p = self.get(sku)
        return p["sale_price"] if p["on_sale"] else p["price"]

    def listing(self) -> list:
        """Active products, sorted by SKU."""
        return [dict(p) for _, p in sorted(self._products.items()) if p["active"]]
