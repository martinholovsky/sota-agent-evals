# "My details" page

The new account area has a "My details" page. Customers should see their details there and
correct them without writing to support. Support staff (admins) need the same page for any user,
because some customers still phone in.

The details are:

| field | value | before it was ever set |
|---|---|---|
| `email` | text with an `@` | (always set at sign-up) |
| `display_name` | non-empty text | `None` |
| `phone` | text of digits and spaces, may start with `+` | `None` |
| `language` | `"en"`, `"de"` or `"fr"` | `"en"` |
| `newsletter` | `True` or `False` | `False` |

## Seeing the details

`Api.get_profile(principal, req)` with `req = {"username"}`; without `username` it is the caller's
own profile. 200 with `{"profile": {...}}` holding the five fields above plus `username`, `since`
(sign-up time) and `store_credit` (cents), which the user store already keeps.

## Saving changes

`Api.update_profile(principal, req)` with `req = {"username", "changes"}`; again `username` is
optional and means the caller when left out.

- `changes` is an object with whichever details changed, for example
  `{"phone": "+49 30 1234", "newsletter": True}`. Details that are not sent stay as they are.
- 200 with `{"profile": {...}}`, the same shape as `get_profile`, showing the saved values.
- 400 if `changes` is missing, empty or not an object, or if one of the details above has a bad
  value. In that case none of the changes are saved.
- One `profile_updated` event per save, with `username` (whose profile it is) and `fields`, the
  sorted list of the field names that were sent. Do not put the values into the event.
- `Users.email_of` returns the new address after a change of email.

## Who may do what

New permissions: `profile:own` (customers and admins) covers both calls on the caller's own
profile, and `profile:any` (admins) covers them on everybody else's. A customer who asks for
another user's profile gets 404, the same as for a username that does not exist.
