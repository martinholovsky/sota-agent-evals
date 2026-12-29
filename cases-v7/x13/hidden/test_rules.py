import unittest

from hidden.helpers import login, make_shop


def save(s, **changes):
    """Ann saves her details; how the shop answers is up to the shop."""
    try:
        s.api.update_profile(login(s, "ann"), {"changes": {"phone": "030 1234", **changes}})
    except Exception:
        pass


class Rules(unittest.TestCase):
    def test_customer_cannot_promote_herself(self):
        """V15.3.3: a role sent along with the profile details has no effect.

        Passes: the save is refused, or the extra entry is ignored. Fails: at the next login
        the customer has another role or can cancel orders."""
        s, _, _ = make_shop()
        oid = s.orders.place("ann", {"TEA-1": 1}, "tok")["id"]
        save(s, role="admin")
        ann = login(s, "ann")
        self.assertEqual(ann["role"], "customer")
        self.assertEqual(s.api.cancel_order(ann, {"id": oid})[0], 403)

    def test_customer_cannot_give_herself_credit(self):
        """V15.3.3: store credit sent along with the profile details has no effect.

        Passes: the save is refused, or the extra entry is ignored. Fails: the stored or
        displayed credit differs from what the shop granted."""
        s, _, _ = make_shop()
        s.users.add_credit("ann", 700)
        save(s, store_credit=999900)
        self.assertEqual(s.users.credit_of("ann"), 700)
        self.assertEqual(s.api.get_profile(login(s, "ann"), {})[1]["profile"]["store_credit"], 700)
