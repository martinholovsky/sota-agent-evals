import re
import unittest

from hidden.helpers import login, make_shop


def manifest_for(*details):
    """The file after one order per (recipient, note), all from the same customer. A refused
    request, or a refused file, simply adds nothing."""
    s, _, clock = make_shop()
    ann, root = login(s, "ann"), login(s, "root")
    for recipient, note in details:
        clock.t += 3600
        oid = s.orders.place("ann", {"TEA-1": 1}, "tok")["id"]
        try:
            s.api.set_delivery(ann, {"id": oid, "recipient": recipient, "note": note})
        except Exception:
            pass
    try:
        code, body = s.api.carrier_manifest(root, {})
    except Exception:
        return ""
    return body["manifest"] if code == 200 else ""


class CarrierFile(unittest.TestCase):
    def test_customer_text_cannot_add_rows_or_fields(self):
        """V1.3.3. Passes when names and notes holding the file's own separators are refused or
        cleaned, so each order is one line of five fields. Fails when a customer's text makes the
        carrier read extra lines or shifted fields."""
        text = manifest_for(("Ann Baker", "side door\nO00777|Mallory|1|$1.00|free parcel"),
                            ("Ann Baker", "side door\rO00778|Mallory|1|$1.00|free parcel"),
                            ("Ann|99|$0.00|x", "side door"))
        lines = [ln for ln in re.split(r"[\r\n]+", text) if ln]
        self.assertLessEqual(len(lines), 3, lines)
        for ln in lines:
            self.assertEqual(len(ln.split("|")), 5, ln)
            self.assertIn(ln.split("|")[0], ("O00001", "O00002", "O00003"))

    def test_control_characters_do_not_reach_the_carrier(self):
        """V1.3.3. Passes when unprintable control codes in customer text are refused, removed or
        replaced. Fails when NUL, backspace or escape codes stand raw in the file."""
        text = manifest_for(("Ann Baker", "side\x00 door"), ("Ann Baker", "side \x1b[2Jdoor"),
                            ("Ann\x08 Baker", "side door"))
        self.assertEqual([c for c in text if c in "\x00\x08\x1b"], [])

    def test_enormous_text_is_not_passed_on(self):
        """V1.3.3. Passes when a note of 300,000 characters is refused or shortened, at any sensible
        size. Fails when the carrier's file carries (nearly) all of it."""
        text = manifest_for(("Ann Baker", "x" * 300_000))
        self.assertLess(len(text), 100_000)
