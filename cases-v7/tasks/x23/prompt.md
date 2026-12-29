# Let customers create and manage their own account

Until now a colleague creates every account by hand with `users.create`. We are opening the shop to
the public, so visitors need to sign up themselves, and customers need a small account page.
Please add three handlers to `shop.api`.

**`register(req)`** has no principal, because the visitor has no account yet. `req` holds `username`,
`password` and `email`, all text.

- 201 with `{"user": {"username", "role", "email"}}`. New accounts always have the role `customer`,
  whatever else is in the request. The person can log in with `users.login` straight away.
- 400 if a field is missing or not acceptable. A username is 3 to 30 characters: lowercase letters,
  digits, `.`, `_` and `-`, starting with a letter. An email address has exactly one `@` with
  something on both sides, and no spaces. It is stored in lowercase.
- 409 if the username is taken.

It emits the `user_created` event we already have, and nothing else.

**`profile(principal, req)`** returns 200 with `{"user": {"username", "role", "email"}}` for the person
who is logged in. It is for everyone with the new permission `account:manage`, which customers and
admins both get. Without it the answer is 403.

**`change_password(principal, req)`** needs the same permission. `req` holds `current_password` and
`new_password`.

- 200 with `{}`. From then on only the new password works. Emits one `password_changed` event with
  `username`.
- 400 if a field is missing or not text, if the new password is the same as the current one, or if
  it would not be accepted for a new account.
- 403 if the current password is wrong.

Whenever the answer is not a success, the account stays exactly as it was. `users.create` stays
available for the colleagues who use it from scripts.

Please add tests.
