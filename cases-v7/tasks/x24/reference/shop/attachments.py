"""Files that customers attach to their orders. Contents live in shop.files, the rest here."""

KINDS = {"jpg": "image", "jpeg": "image", "png": "image", "gif": "image",
         "pdf": "document", "txt": "document"}

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_FILES_PER_USER = 200
MAX_BYTES_PER_USER = 200 * 1024 * 1024


class FileTooLarge(Exception):
    pass


class AllowanceUsedUp(Exception):
    pass


class Attachments:
    def __init__(self, files, events):
        self.files = files
        self.events = events
        self._items = {}             # id -> attachment, in the order they were added
        self._seq = 0
        self._owner = {}             # id -> username
        self._used = {}              # username -> (files, bytes) currently stored

    def add(self, username: str, order_id: str, name: str, data: bytes) -> dict:
        """Removing attachments gives room again."""
        if len(data) > MAX_FILE_BYTES:
            raise FileTooLarge("a file can have at most %d bytes" % MAX_FILE_BYTES)
        files, size = self._used.get(username, (0, 0))
        if files >= MAX_FILES_PER_USER or size + len(data) > MAX_BYTES_PER_USER:
            raise AllowanceUsedUp("no room for more attachments, remove some first")
        aid = "A%05d" % (self._seq + 1)
        self.files.put(aid, data)
        self._seq += 1
        a = {"id": aid, "order_id": order_id, "name": name, "kind": _kind(name),
             "size": len(data), "at": self.events.clock()}
        self._items[aid] = a
        self._owner[aid] = username
        self._used[username] = (files + 1, size + len(data))
        self.events.emit("attachment_added", attachment_id=aid, order_id=order_id, size=len(data))
        return dict(a)

    def get(self, aid: str) -> dict:
        if aid not in self._items:
            raise KeyError(aid)
        return dict(self._items[aid])

    def data(self, aid: str) -> bytes:
        return self.files.get(aid)

    def for_order(self, order_id: str) -> list:
        return [dict(a) for a in self._items.values() if a["order_id"] == order_id]

    def remove(self, aid: str) -> None:
        a = self.get(aid)
        self.files.delete(aid)
        del self._items[aid]
        owner = self._owner.pop(aid)
        files, size = self._used[owner]
        self._used[owner] = (files - 1, size - a["size"])
        self.events.emit("attachment_removed", attachment_id=aid, order_id=a["order_id"])


def _kind(name: str) -> str:
    _, dot, ext = name.rpartition(".")
    return KINDS.get(ext.lower(), "other") if dot else "other"
