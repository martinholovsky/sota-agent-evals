# Charge for delivery

Until now every order was picked up in the store. We have signed with a carrier and want to
charge its price for orders that we deliver. The carrier's client is already wired in as
`shop.carrier`; `shop/carrier.py` describes it.

**Placing an order**

`api.place_order` accepts an optional `postcode`. Without it nothing changes: the order is a
pick-up, and it looks and costs the same as today. With it:

- The fee is what `shop.carrier.rate(postcode, units)` returns, where `units` is the number of
  units in the order over all lines.
- The fee is added after tax. It is not taxed, and coupons do not reduce it.
- `order["quote"]` gets a `delivery` key with the fee in cents, and `total` includes the fee.
  `subtotal`, `discount` and `tax` stay what they would be for a pick-up.
- The customer is charged that total in one charge.
- `order["postcode"]` holds the postcode.
- Cancelling refunds the whole total, delivery included.

`orders.place` takes the postcode as an optional last argument named `postcode`. Pick-up orders
have neither the `delivery` key nor the `postcode` key.

**Showing the fee before the customer orders**

Add `api.delivery_quote(principal, {"items": {sku: qty}, "postcode": "..."})` for the basket
page.

- Needs the permission `order:place`, otherwise 403.
- Returns `200 {"fee": <cents>}` for that basket and postcode.
- It does not look at stock and changes nothing.

**Bad input, both handlers**

- A `postcode` that is not a string or is blank is 400. (For `place_order`, leaving it out or
  sending `None` means pick-up; for `delivery_quote` it is required.)
- Items are checked as `place_order` does it today: 400 for items that are not an object, for an
  empty basket and for a bad quantity, 404 for an unknown SKU.
