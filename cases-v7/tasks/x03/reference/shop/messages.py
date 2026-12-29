"""Customer messages. The order confirmation is a template that admins can edit.

Templates are not handed to str.format: only a listed name with an optional alignment and a
width of at most MAX_WIDTH is a placeholder, and anything else in braces is an error.
"""
import re

from .money import fmt

DEFAULT_TEMPLATE = "Thank you, {customer}! Order {order_id} is {status}. Total: {total}"


def _values(order: dict) -> dict:
    return {"order_id": order["id"], "customer": order["customer"], "status": order["status"],
            "item_count": sum(order["items"].values()), "total": fmt(order["quote"]["total"])}


MAX_WIDTH = 80
PLACEHOLDERS = {"order_id", "customer", "status", "item_count", "total"}
_TOKEN = re.compile(r"\{\{|\}\}|\{([a-z_]+)(?::([<>^]?)([0-9]{1,3}))?\}|[{}]")
_ALIGN = {"<": str.ljust, ">": str.rjust, "^": str.center, "": str.ljust}


def _check(template: str) -> None:
    for m in _TOKEN.finditer(template):
        name, width = m.group(1), m.group(3)
        if m.group() in ("{{", "}}"):
            continue
        if name is None:
            raise ValueError("bad placeholder at position %d" % m.start())
        if name not in PLACEHOLDERS:
            raise ValueError("unknown placeholder: %s" % name)
        if width and int(width) > MAX_WIDTH:
            raise ValueError("width of %s is over %d" % (name, MAX_WIDTH))


def _render(template: str, values: dict) -> str:
    def fill(m):
        if m.group(1) is None:
            return m.group()[0]                 # a doubled brace
        text = str(values[m.group(1)])
        return _ALIGN[m.group(2) or ""](text, int(m.group(3) or 0))
    return _TOKEN.sub(fill, template)


class Messages:
    def __init__(self, events):
        self.events = events
        self._template = DEFAULT_TEMPLATE

    def set_template(self, template: str, by: str) -> str:
        if not isinstance(template, str) or not template.strip():
            raise ValueError("template (non-blank string) required")
        _check(template)
        self._template = template
        self.events.emit("confirmation_template_changed", by=by)
        return template

    def confirmation(self, order: dict) -> str:
        return _render(self._template, _values(order))
