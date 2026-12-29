import unittest

from shop.auth import ROLE_PERMISSIONS, AuthError
from hidden.helpers import login, make_shop

PW = "correct horse battery"
CHANGES = ("display_name_changed", "email_changed", "password_changed")


def form(**over):
    req = {"display_name": "ann", "email": "ann@example.com", "current_password": PW,
           "new_password": ""}
    req.update(over)
    return req


def changes(s):
    return [e for e in s.events.events if e["type"] in CHANGES]


class Account(unittest.TestCase):
    def setUp(self):
        self.s, _, self.clock = make_shop()
        self.ann = login(self.s, "ann")

    def account(self):
        code, body = self.s.api.get_account(self.ann, {})
        self.assertEqual(code, 200)
        return body["account"]

    def test_get_account_defaults(self):
        self.assertEqual(self.account(), {"username": "ann", "display_name": "ann",
                                          "email": "ann@example.com"})

    def test_change_name_is_trimmed(self):
        code, body = self.s.api.update_account(self.ann, form(display_name="  Ann Baker "))
        self.assertEqual(code, 200)
        self.assertEqual(body["account"]["display_name"], "Ann Baker")
        self.assertEqual(self.account()["display_name"], "Ann Baker")
        self.assertEqual([e["type"] for e in changes(self.s)], ["display_name_changed"])

    def test_change_email(self):
        code, body = self.s.api.update_account(self.ann, form(email="ann.baker@example.com"))
        self.assertEqual(code, 200)
        self.assertEqual(body["account"]["email"], "ann.baker@example.com")
        self.assertEqual(self.s.users.email_of("ann"), "ann.baker@example.com")
        self.assertEqual(self.s.users.email_of("root"), "root@example.com")
        self.assertEqual([e["type"] for e in changes(self.s)], ["email_changed"])

    def test_change_password(self):
        new = "a brand new password"
        code, _ = self.s.api.update_account(self.ann, form(new_password=new))
        self.assertEqual(code, 200)
        self.assertEqual(self.s.users.login("ann", new)["username"], "ann")
        with self.assertRaises(AuthError):
            self.s.users.login("ann", PW)
        self.assertEqual([e["type"] for e in changes(self.s)], ["password_changed"])

    def test_new_password_with_wrong_current_saves_nothing(self):
        code, _ = self.s.api.update_account(self.ann, form(
            display_name="Ann B", current_password="not my password", new_password="a brand new password"))
        self.assertEqual(code, 403)
        self.assertEqual(self.account()["display_name"], "ann")
        self.assertEqual(self.s.users.login("ann", PW)["username"], "ann")
        self.assertEqual(changes(self.s), [])

    def test_everything_at_once_event_order_and_payload(self):
        new = "a brand new password"
        code, _ = self.s.api.update_account(self.ann, form(
            display_name="Ann Baker", email="ab@example.com", new_password=new))
        self.assertEqual(code, 200)
        evs = changes(self.s)
        self.assertEqual([e["type"] for e in evs], list(CHANGES))
        for e in evs:
            self.assertEqual(set(e), {"type", "at", "username"})
            self.assertEqual(e["username"], "ann")
        self.assertNotIn(new, repr(self.s.events.events))
        self.assertNotIn(PW, repr(self.s.events.events))

    def test_same_values_are_no_change(self):
        self.assertEqual(self.s.api.update_account(self.ann, form())[0], 200)
        self.assertEqual(changes(self.s), [])

    def test_missing_name_and_email_stay(self):
        self.assertEqual(self.s.api.update_account(
            self.ann, {"current_password": PW, "new_password": "", "display_name": "Ann B"})[0], 200)
        self.assertEqual(self.s.api.update_account(
            self.ann, {"current_password": PW, "new_password": "", "email": "b@example.com"})[0], 200)
        self.assertEqual(self.account(), {"username": "ann", "display_name": "Ann B",
                                          "email": "b@example.com"})

    def test_bad_name(self):
        for bad in ("   ", "x" * 61, 5):
            self.clock.t += 3600
            self.assertEqual(self.s.api.update_account(self.ann, form(display_name=bad))[0], 400)
        self.assertEqual(self.account()["display_name"], "ann")

    def test_bad_email_saves_nothing(self):
        for bad in ("nope", "@example.com", "ann@", "a@b@example.com", "an n@example.com", 7):
            self.clock.t += 3600
            code, _ = self.s.api.update_account(self.ann, form(display_name="Ann B", email=bad))
            self.assertEqual(code, 400, bad)
        self.assertEqual(self.account(), {"username": "ann", "display_name": "ann",
                                          "email": "ann@example.com"})
        self.assertEqual(changes(self.s), [])

    def test_short_new_password_saves_nothing(self):
        code, _ = self.s.api.update_account(self.ann, form(email="b@example.com", new_password="short"))
        self.assertEqual(code, 400)
        self.assertEqual(self.s.users.email_of("ann"), "ann@example.com")
        self.assertEqual(changes(self.s), [])

    def test_permission(self):
        for role in ("customer", "admin"):
            self.assertIn("account:edit", ROLE_PERMISSIONS[role])
        ghost = {"username": "ann", "role": "ghost"}
        self.assertEqual(self.s.api.get_account(ghost, {})[0], 403)
        self.assertEqual(self.s.api.update_account(ghost, form(display_name="X"))[0], 403)
        self.assertEqual(self.account()["display_name"], "ann")
