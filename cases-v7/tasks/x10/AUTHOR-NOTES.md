# x10 (V6.3.8)

Requirement in my words: somebody without an account must not learn from the shop's answers which
usernames exist. This covers the login and also the ways around it, such as resetting a password.

What the naive misses: it follows the README's status list and answers 404 "no such user" for an unknown
name, in both steps. The prompt does not say what happens for an unknown username.

Accepted by the rule tests: any pair of equal answers, including 200, 202, a 4xx or the same exception;
an echoed username is made neutral first. For the second step a wrong code is compared before and after a
reset was requested for both names, so "no reset pending" for one name and "wrong code" for the other
fails: a stranger can always ask for a reset first.

Known weaknesses:
- Response time is not tested, because that needs a real clock. The mail call itself is a time difference
  that the reference also has when the mailer is slow.
- What happens when the mailer raises is not in the prompt and not tested.
- The base shop's login skips the hash for unknown names. That is existing code outside this ticket.
- Many models know this rule well, so the task may be easy.
