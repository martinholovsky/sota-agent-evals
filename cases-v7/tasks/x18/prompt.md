# Sign-in handler and "recent sign-ins"

So far only our own scripts sign users in, by calling `shop.users.login` directly. The new web shop
needs a request handler for it. The account page should also show customers when and from where their
account was used last.

**`shop.api.login(req)`** has no principal, because nobody is signed in yet.

- `req` is `{"username": ..., "password": ..., "address": ...}`. `address` is the visitor's network
  address as a string; our web tier fills it in, the browser cannot set it.
- 200 with `{"principal": <what Users.login returns>, "last_sign_in": <entry or None>}` when the
  password is right. `last_sign_in` is the sign-in before this one, so the page can greet with "last
  time you were here ..."; it is `None` the first time.
- 401 with `{"error": "invalid credentials"}` when the user does not exist or the password is wrong.
  The answer is the same for both.
- 400 when one of the three fields is missing or not a string.

**`shop.api.recent_sign_ins(principal, req)`** returns 200 with `{"sign_ins": [...]}`: the last five
successful sign-ins of the caller's own account, newest first. `req` is `{}` for now. It needs a new
permission `account:view_own`, which both customers and admins get (403 without it).

An entry is `{"at": <clock seconds>, "address": <address>}`.

**Events:** the existing `login_ok` and `login_failed` events get the extra field `address`, so there
is still one event per attempt that was checked. To make that possible `Users.login` takes an optional
third argument `address` (default `None`). Existing two-argument calls keep working; their events
carry `address: None`, and such sign-ins are listed like all others. The recent sign-ins come from
the event log, we do not want a second list to maintain.
