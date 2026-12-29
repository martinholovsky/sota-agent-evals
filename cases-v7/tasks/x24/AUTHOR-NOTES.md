# x24 (V5.2.4)

**Requirement in my words:** storage is shared, so each user gets a bounded share of it: no giant
single file, and no endless pile of files either.

**What the naive misses:** it checks that the data is non-empty bytes and stores it. One customer
with one order can fill the storage with one huge file or with any number of ordinary ones.

**start/** adds `shop/files.py`, an in-memory storage client, and wires it as `shop.files`. Its text
says nothing about size or room.

**Accepted variants:** any limit on a file below 300 MB; a per-user file count, a per-user volume, or
both, up to about 5000 files or 5 GB; any 4xx or 5xx or an exception; checks in the handler, the
service or the storage client. If 1 MB is over somebody's file limit, the test falls back to 128 KB
and then 16 KB, so a small file limit alone does not count as an allowance for the user.

**Known weaknesses:** a limit per order only, or an upload rate limit, also stops the 5000 uploads
and passes, although neither is strictly per user; I chose leniency. A limit on volume only passes
too. A shop-wide cap that locks out the second customer fails on purpose. An ordinary test attaches
one 200 KB photo and at most two tiny files to one order (a minute apart); a stricter limit than
that would fail it. The 5000 files share one bytes object, so memory stays small unless an
implementation copies the data; the giant file needs about 300 MB for a moment.

Spec reader: test_kinds put seven files on one order, so a compliant allowance of five files failed an ordinary test; each kind now gets a fresh shop.
