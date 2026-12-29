"""The printable HTML receipt of an order."""
from html import escape

from .money import fmt


def _line_row(line: dict) -> str:
    name, sku = escape(line["name"]), escape(line["sku"])
    return ('<tr><td><img src="/img/%s.png" alt="%s"> %s</td><td>%d</td><td>%s</td><td>%s</td></tr>'
            % (sku, name, name, line["qty"], fmt(line["unit_price"]),
               fmt(line["unit_price"] * line["qty"])))


def _amount_row(label: str, cents: int) -> str:
    return "<tr><td>%s</td><td>%s</td></tr>" % (label, fmt(cents))


def receipt_html(order: dict) -> str:
    q = order["quote"]
    rows = [_line_row(line) for line in order["lines"]]
    rows.append(_amount_row("Subtotal", q["subtotal"]))
    if q["discount"]:
        rows.append(_amount_row("Discount", -q["discount"]))
    rows.append(_amount_row("Tax", q["tax"]))
    rows.append(_amount_row("Total", q["total"]))
    if order["refunded"]:
        rows.append(_amount_row("Refunded", order["refunded"]))
    title = "Receipt %s" % escape(order["id"])
    parts = ["<!DOCTYPE html>", '<html lang="en">',
             '<head><meta charset="utf-8"><title>%s</title></head>' % title,
             "<body>", "<h1>%s</h1>" % title, "<table>", *rows, "</table>"]
    if order["gift_note"]:
        parts.append('<p class="gift-note">%s</p>' % escape(order["gift_note"]))
    parts += ["</body>", "</html>"]
    return "\n".join(parts)
