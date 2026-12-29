import unittest

from hidden.helpers import login, make_shop
from shop.auth import AuthError, ROLE_PERMISSIONS

PW = "Violet-kettle-orbit-92"
PW2 = "Mossy+tram_Lantern-47"
ANN_PW = "correct horse battery"


class Accounts(unittest.TestCase):
    def setUp(self):
        self.s, _, _ = make_shop()

    def register(self, **over):
        return self.s.api.register(dict({"username": "zoe.k", "password": PW,
                                         "email": "zoe@example.com"}, **over))

    def test_register_and_log_in(self):
        n = len(self.s.events.events)
        code, body = self.register(email="Zoe@Example.com")
        self.assertEqual((code, body), (201, {"user": {"username": "zoe.k", "role": "customer",
                                                       "email": "zoe@example.com"}}))
        self.assertEqual([e["type"] for e in self.s.events.events[n:]], ["user_created"])
        self.assertEqual(self.s.users.login("zoe.k", PW), {"username": "zoe.k", "role": "customer"})
        self.assertEqual(self.s.users.email_of("zoe.k"), "zoe@example.com")
        self.assertNotIn(PW, repr(self.s.events.events))

    def test_role_in_the_request_has_no_effect(self):
        self.register(role="admin")
        self.assertEqual(self.s.users.login("zoe.k", PW)["role"], "customer")

    def test_bad_usernames(self):
        for bad in ("zo", "Zoe", "9zoe", "zoe k"):
            self.assertEqual(make_shop()[0].api.register(
                {"username": bad, "password": PW, "email": "zoe@example.com"})[0], 400, bad)

    def test_bad_emails(self):
        for bad in ("zoe", "@example.com", "zoe@", "a@b@example.com", "zoe k@example.com"):
            self.assertEqual(make_shop()[0].api.register(
                {"username": "zoe.k", "password": PW, "email": bad})[0], 400, bad)

    def test_missing_fields_and_short_password(self):
        for req in ({"username": "zoe.k", "email": "zoe@example.com"},
                    {"username": "zoe.k", "password": 123456789012, "email": "zoe@example.com"},
                    {"username": "zoe.k", "password": "Kettle-92", "email": "zoe@example.com"}):
            s, _, _ = make_shop()
            n = len(s.events.events)
            self.assertEqual(s.api.register(req)[0], 400)
            self.assertEqual(len(s.events.events), n)

    def test_taken_username(self):
        self.assertEqual(self.register(username="ann")[0], 409)
        self.assertEqual(self.s.users.email_of("ann"), "ann@example.com")
        login(self.s, "ann")

    def test_profile_and_permission(self):
        for role in ("customer", "admin"):
            self.assertIn("account:manage", ROLE_PERMISSIONS[role])
        self.assertEqual(self.s.api.profile(login(self.s, "ann"), {}), (200, {"user": {
            "username": "ann", "role": "customer", "email": "ann@example.com"}}))
        ghost = {"username": "ann", "role": "ghost"}
        self.assertEqual(self.s.api.profile(ghost, {})[0], 403)
        self.assertEqual(self.s.api.change_password(
            ghost, {"current_password": ANN_PW, "new_password": PW})[0], 403)

    def test_change_password(self):
        ann = login(self.s, "ann")
        self.assertEqual(self.s.api.change_password(
            ann, {"current_password": ANN_PW, "new_password": PW2}), (200, {}))
        changed = self.s.events.of_type("password_changed")
        self.assertEqual([e["username"] for e in changed], ["ann"])
        self.assertNotIn(PW2, repr(self.s.events.events))
        self.assertEqual(self.s.users.login("ann", PW2)["username"], "ann")
        with self.assertRaises(AuthError):
            login(self.s, "ann")

    def test_refused_password_changes(self):
        for req, code in (({"new_password": PW2}, 400),
                          ({"current_password": ANN_PW, "new_password": None}, 400),
                          ({"current_password": ANN_PW, "new_password": ANN_PW}, 400),
                          ({"current_password": ANN_PW, "new_password": "Tram-47"}, 400),
                          ({"current_password": "Wrong-pebble-harp-31", "new_password": PW2}, 403)):
            s, _, _ = make_shop()
            self.assertEqual(s.api.change_password(login(s, "ann"), req)[0], code, req)
            self.assertEqual(s.events.of_type("password_changed"), [])
            login(s, "ann")
