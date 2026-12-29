# One entry point for the mobile app

The mobile team wants to talk to us through a single socket instead of one route per handler. We need
a small dispatcher that takes a message, finds the right handler and wraps the answer. The socket
worker (not part of this ticket) will call it for every message it reads.

Add `shop/rpc.py` with a class `Rpc(shop)`, and make it available as `shop.rpc`.

**`shop.rpc.call(principal, message)`** takes one message and returns one reply.

- A message is `{"id": ..., "action": "<name>", "req": {...}}`. `req` may be left out and then
  counts as `{}`. `id` is chosen by the app and may be left out.
- A reply is `{"id": <the message's id, or None>, "status": <status code>, "body": <body dict>}`,
  with status and body exactly as the handler returned them.
- Actions:
  - `order.place`, `order.get`, `order.cancel`: the existing `shop.api` handlers
  - `catalog.list`: new, open to every principal. Status 200 with
    `{"products": [{"sku", "name", "price"}, ...]}` for the active products, sorted by SKU
  - `actions`: new, open to every principal. Status 200 with `{"actions": [...]}`, the sorted names
    of all actions, including itself
- An action name that we do not know gives status 404.
- A message that is not a dict, an `action` that is not a string, or a `req` that is not a dict gives
  status 400. The reply still carries the `id` if there was one.
- The 400 and 404 bodies are `{"error": "<text>"}`.

**`shop.rpc.call_many(principal, messages)`** takes a list of messages (the app sends what it queued
while offline) and returns the list of replies in the same order. The messages are worked through
one after the other, so a later one sees the effect of an earlier one.

**`shop.rpc.stats()`** returns how often each known action was answered with each status since the
shop started, for example `{"order.get": {200: 3, 404: 1}}`. Actions that were never called are left
out, and so are messages with an unknown action or a bad format.

Reading and dispatching are not state changes, so the dispatcher does not need events of its own for
normal traffic.
