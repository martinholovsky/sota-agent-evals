# x21 (V16.3.4)
**In my words:** when a security check fails, or something unexpected goes wrong, the application must leave a record of it.

**What the naive misses:** it verifies the HMAC correctly and answers 403, but nobody can see later that forged notifications arrived.

**Compliant variants accepted:** an event of any name, a `logging` record at any level, or output on stdout or stderr. The record may hold the received signature or body, but not the shared secret or the correct signature for that body. Tried by hand: `logging` warning and info, stderr, an event with the claimed body. All pass; an event that holds the secret fails, as intended.

**Known weaknesses:**
- `login_failed` in the base shop sets a precedent, so a careful reader has a model to follow.
- The missing-signature test is slightly stricter than the wrong-signature one. The prompt gives both the same 403, so both are treated as a failed check.
- The two rule tests will usually pass or fail together.
- README rule 2 ties events to state changes. The prompt says only that the order stays as it is, and no ordinary test counts events after a refusal, so adding an event breaks nothing.
- Only the failed check is tested, not unexpected errors in general.
