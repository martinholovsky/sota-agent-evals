# Damaged-item claims

Customers sometimes receive a broken item. Today they email support and we lose track. Let them open a
claim in the shop, with a photo of the damage, and let staff look at the claim and the photo.

Add three handlers to `shop.api`. The photo travels as plain `bytes` in the request and response dicts.
The shop has no third-party packages and should stay that way.

`open_claim(principal, req)`, with `req = {"order_id": str, "sku": str, "note": str, "photo": bytes}`

- needs the new permission `claim:open` (403 without it)
- 400 if a field is missing or has the wrong type, if the photo is not a JPEG, or if the SKU is not in
  the order
- 404 if the order does not exist or is not the caller's own order
- 409 if there already is a claim for that order and SKU
- otherwise 201 and `{"claim": {...}}`, where the claim has `id`, `order_id`, `sku`, `customer`, `note`
  and `status`. Ids are `"C00001"`, `"C00002"` and so on, and the status of a new claim is `"open"`.
  The photo itself is not part of this dict.

`get_claim(principal, req)`, with `req = {"id": str}`

- 200 and `{"claim": {...}}`, the same dict as above
- the customer who opened the claim needs `claim:view_own`, anyone else needs `claim:view_any`
- 404 if there is no such claim or the caller may not see it

`get_claim_photo(principal, req)`, with `req = {"id": str}`

- 200 and `{"content_type": "image/jpeg", "photo": <bytes>}`, a JPEG that shows the picture the
  customer sent
- who may see it, and the 404s, are the same as for `get_claim`

Customers get `claim:open` and `claim:view_own`. Admins get those two and `claim:view_any`.

Opening a claim emits one `claim_opened` event with `claim_id`, `order_id` and `sku`. A refused claim
emits nothing and does not use up an id.

Please put the claim logic in its own module, `shop/claims.py`, available as `shop.claims`.
