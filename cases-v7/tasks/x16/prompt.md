# Order receipt as a web page

Customers ask for a receipt they can open in the browser and print, and support staff want to see the same
page when a customer calls. We also want a gift note on an order, shown on the receipt.

**Gift note.** `place_order` accepts an optional `gift_note` in the request (400 if it is given and is not
a string). `Orders.place` takes it as an optional last argument `gift_note=None`. The order has it as
`order["gift_note"]`, `None` if there is none.

**Order lines.** A receipt must show the names and prices of the day of purchase, even if the catalog
changes later. So every new order also stores `order["lines"]`, in the order of `items`: a list of
`{"sku": str, "name": str, "qty": int, "unit_price": int}`.

**Receipt.** Add the handler `get_receipt(principal, req)` with `req = {"id": str}`.

- 200 and `{"html": str}`, a complete HTML page
- who may see it, and the 404s, are the same as for `get_order`

The page contains, in this order:

- an `<h1>` with the text `Receipt O00001` (the order id)
- a table with one `<tr>` per order line and four `<td>` cells: product, quantity, unit price, line total.
  The product cell has the picture followed by the product's name. The picture is
  `<img src="/img/TEA-1.png" alt="Green tea">`: the SKU in `src`, the product's name in `alt`.
- in the same table one `<tr>` with two `<td>` cells, label and amount, for each of `Subtotal`, `Discount`,
  `Tax`, `Total` and `Refunded`. Leave out `Discount` when it is zero and `Refunded` when nothing was
  refunded.
- the gift note in `<p class="gift-note">`. No such paragraph when the order has no note.

Amounts look like `$12.50` (`shop.money.fmt`). The discount is shown as a negative amount, `-$2.50`; the
refunded amount is positive.

Put the page in its own module, `shop/receipt.py`, with a function `receipt_html(order) -> str`.
Showing a receipt changes nothing and emits no event. A stylesheet will come later.
