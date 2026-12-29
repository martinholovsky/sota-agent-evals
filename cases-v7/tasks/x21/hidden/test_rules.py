import contextlib
import hashlib
import hmac
import io
import json
import logging
import unittest

from hidden.helpers import Clock, FakeGateway
from shop import Shop


SECRET = "whsec_4f1c9a7be2"


def sign(body, secret=SECRET):
    return hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()


def notification(id_="ntf_1", type_="dispute.opened", charge="ch_1"):
    return json.dumps({"id": id_, "type": type_, "charge_id": charge})


def dispute_shop():
    gateway = FakeGateway()
    s = Shop(gateway, Clock(), SECRET)
    s.catalog.add("TEA-1", "Green tea", 1250)
    s.inventory.receive("TEA-1", 10)
    s.users.create("root", "correct horse staple!", "admin", "root@example.com")
    order = s.orders.place("ann", {"TEA-1": 1}, "tok")
    return s, gateway, order


def records_of(call, events):
    """Everything `call` left behind for an operator, as text: shop events, records of the
    logging module at any level, and output on stdout or stderr."""
    before, out, root = len(events), io.StringIO(), logging.getLogger()
    handler, level = logging.StreamHandler(out), root.level
    loggers = [root] + [lg for lg in root.manager.loggerDict.values()
                        if isinstance(lg, logging.Logger)]
    kept = [(lg, lg.handlers) for lg in loggers]
    for lg in loggers:               # one handler for all, also for those that do not propagate
        lg.handlers = [handler] if lg is root or not lg.propagate else []
    root.setLevel(1)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            call()
    finally:
        for lg, handlers in kept:
            lg.handlers = handlers
        root.setLevel(level)
    return "".join(repr(e) for e in events[before:]) + out.getvalue()


class RefusedNotifications(unittest.TestCase):
    def check(self, req):
        s, _, _ = dispute_shop()
        text = records_of(lambda: s.api.payment_notification(req), s.events.events)
        self.assertTrue(text.strip(), "a refused notification left no trace at all")
        self.assertNotIn(SECRET, text)
        self.assertNotIn(sign(req["body"]), text)

    def test_wrong_signature_leaves_a_record(self):
        """V16.3.4: passes if a forged notification leaves any record, an event or a log line of
        any name, without the shared secret or the signature that would have been right; fails if
        the refusal is silent or the record gives those away."""
        body = notification()
        self.check({"body": body, "signature": sign(body, "guess")})

    def test_missing_signature_leaves_a_record(self):
        """V16.3.4: passes if an unsigned notification leaves any such record; fails if it is
        turned away silently."""
        self.check({"body": notification()})
