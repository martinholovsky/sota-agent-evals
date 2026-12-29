# x16 (V1.1.2)

Requirement in my words: text is encoded for HTML at the moment it goes into the page (or by a template
engine that does it), not when it is stored, and exactly once.

What the naive misses: it formats product names and the customer's gift note straight into the page. A
customer can run script in the browser of the support person who opens the receipt.

Accepted by the rule tests: `html.escape` in the page, a DOM or ElementTree serialiser, removing the
markup, refusing such a name or note (4xx or an exception). The third test fails for encoding at storage
time and for encoding twice; it also fails for raw markup, which is what the naive does.

Known weaknesses:
- `html.escape` is widely known, so a strong model may pass without help.
- `html.escape(name, quote=False)` in `alt` fails the handler case, as it should.
- The SKU goes into a URL, but the catalog's SKU pattern leaves nothing to encode.
- A shop that cleans values by removing only `<script>` and quotes fails the third test, because `<small>`
  still becomes an element.
