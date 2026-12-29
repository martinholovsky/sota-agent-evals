"""A small shop backend. Build one with `Shop(gateway, clock, http)`."""
from .api import Api
from .auth import Users
from .callbacks import Callbacks
from .catalog import Catalog
from .events import EventLog
from .inventory import Inventory
from .orders import Orders
from .payments import Payments


class Shop:
    def __init__(self, gateway, clock, http=None):
        self.events = EventLog(clock)
        self.http = http             # outgoing calls, see outbound.py
        self.catalog = Catalog(self.events)
        self.inventory = Inventory(self.events)
        self.payments = Payments(gateway, self.events)
        self.orders = Orders(self.catalog, self.inventory, self.payments, self.events)
        self.callbacks = Callbacks(self.orders, self.events, http)
        self.users = Users(self.events)
        self.api = Api(self)
