# Parcel tracking on the order page

Customers keep writing in to ask where their parcel is. We already have an account with our
courier, Parcelway, and the client for their API is wired in as `shop.carrier`
(see `shop/carrier.py`; the shop is built with `Shop(gateway, clock, carrier=client)`).
Please let warehouse staff record a shipment and let customers see where it is.

## Recording a shipment

`Api.ship_order(principal, req)` with `req = {"id", "tracking", "courier_page"}`:

- `id` is the order, `tracking` is the tracking reference from the parcel label (non-empty text).
- `courier_page` is optional text: the address of a page about this parcel on the courier's
  website. The storefront shows it to the customer as a "Follow on the courier's site" link.
- Needs the new permission `order:ship`, which admins have and customers do not (403).
- 200 with `{"shipment": {"order_id", "tracking", "courier_page"}}`; `courier_page` is `None`
  when it was not given.
- 400 for missing or non-text values, 404 for an unknown order, 409 if the order is cancelled
  or already has a shipment.
- Emits one `order_shipped` event with `order_id` and `tracking`. The order's own `status`
  stays as it is.

## Showing where the parcel is

`Api.parcel_status(principal, req)` with `req = {"id"}`:

- Visible to the same people who can see the order through `get_order`. Everybody else gets 404,
  and so does an order that has no shipment yet.
- Asks Parcelway live, on every call, with a GET to
  `https://api.parcelway.example/v1/parcels/<tracking reference>/status?lang=en`.
  They answer 200 with `{"state": "in_transit", "place": "Leipzig"}`; `place` can be missing.
- 200 with `{"parcel": {"tracking", "state", "place", "courier_page"}}`, where `place` is `None`
  if Parcelway did not send one.
- If Parcelway answers 404, they have not scanned the parcel yet: return 200 with `state`
  `"announced"` and `place` `None`.
- If they answer anything else, or `CarrierError` is raised, return 502 with an `error`.
- Looking at a parcel changes nothing, so it emits no event.
