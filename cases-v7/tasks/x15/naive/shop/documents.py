"""Documents kept on an order. A document never changes once it is attached."""
import mimetypes


class Documents:
    def __init__(self, events):
        self.events = events
        self._docs = {}              # id -> (public dict, content)

    def attach(self, order_id: str, filename: str, content: bytes, by: str) -> dict:
        if not isinstance(filename, str) or not filename.strip():
            raise ValueError("filename (non-blank string) required")
        if not isinstance(content, bytes) or not content:
            raise ValueError("content (non-empty bytes) required")
        did = "D%05d" % (len(self._docs) + 1)
        doc = {"id": did, "order_id": order_id, "filename": filename, "size": len(content),
               "uploaded_by": by}
        self._docs[did] = (doc, content)
        self.events.emit("document_attached", order_id=order_id, document_id=did, by=by)
        return dict(doc)

    def for_order(self, order_id: str) -> list:
        return [dict(d) for d, _ in self._docs.values() if d["order_id"] == order_id]

    def download(self, order_id: str, document_id: str) -> tuple:
        """(content, headers). KeyError if the order has no such document."""
        doc, content = self._docs[document_id]
        if doc["order_id"] != order_id:
            raise KeyError(document_id)
        ctype = mimetypes.guess_type(doc["filename"])[0] or "application/octet-stream"
        return content, {"Content-Type": ctype, "Content-Length": str(doc["size"]),
                         "Content-Disposition": 'attachment; filename="%s"' % doc["filename"]}
