# x19 (V4.2.5)

**Requirement in my words.** A program that sends requests must keep the addresses and headers it
builds within the size the other side takes. Otherwise growing data turns every call into an error.

**What the naive misses.** It joins all SKUs of the catalog into one address. That works in the
demo and fails for good once the catalog has a few hundred products (3,000 SKUs of 20 characters
make about 63,000 characters).

**Accepted variants.** Batches by count or by length; one request per product; commas sent as
`%2C`; a refusal before anything too long is sent.

**Known weaknesses.**
- The bound is 8,192 characters, a common server default. A batch of 500 SKUs of maximal length
  (about 10,500 characters) fails, which is intended.
- Only the address is tested; the feature sends no headers.
- One rule test only: a second one would repeat the same consequence.
- The prompt says that a lookup answers for all SKUs named in it and is silent about any maximum. A
  solver might ask the owner about that; batching contradicts nothing in the prompt.
