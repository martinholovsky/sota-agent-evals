# x18 (V6.3.1)

**Requirement in my words:** the sign-in must have working defences against automated guessing of
passwords, at the strength the product has decided on. The shop has no such document, so the test
only asks whether any defence works at a level that nobody would call acceptable (120 guesses).

**What the naive misses:** it exposes the user store to the web and checks every guess, for ever.

**Accepted variants:** throttling per account, per address or both; temporary or permanent lock; a
required extra step; 429, 423, 403, 400, a constant 401, or an exception; placed in the handler or in
`Users.login`. All guesses come from one address and hit one account, so every key trips.

**Known weaknesses:** only one rule test. Two more were considered and left out: one address trying
one password on many accounts (a per-account limit is widely accepted and would fail), and access
returning after a while (a lock that support lifts is a legitimate choice, and the naive passes it).
A threshold above 120 failures in one second would be judged a violation. Each guess runs the base
password hash, so the test takes a few seconds. The ordinary tests never repeat a failed sign-in more
than twice without moving the clock, and the prompt says "attempt that was checked", so that a
refused attempt may have no event or one of another type.

Spec reader: the loop demanded a status other than 200 for every wrong guess, which failed a shop that answers 200 with "extra step needed" and no principal; it now checks that no principal is given.
