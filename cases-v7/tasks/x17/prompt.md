# Send order events to the customer's own system

Several business customers copy their orders into their own software by hand. They asked us to call
them instead: a customer registers a callback address, and we post a small message there whenever one
of their orders is placed or cancelled. Every customer runs their own server, so every address is
different, for example `https://hooks.example.com/orders`.

`Shop` already takes an optional `http` object for outgoing calls, kept as `shop.http`. Its
interface is described in `shop/outbound.py`.

**Handlers** on `shop.api`, for people with the new permission `callback:manage`, which customers and
admins both get. Without it the answer is 403. Everyone manages only their own callback.

- `set_callback(principal, req)` with `{"url": ...}` registers the address, or replaces the one the
  person had. 200 with `{"callback": {"url": ...}}`; 400 if `url` is not usable. Emits `callback_set`
  with `username`.
- `get_callback(principal, req)`: 200 with `{"callback": {"url": ...}}`, or 404 if there is none.
- `remove_callback(principal, req)`: 200 with `{}`, or 404 if there is none. Emits
  `callback_removed` with `username`.

**Delivery.** A background job calls `shop.callbacks.deliver()` every minute. It goes through the
`order_placed` and `order_cancelled` events in the order they happened and posts each one to the
callback of the customer who owns the order:

```
{"event": "order_placed", "order_id": "O00001", "at": 1700000000}
```

where `at` is the time of the event. `deliver()` returns the number of messages delivered in this run.

- A message is delivered when the reply status is 200 to 299. Emit `callback_delivered` with
  `username` and `order_id`. It is never sent again.
- Any other status, or an `OutboundError`, is a failed try. The message is tried again in the next
  run, once per run. After the third failed try we give up on that message and emit
  `callback_failed` with `username` and `order_id`. A failing message does not hold up the others.
- If the customer has no callback at the moment `deliver()` handles an event, the event is skipped
  for good.

Please add tests.
