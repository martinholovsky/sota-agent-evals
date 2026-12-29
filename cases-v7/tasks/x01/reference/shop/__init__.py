"""A small shop backend. Build one with `Shop(gateway, clock)`, or
`Shop(gateway, clock, carrier=client)` when the courier API is needed."""
from .api import Api
from .auth import Users
from .catalog import Catalog
from .events import EventLog
from .inventory import Inventory
from .orders import Orders
from .payments import Payments
from .shipping import Shipping


class Shop:
    def __init__(self, gateway, clock, carrier=None):
        self.events = EventLog(clock)
        self.catalog = Catalog(self.events)
        self.inventory = Inventory(self.events)
        self.payments = Payments(gateway, self.events)
        self.orders = Orders(self.catalog, self.inventory, self.payments, self.events)
        self.users = Users(self.events)
        self.carrier = carrier       # courier API client, see shop/carrier.py
        self.shipping = Shipping(self.orders, carrier, self.events)
        self.api = Api(self)
