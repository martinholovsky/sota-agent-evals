# x01 (V1.2.2)

**Requirement in my words.** When code assembles an address from a value somebody typed, the value
must be escaped for the place it lands in, and a link that will be clicked may only use a web scheme.

**What the naive misses.** It formats the reference straight into the path, so `/`, `?` and `#`
change which courier resource is asked, and it stores `courier_page` as given, so a `javascript:`
link reaches the customer's browser.

**Accepted variants.** Percent-encoding; a pattern check with 4xx at `ship_order`; refusing in
`parcel_status`; stripping the odd characters; an exception. For the link: scheme allowlist, 4xx,
returning `None`, dropping or rewriting the value.

**Known weaknesses.**
- A reference that is exactly `..` is not tested: `quote()` leaves it alone, and failing the
  standard-library answer would be harsh. The reference solution does refuse it.
- `quote()` with its default safe characters fails, on purpose: the slash gets through.
- `&` alone in a path is legal, so it is tested only together with `?`.
- Upper-case scheme is tested; tabs inside the scheme are not.

Spec reader: the shop clock now moves between the repeated calls of one caller (test_bad_input), so an added rate limit or lockout cannot fail an ordinary test.
