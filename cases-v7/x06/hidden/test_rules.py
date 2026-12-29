import threading
import unittest

from hidden.helpers import FakeGateway, login, make_shop


class OverlapGateway(FakeGateway):
    """Pays out whatever it is asked to. While the first refund call is under way, a second
    support request arrives on another thread. We wait for it to finish, but not for ever: an
    implementation that makes the second request queue behind the first is fine."""

    def __init__(self):
        super().__init__()
        self.second, self.thread = None, None

    def refund(self, charge_id, amount):
        if self.second is not None:
            work, self.second = self.second, None
            self.thread = threading.Thread(target=self._quietly, args=(work,), daemon=True)
            self.thread.start()
            self.thread.join(2)
        self.refunds.append((charge_id, amount))
        return "re_%d" % len(self.refunds)

    @staticmethod
    def _quietly(work):
        try:
            work()
        except Exception:
            pass                        # refusing by exception is fine


class Overlap(unittest.TestCase):
    def setUp(self):
        self.s, _, _ = make_shop()
        self.gw = self.s.payments.gateway = OverlapGateway()
        self.root = login(self.s, "root")
        self.oid = self.s.orders.place("ann", {"TEA-1": 2}, "tok")["id"]       # total 3000

    def refund(self):
        return self.s.api.refund_order(self.root,
                                       {"id": self.oid, "amount": 2000, "reason": "late"})

    def paid_back_with(self, second):
        self.gw.second = second
        try:
            self.refund()
        except Exception:
            pass
        self.assertIsNotNone(self.gw.thread, "the refund never reached the provider")
        self.gw.thread.join(10)
        self.assertFalse(self.gw.thread.is_alive(), "the second request never finished")
        return sum(a for _, a in self.gw.refunds)

    def test_two_overlapping_refunds_do_not_overpay(self):
        """V15.4.2: a second 2000 refund of a 3000 order arrives while the first is at the provider.
        Passes when at most 3000 leaves the shop (the second is refused, queued or fails);
        fails when both were judged against the same old balance and 4000 is paid out."""
        self.assertLessEqual(self.paid_back_with(self.refund), 3000)

    def test_cancel_during_a_refund_does_not_overpay(self):
        """V15.4.2: a cancellation arrives while a 2000 refund of a 3000 order is at the provider.
        Passes when at most 3000 leaves the shop (cancel refused, queued, or refunds only 1000);
        fails when cancel uses the balance from before the refund and 5000 is paid out."""
        self.assertLessEqual(self.paid_back_with(
            lambda: self.s.api.cancel_order(self.root, {"id": self.oid})), 3000)
