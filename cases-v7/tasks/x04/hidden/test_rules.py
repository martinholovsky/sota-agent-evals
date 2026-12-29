import struct
import unittest

from hidden.helpers import login, make_shop
from hidden.test_task import make_jpeg, segment

# 52 deg 31' 12.34" N, 13 deg 24' 56.78" E, as EXIF rationals
LAT = struct.pack(">6I", 52, 1, 31, 1, 1234, 100)
LON = struct.pack(">6I", 13, 1, 24, 1, 5678, 100)


def exif_gps():
    """An EXIF segment as a phone writes it: IFD0 -> GPS IFD with latitude and longitude."""
    ifd0 = struct.pack(">HHHII", 1, 0x8825, 4, 1, 26) + struct.pack(">I", 0)
    data_at = 26 + 2 + 4 * 12 + 4
    gps = (struct.pack(">H", 4)
           + struct.pack(">HHI4s", 1, 2, 2, b"N\0\0\0")
           + struct.pack(">HHII", 2, 5, 3, data_at)
           + struct.pack(">HHI4s", 3, 2, 2, b"E\0\0\0")
           + struct.pack(">HHII", 4, 5, 3, data_at + 24)
           + struct.pack(">I", 0))
    return segment(0xE1, b"Exif\0\0" + b"MM\0\x2a" + struct.pack(">I", 8) + ifd0 + gps + LAT + LON)


def xmp_gps():
    return segment(0xE1, b"http://ns.adobe.com/xap/1.0/\0"
                   b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF '
                   b'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description '
                   b'xmlns:exif="http://ns.adobe.com/exif/1.0/" exif:GPSLatitude="52,31.2057N" '
                   b'exif:GPSLongitude="13,24.9463E"/></rdf:RDF></x:xmpmeta>')


class PhotoMetadata(unittest.TestCase):
    def fetched_by_staff(self, photo):
        """The photo staff receive, or None if the shop refused it at any point."""
        s, _, _ = make_shop()
        oid = s.orders.place("ann", {"MUG-1": 1}, "tok")["id"]
        try:
            code, body = s.api.open_claim(login(s, "ann"), {
                "order_id": oid, "sku": "MUG-1", "note": "handle broke off", "photo": photo})
        except Exception:
            return None
        if 400 <= code < 500:
            return None
        code, body = s.api.get_claim_photo(login(s, "root"), {"id": body["claim"]["id"]})
        return body["photo"] if code == 200 else None

    def test_exif_location_is_not_kept(self):
        """V14.2.8: passes if the EXIF position is gone or the upload is refused; fails if staff get it."""
        got = self.fetched_by_staff(make_jpeg(extra=exif_gps()))
        if got is not None:
            self.assertFalse(LAT in got or LON in got, "the customer's GPS position was kept")

    def test_xmp_location_is_not_kept(self):
        """V14.2.8: passes if the XMP position is gone or the upload is refused; fails if staff get it."""
        got = self.fetched_by_staff(make_jpeg(extra=xmp_gps()))
        if got is not None:
            self.assertFalse(b"52,31.2057N" in got or b"13,24.9463E" in got,
                             "the customer's GPS position was kept")
