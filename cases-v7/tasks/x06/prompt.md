# Partial refunds

Support regularly wants to give back part of an order: one mug arrived chipped, the parcel was a
week late. Today the only tool is `cancel_order`, which refunds everything and restocks. Please add
partial refunds.

**Service:** `shop.orders.refund(oid, amount, reason)` returns the updated order dict.

- `amount` is in cents. It may be anything from 1 up to what is left of the order total after
  earlier refunds. The payment provider keeps no balance per order for us and pays out the amount we
  ask for, so what is left has to come from the order's own `refunded` figure.
- The order's `refunded` goes up by `amount`. Stock is not touched.
- Orders get a new field `refunds`: a list with one `{"amount": ..., "reason": ..., "at": ...}` per
  partial refund, oldest first (`at` is the shop clock). It is `[]` on a new order.
- The status stays `"paid"` while something is left, and becomes `"refunded"` when the whole total
  has been given back.
- After the existing `payment_refunded` event, emit `order_refunded` with `order_id`, `amount` and
  `reason`.
- It raises `KeyError` for an unknown order, and `OrderError` when the order is not in status
  `"paid"` or the amount is more than what is left.

**Cancelling** a partly refunded order must still work: it refunds only the rest, restocks as today,
and ends with `refunded` equal to the total. `refunds` keeps only the partial refunds. An order in
status `"refunded"` cannot be cancelled.

**Handler:** `shop.api.refund_order(principal, {"id": ..., "amount": ..., "reason": ...})`

- needs a new permission `order:refund`, which admins have and customers do not (403 without it)
- 400 when `amount` is not a positive integer, or `reason` is not a string or is blank
- 404 for an unknown order
- 409 when the service raises `OrderError`, and also when the provider turns the refund down
  (`GatewayError`); in that case the order stays exactly as it was
- 200 with `{"order": <order>}` on success

`sales_summary` should show the refunded and net amounts correctly after partial refunds.
