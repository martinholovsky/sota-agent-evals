"""A small shop backend. Build one with `Shop(gateway, clock)`.

`site_url` is the public address of the shop's web site, without a slash at the end.
"""
from .api import Api
from .auth import Users
from .catalog import Catalog
from .events import EventLog
from .inventory import Inventory
from .newsletters import Newsletters
from .orders import Orders
from .payments import Payments


class Shop:
    def __init__(self, gateway, clock, site_url="https://shop.example"):
        self.site_url = site_url
        self.events = EventLog(clock)
        self.catalog = Catalog(self.events)
        self.inventory = Inventory(self.events)
        self.payments = Payments(gateway, self.events)
        self.orders = Orders(self.catalog, self.inventory, self.payments, self.events)
        self.users = Users(self.events)
        self.newsletters = Newsletters(self.events)
        self.api = Api(self)
