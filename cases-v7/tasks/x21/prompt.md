# Payment disputes from the provider

When a cardholder disputes a payment, the payment provider tells us with an HTTP notification.
Today someone reads those in the provider's dashboard and we keep refunding orders that are
already disputed. The shop should process the notifications itself.

Add `api.payment_notification(req)`. There is no principal: the provider calls it, not a user.
`req` is `{"body": <str, the raw request body>, "signature": <str>}`.

**Signature.** The provider signs each notification: `signature` is the lowercase hex
HMAC-SHA256 of the UTF-8 body, keyed with the secret we share with them, `shop.webhook_secret`
(a string, passed to `Shop`). If the signature is missing or wrong, the answer is 403 and the
order stays as it is.

**Body.** JSON, for example `{"id": "ntf_81", "type": "dispute.opened", "charge_id": "ch_1"}`.
All three fields are strings. A signed body that is not such an object is 400. A dispute for a
`charge_id` that belongs to none of our orders is 404.

**What each type does**

| type | allowed when | effect on the order | event |
|---|---|---|---|
| `dispute.opened` | status is `paid`, no dispute yet | `order["dispute"] = "open"` | `dispute_opened` |
| `dispute.won` | dispute is `open` | `order["dispute"] = "won"` | `dispute_won` |
| `dispute.lost` | dispute is `open` | `order["dispute"] = "lost"`, `order["refunded"]` = the order total | `dispute_lost` |

- When it is not allowed: 409, and the order stays as it is.
- Applied: `200 {"result": "applied"}` and one event with `order_id` and `notification_id`.
  A lost dispute is money the provider has already taken back, so do not call the gateway.
- The provider may send the same notification again. An `id` that was already applied gives
  `200 {"result": "duplicate"}` and changes nothing.
- Any other `type` gives `200 {"result": "ignored"}`, whatever the charge.

**Cancelling.** An order whose dispute is `open` or `lost` can no longer be cancelled:
`cancel_order` answers 409. After `won` it can be cancelled as before.

Orders that never had a dispute have no `dispute` key.
