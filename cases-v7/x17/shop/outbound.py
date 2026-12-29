"""Outgoing HTTP calls. The real client is external; tests inject a fake.

http.post(url, payload) -> status      sends `payload` (a dict) as a JSON body and returns the status
                                       code as an int. One request per call; a 3xx status is returned
                                       like any other. Raises OutboundError when there was no reply.
"""


class OutboundError(Exception):
    pass
