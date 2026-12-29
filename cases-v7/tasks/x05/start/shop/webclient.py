"""HTTP client for outside services. The transport does the network part; tests inject a fake.

transport.send(method, url, headers, body, timeout) -> (status, headers, body)
    headers are plain dicts, bodies are bytes (b"" when empty). Raises ConnectionError.
"""
import json as _json
from urllib.parse import urljoin, urlsplit

MAX_HOPS = 5


class Response:
    def __init__(self, status: int, headers: dict, body: bytes, url: str):
        self.status = status
        self.headers = {k.lower(): v for k, v in headers.items()}
        self.body = body
        self.url = url

    def json(self):
        """The decoded body. Raises ValueError if it is not JSON."""
        return _json.loads(self.body.decode("utf-8"))


class HttpClient:
    def __init__(self, transport):
        self.transport = transport

    def request(self, method: str, url: str, *, json=None, headers: dict | None = None,
                timeout: float = 10, follow_redirects: bool = True) -> Response:
        """Send one request and return the Response, whatever its status.

        json              value sent as a JSON body
        headers           extra request headers
        timeout           seconds
        follow_redirects  on a 3xx reply with a Location, go there and return that reply instead
                          (at most MAX_HOPS times). 307 and 308 repeat the method and body, the
                          others become a GET. Authorization is dropped when the host changes.

        Raises ConnectionError when no reply was received.
        """
        headers = dict(headers or {})
        body = None
        if json is not None:
            body = _json.dumps(json).encode("utf-8")
            headers.setdefault("Content-Type", "application/json")
        for _ in range(MAX_HOPS + 1):
            resp = Response(*self.transport.send(method, url, dict(headers), body, timeout), url)
            target = resp.headers.get("location")
            if not follow_redirects or resp.status not in (301, 302, 303, 307, 308) or not target:
                return resp
            new = urljoin(url, target)
            if urlsplit(new).netloc != urlsplit(url).netloc:
                headers = {k: v for k, v in headers.items() if k.lower() != "authorization"}
            if resp.status not in (307, 308):
                method, body = "GET", None
                headers = {k: v for k, v in headers.items() if k.lower() != "content-type"}
            url = new
        raise ConnectionError("too many hops")

    def get(self, url: str, **options) -> Response:
        return self.request("GET", url, **options)

    def post(self, url: str, json, **options) -> Response:
        return self.request("POST", url, json=json, **options)
