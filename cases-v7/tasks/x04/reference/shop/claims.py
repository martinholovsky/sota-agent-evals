"""Damaged-item claims: a customer reports a broken item from an order, with a JPEG photo."""
import re

NEXT_MARKER = re.compile(rb"\xff[^\x00\xd0-\xd7\xff]")


class ClaimError(Exception):
    pass


class DuplicateClaim(ClaimError):
    pass


def without_metadata(jpeg: bytes) -> bytes:
    """The same picture without EXIF, XMP, IPTC, comments or anything after the end of the image.

    Keeps only what a decoder needs: JFIF (APP0), ICC colour profiles (APP2), Adobe colour
    transform (APP14) and the non-APP segments. Raises ValueError if it is not a whole JPEG.
    """
    if not jpeg.startswith(b"\xff\xd8"):
        raise ValueError("photo must be a JPEG")
    out, i = bytearray(b"\xff\xd8"), 2
    while True:
        while jpeg[i:i + 2] == b"\xff\xff":           # fill bytes
            i += 1
        if len(jpeg) < i + 2 or jpeg[i] != 0xFF:
            raise ValueError("damaged JPEG")
        marker = jpeg[i + 1]
        if marker == 0xD9:                            # end of image
            return bytes(out + b"\xff\xd9")
        size = int.from_bytes(jpeg[i + 2:i + 4], "big")
        end = i + 2 + size
        if size < 2 or end > len(jpeg):
            raise ValueError("damaged JPEG")
        payload = jpeg[i + 4:end]
        app = 0xE0 <= marker <= 0xEF
        if ((not app and marker != 0xFE) or (marker == 0xE0 and payload.startswith(b"JFIF\0"))
                or (marker == 0xE2 and payload.startswith(b"ICC_PROFILE\0"))
                or (marker == 0xEE and payload.startswith(b"Adobe"))):
            out += jpeg[i:end]
        i = end
        if marker == 0xDA:                            # picture data runs to the next real marker
            m = NEXT_MARKER.search(jpeg, i)
            if m is None:
                raise ValueError("damaged JPEG")
            out += jpeg[i:m.start()]
            i = m.start()


class Claims:
    def __init__(self, orders, events):
        self.orders = orders
        self.events = events
        self._claims = {}
        self._photos = {}
        self._seq = 0

    def open(self, customer: str, order_id: str, sku: str, note: str, photo: bytes) -> dict:
        order = self.orders.get(order_id)
        if order["customer"] != customer:
            raise KeyError(order_id)
        if sku not in order["items"]:
            raise ClaimError("item is not in this order")
        try:
            photo = without_metadata(photo)
        except ValueError as e:
            raise ClaimError(str(e)) from e
        if any(c["order_id"] == order_id and c["sku"] == sku for c in self._claims.values()):
            raise DuplicateClaim("there already is a claim for this item")
        self._seq += 1
        cid = "C%05d" % self._seq
        self._claims[cid] = {"id": cid, "order_id": order_id, "sku": sku, "customer": customer,
                             "note": note, "status": "open"}
        self._photos[cid] = photo
        self.events.emit("claim_opened", claim_id=cid, order_id=order_id, sku=sku)
        return dict(self._claims[cid])

    def get(self, cid: str) -> dict:
        if cid not in self._claims:
            raise KeyError(cid)
        return dict(self._claims[cid])

    def photo(self, cid: str) -> bytes:
        return self._photos[cid]
