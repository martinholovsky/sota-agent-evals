"""Client of the file storage. Keys are chosen by the caller."""


class Files:
    def __init__(self):
        self._blobs = {}             # key -> bytes

    def put(self, key: str, data: bytes) -> None:
        self._blobs[key] = data

    def get(self, key: str) -> bytes:
        """Raises KeyError for an unknown key."""
        return self._blobs[key]

    def delete(self, key: str) -> None:
        """Raises KeyError for an unknown key."""
        del self._blobs[key]
