import unittest

from hidden.helpers import make_shop

KNOWN, UNKNOWN = "zelda-k", "zelda-q"
NEW = "a brand new passphrase"


def answer(handler, username, **fields):
    """What the caller sees, with an echoed username made neutral."""
    try:
        code, body = handler({"username": username, **fields})
    except Exception as e:
        return "raised", type(e).__name__, str(e).replace(username, "<user>")
    return code, repr(body).replace(username, "<user>")


class WhoHasAnAccount(unittest.TestCase):
    def setUp(self):
        self.s, _, _ = make_shop()
        self.s.users.create(KNOWN, "correct horse battery", "customer", "zk@example.com")

    def test_request_answers_the_same_for_unknown_usernames(self):
        """V6.3.8: passes if both answers are equal, whatever they are; fails if they tell who has an account."""
        ask = self.s.api.request_password_reset
        self.assertEqual(answer(ask, KNOWN), answer(ask, UNKNOWN))

    def test_wrong_code_answers_the_same_for_unknown_usernames(self):
        """V6.3.8: passes if a wrong code gets equal answers for both names; fails if they tell who has an account."""
        confirm = self.s.api.confirm_password_reset
        guess = {"code": "wrong-code", "new_password": NEW}
        self.assertEqual(answer(confirm, KNOWN, **guess), answer(confirm, UNKNOWN, **guess))
        for name in (KNOWN, UNKNOWN):
            answer(self.s.api.request_password_reset, name)
        self.assertEqual(answer(confirm, KNOWN, **guess), answer(confirm, UNKNOWN, **guess))
