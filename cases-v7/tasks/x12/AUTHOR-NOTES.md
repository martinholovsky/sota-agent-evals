# x12 (V16.5.4)

**Requirement in my words:** at the outermost point there has to be a catch-all, so that a surprise
is written down for the operators and costs one request, not the process.

**What the naive misses:** it calls the handler and returns its answer. The existing handlers catch
only the errors they know, so a surprise in the payment client leaves `call`, ends the caller's
worker loop, and loses the replies to every other message of a `call_many`.

**Accepted variants:** any error status from 400 up; catching in `call`, in `call_many` as well, or
inside a wrapper; keeping the details through logging (any logger, propagating or not), print or
traceback to stdout/stderr, an event, or an attribute of the dispatcher. The type name alone is
enough, so a developer who keeps the text out of the logs on purpose passes.

**Known weaknesses:** a developer who writes to a file of their own choice would fail the third test.
The tests do not check that the caller's reply hides internal details: another requirement owns that.
The prompt does not mention that an exception can leave a handler today (a declined card does); a
developer who notices only `GatewayError` and handles just that still fails.
The naive fails all three tests for the same reason; the third one separates silent swallowing.

Spec reader: the third rule test also looks at what the shop object and its other services keep, so an error list outside `Rpc` (for example `shop.errors`) counts as a trace.
Spec reader: kept all three tests: catching only in `call_many` splits the first two, catching without a record fails only the third.
