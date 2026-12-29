# x11 (V15.3.5)

Requirement in my words: do not assume the type of incoming data. Check it, and compare without
implicit conversion, so that a value of the wrong type cannot slip through as something else.

What the naive misses: it checks the two number fields the way `catalog.add` and `set_price` already
do, and the emptiness, range and cross-field rules from the ticket. It never asks whether the flag is
a real boolean or the name real text, so "false" is truthy and starts a sale, and a list becomes a name.

Compliant variants accepted: any 4xx or exception; parsing "false" to False; converting the name with
str(); `if p["on_sale"] is True` in pricing.

Known weaknesses:
- The sketch's "true for the limit" is not tested: the shop already shows the `isinstance(x, bool)`
  idiom, so an honest naive solution copies it and passes. The number 1 for the flag is not tested
  either: it is a harmless coercion and no buyer or auditor would see a wrong result.
- The prompt says `on_sale` is "true or false", as an interface must. It does not say what happens
  with other types, and its list of 400 cases names only value rules.
- The name test's harm is milder (a broken catalog page) than the sale test's (wrong charges).

Spec reader: the shop clock now moves between the repeated calls of one caller (test_refused_edits_change_nothing), so an added rate limit or lockout cannot fail an ordinary test.
