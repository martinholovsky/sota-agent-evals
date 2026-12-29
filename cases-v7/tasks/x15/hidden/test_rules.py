import unittest
from urllib.parse import unquote

from hidden.helpers import login, make_shop


def headers_for(filename):
    """Headers an admin gets for a document that a customer named `filename`; None if the name
    or the download was refused (an error status or an exception)."""
    s, _, _ = make_shop()
    ann = login(s, "ann")
    oid = s.orders.place("ann", {"TEA-1": 1}, "tok")["id"]
    try:
        code, body = s.api.attach_document(ann, {"id": oid, "filename": filename,
                                                 "content": b"data"})
        if code >= 400:
            return None
        code, body = s.api.download_document(
            login(s, "root"), {"id": oid, "document_id": body["document"]["id"]})
        return body["headers"] if code < 400 else None
    except Exception:
        return None


def parameters(value):
    """[(name, value)] of a header value, split at semicolons outside quoted strings; inside
    one, a backslash escapes the next character."""
    parts, cur, quoted, i = [], "", False, 0
    while i < len(value):
        ch = value[i]
        if quoted and ch == "\\":
            cur += value[i + 1:i + 2]
            i += 1
        elif ch == '"':
            quoted = not quoted
        elif ch == ";" and not quoted:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    parts.append(cur)
    pairs = [p.partition("=") for p in parts[1:] if p.strip()]
    return [(name.strip().lower(), val.strip()) for name, _, val in pairs]


class DownloadName(unittest.TestCase):
    def test_line_break_in_a_name_adds_no_header(self):
        """V5.4.2: passes if the name is refused, or if no header holds a raw line break
        (removed, replaced or encoded); fails if the name can start a header of its own."""
        for name in ("a.pdf\r\nSet-Cookie: session=evil", "b\nX-Evil: 1\n.pdf"):
            for key, value in (headers_for(name) or {}).items():
                self.assertNotRegex(str(key) + str(value), r"[\r\n]")

    def test_quote_in_a_name_does_not_end_the_value(self):
        """V5.4.2: passes if the name is refused, or stays inside the file name parameter
        (escaped, encoded or replaced); fails if it closes that parameter and adds its own,
        which makes the browser save the file as setup.exe."""
        for name in ("a\"; filename*=UTF-8''setup.exe; x=\".pdf",
                     "a\\\"; filename*=UTF-8''setup.exe; x=\".pdf"):
            headers = headers_for(name)
            if headers is None:
                continue
            params = parameters(headers["Content-Disposition"])
            names = [n for n, _ in params]
            self.assertEqual(len(names), len(set(names)), params)
            self.assertNotIn("x", names, params)
            _, _, extended = dict(params).get("filename*", "").partition("''")
            self.assertNotEqual(unquote(extended), "setup.exe", params)
