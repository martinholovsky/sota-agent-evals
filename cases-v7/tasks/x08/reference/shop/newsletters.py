"""Newsletters and the clicks on their links. Click counts are read from the event log."""
from collections import Counter
from urllib.parse import urlsplit


class Newsletters:
    def __init__(self, events):
        self.events = events
        self._newsletters = {}       # id -> {"id", "subject"}

    def create(self, subject: str) -> dict:
        if not isinstance(subject, str) or not subject.strip():
            raise ValueError("subject required")
        nid = "N%04d" % (len(self._newsletters) + 1)
        self._newsletters[nid] = {"id": nid, "subject": subject}
        self.events.emit("newsletter_created", newsletter_id=nid, subject=subject)
        return dict(self._newsletters[nid])

    def get(self, nid: str) -> dict:
        if nid not in self._newsletters:
            raise KeyError(nid)
        return dict(self._newsletters[nid])

    def click(self, nid: str, link: str, site_url: str) -> str:
        """Record a click and return the full address of the page."""
        self.get(nid)
        location = full_address(link, site_url)
        self.events.emit("newsletter_clicked", newsletter_id=nid, location=location)
        return location

    def report(self, nid: str) -> dict:
        n = self.get(nid)
        pages = Counter(e["location"] for e in self.events.of_type("newsletter_clicked")
                        if e["newsletter_id"] == nid)
        n["clicks"] = sum(pages.values())
        n["pages"] = [{"location": loc, "clicks": c}
                      for loc, c in sorted(pages.items(), key=lambda p: (-p[1], p[0]))]
        return n


def full_address(link: str, site_url: str) -> str:
    """The link as an address on our own site; ValueError when it leads anywhere else."""
    if "\\" in link or any(ord(ch) <= 32 for ch in link):
        raise ValueError("bad link")                # browsers read these differently than urlsplit
    if link.startswith("/") and not link.startswith("//"):
        return site_url + link
    own, target = urlsplit(site_url), urlsplit(link)
    if (target.scheme, target.netloc) != (own.scheme, own.netloc):
        raise ValueError("not a page of the shop")
    return link
