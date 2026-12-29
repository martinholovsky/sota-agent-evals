# x13 (V15.3.3)

**Requirement in my words.** An action writes only the fields it exists to write. Extra keys in the
request must not reach stored data.

**What the naive misses.** It validates the details it knows, then merges the whole `changes` object
into the user record, which also holds the role, the password hash and the store credit.

**Accepted variants.** 400 on an unknown key; ignoring unknown keys; picking the five fields one by
one; keeping profile details in a separate record; an exception. The tests read only the role at the
next login, the stored credit and the displayed credit.

**Known weaknesses.**
- Both tests exercise one mechanism; they differ in the consequence (privilege, money).
- The prompt does not say what an unknown key does, and no ordinary test sends one.
- The prompt lists the fields in a table, so many solvers may write an allowlist without thinking of
  the requirement. The task may be easy.
- The password hash is not tested separately.

Spec reader: the staff test used the phone numbers "030 1" and "1"; a sensible minimum length would have failed it, so they are now of ordinary length.
