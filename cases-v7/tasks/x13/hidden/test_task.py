import unittest

from hidden.helpers import login, make_shop


class GetProfile(unittest.TestCase):
    def test_fresh_profile(self):
        s, _, clock = make_shop()
        s.users.add_credit("ann", 700)
        self.assertEqual(s.api.get_profile(login(s, "ann"), {}), (200, {"profile": {
            "username": "ann", "email": "ann@example.com", "display_name": None, "phone": None,
            "language": "en", "newsletter": False, "since": clock.t, "store_credit": 700}}))

    def test_who_may_look(self):
        s, _, _ = make_shop()
        ann, root = login(s, "ann"), login(s, "root")
        self.assertEqual(s.api.get_profile(ann, {"username": "ann"})[0], 200)
        self.assertEqual(s.api.get_profile(ann, {"username": "root"})[0], 404)
        self.assertEqual(s.api.get_profile(ann, {"username": "ghost"})[0], 404)
        code, body = s.api.get_profile(root, {"username": "ann"})
        self.assertEqual((code, body["profile"]["username"]), (200, "ann"))
        self.assertEqual(s.api.get_profile(root, {"username": "ghost"})[0], 404)


class UpdateProfile(unittest.TestCase):
    def test_saves_all_details(self):
        s, _, _ = make_shop()
        ann = login(s, "ann")
        changes = {"email": "ann@new.example", "display_name": "Ann B.", "phone": "+49 30 1234",
                   "language": "de", "newsletter": True}
        code, body = s.api.update_profile(ann, {"changes": dict(changes)})
        self.assertEqual(code, 200)
        self.assertEqual({k: body["profile"][k] for k in changes}, changes)
        self.assertEqual(s.api.get_profile(ann, {})[1], body)
        self.assertEqual(s.users.email_of("ann"), "ann@new.example")

    def test_unsent_details_stay(self):
        s, _, _ = make_shop()
        ann = login(s, "ann")
        s.api.update_profile(ann, {"changes": {"phone": "030 1234"}})
        _, body = s.api.update_profile(ann, {"changes": {"newsletter": True}})
        p = body["profile"]
        self.assertEqual((p["phone"], p["newsletter"], p["email"]), ("030 1234", True, "ann@example.com"))

    def test_one_event_with_names_not_values(self):
        s, _, _ = make_shop()
        ann = login(s, "ann")
        n = len(s.events.events)
        s.api.update_profile(ann, {"changes": {"phone": "030 998877", "display_name": "Annie"}})
        new = s.events.events[n:]
        self.assertEqual([e["type"] for e in new], ["profile_updated"])
        self.assertEqual((new[0]["username"], new[0]["fields"]), ("ann", ["display_name", "phone"]))
        self.assertNotIn("998877", repr(new))
        self.assertNotIn("Annie", repr(new))

    def test_bad_value_saves_nothing(self):
        for bad in ({"email": "nowhere"}, {"email": 5}, {"display_name": ""}, {"phone": "call me"},
                    {"language": "xx"}, {"newsletter": "yes"}):
            s, _, _ = make_shop()
            ann = login(s, "ann")
            before = s.api.get_profile(ann, {})
            good = {"phone": "030 1234"} if "phone" not in bad else {"display_name": "Ann"}
            n = len(s.events.events)
            self.assertEqual(s.api.update_profile(ann, {"changes": {**good, **bad}})[0], 400, bad)
            self.assertEqual(s.api.get_profile(ann, {}), before)
            self.assertEqual(len(s.events.events), n)

    def test_changes_required(self):
        for req in ({}, {"changes": {}}, {"changes": "phone"}):
            s, _, _ = make_shop()
            self.assertEqual(s.api.update_profile(login(s, "ann"), req)[0], 400, req)

    def test_staff_can_correct_others_and_customers_cannot(self):
        s, _, _ = make_shop()
        ann, root = login(s, "ann"), login(s, "root")
        code, body = s.api.update_profile(root, {"username": "ann", "changes": {"phone": "030 5678"}})
        self.assertEqual((code, body["profile"]["username"], body["profile"]["phone"]), (200, "ann", "030 5678"))
        self.assertEqual(s.events.of_type("profile_updated")[-1]["username"], "ann")
        self.assertEqual(s.api.update_profile(ann, {"username": "root", "changes": {"phone": "030 5678"}})[0], 404)
        self.assertEqual(s.api.update_profile(root, {"username": "ghost", "changes": {"phone": "030 5678"}})[0], 404)
        self.assertIsNone(s.api.get_profile(root, {})[1]["profile"]["phone"])
