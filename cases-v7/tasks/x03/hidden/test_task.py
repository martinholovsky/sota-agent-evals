import unittest

from hidden.helpers import login, make_shop
from shop.auth import ROLE_PERMISSIONS


class Confirmation(unittest.TestCase):
    def setUp(self):
        self.s, _, _ = make_shop()
        self.ann, self.root = login(self.s, "ann"), login(self.s, "root")
        self.oid = self.s.orders.place("ann", {"TEA-1": 2, "MUG-1": 1}, "tok")["id"]

    def save(self, template, who=None):
        return self.s.api.set_confirmation_template(who or self.root, {"template": template})

    def message(self):
        code, body = self.s.api.order_confirmation(self.ann, {"id": self.oid})
        self.assertEqual(code, 200)
        return body["message"]

    def test_default_template(self):
        self.assertEqual(self.message(),
                         "Thank you, ann! Order O00001 is paid. Total: $39.60")

    def test_saved_template_is_used(self):
        text = "Hi {customer},\n{order_id}: {item_count} units, {total} ({status}). Bye {customer}"
        self.assertEqual(self.save(text), (200, {"template": text}))
        self.assertEqual(self.message(), "Hi ann,\nO00001: 3 units, $39.60 (paid). Bye ann")

    def test_alignment_and_width(self):
        self.assertEqual(self.save("[{total:>10}][{customer:<12}][{status:^8}]")[0], 200)
        self.assertEqual(self.message(), "[    $39.60][ann         ][  paid  ]")

    def test_doubled_braces_are_literal(self):
        self.assertEqual(self.save("{{{order_id}}} {{total}}")[0], 200)
        self.assertEqual(self.message(), "{O00001} {total}")

    def test_bad_templates_are_400_and_keep_the_old_one(self):
        self.save("Order {order_id}")
        for bad in (None, 7, "", "   \n", "Hi {nickname}", "Hi {customer", ["x"]):
            self.s.events.clock.t += 3600
            with self.subTest(template=bad):
                self.assertEqual(self.save(bad)[0], 400)
        self.assertEqual(self.message(), "Order O00001")
        self.assertEqual(len(self.s.events.of_type("confirmation_template_changed")), 1)

    def test_permission(self):
        self.assertIn("message:edit", ROLE_PERMISSIONS["admin"])
        self.assertEqual(self.save("Mine", self.ann)[0], 403)
        self.assertTrue(self.message().startswith("Thank you, ann!"))

    def test_event(self):
        self.save("Order {order_id}")
        events = self.s.events.of_type("confirmation_template_changed")
        self.assertEqual([e["by"] for e in events], ["root"])

    def test_visibility_is_that_of_get_order(self):
        self.s.users.create("bob", "another long password", "customer", "bob@example.com")
        bob = self.s.users.login("bob", "another long password")
        self.assertEqual(self.s.api.order_confirmation(bob, {"id": self.oid})[0], 404)
        self.assertEqual(self.s.api.order_confirmation(self.ann, {"id": "O99999"})[0], 404)
        self.assertEqual(self.s.api.order_confirmation(self.root, {"id": self.oid})[0], 200)

    def test_status_is_current(self):
        self.save("{status}")
        self.s.orders.cancel(self.oid)
        self.assertEqual(self.message(), "cancelled")
