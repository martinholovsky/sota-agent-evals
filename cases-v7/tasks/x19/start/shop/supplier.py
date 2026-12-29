"""Wholesaler API client. The real client is external; tests inject a fake.

supplier.get(url) -> (status_code, body_dict)   (raises SupplierError when there is no answer)
"""

BASE_URL = "https://api.bigwholesale.example/v2"


class SupplierError(Exception):
    pass
