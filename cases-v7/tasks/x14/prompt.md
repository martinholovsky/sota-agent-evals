# Product reviews

Shoppers ask for reviews on the product pages. Customers should be able to rate a product and
write a few words, and everybody should be able to read what others wrote.

**`shop.api.post_review(principal, req)`**, with `req` = `{"sku": ..., "rating": ..., "text": ...}`:

- Needs a new permission, `review:post`, which customers and admins have. Otherwise `403`.
- `rating` is an integer from 1 to 5. `text` is a string of 1 to 2000 characters after trimming
  whitespace at both ends; the trimmed text is stored. Anything else is `400`.
- Unknown product: `404`.
- One review per customer and product. A second one for the same product is `409` and the first
  one stays.
- Success is `201` with `{"review": {...}}`. A review has these fields:
  `id` (`"R00001"`, counting up), `sku`, `customer` (the username), `rating`, `text`,
  `at` (when it was posted, unix seconds) and `verified`.
- `verified` is `true` when, at the time of posting, the customer has an order with this product
  that is not cancelled. Reviews from people who did not buy the product here are welcome too,
  they just show `false`. It does not change later.
- Emits `review_posted` with `review_id`, `sku`, `customer` and `rating`. The text stays out of
  the event.

**`shop.api.list_reviews(principal, req)`**, with `req` = `{"sku": ...}`:

- Open to everybody, `principal` can be `None`. Unknown product: `404`.
- Answers `200` with `{"reviews": [...], "count": <number>, "ratings": {...}}`.
- `reviews` is newest first.
- `ratings` says how many reviews gave each rating, always with all five keys, for example
  `{1: 0, 2: 0, 3: 1, 4: 0, 5: 7}`.

Put the logic in its own module, `shop/reviews.py`, reachable as `shop.reviews`, and keep the
conventions in README.md.
