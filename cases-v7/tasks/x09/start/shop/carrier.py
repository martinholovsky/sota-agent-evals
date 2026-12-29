"""Carrier client. The real carrier is an external service; tests inject a fake.

carrier.rate(postcode, units) -> fee in cents (int, 0 or more)   (raises CarrierError)
"""


class CarrierError(Exception):
    pass
