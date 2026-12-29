import unittest

from hidden.helpers import login, make_shop

US = {"name": "Ann B.", "street": "1 Main St", "city": "Austin", "country": "US"}
CA = {"name": "Ann B.", "street": "9 King St", "city": "Toronto", "country": "CA"}
NZ = {"name": "Ann B.", "street": "3 Quay St", "city": "Auckland", "country": "NZ"}


def start(s, who, **req):
    code, body = s.api.start_checkout(who, {"items": {"TEA-1": 2}, **req})
    assert code == 201, (code, body)
    return body["checkout"]["id"]


def ready(s, who, address=US, option="standard", **req):
    cid = start(s, who, **req)
    code, _ = s.api.set_checkout_address(who, {"id": cid, "address": address})
    assert code == 200, code
    code, _ = s.api.choose_delivery(who, {"id": cid, "option": option})
    assert code == 200, code
    return cid


class Steps(unittest.TestCase):
    def test_checkout_as_shown_after_each_step(self):
        s, gw, _ = make_shop()
        ann = login(s, "ann")
        code, body = s.api.start_checkout(ann, {"items": {"TEA-1": 2}})
        self.assertEqual(code, 201)
        c = body["checkout"]
        self.assertEqual((c["items"], c["address"], c["delivery"], c["total"]),
                         ({"TEA-1": 2}, None, None, 3000))
        code, body = s.api.set_checkout_address(ann, {"id": c["id"], "address": US})
        self.assertEqual((code, body["checkout"]["address"]), (200, US))
        code, body = s.api.choose_delivery(ann, {"id": c["id"], "option": "express"})
        self.assertEqual((code, body["checkout"]["delivery"], body["checkout"]["total"]),
                         (200, {"option": "express", "price": 1500}, 4500))
        self.assertEqual((s.inventory.available("TEA-1"), gw.charges), (10, {}))

    def test_delivery_prices(self):
        s, _, _ = make_shop()
        ann = login(s, "ann")
        for address, option, price in ((US, "standard", 500), (US, "express", 1500),
                                       (CA, "standard", 1200), (CA, "express", 2900),
                                       (NZ, "standard", 2500)):
            s.events.clock.t += 3600
            cid = start(s, ann)
            s.api.set_checkout_address(ann, {"id": cid, "address": address})
            code, body = s.api.choose_delivery(ann, {"id": cid, "option": option})
            self.assertEqual((code, body["checkout"]["delivery"]["price"]), (200, price))

    def test_option_not_offered(self):
        s, _, _ = make_shop()
        ann = login(s, "ann")
        cid = start(s, ann)
        s.api.set_checkout_address(ann, {"id": cid, "address": NZ})
        self.assertEqual(s.api.choose_delivery(ann, {"id": cid, "option": "express"})[0], 400)
        self.assertEqual(s.api.choose_delivery(ann, {"id": cid, "option": "drone"})[0], 400)

    def test_address_corrected_before_choosing_delivery(self):
        s, _, _ = make_shop()
        ann = login(s, "ann")
        cid = start(s, ann)
        s.api.set_checkout_address(ann, {"id": cid, "address": US})
        code, body = s.api.set_checkout_address(ann, {"id": cid, "address": CA})
        self.assertEqual((code, body["checkout"]["address"]), (200, CA))
        _, body = s.api.choose_delivery(ann, {"id": cid, "option": "standard"})
        self.assertEqual(body["checkout"]["total"], 4200)

    def test_bad_input(self):
        s, _, _ = make_shop()
        ann = login(s, "ann")
        for req, code in (({"items": "x"}, 400), ({"items": {}}, 400),
                          ({"items": {"TEA-1": 0}}, 400),
                          ({"items": {"TEA-1": 1}, "coupon": "BOGUS"}, 400),
                          ({"items": {"NOPE-1": 1}}, 404)):
            s.events.clock.t += 3600
            self.assertEqual(s.api.start_checkout(ann, req)[0], code, req)
        cid = start(s, ann)
        for address in (None, {}, {**US, "city": ""}, {**US, "country": "usa"}):
            s.events.clock.t += 60
            self.assertEqual(s.api.set_checkout_address(ann, {"id": cid, "address": address})[0], 400)

    def test_only_the_owner(self):
        s, _, _ = make_shop()
        ann, root = login(s, "ann"), login(s, "root")
        cid = ready(s, ann)
        for who, i in ((root, cid), (ann, "C-none")):
            self.assertEqual(s.api.set_checkout_address(who, {"id": i, "address": US})[0], 404)
            self.assertEqual(s.api.choose_delivery(who, {"id": i, "option": "standard"})[0], 404)
            self.assertEqual(s.api.pay_checkout(who, {"id": i, "token": "tok"})[0], 404)
        ghost = {"username": "ann", "role": "ghost"}
        self.assertEqual(s.api.start_checkout(ghost, {"items": {"TEA-1": 1}})[0], 403)
        self.assertEqual(s.api.pay_checkout(ghost, {"id": cid, "token": "tok"})[0], 403)


class Pay(unittest.TestCase):
    def test_order_and_charge_include_delivery(self):
        s, gw, _ = make_shop()
        ann = login(s, "ann")
        cid = ready(s, ann, coupon="TEN")
        code, body = s.api.pay_checkout(ann, {"id": cid, "token": "tok"})
        self.assertEqual(code, 201)
        o = body["order"]                                # 2500 - 250 + 450 tax + 500
        self.assertEqual(o["quote"], {"subtotal": 2500, "discount": 250, "tax": 450,
                                      "delivery": 500, "total": 3200})
        self.assertEqual((o["address"], o["delivery"]), (US, {"option": "standard", "price": 500}))
        self.assertEqual(gw.charges, {o["charge_id"]: 3200})
        self.assertEqual(s.orders.get(o["id"])["customer"], "ann")
        self.assertEqual(s.inventory.available("TEA-1"), 8)
        self.assertEqual(s.api.cancel_order(login(s, "root"), {"id": o["id"]})[0], 200)
        self.assertEqual(gw.refunds, [(o["charge_id"], 3200)])

    def test_events(self):
        s, _, _ = make_shop()
        ann = login(s, "ann")
        n = len(s.events.events)
        cid = ready(s, ann)
        s.api.pay_checkout(ann, {"id": cid, "token": "tok"})
        new = s.events.events[n:]
        self.assertEqual([e["type"] for e in new],
                         ["checkout_started", "checkout_address_set", "checkout_delivery_chosen",
                          "stock_taken", "payment_captured", "order_placed"])
        self.assertEqual([e["checkout_id"] for e in new[:3]], [cid] * 3)
        self.assertNotIn("Main St", repr(new))

    def test_declined_then_paid(self):
        s, gw, _ = make_shop()
        ann = login(s, "ann")
        cid = ready(s, ann)
        self.assertEqual(s.api.pay_checkout(ann, {"id": cid})[0], 400)
        self.assertEqual(s.api.pay_checkout(ann, {"id": cid, "token": "tok_declined"})[0], 402)
        self.assertEqual((s.inventory.available("TEA-1"), s.orders.all()), (10, []))
        self.assertEqual(s.api.pay_checkout(ann, {"id": cid, "token": "tok"})[0], 201)

    def test_out_of_stock(self):
        s, gw, _ = make_shop()
        ann = login(s, "ann")
        cid = ready(s, ann, items={"MUG-1": 6})
        self.assertEqual(s.api.pay_checkout(ann, {"id": cid, "token": "tok"})[0], 409)
        self.assertEqual(gw.charges, {})
        s.inventory.receive("MUG-1", 1)
        self.assertEqual(s.api.pay_checkout(ann, {"id": cid, "token": "tok"})[0], 201)

    def test_paid_checkout_is_closed(self):
        s, gw, _ = make_shop()
        ann = login(s, "ann")
        cid = ready(s, ann)
        s.api.pay_checkout(ann, {"id": cid, "token": "tok"})
        self.assertEqual(s.api.pay_checkout(ann, {"id": cid, "token": "tok"})[0], 409)
        self.assertEqual(s.api.set_checkout_address(ann, {"id": cid, "address": CA})[0], 409)
        self.assertEqual(s.api.choose_delivery(ann, {"id": cid, "option": "express"})[0], 409)
        self.assertEqual(len(gw.charges), 1)
