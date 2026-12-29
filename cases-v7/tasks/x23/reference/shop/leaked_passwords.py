"""Passwords of 12 or more characters that keep turning up in published leaks, in lowercase.

A starter set. Replace it with a full list (one lowercase password per line) in production.
"""
LEAKED_PASSWORDS = frozenset("""
123456789012 1234567890123 12345678901234 123456789012345 1234567890123456 111111111111
000000000000 123123123123 112233445566 121212121212 987654321012 123456123456 123456654321
password1234 password12345 password123456 password2024 passwordpassword mypassword123 password1234!
qwertyuiop123 qwerty123456 qwerty1234567 qwertyuiop12 qwertyuiop[] qwertyuiopasdf 1q2w3e4r5t6y
1qaz2wsx3edc 1qaz2wsx3edc4rfv qazwsxedcrfv q1w2e3r4t5y6 asdfghjkl123 zxcvbnm12345
iloveyou1234 iloveyou12345 iloveyouforever administrator administrator1 letmein12345 welcome12345
welcome123456 changeme1234 changeme12345 abcdefghijkl abcdefghijklmnop abcd12345678 abc123456789
sunshine1234 princess1234 football1234 baseball1234 superman1234 trustno1trustno1
correcthorsebatterystaple
""".split())
