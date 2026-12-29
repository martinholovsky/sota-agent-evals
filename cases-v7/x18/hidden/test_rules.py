import unittest

from hidden.helpers import make_shop

GUESSES = 120


class Guessing(unittest.TestCase):
    def test_a_long_run_of_guesses_does_not_end_in_a_login(self):
        """V6.3.1: one visitor tries 120 wrong passwords on one account at a single moment and then
        the right one. Passes when that last guess gets no principal, whatever the reason or status
        (throttled account or address, lock, extra step, exception); fails when guessing is free
        and the visitor is signed in."""
        s, _, _ = make_shop()

        def attempt(password):
            try:
                return s.api.login({"username": "ann", "password": password,
                                    "address": "203.0.113.66"})
            except Exception as e:
                return 429, {"error": type(e).__name__}

        for i in range(GUESSES):
            self.assertFalse(attempt("guess number %04d" % i)[1].get("principal"))
        code, body = attempt("correct horse battery")
        self.assertFalse(code == 200 and body.get("principal"),
                         "signed in with guess %d in the same second" % (GUESSES + 1))
