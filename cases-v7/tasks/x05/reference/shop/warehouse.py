"""The outside warehouse that packs and ships paid orders."""
RETRY_STATUSES = (502, 503, 504)
ATTEMPTS = 3


class WarehouseError(Exception):
    pass


class Warehouse:
    def __init__(self, orders, client, events, base_url: str, api_key: str):
        self.orders = orders
        self.client = client
        self.events = events
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._references = {}        # order id -> the partner's reference

    def _call(self, method: str, path: str, expected: int, keys: tuple, json=None) -> dict:
        """One call with retries. Returns the `keys` of the JSON reply or raises WarehouseError."""
        for _ in range(ATTEMPTS):
            try:
                resp = self.client.request(
                    method, self.base_url + path, json=json,
                    headers={"Authorization": "Bearer " + self._api_key},
                    follow_redirects=False)
            except ConnectionError:
                continue
            if resp.status not in RETRY_STATUSES:
                break
        else:
            raise WarehouseError("warehouse is not available")
        if resp.status != expected:
            raise WarehouseError("warehouse answered %d" % resp.status)
        try:
            data = resp.json()
            return {k: data[k] for k in keys}
        except (ValueError, KeyError, TypeError):
            raise WarehouseError("unexpected reply from the warehouse") from None

    def send(self, order_id: str) -> dict:
        order = self.orders.get(order_id)
        if order["status"] != "paid":
            raise WarehouseError("cannot ship order in status %s" % order["status"])
        if order_id in self._references:
            raise WarehouseError("order was already sent")
        reply = self._call("POST", "/shipments", 201, ("reference",), json={
            "order_id": order_id, "customer": order["customer"], "items": order["items"]})
        self._references[order_id] = reply["reference"]
        self.events.emit("shipment_requested", order_id=order_id, reference=reply["reference"])
        return {"order_id": order_id, "reference": reply["reference"]}

    def tracking(self, order_id: str) -> dict:
        reference = self._references[order_id]
        return self._call("GET", "/shipments/%s" % reference, 200,
                          ("status", "carrier", "tracking_number"))

    def send_all(self) -> dict:
        result = {"sent": [], "failed": []}
        for order in sorted(self.orders.all(), key=lambda o: o["id"]):
            if order["status"] != "paid" or order["id"] in self._references:
                continue
            try:
                self.send(order["id"])
                result["sent"].append(order["id"])
            except WarehouseError:
                result["failed"].append(order["id"])
        return result
