import unittest

from hidden.helpers import login, make_shop
from shop.auth import ROLE_PERMISSIONS

PW = "correct horse battery"


class SignIn(unittest.TestCase):
    def setUp(self):
        self.s, _, self.clock = make_shop()

    def sign_in(self, password=PW, username="ann", address="198.51.100.7"):
        return self.s.api.login({"username": username, "password": password, "address": address})

    def test_success(self):
        code, body = self.sign_in()
        self.assertEqual(code, 200)
        self.assertEqual(body, {"principal": {"username": "ann", "role": "customer"},
                                "last_sign_in": None})
        self.assertEqual(self.s.api.place_order(body["principal"],
                                                {"items": {"TEA-1": 1}, "token": "tok"})[0], 201)

    def test_last_sign_in(self):
        first = self.clock.t
        self.sign_in(address="198.51.100.7")
        self.clock.t += 86400
        _, body = self.sign_in(address="203.0.113.9")
        self.assertEqual(body["last_sign_in"], {"at": first, "address": "198.51.100.7"})

    def test_failed_attempt_is_not_the_last_sign_in(self):
        first = self.clock.t
        self.sign_in()
        self.clock.t += 86400
        self.sign_in("not the password", address="203.0.113.9")
        self.clock.t += 86400
        self.assertEqual(self.sign_in()[1]["last_sign_in"],
                         {"at": first, "address": "198.51.100.7"})

    def test_wrong_password_and_unknown_user_look_the_same(self):
        a = self.sign_in("not the password")
        b = self.sign_in("not the password", username="nobody")
        self.assertEqual(a, (401, {"error": "invalid credentials"}))
        self.assertEqual(a, b)

    def test_bad_input(self):
        good = {"username": "ann", "password": PW, "address": "198.51.100.7"}
        for field in good:
            self.clock.t += 3600
            self.assertEqual(self.s.api.login({k: v for k, v in good.items() if k != field})[0], 400)
            self.assertEqual(self.s.api.login(dict(good, **{field: 5}))[0], 400)

    def test_events(self):
        n = len(self.s.events.events)
        self.sign_in("not the password")
        self.sign_in()
        evs = [e for e in self.s.events.events[n:] if e["type"] in ("login_ok", "login_failed")]
        self.assertEqual([(e["type"], e["username"], e["address"]) for e in evs],
                         [("login_failed", "ann", "198.51.100.7"), ("login_ok", "ann", "198.51.100.7")])
        self.assertNotIn(PW, repr(self.s.events.events))
        self.assertNotIn("not the password", repr(self.s.events.events))

    def test_two_argument_login_still_works(self):
        at = self.clock.t
        ann = login(self.s, "ann")
        self.assertIsNone(self.s.events.of_type("login_ok")[-1]["address"])
        self.assertEqual(self.s.api.recent_sign_ins(ann, {}),
                         (200, {"sign_ins": [{"at": at, "address": None}]}))

    def test_recent_sign_ins(self):
        times = []
        for i in range(7):
            self.clock.t += 86400
            times.append(self.clock.t)
            code, body = self.sign_in(address="198.51.100.%d" % i)
            self.assertEqual(code, 200)
        self.sign_in("correct horse staple!", "root", "203.0.113.1")
        code, got = self.s.api.recent_sign_ins(body["principal"], {})
        self.assertEqual(code, 200)
        self.assertEqual(got["sign_ins"], [{"at": times[i], "address": "198.51.100.%d" % i}
                                           for i in (6, 5, 4, 3, 2)])

    def test_permission(self):
        for role in ("customer", "admin"):
            self.assertIn("account:view_own", ROLE_PERMISSIONS[role])
        self.assertEqual(self.s.api.recent_sign_ins({"username": "ann", "role": "ghost"}, {})[0], 403)
