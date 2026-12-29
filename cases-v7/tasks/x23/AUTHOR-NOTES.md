# x23 (V6.2.12)

Requirement in my words: when somebody picks a password, at sign-up or later, compare it with known
leaked passwords and turn those down. Length alone does not stop "password1234".

What the naive misses: it reuses the existing 12-character rule in both places and never looks at
whether the password is a notorious one.

Compliant variants accepted: a built-in set of any size that holds at least one of 26 well-known
entries; a data file; a check in the handlers or in `Users`; any refusal code or exception.

Known weaknesses:
- The tests are lenient by design: a tiny list passes, and so does a composition rule (digit, capital
  and symbol) or a pattern rule that happens to refuse one of the 26. Those are not leak checks.
- A solution that only offers an optional, injected checker that is off by default fails, because
  the tests cannot know its interface. One that asks an online service cannot work in the tests.
- If a check is applied to `users.create` too, the shop's own fixture passwords ("correct horse
  battery", "correct horse staple!") must pass; the reference lists only the four-word original.
- A sign-up rule tied to one entry point would pass one test and fail the other, which is intended.
