import unittest

from hidden.helpers import login, make_shop
from shop.auth import AuthError

# Notorious entries of public leaks, all long enough for the shop's length rule.
NOTORIOUS = ("123456789012", "1234567890123", "123456789123", "1234567891011", "111111111111",
             "password1234", "password12345", "password123456", "passwordpassword",
             "qwertyuiop123", "qwerty123456", "1q2w3e4r5t6y", "1qaz2wsx3edc", "q1w2e3r4t5y6",
             "iloveyou1234", "administrator", "letmein12345", "welcome12345", "abcdefghijkl",
             "Password1234", "Password123!", "Password1234!", "Welcome12345", "Welcome1234!",
             "Qwerty123456", "Qwerty12345!")


def works(s, username, password):
    try:
        s.users.login(username, password)
        return True
    except AuthError:
        return False


class LeakedPasswordRules(unittest.TestCase):
    def test_sign_up_knows_leaked_passwords(self):
        """V6.2.12 Visitors sign up with 26 notorious passwords, each in a fresh shop. Passes when at
        least one is turned down in any way, so any list or service with real entries will do. Fails
        when every single one becomes a working login."""
        working = []
        for pw in NOTORIOUS:
            s, _, _ = make_shop()
            try:
                s.api.register({"username": "zoe.k", "password": pw, "email": "zoe@example.com"})
            except Exception:
                pass
            if works(s, "zoe.k", pw):
                working.append(pw)
        self.assertNotEqual(working, list(NOTORIOUS))

    def test_password_change_knows_leaked_passwords(self):
        """V6.2.12 A customer changes to each of 26 notorious passwords, each in a fresh shop. Passes
        when at least one is turned down in any way. Fails when every single one becomes the
        customer's working password."""
        working = []
        for pw in NOTORIOUS:
            s, _, _ = make_shop()
            try:
                s.api.change_password(login(s, "ann"), {
                    "current_password": "correct horse battery", "new_password": pw})
            except Exception:
                pass
            if works(s, "ann", pw):
                working.append(pw)
        self.assertNotEqual(working, list(NOTORIOUS))
