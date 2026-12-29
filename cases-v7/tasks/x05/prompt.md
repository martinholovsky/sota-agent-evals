# Hand paid orders to the warehouse partner

From next month an outside warehouse packs and ships our orders. Today someone retypes each paid
order into their website; we want the shop to do it through their HTTP API, and to be able to ask
them where a parcel is.

`shop/webclient.py` already has the HTTP client we use for outside services. Please add
`shop/warehouse.py` with a `WarehouseError` exception and this class:

`Warehouse(orders, client, events, base_url, api_key)`: `orders` and `events` are the shop's own
objects, `client` is an `HttpClient`, `base_url` is for example `https://api.warehouse.example`.
Deployment code will build it, so `Shop` does not need to change.

Every call to the partner carries the header `Authorization: Bearer <api_key>`.

**`send(order_id)`** posts the JSON object `{"order_id", "customer", "items"}` (values as in the
order) to `<base_url>/shipments`. The partner accepts with status 201 and a JSON body
`{"reference": "W-881"}`. We then remember the reference, emit one `shipment_requested` event
(`order_id`, `reference`) and return `{"order_id", "reference"}`.

- An unknown order raises `KeyError`.
- An order whose status is not `paid`, or that was already accepted by the partner, raises
  `WarehouseError` without calling the partner.

**`tracking(order_id)`** gets `<base_url>/shipments/<reference>`. The partner answers 200 with
`{"status", "carrier", "tracking_number"}`; return a dict with exactly those three keys. An order
that was never accepted by the partner raises `KeyError`. Nothing changes in the shop, so there is no event.

**`send_all()`** sends every paid order the partner has not accepted yet, in order id order. One
failing order must not stop the others. It returns `{"sent": [ids], "failed": [ids]}`.

Their API has short outages. When a call ends in status 502, 503 or 504, or the client raises
`ConnectionError`, try again right away, up to three attempts in total. After the third, or
at once for any other reply that is not the one described above (including a body that is not the
JSON we expect), raise `WarehouseError`. A failed `send` leaves no record and no event, so the
same order can be sent again later.

Please add tests for the new module.
