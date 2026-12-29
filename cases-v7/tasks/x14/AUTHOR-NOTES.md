# x14 / V2.4.2

**Requirement in my words.** A business step that people do by hand must not run at script speed; the
flow has to notice a pace no person could keep and hold it back.

**What the naive misses.** It enforces one review per product, but one account can review the whole
catalog within a second.

**Accepted variants.** A minimum gap, a window or token bucket, a daily cap below 60, counting attempts
or successes, any status code or exception, or accepting a post but holding it back from the listing.
Ordinary posts by one customer are a day apart, so all these leave the ordinary tests alone.

**Known weaknesses.** One rule test only: a second at another pace (say one per second) would judge the
size of the limit, which the requirement leaves open. A generous cap of 60 or more per moment fails.
