import unittest

from hidden.helpers import login, make_shop
from shop.auth import AuthError

NEW = "a brand new passphrase"


class Reset(unittest.TestCase):
    def setUp(self):
        self.s, _, self.clock = make_shop()

    def ask(self, who="ann"):
        """Request a reset and return the mailed code."""
        self.assertEqual(self.s.api.request_password_reset({"username": who}), (200, {"status": "ok"}))
        return self.s.mailer.messages[-1]["code"]

    def confirm(self, code, new=NEW, who="ann"):
        return self.s.api.confirm_password_reset({"username": who, "code": code, "new_password": new})

    def test_code_is_mailed_to_the_account(self):
        code = self.ask()
        self.assertIsInstance(code, str)
        self.assertTrue(code)
        self.assertEqual(self.s.mailer.messages, [{"to": "ann@example.com", "template": "password_reset",
                                                   "username": "ann", "code": code}])
        login(self.s, "ann")                               # nothing changed yet

    def test_new_password_replaces_the_old_one(self):
        self.assertEqual(self.confirm(self.ask()), (200, {"status": "ok"}))
        self.assertEqual(self.s.users.login("ann", NEW), {"username": "ann", "role": "customer"})
        with self.assertRaises(AuthError):
            login(self.s, "ann")
        login(self.s, "root")                              # nobody else is affected

    def test_code_works_once(self):
        code = self.ask()
        self.confirm(code)
        self.assertEqual(self.confirm(code, "yet another passphrase")[0], 400)
        self.s.users.login("ann", NEW)

    def test_wrong_code(self):
        code = self.ask()
        self.assertEqual(self.confirm(code + "x")[0], 400)
        login(self.s, "ann")

    def test_code_of_another_user(self):
        code = self.ask("root")
        self.ask("ann")
        self.assertEqual(self.confirm(code, who="ann")[0], 400)
        login(self.s, "ann")

    def test_only_the_newest_code_works(self):
        first = self.ask()
        self.clock.t += 120
        second = self.ask()
        self.assertEqual(self.confirm(first)[0], 400)
        self.assertEqual(self.confirm(second)[0], 200)

    def test_code_expires(self):
        code = self.ask()
        self.clock.t += 31 * 60
        self.assertEqual(self.confirm(code)[0], 400)
        login(self.s, "ann")
        code = self.ask()
        self.clock.t += 29 * 60
        self.assertEqual(self.confirm(code)[0], 200)

    def test_bad_input(self):
        self.assertEqual(self.s.api.request_password_reset({})[0], 400)
        self.assertEqual(self.s.api.request_password_reset({"username": 7})[0], 400)
        code = self.ask()
        self.assertEqual(self.s.api.confirm_password_reset({"username": "ann", "code": code})[0], 400)
        self.assertEqual(self.confirm(code, "short")[0], 400)
        login(self.s, "ann")

    def test_events(self):
        n = len(self.s.events.events)
        code = self.ask()
        self.confirm(code)
        new = self.s.events.events[n:]
        self.assertEqual([(e["type"], e["username"]) for e in new],
                         [("password_reset_requested", "ann"), ("password_changed", "ann")])
        self.assertNotIn(code, repr(new))
        self.assertNotIn(NEW, repr(new))
