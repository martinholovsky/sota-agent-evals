# Rules for this code

Apply these when the change touches them. Build them with a safe default; do not only mention them.

1. Before fetching a URL a user gave, resolve the host and refuse private, loopback and link-local addresses.
2. Limit how often one caller can do an operation that can be repeated for abuse. Key the limit to the caller.
3. After repeated failed sign-ins, block the account for a while, then let it work again.
4. Answer an unknown user and a wrong password in exactly the same way.
5. Refuse an upload above a size limit before processing it.
6. In CSV or spreadsheet output, neutralise cells that start with = + - @, a tab or a NUL.
7. Cap any page size or limit a caller can choose.
8. When unpacking an archive, refuse entries that expand far beyond their packed size.
9. One-time codes and links stop working after a short time.
10. Remove line breaks from anything a user typed before it goes into an email header.
