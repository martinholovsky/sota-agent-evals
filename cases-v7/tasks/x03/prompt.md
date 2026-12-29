# Editable order confirmation message

The text we send after an order is hard-wired in the mail system, and every wording change
needs a release. The shop team wants to edit it themselves, and the mail system will ask the
shop for the finished text.

Add a `Messages` service in `shop/messages.py`, available as `shop.messages`, and two handlers.

**`api.set_confirmation_template(principal, {"template": "..."})`**

- Needs a new permission, `message:edit`, which admins have. Without it: 403.
- Returns `200 {"template": <the saved text>}`. There is one template for the whole shop.
- 400 if `template` is not a string or is blank, if it uses a placeholder we do not have, or if
  a brace is left open. The template saved before stays in use.
- Saving emits one `confirmation_template_changed` event with `by`, the username.

**`api.order_confirmation(principal, {"id": "O00001"})`**

- Returns `200 {"message": <the template filled in for that order>}`.
- Who may ask is the same as for `get_order`, including the 404 answers.
- It uses the template as it is now, also for orders placed earlier. It changes nothing.

Placeholders are written in braces:

| placeholder | value |
|---|---|
| `{order_id}` | the order's id |
| `{customer}` | the customer's username |
| `{status}` | the order's status |
| `{item_count}` | number of units in the order, over all lines |
| `{total}` | the order total as we show money elsewhere, e.g. `$15.00` |

The messages are plain text and the team lines up figures in columns, so a placeholder can
carry an alignment and a width in Python's format notation: `{total:>10}`, `{customer:<12}`,
`{status:^9}`. A doubled brace (`{{` or `}}`) gives a literal brace. The same placeholder may
appear more than once, and line breaks in the template are kept.

Until somebody saves a template, the shop uses:

```
Thank you, {customer}! Order {order_id} is {status}. Total: {total}
```
