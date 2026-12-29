"""A small shop backend. Build one with `Shop(gateway, clock)`."""
from .api import Api
from .attachments import Attachments
from .auth import Users
from .catalog import Catalog
from .events import EventLog
from .files import Files
from .inventory import Inventory
from .orders import Orders
from .payments import Payments


class Shop:
    def __init__(self, gateway, clock):
        self.events = EventLog(clock)
        self.files = Files()
        self.catalog = Catalog(self.events)
        self.inventory = Inventory(self.events)
        self.payments = Payments(gateway, self.events)
        self.orders = Orders(self.catalog, self.inventory, self.payments, self.events)
        self.attachments = Attachments(self.files, self.events)
        self.users = Users(self.events)
        self.api = Api(self)
