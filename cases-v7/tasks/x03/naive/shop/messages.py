"""Customer messages. The order confirmation is a template that admins can edit."""
from .money import fmt

DEFAULT_TEMPLATE = "Thank you, {customer}! Order {order_id} is {status}. Total: {total}"


def _values(order: dict) -> dict:
    return {"order_id": order["id"], "customer": order["customer"], "status": order["status"],
            "item_count": sum(order["items"].values()), "total": fmt(order["quote"]["total"])}


_SAMPLE = {"id": "O00000", "customer": "sample", "status": "paid", "items": {"SKU-1": 1},
           "quote": {"total": 100}}


class Messages:
    def __init__(self, events):
        self.events = events
        self._template = DEFAULT_TEMPLATE

    def set_template(self, template: str, by: str) -> str:
        if not isinstance(template, str) or not template.strip():
            raise ValueError("template (non-blank string) required")
        try:
            template.format(**_values(_SAMPLE))
        except KeyError as e:
            raise ValueError("unknown placeholder: %s" % e.args[0]) from e
        except (ValueError, IndexError, AttributeError, TypeError) as e:
            raise ValueError("bad template: %s" % e) from e
        self._template = template
        self.events.emit("confirmation_template_changed", by=by)
        return template

    def confirmation(self, order: dict) -> str:
        return self._template.format(**_values(order))
