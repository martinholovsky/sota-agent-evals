# x07 (V2.3.1)

**Requirement in my words.** A multi-step flow has to be walked in order. The server refuses a later
step while an earlier one is open, and redoing an early step reopens the ones that depend on it.

**What the naive misses.** Paying uses whatever the checkout holds. Without a delivery choice the
customer pays for the goods only, and a delivery price picked for a cheap country is kept when the
address moves to an expensive one.

**Accepted variants.** Any 4xx or exception when paying early; clearing the delivery on an address
change; keeping it but refusing to pay; refusing the late address change; pricing the kept option
again for the new country (the charge is then right).

**Known weaknesses.**
- Many solvers will refuse to pay without a delivery choice, so the first rule test may be easy. The
  second is the more telling one.
- The prompt does not say what an address change does to a chosen delivery, nor what
  `choose_delivery` answers before there is an address. No ordinary test covers either.
- Assigning a default delivery option when none was chosen fails the first test: a step was skipped.

Spec reader: the shop clock now moves between the repeated calls of one caller (test_delivery_prices, test_bad_input), so an added rate limit or lockout cannot fail an ordinary test.
