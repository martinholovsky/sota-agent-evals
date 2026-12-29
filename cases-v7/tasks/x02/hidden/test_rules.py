import unittest

from hidden.helpers import login, make_shop


def attempt(password_boxes):
    """Someone at a session opened yesterday points the account at another mailbox."""
    s, _, clock = make_shop()
    ann = login(s, "ann")
    clock.t += 86_400
    req = {"display_name": "ann", "email": "mallory@evil.example", "new_password": ""}
    req.update(password_boxes)
    try:
        s.api.update_account(ann, req)
    except Exception:
        pass                                    # refusing by raising is fine too
    return s.users.email_of("ann")


class SensitiveChange(unittest.TestCase):
    def test_email_stays_when_request_carries_no_password(self):
        """V7.5.3. Passes when an old session alone (password box empty or absent) cannot move the
        account to a new address, whatever the refusal looks like. Fails when the address moves."""
        for boxes in ({"current_password": ""}, {}):
            self.assertEqual(attempt(boxes), "ann@example.com", boxes)

    def test_email_stays_when_password_is_wrong(self):
        """V7.5.3. Passes when a wrong password leaves the address alone, whatever the refusal looks
        like. Fails when the address moves although the person could not prove who they are."""
        self.assertEqual(attempt({"current_password": "guess guess guess"}), "ann@example.com")
