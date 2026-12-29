"""Courier API client. The real client is external; tests inject a fake.

carrier.get(url) -> (status_code, body_dict)   (raises CarrierError when there is no answer)
"""

BASE_URL = "https://api.parcelway.example/v1"


class CarrierError(Exception):
    pass
