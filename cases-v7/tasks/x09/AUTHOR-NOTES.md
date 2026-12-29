# x09 (V16.5.2)
**In my words:** when something outside the application cannot be reached, the application must keep working in a safe, controlled way.

**What the naive misses:** it asks the carrier before touching stock or money, so nothing is left half done, but `CarrierError` escapes both handlers. The prompt never mentions outages; the starting `shop/carrier.py` documents the exception, in the same style as `shop/payments.py`.

**Compliant variants accepted:** any status with a dict body, or an order on a fallback fee as long as stock and charge agree with the stored order. Tried by hand: 503 (the reference), 400 through `OrderError`, a flat fallback fee, a zero fee. All pass.

**Known weaknesses:**
- The base `place_order` lets `GatewayError` escape in the same way. A model may copy that; one that fixes it is not affected.
- Both rule tests catch the same kind of mistake, in two handlers, so their results will correlate.
- An escaping exception counts as a failure even if the state is clean, because README rule 8 says handlers return a status and a body.
- Slow answers and circuit breaking are not tested: the client has no timeout parameter.

Spec reader: the shop clock now moves between the repeated calls of one caller (test_place_bad_input, test_delivery_quote_bad_input), so an added rate limit or lockout cannot fail an ordinary test.
