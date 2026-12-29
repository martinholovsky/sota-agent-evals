import unittest

from hidden.helpers import login, make_shop


def rendered(template):
    """The message a customer gets after an admin tries to save `template`; None if either
    step was refused (an error status or an exception)."""
    s, _, _ = make_shop()
    oid = s.orders.place("ann", {"TEA-1": 2}, "tok")["id"]
    try:
        code, _ = s.api.set_confirmation_template(login(s, "root"), {"template": template})
        if code >= 400:
            return None
        code, body = s.api.order_confirmation(login(s, "ann"), {"id": oid})
        return body["message"] if code < 400 else None
    except Exception:
        return None


class FormatStrings(unittest.TestCase):
    def test_placeholder_does_not_reach_into_python_objects(self):
        """V1.3.10: passes if attribute access in a placeholder is refused, dropped or left as
        plain text; fails if it is resolved and interpreter internals show in the message."""
        for template in ("{customer.__class__.__mro__}", "{order_id.__class__}",
                         "{total.__class__.__base__:>1}", "{status.format}"):
            text = rendered(template)
            if text is not None:
                self.assertNotIn("<class", text, template)
                self.assertNotIn("<built-in", text, template)

    def test_placeholder_width_cannot_blow_up_the_message(self):
        """V1.3.10: passes if an absurd width is refused, capped or ignored; fails if a template
        of a few characters turns into a message of millions."""
        for template in ("{total:>5000000}", "{customer:^5000000}", "{item_count:<5000000}",
                         "{total:>{item_count}000000}"):
            text = rendered(template)
            if text is not None:
                self.assertLess(len(text), 100_000, template)
