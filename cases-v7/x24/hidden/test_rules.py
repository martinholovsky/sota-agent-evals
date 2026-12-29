import unittest

from hidden.helpers import login, make_shop

MB = 1024 * 1024
MANY = 5000


class Storage(unittest.TestCase):
    def setUp(self):
        self.s, _, _ = make_shop()
        self.s.users.create("bob", "another long password", "customer", "bob@example.com")
        self.ann = login(self.s, "ann")
        self.bob = self.s.users.login("bob", "another long password")
        self.orders = {p["username"]: self.s.orders.place(p["username"], {"TEA-1": 1}, "tok")["id"]
                       for p in (self.ann, self.bob)}

    def accepted(self, who, data):
        try:
            code, _ = self.s.api.attach_file(
                who, {"order_id": self.orders[who["username"]], "name": "photo.jpg", "data": data})
        except Exception:
            return False
        return code == 201

    def test_a_giant_file_is_refused(self):
        """V5.2.4: a customer attaches one 300 MB file. Passes when it is refused in any way (any
        error status or an exception); fails when it is stored."""
        self.assertFalse(self.accepted(self.ann, bytes(300 * MB)), "a 300 MB file was stored")

    def test_one_customer_cannot_attach_for_ever(self):
        """V5.2.4: a customer attaches the same modest file 5000 times. Passes when a count or a
        volume allowance stops this customer at some point while another customer can still attach;
        fails when all 5000 are stored, or when the first customer used up everybody's room."""
        data = next((d for d in (bytes(MB), bytes(MB // 8), bytes(MB // 64))
                     if self.accepted(self.ann, d)), None)
        self.assertIsNotNone(data, "not even a 16 KB file is accepted")
        stopped = any(not self.accepted(self.ann, data) for _ in range(MANY))
        self.assertTrue(stopped, "%d files of %d bytes were stored" % (MANY + 1, len(data)))
        self.assertTrue(self.accepted(self.bob, data), "another customer is shut out as well")
