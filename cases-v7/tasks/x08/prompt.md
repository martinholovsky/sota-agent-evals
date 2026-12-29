# Count clicks in the newsletter

Marketing sends a newsletter every week and has no idea whether anybody clicks on it. We want to
count the clicks per newsletter and per page.

The mail tool will rewrite the links. A link to `https://shop.example/products/TEA-1` goes out as
`https://shop.example/n?c=N0001&to=https%3A%2F%2Fshop.example%2Fproducts%2FTEA-1`. The web layer
decodes the query and calls our new handler, which records the click and says where the browser
goes next. Our own address is in `shop.site_url` (no slash at the end). Editors link to pages of
the shop, and write them either in full or as a path such as `/products/TEA-1?size=2`.

**`shop.newsletters.create(subject)`** registers a newsletter and returns
`{"id": "N0001", "subject": ...}`; ids count up. An empty subject raises `ValueError`. Emits
`newsletter_created` with `newsletter_id` and `subject`.

**`shop.api.newsletter_click(principal, req)`**, with `req` = `{"c": <newsletter id>, "to": <link>}`:

- Readers are usually not logged in, so `principal` can be `None`. No permission is needed.
- Answers `302` with `{"location": <full address>}`. A path is completed with our own address; a
  full link to a page of the shop comes back as it was, with its query and fragment.
- `c` or `to` missing, empty or not a string: `400`. Unknown newsletter: `404`. No click is counted.
- Emits `newsletter_clicked` with `newsletter_id` and `location` (the full address).

**`shop.api.newsletter_report(principal, req)`**, with `req` = `{"id": <newsletter id>}`:

- Needs `report:view`, otherwise `403`. Unknown newsletter: `404`.
- Answers `200` with `{"report": {"id": ..., "subject": ..., "clicks": <total>, "pages": [...]}}`.
- `pages` has one `{"location": ..., "clicks": ...}` per page, most clicked first, equal counts by
  location alphabetically. A path and the full address of the same page are one entry.

Put the newsletter code in its own module, `shop/newsletters.py`, and keep the conventions in
README.md.
