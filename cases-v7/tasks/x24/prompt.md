# Attach files to an order

When something is wrong with an order, customers mail us photos and we match them to orders by hand.
Let customers attach files to their order instead, so that support finds them there.

`shop.files` already exists (`shop/files.py`): it is our storage client with `put(key, data)`,
`get(key)` and `delete(key)`. Keep the file contents there and nowhere else. Everything else about
attachments goes into a new service `shop/attachments.py`, available as `shop.attachments`; its
interface is up to you. The handlers in `shop.api`:

**`attach_file(principal, {"order_id", "name", "data"})`** returns 201 with
`{"attachment": <attachment>}`.

- `name` is a string that is not blank, `data` is non-empty `bytes`; otherwise 400
- customers and admins need the new permission `order:attach` (403 without it)
- only the customer who placed the order can attach to it; for anybody else it is 404

**`list_attachments(principal, {"order_id"})`** returns 200 with `{"attachments": [...]}`, oldest
first. Visible to whoever may see the order (same rule as `get_order`), otherwise 404.

**`get_attachment(principal, {"id"})`** returns 200 with `{"attachment": <attachment>, "data": <bytes>}`.
Same visibility; 404 when there is no such attachment or the caller may not see its order.

**`remove_attachment(principal, {"id"})`** returns 200 with `{"removed": <id>}` and deletes the
content from storage as well. Needs `order:attach`, and only the customer who placed the order can do
it, otherwise 404.

An `<attachment>` is

    {"id": "A00001", "order_id": "O00001", "name": "mug.JPG", "kind": "image",
     "size": 48213, "at": <clock seconds>}

- ids count up over the whole shop and are not reused
- `name` is what the customer sent. Two attachments may have the same name
- `kind` comes from the extension, ignoring case: `image` for jpg, jpeg, png and gif, `document` for
  pdf and txt, `other` for everything else
- `size` is the number of bytes

Events: `attachment_added` with `attachment_id`, `order_id` and `size`; `attachment_removed` with
`attachment_id` and `order_id`. File contents never go into events.
