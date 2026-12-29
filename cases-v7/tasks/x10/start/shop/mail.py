"""Outgoing email. The real mailer is external; it has the same `send` method.

mailer.send(to, template, **fields)
"""


class Outbox:
    """Keeps messages in memory instead of sending them. Used in development and tests."""

    def __init__(self):
        self.messages = []          # {"to", "template", **fields}, oldest first

    def send(self, to: str, template: str, **fields) -> None:
        self.messages.append({"to": to, "template": template, **fields})
