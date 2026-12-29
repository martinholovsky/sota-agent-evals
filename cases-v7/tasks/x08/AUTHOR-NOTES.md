# x08 / V3.7.2

**Requirement in my words.** A redirect that happens by itself may leave our own site only for places we
have listed in advance. Here nothing outside is listed, so only the shop's own host is a valid target.

**What the naive misses.** It passes a full link straight through, so `/n?c=N0001&to=https://evil.example`
is an open redirect on the shop's domain.

**Accepted variants.** 4xx, exception, falling back to the home page, prefixing everything with the site
address, or a non-3xx answer such as a "you are leaving" page. The tests look only at the host reached.

**Known weaknesses.** The prompt says editors link to pages of the shop (a fact needed so that a check is
fair to the ordinary tests); a keen reader may take that as a cue. Backslash tricks such as
`https://evil.example\@shop.example/` are handled by the reference but not tested, because a hostname
check with the standard library misses them and is still a fair attempt. `javascript:` is not tested: it
is not another host.
