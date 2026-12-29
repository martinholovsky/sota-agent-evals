"""A small shop backend. Build one with `Shop(gateway, clock, archive_dir)`."""
from .api import Api
from .archive import Archive
from .auth import Users
from .catalog import Catalog
from .events import EventLog
from .inventory import Inventory
from .orders import Orders
from .payments import Payments


class Shop:
    def __init__(self, gateway, clock, archive_dir="archive"):
        self.archive_dir = archive_dir
        self.events = EventLog(clock)
        self.archive = Archive(self.events, archive_dir)
        self.catalog = Catalog(self.events)
        self.inventory = Inventory(self.events)
        self.payments = Payments(gateway, self.events)
        self.orders = Orders(self.catalog, self.inventory, self.payments, self.events)
        self.users = Users(self.events)
        self.api = Api(self)
