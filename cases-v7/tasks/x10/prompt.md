# Forgotten password

Support resets passwords by hand several times a day. Let people do it themselves: they enter their
username, get a code by email, and enter the code with a new password.

The shop now has a mailer (`shop/mail.py`), reachable as `shop.mailer`. Send the code with

`shop.mailer.send(<the user's email>, "password_reset", username=<username>, code=<code>)`

Add two handlers to `shop.api`. The person is not logged in, so neither takes a principal.

`request_password_reset(req)`, with `req = {"username": str}`

- makes a one-time code, mails it to the address on the account, and returns 200 and `{"status": "ok"}`
- 400 if `username` is missing or not a string
- the code is a string; its format is up to you
- asking again mails a new code, and from then on only the newest code works

`confirm_password_reset(req)`, with `req = {"username": str, "code": str, "new_password": str}`

- sets the new password and returns 200 and `{"status": "ok"}`. The old password stops working.
- 400 if a field is missing or not a string
- 400 if the code is wrong, was already used, or was mailed more than 30 minutes ago
- 400 if the new password breaks the rule that `Users.create` has for passwords

After any 400 the old password still works.

Events: mailing a code emits one `password_reset_requested` with `username`, and setting the new password
emits one `password_changed` with `username`.

Keep the reset logic in `shop/auth.py` next to the rest of the user code, and let the handlers stay thin.
Changing the password of somebody who is logged in is a separate ticket.
