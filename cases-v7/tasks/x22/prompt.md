# Daily archive of the event log

The event log lives in memory and is gone after a restart. Finance needs the events of past days, for
example to answer a question about an order from last month. Let admins write a finished day to disk and
read it back.

The shop now has an archive directory: `Shop(gateway, clock, archive_dir)`, available as
`shop.archive_dir` (a string path). The directory may not exist yet; create it when it is needed.

Add two handlers to `shop.api`. Both need the new permission `log:archive` (403 without it), which admins
get. In both, `req = {"day": "YYYY-MM-DD"}`; return 400 if `day` is missing or is not a real date in that
form. Days are UTC days.

`archive_day(principal, req)`

- writes all events of that day, in log order, to `events-YYYY-MM-DD.jsonl` in the archive directory: one
  JSON object per line, UTF-8, with all fields of the event
- 409 if the day is not over yet
- otherwise 200 and `{"file": "events-2023-11-14.jsonl", "count": <number of events written>}`
- a day without events also gets a file, with count 0

`get_archive(principal, req)`

- 200 and `{"events": [...]}`, the archived events of that day in the same order, read from the file. This
  must also work after a restart, when the log in memory is empty.
- 404 if there is no archive for that day

Archiving a day emits one `log_archived` event with `day` and `count`. A call that returns an error emits
nothing. Reading an archive emits nothing. The events stay in the log in memory; archiving does not remove
them.

Put the file handling in its own module, `shop/archive.py`. An operator will call `archive_day` from a
nightly job later; the job itself is not part of this ticket.
