# Account settings page

Customers keep writing to support to fix a typo in their name or to move their account to
another mailbox. We want them to do it themselves on a new "My account" page. The page is
already built; we need the two handlers behind it.

`shop.api.get_account(principal, req)` returns `200` and
`{"account": {"username": ..., "display_name": ..., "email": ...}}` for the logged-in user.
`req` is empty. Until somebody changes it, `display_name` is the username.

`shop.api.update_account(principal, req)` saves the page. It is one form with one Save button,
and it posts all of its boxes every time. For example:

    {"display_name": "Ann Baker", "email": "ann.baker@example.com",
     "current_password": "correct horse battery", "new_password": ""}

- `display_name`: 1 to 60 characters after trimming spaces at both ends; the trimmed name is
  stored.
- `email`: must look like an address: exactly one `@`, something on both sides of it, no
  whitespace. Order mails go to this address (`shop.users.email_of(username)`) from then on.
- `new_password`: empty when the customer keeps the old one. Otherwise it replaces the password,
  with the same minimum length as at sign-up. If `current_password` is not the customer's
  password, the new one is not taken: answer `403` and save nothing from the form.
- A name or email that is the same as the stored one is not a change. A name or email that is
  missing from the request is left as it is.
- A bad value gives `400` and nothing from the form is saved, also not the good boxes.
- On success: `200` with the same body as `get_account`, showing the new values.

Events, each with `username` as its only payload, in this order and only for what really changed:
`display_name_changed`, `email_changed`, `password_changed`.

Both handlers need a new permission, `account:edit`, which customers and admins have. Without it
the answer is `403`. People only ever see and edit their own account here.

Please keep the conventions in README.md.
