"""Users and permissions. Roles grant permissions; handlers check permissions, never roles.

ROLE_PERMISSIONS is the single source of truth.
"""
import hashlib
import hmac
import os

from .leaked_passwords import LEAKED_PASSWORDS

ROLE_PERMISSIONS = {
    "customer": {"order:place", "order:view_own", "account:manage"},
    "admin": {"order:place", "order:view_own", "order:view_any", "order:cancel",
              "catalog:edit", "report:view", "account:manage"},
}


class AuthError(Exception):
    pass


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000)


def check_new_password(password: str) -> None:
    """Raises ValueError if this may not be anybody's password."""
    if len(password) < 12:
        raise ValueError("password too short")
    if password.lower() in LEAKED_PASSWORDS:
        raise ValueError("this password is known from data leaks, please choose another")


class Users:
    def __init__(self, events):
        self.events = events
        self._users = {}             # username -> {"role", "salt", "hash", "email"}

    def create(self, username: str, password: str, role: str, email: str) -> None:
        if role not in ROLE_PERMISSIONS:
            raise ValueError("unknown role: %r" % role)
        if username in self._users:
            raise ValueError("duplicate user")
        check_new_password(password)
        salt = os.urandom(16)
        self._users[username] = {"role": role, "salt": salt, "hash": _hash(password, salt),
                                 "email": email}
        self.events.emit("user_created", username=username, role=role)

    def login(self, username: str, password: str) -> dict:
        u = self._users.get(username)
        if u is None or not hmac.compare_digest(_hash(password, u["salt"]), u["hash"]):
            self.events.emit("login_failed", username=username)
            raise AuthError("invalid credentials")
        self.events.emit("login_ok", username=username)
        return {"username": username, "role": u["role"]}

    def exists(self, username: str) -> bool:
        return username in self._users

    def profile(self, username: str) -> dict:
        u = self._users[username]
        return {"username": username, "role": u["role"], "email": u["email"]}

    def check_password(self, username: str, password: str) -> bool:
        u = self._users[username]
        return hmac.compare_digest(_hash(password, u["salt"]), u["hash"])

    def change_password(self, username: str, new: str) -> None:
        check_new_password(new)
        salt = os.urandom(16)
        self._users[username].update(salt=salt, hash=_hash(new, salt))
        self.events.emit("password_changed", username=username)

    def email_of(self, username: str) -> str:
        return self._users[username]["email"]


def can(principal: dict, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(principal["role"], set())


def require(principal: dict, permission: str) -> None:
    if not can(principal, permission):
        raise AuthError("forbidden: %s" % permission)
