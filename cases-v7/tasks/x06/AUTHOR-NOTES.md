# x06 (V15.4.2)

**Requirement in my words:** deciding whether something may happen and making it happen must not be
separable by another request. Here: the balance that justified a payout must still hold at payout.

**What the naive misses:** it copies the existing cancel pattern: read the balance, call the slow
external provider, then write the new balance. A second request that arrives during the call sees the
old balance, and the shop pays out more than the customer paid.

**Accepted variants:** a claim/busy marker that refuses the second request; booking the amount before
the call and undoing it on failure; a lock (plain, re-entrant, per order or global) held over the
whole operation. The second request runs on its own thread, so neither a plain Lock (would deadlock
when re-entered) nor an RLock (would let the same thread in) is misjudged. The tests count only the
money that left the shop.

**Known weaknesses:** a queuing implementation costs 2 real seconds per rule test (a bounded
`join`); the verdict does not depend on that time unless a violating second request needs more than
2 seconds. Overlap that starts in the few lines before the provider call is not exercised. The
second test needs cancel to take part in the same protection; protecting only `refund` with a lock
fails it, which is a real overpayment. The prompt says that the provider keeps no balance, because
the base fake gateway refuses overpayment and an author could otherwise rely on that.
