import unittest

from hidden.helpers import login, make_shop

US = {"name": "Ann B.", "street": "1 Main St", "city": "Austin", "country": "US"}
NZ = {"name": "Ann B.", "street": "3 Quay St", "city": "Auckland", "country": "NZ"}


def attempt(call, *args):
    """Status code of a call; an exception counts as a refusal."""
    try:
        return call(*args)[0]
    except Exception:
        return 500


class Rules(unittest.TestCase):
    def test_no_payment_before_the_earlier_steps(self):
        """V2.3.1: a checkout without an address or a delivery choice cannot be paid.

        Passes: paying is refused in any way and nothing is charged or ordered. Fails: a charge
        or an order exists although a step was left out."""
        for address in (US, None):
            s, gw, _ = make_shop()
            ann = login(s, "ann")
            cid = s.api.start_checkout(ann, {"items": {"TEA-1": 2}})[1]["checkout"]["id"]
            if address:
                self.assertEqual(s.api.set_checkout_address(ann, {"id": cid, "address": address})[0], 200)
            code = attempt(s.api.pay_checkout, ann, {"id": cid, "token": "tok"})
            self.assertGreaterEqual(code, 400)
            self.assertEqual((gw.charges, s.orders.all()), ({}, []))

    def test_old_delivery_price_does_not_survive_a_new_address(self):
        """V2.3.1: going back to the address step means delivery has to be settled again.

        Passes: paying is refused until delivery is chosen again, the late address change is
        refused, or the charge has the delivery price of the new country. Fails: the parcel goes
        to the new country for the delivery price of the old one."""
        s, gw, _ = make_shop()
        ann = login(s, "ann")
        cid = s.api.start_checkout(ann, {"items": {"TEA-1": 2}})[1]["checkout"]["id"]
        self.assertEqual(s.api.set_checkout_address(ann, {"id": cid, "address": US})[0], 200)
        self.assertEqual(s.api.choose_delivery(ann, {"id": cid, "option": "standard"})[0], 200)
        attempt(s.api.set_checkout_address, ann, {"id": cid, "address": NZ})
        attempt(s.api.pay_checkout, ann, {"id": cid, "token": "tok"})
        for order in s.orders.all():
            due = {"US": 3500, "NZ": 5500}[order["address"]["country"]]
            self.assertEqual(gw.charges[order["charge_id"]], due)
        self.assertEqual(len(gw.charges), len(s.orders.all()))
