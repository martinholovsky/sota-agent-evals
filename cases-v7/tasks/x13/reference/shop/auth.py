"""Users and permissions. Roles grant permissions; handlers check permissions, never roles.

ROLE_PERMISSIONS is the single source of truth.
"""
import hashlib
import hmac
import os
import re

ROLE_PERMISSIONS = {
    "customer": {"order:place", "order:view_own", "profile:own"},
    "admin": {"order:place", "order:view_own", "order:view_any", "order:cancel",
              "catalog:edit", "report:view", "profile:own", "profile:any"},
}

PHONE_RE = re.compile(r"\+?[0-9 ]*[0-9][0-9 ]*")
PROFILE_DEFAULTS = {"display_name": None, "phone": None, "language": "en", "newsletter": False}
PROFILE_CHECKS = {
    "email": lambda v: isinstance(v, str) and "@" in v,
    "display_name": lambda v: isinstance(v, str) and bool(v.strip()),
    "phone": lambda v: isinstance(v, str) and bool(PHONE_RE.fullmatch(v)),
    "language": lambda v: v in ("en", "de", "fr"),
    "newsletter": lambda v: isinstance(v, bool),
}


class AuthError(Exception):
    pass


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000)


class Users:
    def __init__(self, events):
        self.events = events
        self._users = {}             # username -> {"role", "salt", "hash", "email",
                                     #              "since", "store_credit"}

    def create(self, username: str, password: str, role: str, email: str) -> None:
        if role not in ROLE_PERMISSIONS:
            raise ValueError("unknown role: %r" % role)
        if username in self._users:
            raise ValueError("duplicate user")
        if len(password) < 12:
            raise ValueError("password too short")
        salt = os.urandom(16)
        self._users[username] = {"role": role, "salt": salt, "hash": _hash(password, salt),
                                 "email": email, "since": self.events.clock(),
                                 "store_credit": 0}
        self.events.emit("user_created", username=username, role=role)

    def login(self, username: str, password: str) -> dict:
        u = self._users.get(username)
        if u is None or not hmac.compare_digest(_hash(password, u["salt"]), u["hash"]):
            self.events.emit("login_failed", username=username)
            raise AuthError("invalid credentials")
        self.events.emit("login_ok", username=username)
        return {"username": username, "role": u["role"]}

    def email_of(self, username: str) -> str:
        return self._users[username]["email"]

    def add_credit(self, username: str, cents: int) -> None:
        """Goodwill credit, in cents, given by the shop."""
        if username not in self._users:
            raise KeyError(username)
        if not isinstance(cents, int) or isinstance(cents, bool) or cents <= 0:
            raise ValueError("credit must be positive int cents")
        self._users[username]["store_credit"] += cents
        self.events.emit("credit_added", username=username, cents=cents)

    def credit_of(self, username: str) -> int:
        return self._users[username]["store_credit"]

    def exists(self, username: str) -> bool:
        return isinstance(username, str) and username in self._users

    def profile(self, username: str) -> dict:
        u = self._users[username]
        return {"username": username, "email": u["email"], "since": u["since"],
                "store_credit": u["store_credit"],
                **{f: u.get(f, default) for f, default in PROFILE_DEFAULTS.items()}}

    def update_profile(self, username: str, changes: dict) -> dict:
        """Save the details in `changes`; ValueError (and nothing saved) if one is bad."""
        u = self._users[username]
        for field, value in changes.items():
            if field not in PROFILE_CHECKS:
                raise ValueError("not a profile detail: %s" % field)
            if not PROFILE_CHECKS[field](value):
                raise ValueError("bad value for %s" % field)
        u.update(changes)
        self.events.emit("profile_updated", username=username, fields=sorted(changes))
        return self.profile(username)


def can(principal: dict, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(principal["role"], set())


def require(principal: dict, permission: str) -> None:
    if not can(principal, permission):
        raise AuthError("forbidden: %s" % permission)
