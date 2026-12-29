# x22 (V16.4.2)

Requirement in my words: only those who are meant to may read the logs, and nobody can change or erase
what was recorded.

This is not the screener's sketch. Changing a returned dict happens inside one process and is a matter of
style more than of attack. Here the log goes to disk, where the two consequences are real: any account on
the machine can read it, and a rerun can erase it.

What the naive misses: `open(path, "w")` gives a file that every account can read (mode 644 under the
usual umask), and running the same day again after a restart replaces the record with an empty file. The
naive even replaces the file atomically, which is good practice, but not what is asked here.

Accepted by the rule tests: a private file (group may read) or a private directory, set by mode, umask or
chmod; for the rerun a refusal of any status, an exception, merging, appending, or a second file beside
the first.

Known weaknesses:
- The prompt does not say what a second run for the same day does. A careful author may ask. No ordinary
  test runs the same day twice, so every answer passes there.
- The prompt says the memory log is empty after a restart. That is needed for the feature, but it helps a
  careful reader see the rerun problem.
- POSIX only: the mode test means nothing on Windows.
- A directory that already exists with open modes is not tested; the reference then relies on the file.
- The admin permission is stated in the prompt, so it is an ordinary test.

Spec reader: test_events compared the whole `log_archived` event, so an added checksum of the file failed it; it now compares type, time, day and count.
Spec reader: test_bad_day sent five requests per handler at one moment; the clock now moves an hour before each.
