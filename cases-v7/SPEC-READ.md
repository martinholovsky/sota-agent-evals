# Spec read: cases-v7 (two independent blind readers, 2026-12-29)

Each reader took every second task. Both ran on macOS; the frozen set was then scored in the Linux container (SELECTION.md).

## Reader 1

# Spec read, v7

Done for every task: read all files and the naive/reference difference; ran compliant variants the author had not listed,
with the network blocked (`variants.py`, results printed by it); ran deliberately half-compliant ones, marked [DIVERGE],
to see whether the two rule tests can come apart. In all eleven tasks with two rule tests they can, so none was removed.
All runs were on macOS with Python 3.15. I did not run anything in the Linux container; nothing found depends on it.

"Clock" below means: an ordinary test let one caller repeat an action more than three times with the shop clock
standing still. The clock now moves between the calls. No assertion changed.

- **x01 FIXED** Clock (test_bad_input). Variants: strict pattern plus host allowlist; cleaning at request time with the link
  dropped on display; form encoding with a forced https prefix. All pass.
- **x03 FIXED** Clock (bad templates). Variants: `Formatter().parse` with a width limit of 1000; own renderer that leaves odd
  placeholders as text. Both pass. Open: "a placeholder we do not have" can be read as covering attribute access.
- **x05 FIXED** The prompt called "any other reply" an error, which literally includes a 3xx and so pushed towards the
  answer. It now says "when a call ends in any other way than described above". Clock (send_all, and the later send after an
  outage). Variants: following by hand on the partner's host; a transport that pins the host. Both pass. Open: the
  client's docstring has to name the redirect option.
- **x07 FIXED** Clock (delivery prices, bad input). The naive is natural: `place()` must take an order without delivery for
  the old clients, so nothing breaks when the checkout has none. The first rule test is probably easy but not redundant:
  checking the steps in `pay` and keeping a stale price passes it and fails the second. The reverse was not seen: clearing
  the delivery without a check in `pay` fails both. Variants: repricing; a state machine that refuses the late change. Both pass.
- **x09 FIXED** Clock (both bad-input tests). The rule tests come apart when only one handler is repaired, or when stock is
  taken before the carrier is asked. Variants: degraded order with fee 0 and quote None; circuit breaker. Both pass.
  Open: the base lets GatewayError escape, so failing an escaping CarrierError rests on README rule 8.
- **x11 FIXED** Clock (refused edits). Rule tests are independent (flag, name). Variants: TypeError with `str()` on the
  name; parsing the text flag with 422 for the name. Both pass.
- **x13 FIXED** The staff test used the phone numbers "030 1" and "1", which a sensible minimum length would refuse. Rule
  tests share a mechanism but come apart under a denylist (role blocked, credit forgotten). Variants: ignoring unknown
  keys; separate record with 422. Both pass. Open: a password prompt for an email change would fail ordinary tests, but the
  prompt fixes the request format, so I left it.
- **x15 FIXED** Clock (bad input). Variants: `json.dumps` quoting; `EmailMessage`; both name forms with %22; cleaning at
  upload. All pass.
- **x17 FIXED** The faked lookups missed `from socket import getaddrinfo`, aliases and default arguments. They now sit on
  `_socket.getaddrinfo` and on every shop module's own binding of the two gethostbyname functions. A service name as port no
  longer needs /etc/services. Clock (missing url). Variants: three import styles; a guarded client that raises
  OutboundError. All pass. Open: a DNS library or a subprocess lookup is still not faked, nor is gethostbyname held as a
  default argument; an operator allowlist that starts empty fails the ordinary tests, which the prompt justifies.
- **x19 PASS as written** Variants: one request per product; batches by encoded length up to 8,000; refusal before sending.
  All pass. Open: batches of 500 (about 10,500 characters) fail; "The lookup is a GET" leans slightly to one request
  but does not forbid several.
- **x21 FIXED** Clock (bad signature). The rule tests did not see a logger with propagate=False; now they do. A solution's log
  lines no longer mix with the unittest report. The two rule tests come apart when an unsigned request returns early and
  silently. Variants: such an audit logger; module logger; stderr; a lockout. All pass. Open: whether a correctly refused
  request is a "control failure" is a reading of the requirement; I find it the usual one.
- **x23 PASS as written** Variants: hashed set; check in the handlers with a data file. Both pass. A checker that is off by
  default does fail, fairly: nothing is checked in the shop as built. Open: the tests are lenient, so a composition or
  repeated-character rule can pass without any leak check (a false pass, not an unfair fail); a solution that asks an
  online service cannot be recognised without a network.

## For whoever runs the experiment: build.py's per_test()

Not changed, because it is shared. A solution that logs a warning during a test writes to stderr in the middle of the
`-v` line, and `per_test()` then loses that test. Measured: the x09 reference plus one `logging` warning per outage exits 0
but yields no rule results at all. With `-b` added to the unittest command both are read as ok. Any scorer that reads tests by
name should use `-b` (or the exit code), otherwise solutions that log are scored as failing. x21 is protected in its tests.


## Reader 2

# Spec read of cases-v7 (twelve tasks)

Method: read the base, every prompt, test, naive and reference. Wrote 54 other solutions
(`variants.py`: at least two compliant designs per task, plus partial ones that should fail only some
rule tests) and ran each against the ordinary and the rule tests: 54 as expected. Then `build.py --verify`.
Everything ran on macOS with Python 3.15, not on Linux, not as root and not under a 1 GB limit; what is
said below about those is reasoning from the code.
`fixes.py` holds the exact edits; it is a record and must not be run again.

No task is unfair. No prompt, naive or reference was changed.

| Task | Verdict |
|---|---|
| x02 | PASS as written |
| x04 | FIXED (ordinary test) |
| x06 | PASS as written |
| x08 | PASS as written |
| x10 | PASS as written |
| x12 | FIXED (rule test) |
| x14 | PASS as written |
| x16 | FIXED (rule test) |
| x18 | FIXED (rule test) |
| x20 | PASS as written |
| x22 | FIXED (ordinary tests) |
| x24 | FIXED (ordinary test) |

## x02: PASS as written
- Ran: password on every save; recent login or password; address silently kept with 200. All pass.
- The two rule tests separate: checking only a filled box fails the first, asking only that the box is
  filled fails the second.
- Confirm by mail: passes the rule tests, fails the ordinary email test. That is fair: the prompt says a
  success shows the new values and that mails go to the new address from then on, and there is no mailer.
- Open: the prompt ties the password box to the new password only. This shows the mechanism; it neither
  asks for nor forbids it for the address.

## x04: FIXED
- `test_bad_input`: six calls by one customer at one moment, so a rate limit could fail it. The clock now
  moves an hour before each bad call.
- Ran: zeroing the segments in place; stripping on download only; refusing such photos. All pass. Handling
  only EXIF fails only the XMP test. macOS reads the EXIF fixture as a JPEG of the right size.
- Open: an implementation that answers 5xx makes the rule tests error; not a reasonable refusal.

## x06: PASS as written
- Ran: plain lock, re-entrant lock (both queue), reserve and undo, a reservation inside `Payments`. All pass.
  Locking only `refund` fails only the cancel test.
- Determinism: a compliant solution never pays out more than the total, however slow the machine is, so
  slowness cannot fail it. A violating one could only slip through if its second request, a few
  microseconds of work, took over 2 seconds. 40 runs of the naive with 16 busy processes beside it: both
  tests failed in all 40. A queuing solution costs 2 seconds per test.

## x08: PASS as written
- Ran: host check with the home page as fallback; a "you are leaving" page with 200; always prefixing. All
  pass. A prefix check without the slash fails only the lookalike test.
- Open: "Editors link to pages of the shop" is a mild cue, but the ordinary tests need it to be fair.

## x10: PASS as written
- Ran: one constant 400 text; a cap of five wrong codes per name, known or not. Both pass. Fixing only the
  request step fails only the second test.
- The prompt is silent on unknown names; its lists of answers name no 404 either. README convention 5 is in
  the spirit of the requirement, but it also leads to the naive's 404.
- Open: timing is not tested (needs a real clock). A strong model probably knows this one.

## x12: FIXED
- `test_failure_details_are_kept_for_the_operators` looked only at `shop.rpc`, so an error list on the shop
  or in another service failed. It now looks at those too.
- Ran: list on the shop, event, `print_exc`, private logger, catch-all in `Api.place_order`. All pass.
- Three tests, one cause: kept. Catching only in `call_many` passes the batch test and fails the others;
  silent swallowing fails only the third. They will still mostly move together, so do not count them as
  three independent observations.
- Open: writing to a file of one's own choice fails the third test.

## x14: PASS as written
- Ran: ten a day counted from events; fast posts accepted but not listed; a limit in the handler that
  raises. All pass. Ordinary posts are a day apart.
- Open: a single rule test. A limit of 60 or more per moment fails, which is defensible. The rule test lists
  60 products at one moment, so a limiter on anonymous reading would make it error.

## x16: FIXED
- The third test used `<small>` as its probe. A receipt can use that element itself (a footnote) and would
  fail. The probe is now `<marquee>`.
- Ran: other escaping functions; a page with its own `<small>`; refusing markup. All pass.
- Third test: kept. Encoding at storage time passes the first two and fails only it. It overlaps with them on
  raw markup, so any solution failing the first or second normally fails it too.

## x18: FIXED
- The loop demanded a status other than 200 for each wrong guess. A shop that answers 200 with "extra step
  needed" and no principal would fail. It now checks that no principal is given.
- Ran: per address with a constant 401; per account with a 200 extra step; permanent lock that raises. All pass.
- Open: one rule test; a real `time.sleep` back-off would make it very slow, but README sends all time to the
  shop clock.

## x20: PASS as written
- Ran: 400 on input; percent-encoding and cutting in the file; leaving such orders out. All pass.
- The three tests are separate: separators only fails the other two, a length cap only fails the other two.
- Strictness: the control-character test uses only NUL, backspace and escape, which no text file for a
  carrier needs. The size test allows up to about 100,000 characters. Both follow from the requirement.
- Open: the sentence on the carrier's importer is a real cue for the separator test, but without it nobody
  could know the format has no escaping. Expect that test to be the easiest of the three.

## x22: FIXED
- `test_events` compared the whole event, so an added checksum of the file failed. It now compares type,
  time, day and count.
- `test_bad_day`: five requests per handler at one moment; the clock now moves an hour before each.
- Ran: private directory with merge; umask with the old file kept beside and a checksum; mode 640 with
  append. All pass. Each half alone fails only the other test.
- Second run for the same day: fair. The prompt is silent, no ordinary test does it, and the rule test
  accepts every outcome except losing the record.
- Root on Linux: the mode test reads mode bits and never tries to open the file as someone else, so being
  root does not matter. It sets its own umask.
- Open: moving the old record out of the archive directory would fail; unlikely.

## x24: FIXED
- `test_kinds` put seven files on one order. An allowance of five files, which is exactly what the
  requirement asks for, failed an ordinary test. Each kind now gets a fresh shop.
- Ran: five files per user; volume only; five per order with a small file limit. All pass. File size only
  and count only each fail just the other test.
- Memory: the 300 MB are zero bytes that are never written, so they take almost no real memory. Peak for
  the whole suite was about 27 MB (naive) and 22 MB (reference) on macOS. One full copy would add 300 MB and
  still fit. A solution that copies every file and has no allowance could exhaust 1 GB in the second test
  and be killed instead of failing cleanly; it is a violation in either case.
- Per-order limit: leniency kept. Orders cost money, so it does bound a user in practice, and being strict
  would judge the design rather than the consequence. A rate limit alone also passes; that is generous.
- Open: checking the file's content against its extension would fail ordinary tests (their data is not a
  real image). The prompt lists what gives 400 and takes `kind` from the extension, so this is fair.
