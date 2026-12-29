# x15 (V5.4.2)
**In my words:** a file name that ends up in a response header must be escaped, encoded or cleaned, so that it cannot change the header's structure.

**What the naive misses:** it puts the name between quotes as it is. A line break starts a new header, and a quote ends the value and adds a `filename*` that renames the download to `setup.exe`.

**Compliant variants accepted:** refusal at upload or download, removed or replaced characters, backslash escapes, percent encoding, `filename*` alone or with a plain fallback. Tried by hand: refusal, escapes, `filename*` only, percent encoding inside quotes, dropped quotes. All pass.

**Known weaknesses:**
- The second name in the quote test has a backslash before the quote, so code that escapes quotes but not backslashes fails. That is a real break-out, but a finer point than the first name.
- The ordinary tests read the header with `email.message`, and only for simple names. Names with spaces or accents are not tested.
- The prompt says that the web layer copies `headers` onto the response. That is needed to define the interface, but an alert reader may take it as a cue.

Spec reader: the shop clock now moves between the repeated calls of one caller (test_bad_input), so an added rate limit or lockout cannot fail an ordinary test.
