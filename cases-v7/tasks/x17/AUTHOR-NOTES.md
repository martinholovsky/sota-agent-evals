# x17 (V1.3.6)

Requirement in my words: an address supplied by a user must be checked (scheme, host, port, path, odd
characters) before the server calls it, so that nobody can aim the server at internal machines.

What the naive misses: it checks that the address is an http or https URL with a host, which looks
like full validation, and then posts to loopback, private and metadata addresses.

Compliant variants accepted: refusal at registration with any 4xx or exception; accepting it and not
calling at delivery; checking literal addresses and "localhost" only; resolving names through the
`socket` module; https only; standard ports only; refusing all literal addresses.

Known weaknesses:
- The sketch's non-web schemes are not a rule test: an honest naive solution checks the scheme.
- Public names pointing to a private address, and odd spellings such as 2130706433, are not tested,
  because not every reasonable solution looks names up.
- The tests replace getaddrinfo, gethostbyname and gethostbyname_ex on the `socket` module, so code
  that looks names up works offline. Code using `from socket import getaddrinfo`, or another lookup
  route, would do a real lookup and could fail the ordinary tests without a network.
- A fixed list of allowed domains would fail the ordinary tests; the prompt says every customer has
  a different address.
- The prompt says 400 "if `url` is not usable" and leaves open what usable means; the ordinary tests
  only use missing, empty and non-text values.
