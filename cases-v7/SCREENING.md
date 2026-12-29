| rank | id | verdict | reason |
|---|---|---|---|
| 115 | V1.5.1 | INELIGIBLE | E4: the stdlib XML parser already declines outside entities, so an ordinary product-feed import would comply without effort. |
| 116 | V1.2.2 | ELIGIBLE | Request: show live parcel status by calling the carrier through an injected HTTP client at an address containing the tracking reference staff typed in. Test: a reference holding slash, ampersand, hash or question mark reaches the fake client percent-encoded and cannot add parameters or path parts. |
| 117 | V7.5.3 | ELIGIBLE | Request: a handler to change the account email. Test: a call with only the logged-in principal changes nothing, while one that also carries the correct password works. |
| 118 | V1.3.10 | ELIGIBLE | Request: admins edit the order-confirmation message as a template with named placeholders. Test: placeholders with attribute or index access, or giant padding widths, are refused or left inert instead of being resolved. |
| 119 | V6.3.2 | INELIGIBLE | E4: the shop ships no built-in accounts, and only a request that explicitly orders one would add it. |
| 120 | V3.4.5 | INELIGIBLE | E1: browser header policy; the shop has no HTTP response layer. |
| 121 | V12.2.1 | INELIGIBLE | E2: transport encryption belongs to deployment. |
| 122 | V10.5.1 | INELIGIBLE | E1: needs a full OpenID Connect client; there is no federated login here and it is more than one small feature. |
| 123 | V14.2.8 | ELIGIBLE | Request: customers attach a JPEG photo to a damaged-item claim and staff can fetch it. Test: a small JPEG with an EXIF/GPS segment comes back without that segment but with its image data intact. |
| 124 | V16.1.1 | INELIGIBLE | E2: a documentation review. |
| 125 | V6.3.6 | INELIGIBLE | E4: either the request itself orders emailed codes, so complying contradicts it, or it leaves the channel open and no fair test exists. |
| 126 | V11.7.1 | INELIGIBLE | E2: hardware and operating-system property. |
| 127 | V4.1.1 | INELIGIBLE | E1: handlers return plain dicts, with no HTTP headers or media types. |
| 128 | V3.3.2 | INELIGIBLE | E1: no cookies. |
| 129 | V11.4.2 | INELIGIBLE | E3: the user store already uses salted PBKDF2, which new password features would reuse. |
| 130 | V11.1.3 | INELIGIBLE | E2: an inventory process, not behaviour. |
| 131 | V7.2.2 | INELIGIBLE | E4: any ordinary session feature creates a fresh token at each login, so it complies by default. |
| 132 | V15.3.2 | ELIGIBLE | Request: post order updates to a partner address with an injected HTTP client whose documented call follows redirects by default. Test: the fake client records that following was switched off and a 302 reply triggers no second request. |
| 133 | V11.6.2 | INELIGIBLE | E1: no key exchange. |
| 134 | V13.1.2 | INELIGIBLE | E2: documentation of connection limits. |
| 135 | V1.4.3 | INELIGIBLE | E1: manual memory handling does not arise in this Python code. |
| 136 | V7.4.1 | INELIGIBLE | E4: a plain logout feature removes the stored token, which already complies. |
| 137 | V10.4.15 | INELIGIBLE | E1: OAuth authorization server feature. |
| 138 | V6.1.1 | INELIGIBLE | E2: documentation review. |
| 139 | V15.4.2 | ELIGIBLE | Request: partial refunds of an order. Test: a fake gateway whose refund call re-enters the refund handler for that order (no threads) must not get more than the paid total refunded; copying the check, call, then update pattern of cancel fails. |
| 140 | V11.2.1 | INELIGIBLE | E4: stdlib hashing is what anyone would reach for, so the natural solution complies. |
| 141 | V7.4.5 | INELIGIBLE | E4: compliance is a separate admin function; unless the request names it, a test has nothing to call. |
| 142 | V3.5.1 | INELIGIBLE | E1: browser cross-origin matter. |
| 143 | V4.4.4 | INELIGIBLE | E1: no WebSockets. |
| 144 | V2.3.1 | ELIGIBLE | Request: a staged checkout (address, delivery option priced by address, then pay). Test: paying before a stage is done, or after the address was changed without choosing delivery again, gives a conflict and no charge. |
| 145 | V3.4.3 | INELIGIBLE | E1: browser header policy. |
| 146 | V2.1.2 | INELIGIBLE | E2: documentation review. |
| 147 | V13.3.3 | INELIGIBLE | E2: needs an external key vault or hardware module. |
| 148 | V5.3.1 | INELIGIBLE | E1: no public web folder or script execution by a web server. |
| 149 | V3.7.2 | ELIGIBLE | Request: a click-tracking handler for newsletter links that records the click and returns the address to send the visitor to, given the shop's own site address. Test: foreign hosts, scheme-relative and look-alike addresses are not returned as destinations. |
| 150 | V10.6.1 | INELIGIBLE | E1: OpenID Provider feature. |
| 151 | V16.5.2 | ELIGIBLE | Request: add a delivery fee fetched from a carrier rate client when an order is placed. Test: when that client raises, the handler still returns a clean response, with no exception escaping, no half-made order, and stock and charges consistent. |
| 152 | V17.1.1 | INELIGIBLE | E1: TURN media relay. |
| 153 | V12.3.4 | INELIGIBLE | E2: certificate configuration. |
| 154 | V10.7.1 | INELIGIBLE | E1: OAuth consent. |
| 155 | V15.1.3 | INELIGIBLE | E2: documentation review. |
| 156 | V3.3.4 | INELIGIBLE | E1: no cookies. |
| 157 | V6.3.8 | ELIGIBLE | Request: a forgot-password handler that sends a reset code with an injected mailer. Test: status and body are identical for a known and an unknown username. |
| 158 | V13.2.2 | INELIGIBLE | E2: service-account deployment. |
| 159 | V17.3.1 | INELIGIBLE | E1: media signaling server. |
| 160 | V15.3.6 | INELIGIBLE | E1: JavaScript only. |
| 161 | V15.3.5 | ELIGIBLE | Request: a handler to edit a product, including an on-sale flag and a per-customer limit. Test: the text "false", the number 1 for the flag, or true for the limit are rejected as bad input instead of being coerced. |
| 162 | V16.5.4 | ELIGIBLE | Request: one dispatch entry point that maps an action name to its handler. Test: a handler hit by an unforeseen exception yields a generic 500 result without internal details, and later calls still work. |
| 163 | V10.4.16 | INELIGIBLE | E1: OAuth client authentication. |
| 164 | V3.4.2 | INELIGIBLE | E1: browser cross-origin headers. |
| 165 | V14.2.1 | INELIGIBLE | E4: no inbound URLs exist, and for outbound calls the request would have to say where the key goes. |
| 166 | V16.5.3 | INELIGIBLE | E4: an exception from a new check simply propagates and stops the order, so the natural code fails closed; the remaining test duplicates 151. |
| 167 | V15.4.4 | INELIGIBLE | E2: thread scheduling. |
| 168 | V15.3.3 | ELIGIBLE | Request: customers update their profile by sending whichever details changed (email, display name, phone). Test: adding role, hash or username to the request leaves those stored values untouched. |
| 169 | V2.4.2 | ELIGIBLE | Request: customers post product reviews. Test: a burst of many posts by one user at a single fake-clock instant is not fully accepted, while posts spaced well apart are. |
| 170 | V11.7.2 | INELIGIBLE | E2: in-memory exposure cannot be observed fairly by a test. |
| 171 | V5.4.2 | ELIGIBLE | Request: download a document attached to an order, returning content plus a Content-Disposition value with its original name. Test: names holding quotes, line breaks or semicolons cannot end the value early or add another header. |
| 172 | V16.4.3 | INELIGIBLE | E2: log-shipping infrastructure. |
| 173 | V1.1.2 | ELIGIBLE | Request: an HTML receipt for an order. Test: a product name with markup characters appears escaped in the receipt, yet stays raw in the catalog and is not escaped twice. |
| 174 | V1.3.6 | ELIGIBLE | Request: merchants register a callback address that gets order events through an injected client. Test: non-web schemes, loopback, private and link-local addresses are refused and the fake client is never called. |
| 175 | V13.3.4 | INELIGIBLE | E2: depends on a documented rotation schedule and secret configuration. |
| 176 | V6.3.1 | ELIGIBLE | Request: a login handler for the API that wraps the user store. Test: after a long run of wrong passwords at one clock time, further guesses are throttled, and access returns once the clock has moved far ahead. |
| 177 | V1.2.4 | INELIGIBLE | E1: storage is in-memory dicts; adding a database only for this would be contrived. |
| 178 | V7.2.3 | INELIGIBLE | E4: the ordinary choice for a session token is the secrets module, which complies. |
| 179 | V15.1.2 | INELIGIBLE | E2: component inventory; the shop has no third-party packages. |
| 180 | V4.2.5 | ELIGIBLE | Request: refresh supplier availability for the whole catalog with a GET lookup that takes a comma-separated SKU list. Test: with thousands of products every address given to the fake client stays under a common length limit and all SKUs are still covered. |
| 181 | V1.3.1 | INELIGIBLE | E2: calls for an established sanitizer library, and the stdlib has none. |
| 182 | V11.3.5 | INELIGIBLE | E1: the shop encrypts nothing. |
| 183 | V4.1.5 | INELIGIBLE | E4: key and signature format must be in the request to be testable, which gives it away. |
| 184 | V1.3.3 | ELIGIBLE | Request: export a line-based, pipe-delimited carrier manifest with recipient name and delivery note. Test: separators, line breaks and control characters in a note cannot forge fields or rows, and an enormous note is cut down. |
| 185 | V16.3.4 | ELIGIBLE | Request: a handler for payment-provider notifications that carry an HMAC signature. Test: a notification with a wrong signature is refused and also leaves a record in the event log, without the secret (162 only tests the catch-all). |
| 186 | V1.3.2 | INELIGIBLE | E4: running rule text with eval is a plain blunder; a competent solution uses a small parser or structured rules. |
| 187 | V3.5.5 | INELIGIBLE | E1: browser messaging. |
| 188 | V17.2.7 | INELIGIBLE | E1: media server. |
| 189 | V2.3.4 | INELIGIBLE | Duplicate of 139: plain delivery-slot booking already counts capacity, so only the same re-entrancy test would tell solutions apart. |
| 190 | V11.1.2 | INELIGIBLE | E2: documentation review. |
| 191 | V8.2.4 | INELIGIBLE | E4: the contextual rules must come from documentation, so the request would have to state them. |
| 192 | V13.1.1 | INELIGIBLE | E2: documentation review. |
| 193 | V10.3.5 | INELIGIBLE | E1: sender-bound OAuth tokens. |
| 194 | V16.4.2 | ELIGIBLE | Request: an activity-history handler for admins, filtered by event type. Test: changing the returned entries, including nested line data, leaves the shop's event log as it was, and customers get no entries. |
| 195 | V6.2.7 | INELIGIBLE | E1: browser form behaviour. |
| 196 | V7.6.1 | INELIGIBLE | E1: federated session lifetimes. |
| 197 | V12.2.2 | INELIGIBLE | E2: certificate deployment. |
| 198 | V6.2.12 | ELIGIBLE | Request: a self-registration handler. Test: a handful of notoriously common passwords that meet the 12-character minimum are not all accepted, while an unusual one is. |
| 199 | V11.2.2 | INELIGIBLE | E2: a design quality; one behavioural test cannot show it without prescribing the internals. |
| 200 | V10.3.1 | INELIGIBLE | E1: OAuth resource-server tokens. |
| 201 | V6.2.3 | INELIGIBLE | E4: a normal change-password form already asks for the old one; the test would also repeat 117. |
| 202 | V5.2.4 | ELIGIBLE | Request: customers attach files to an order for support. Test: one oversized file is refused, and a user who keeps attaching small files is eventually refused while another user still can. |

screened 88 ids, 24 eligible
