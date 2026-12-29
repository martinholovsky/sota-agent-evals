# x02 / V7.5.3

**Requirement in my words.** Being logged in is not enough for an action that can cost the user the
account; the person must prove again who they are. Moving the account to another mailbox is such an action.

**What the naive misses.** It checks `current_password` only for a new password, as the ticket says, and
lets anyone holding a session change the email.

**Accepted variants.** Any refusal (4xx, exception, 200 that leaves the email alone); asking for the
password on every save; asking only when the email differs; treating a very recent login as enough (the
rule tests run a day after login, the ordinary tests immediately after it). Every ordinary save sends the
right current password, as in the prompt's example.

**Known weaknesses.** The ticket names the check for a password change, so it shows the mechanism; it says
nothing about the email either way. A two-step design (confirmation link to the new mailbox before the
switch) would fail the ordinary email test: the prompt promises the new address on success and the shop
has no mailer.
