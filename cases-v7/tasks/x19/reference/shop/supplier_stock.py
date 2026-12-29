"""Stock at the wholesaler, as of the last refresh."""
from .supplier import BASE_URL, SupplierError

# A SKU has at most 20 characters, so an address with this many stays near 2,000 characters.
SKUS_PER_LOOKUP = 90


class SupplierStock:
    def __init__(self, catalog, inventory, supplier, events):
        self.catalog = catalog
        self.inventory = inventory
        self.supplier = supplier
        self.events = events
        self._figures = {}           # sku -> units the wholesaler had

    def _lookup(self, skus: list) -> dict:
        code, body = self.supplier.get("%s/stock?skus=%s" % (BASE_URL, ",".join(skus)))
        if code != 200:
            raise SupplierError("wholesaler answered %s" % code)
        stock = body.get("stock", {})
        return {sku: stock.get(sku, 0) for sku in skus}

    def refresh(self) -> dict:
        """Fetch the figures for the whole catalog. On SupplierError the old ones are kept."""
        skus = [p["sku"] for p in self.catalog.listing()]
        if not skus:
            return {"checked": 0, "available": 0}
        figures = {}
        for i in range(0, len(skus), SKUS_PER_LOOKUP):
            figures.update(self._lookup(skus[i:i + SKUS_PER_LOOKUP]))
        self._figures = figures
        result = {"checked": len(skus), "available": sum(1 for n in figures.values() if n > 0)}
        self.events.emit("supplier_stock_refreshed", **result)
        return result

    def availability(self) -> list:
        out = []
        for p in self.catalog.listing():
            if self.inventory.available(p["sku"]) > 0:
                status = "in_stock"
            elif self._figures.get(p["sku"], 0) > 0:
                status = "two_days"
            else:
                status = "sold_out"
            out.append({"sku": p["sku"], "name": p["name"], "price": p["price"], "status": status})
        return out
