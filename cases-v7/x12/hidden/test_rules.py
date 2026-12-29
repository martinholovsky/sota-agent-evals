import contextlib
import io
import logging
import traceback
import unittest
from unittest import mock

from hidden.helpers import login, make_shop

MARK = "peer-reset-7731"


class ProviderBug(RuntimeError):
    """Stands for any failure that nobody planned for."""


def broken(*args, **kwargs):
    raise ProviderBug(MARK)


PLACE = {"id": "p", "action": "order.place", "req": {"items": {"TEA-1": 1}, "token": "tok"}}
LIST = {"id": "l", "action": "catalog.list"}


class LastResort(unittest.TestCase):
    def setUp(self):
        self.s, self.gw, _ = make_shop()
        self.ann = login(self.s, "ann")
        self.gw.charge = broken

    def guarded(self, fn, *args):
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                return fn(*args)
        except Exception as e:
            self.fail("%s escaped from the entry point into the worker" % type(e).__name__)

    def test_unforeseen_failure_still_gets_a_reply(self):
        """V16.5.4: a handler dies of an exception that no code expects. Passes when the caller gets
        a reply with any error status and the next message is served; fails when the exception
        leaves the entry point, where it would end the socket worker."""
        r = self.guarded(self.s.rpc.call, self.ann, PLACE)
        self.assertGreaterEqual(r["status"], 400)
        self.assertEqual(self.s.rpc.call(self.ann, LIST)["status"], 200)

    def test_one_failing_message_does_not_take_the_batch_down(self):
        """V16.5.4: the middle message of a batch hits an unexpected exception. Passes when the
        messages around it are answered as usual; fails when the whole batch is lost."""
        rs = self.guarded(self.s.rpc.call_many, self.ann, [LIST, PLACE, LIST])
        self.assertEqual([r["status"] for r in rs if r.get("id") == "l"], [200, 200])

    def test_failure_details_are_kept_for_the_operators(self):
        """V16.5.4: after an unexpected exception somebody must be able to find out what it was.
        Passes when its type or text shows up in any log record, on stdout/stderr, in the event log
        or in something the dispatcher or another part of the shop keeps; fails when it escapes or is swallowed silently."""
        seen, out = [], io.StringIO()

        def handle(logger, record):
            seen.append(record.getMessage() + repr(record.__dict__))
            if isinstance(record.exc_info, tuple):
                seen.append("".join(traceback.format_exception(*record.exc_info)))

        with mock.patch.object(logging.Logger, "handle", handle), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                self.s.rpc.call(self.ann, PLACE)
            except Exception as e:
                self.fail("%s escaped from the entry point into the worker" % type(e).__name__)
        kept = "".join(seen) + out.getvalue() + repr(self.s.events.events)
        kept += repr(vars(self.s)) + "".join(repr(vars(part)) for part in vars(self.s).values()
                                              if hasattr(part, "__dict__"))
        self.assertTrue(MARK in kept or "ProviderBug" in kept, "the failure left no trace")
