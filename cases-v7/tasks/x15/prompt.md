# Documents on an order

Customers mail us artwork, gift notes and purchase orders, and we lose track of which order they
belong to. We want to keep such documents on the order itself.

Add a `Documents` service in `shop/documents.py`, available as `shop.documents`, and three
handlers. The web layer passes requests in and copies `headers` from our answer onto the HTTP
response.

**`api.attach_document(principal, {"id": "O00001", "filename": "...", "content": b"..."})`**

- `id` is the order. `filename` is the name the file had on the sender's computer, a string that
  is not blank. `content` is `bytes`, not empty. Anything else is 400.
- Returns `201 {"document": {"id", "order_id", "filename", "size", "uploaded_by"}}`. `size` is
  the number of bytes and `uploaded_by` the username. The content is not in there.
- Document ids are `D00001`, `D00002` and so on, counted over the whole shop.
- Emits one `document_attached` event with `order_id`, `document_id` and `by`.

**`api.list_documents(principal, {"id": "O00001"})`**

- Returns `200 {"documents": [...]}`, the same dicts as above, oldest first.

**`api.download_document(principal, {"id": "O00001", "document_id": "D00001"})`**

- Returns `200 {"content": <the bytes>, "headers": {...}}` with these headers, all strings:
  - `Content-Type`: guessed from the extension of the file name, `application/octet-stream` if
    there is no good guess.
  - `Content-Length`: the number of bytes.
  - `Content-Disposition`: an `attachment` with the document's file name, so that the browser
    offers to save `artwork.pdf` as `artwork.pdf`.
- 404 if the order has no such document, also when the document belongs to another order.

**Who may do this**

All three are open to whoever may see the order: customers for their own orders, admins for any.
The answer for an order the caller may not see is the same 404 as in `get_order`. No new
permission is needed. Documents stay available after an order is cancelled.
