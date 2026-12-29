# Checkout page with delivery

Today an order is placed in one call and delivery is free. We are launching a real checkout page:
the customer enters an address, picks a delivery option with a price for that address, and pays.
`Api.place_order` stays as it is for the old clients.

All four calls need the permission `order:place` (403 without it). A checkout belongs to the
customer who started it; anybody else gets 404, as for an unknown id.

- `Api.start_checkout(principal, {"items", "coupon"})`: `items` is `{sku: qty}` and `coupon` is
  optional, with the same checks and status codes as `place_order` for bad input (400) and
  unknown products (404). 201 with `{"checkout": {...}}`. Stock is not touched yet.
- `Api.set_checkout_address(principal, {"id", "address"})`: `address` has the non-empty texts
  `name`, `street`, `city` and `country` (two capital letters), otherwise 400. 200 with the
  checkout. The page has a "change" link next to the address, so this can be called again.
- `Api.choose_delivery(principal, {"id", "option"})`: 200 with the checkout, 400 for an option that
  does not exist or is not offered in that country.
- `Api.pay_checkout(principal, {"id", "token"})`: charges the total and creates the order. 201 with
  `{"order": {...}}`. 400 if `token` is not text, 402 if the payment is declined, 409 if something
  is out of stock. After a 402 or 409 the customer can try to pay again. Once a checkout is paid,
  all calls on it answer 409.

Delivery prices in cents:

| country | `standard` | `express` |
|---|---|---|
| `US` | 500 | 1500 |
| `CA`, `MX` | 1200 | 2900 |
| all others | 2500 | not offered |

A checkout is shown as `{"id", "items", "address", "delivery", "total"}`. `address` is `None` until
entered, `delivery` is `None` until chosen and then `{"option", "price"}`. `total` is the usual
quote total for the items (with coupon and tax) plus the delivery price; delivery is not taxed or
discounted.

The order made by `pay_checkout` is a normal order in `shop.orders`, with two more keys, `address`
and `delivery`, as in the checkout. Its `quote` also has `delivery` (the price in cents), and
`quote["total"]` includes it, so that cancelling refunds the delivery too.

Events: `checkout_started`, `checkout_address_set` and `checkout_delivery_chosen`, each with
`checkout_id` (please keep the address itself out of them). Paying emits the same three events as
`place_order` does today, and nothing else.
