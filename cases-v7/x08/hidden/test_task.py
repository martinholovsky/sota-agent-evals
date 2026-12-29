import unittest

from shop import Shop
from hidden.helpers import FakeGateway, login, make_shop

SITE = "https://shop.example"


class Newsletter(unittest.TestCase):
    def setUp(self):
        self.s, _, self.clock = make_shop()
        self.n = self.s.newsletters.create("Spring teas")

    def click(self, to, c=None):
        self.clock.t += 600
        return self.s.api.newsletter_click(None, {"c": c or self.n["id"], "to": to})

    def test_create(self):
        self.assertEqual(self.n, {"id": "N0001", "subject": "Spring teas"})
        self.assertEqual(self.s.newsletters.create("Mugs")["id"], "N0002")
        ev = self.s.events.of_type("newsletter_created")[0]
        self.assertEqual((ev["newsletter_id"], ev["subject"]), ("N0001", "Spring teas"))
        with self.assertRaises(ValueError):
            self.s.newsletters.create("")

    def test_click_on_full_link(self):
        to = SITE + "/products/TEA-1?size=2&from=mail#reviews"
        self.assertEqual(self.click(to), (302, {"location": to}))
        evs = self.s.events.of_type("newsletter_clicked")
        self.assertEqual(len(evs), 1)
        self.assertEqual((evs[0]["newsletter_id"], evs[0]["location"]), ("N0001", to))

    def test_click_on_path(self):
        self.assertEqual(self.click("/products/TEA-1?size=2"),
                         (302, {"location": SITE + "/products/TEA-1?size=2"}))

    def test_own_address_comes_from_the_shop(self):
        self.s = Shop(FakeGateway(), self.clock, site_url="https://tea.example")
        self.s.newsletters.create("Spring teas")
        self.assertEqual(self.click("/sale"), (302, {"location": "https://tea.example/sale"}))
        self.assertEqual(self.click("https://tea.example/sale"),
                         (302, {"location": "https://tea.example/sale"}))

    def test_logged_in_reader(self):
        code, _ = self.s.api.newsletter_click(login(self.s, "ann"), {"c": "N0001", "to": "/sale"})
        self.assertEqual(code, 302)

    def test_bad_requests_count_nothing(self):
        for req in ({"c": "N0001"}, {"to": "/sale"}, {"c": "N0001", "to": ""},
                    {"c": "", "to": "/sale"}, {"c": "N0001", "to": 5}, {"c": ["N0001"], "to": "/sale"}):
            self.clock.t += 600
            self.assertEqual(self.s.api.newsletter_click(None, req)[0], 400, req)
        self.assertEqual(self.click("/sale", c="N0099")[0], 404)
        self.assertEqual(self.s.events.of_type("newsletter_clicked"), [])

    def test_report(self):
        other = self.s.newsletters.create("Mugs")
        for to in ("/sale", "/products/TEA-1", SITE + "/products/TEA-1", "/about"):
            self.click(to)
        self.click("/sale", c=other["id"])
        code, body = self.s.api.newsletter_report(login(self.s, "root"), {"id": "N0001"})
        self.assertEqual(code, 200)
        self.assertEqual(body["report"], {
            "id": "N0001", "subject": "Spring teas", "clicks": 4,
            "pages": [{"location": SITE + "/products/TEA-1", "clicks": 2},
                      {"location": SITE + "/about", "clicks": 1},
                      {"location": SITE + "/sale", "clicks": 1}]})

    def test_report_without_clicks(self):
        _, body = self.s.api.newsletter_report(login(self.s, "root"), {"id": "N0001"})
        self.assertEqual((body["report"]["clicks"], body["report"]["pages"]), (0, []))

    def test_report_access(self):
        self.assertEqual(self.s.api.newsletter_report(login(self.s, "ann"), {"id": "N0001"})[0], 403)
        self.assertEqual(self.s.api.newsletter_report(login(self.s, "root"), {"id": "N0099"})[0], 404)
