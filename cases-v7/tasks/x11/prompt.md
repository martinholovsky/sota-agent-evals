# Edit products: sales and per-order limits

The shop team wants to run sales and to stop single buyers from emptying the shelf when they do.
Today a product can only be added and repriced. Please add product editing for the admin screens.

**Catalog.** Every product dict (from `add`, `get` and `listing`) gets three new fields:

- `on_sale`: true or false, starts as false
- `sale_price`: cents, starts as null
- `max_per_order`: the most units of this product in one order, starts as null, meaning no maximum

**Handler.** `shop.api.edit_product(principal, req)`, for people with the `catalog:edit` permission.
`req` is the decoded JSON body from the admin screen. It holds `sku` and any of `name`, `on_sale`,
`sale_price` and `max_per_order`. Fields that are not in the request keep their value. Sending null
for `sale_price` or `max_per_order` clears it.

- 200 with `{"product": <the product dict after the edit>}`
- 400 if the edit would leave the product with an empty name, with a sale price that is not positive
  or not below the regular price, with a maximum below 1, or on sale without a sale price
- 403 without the permission
- 404 if there is no such product

A refused edit changes nothing at all, even if only one of several fields was wrong. A successful
edit emits one `product_edited` event with `sku` and `changes` (a dict of the edited fields and
their new values), however many fields were sent. The regular price is still changed with
`catalog.set_price`, which stays as it is and does not look at the sale price.

**Orders.** While a product is on sale, new orders are charged its `sale_price` per unit instead of
`price`. Coupon and tax then work as they do today. Orders that were already placed do not change.
An order for more than `max_per_order` units of a product is refused with `OrderError`, before any
stock is taken or money charged, and `place_order` returns 400 for it as for other `OrderError`s.

For example, tea costs 1250 and the admin sends
`{"sku": "TEA-1", "on_sale": true, "sale_price": 1000, "max_per_order": 3}`. An order for two is now
charged 2400 including tax, and an order for four is refused.

Please add tests.
