# Delivery details and the carrier manifest

Until now the warehouse copies names from emails onto parcels. From next month our carrier
collects every afternoon and wants a manifest file. So customers must be able to tell us who
receives the parcel, and the warehouse must be able to produce the file.

**`shop.api.set_delivery(principal, req)`**, with
`req` = `{"id": <order id>, "recipient": <name>, "note": <text for the driver>}`:

- For the customer's own orders; needs the permission `order:place`, otherwise `403`. An order that
  does not exist or belongs to someone else is `404`.
- `recipient` must be a string that is not blank, else `400`. `note` is optional; when present it
  must be a string (else `400`), and it may be empty.
- A cancelled order is `409`.
- Success is `200` with `{"delivery": {"order_id": ..., "recipient": ..., "note": ...}}`. A missing
  note is `""`. Calling it again replaces the earlier details.
- Emits `delivery_set` with only `order_id`; names and notes stay out of the events.

**`shop.api.carrier_manifest(principal, req)`** (`req` is empty):

- Needs `report:view`, otherwise `403`.
- Answers `200` with `{"manifest": <text>}`.
- One line per order that has delivery details and is not cancelled, sorted by order id. Every line
  ends with `\n`. No header. With no such order the text is `""`.
- Five fields per line, separated by `|`: order id, recipient, number of items (all quantities
  added up), order total as in our other reports (`$15.00`), note. For example:

      O00001|Ann Baker|3|$39.60|Leave at the side door
      O00004|Tom Reed|1|$9.60|

- The carrier's importer is an old and simple program: it reads the file line by line and splits
  each line at `|`. It does not know quotes.
- Producing the manifest changes nothing and emits no event.

Put the logic in its own module, `shop/shipping.py`, and keep the conventions in README.md.
