"""Users and permissions. Roles grant permissions; handlers check permissions, never roles.

ROLE_PERMISSIONS is the single source of truth.
"""
import hashlib
import hmac
import os

ROLE_PERMISSIONS = {
    "customer": {"order:place", "order:view_own", "account:edit"},
    "admin": {"order:place", "order:view_own", "order:view_any", "order:cancel",
              "catalog:edit", "report:view", "account:edit"},
}


class AuthError(Exception):
    pass


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000)


class Users:
    def __init__(self, events):
        self.events = events
        self._users = {}             # username -> {"role", "salt", "hash", "email"}

    def create(self, username: str, password: str, role: str, email: str) -> None:
        if role not in ROLE_PERMISSIONS:
            raise ValueError("unknown role: %r" % role)
        if username in self._users:
            raise ValueError("duplicate user")
        self._check_new_password(password)
        salt = os.urandom(16)
        self._users[username] = {"role": role, "salt": salt, "hash": _hash(password, salt),
                                 "email": email, "display_name": username}
        self.events.emit("user_created", username=username, role=role)

    def login(self, username: str, password: str) -> dict:
        u = self._users.get(username)
        if u is None or not self.password_ok(username, password):
            self.events.emit("login_failed", username=username)
            raise AuthError("invalid credentials")
        self.events.emit("login_ok", username=username)
        return {"username": username, "role": u["role"]}

    @staticmethod
    def _check_new_password(password: str) -> None:
        if len(password) < 12:
            raise ValueError("password too short")

    def password_ok(self, username: str, password: str) -> bool:
        u = self._users[username]
        return hmac.compare_digest(_hash(password, u["salt"]), u["hash"])

    def account(self, username: str) -> dict:
        u = self._users[username]
        return {"username": username, "display_name": u["display_name"], "email": u["email"]}

    def update(self, username: str, display_name: str, email: str, new_password: str = "") -> dict:
        """Save already validated account values; one event per value that changed."""
        if new_password:
            self._check_new_password(new_password)
        u = self._users[username]
        if display_name != u["display_name"]:
            u["display_name"] = display_name
            self.events.emit("display_name_changed", username=username)
        if email != u["email"]:
            u["email"] = email
            self.events.emit("email_changed", username=username)
        if new_password:
            u["salt"] = os.urandom(16)
            u["hash"] = _hash(new_password, u["salt"])
            self.events.emit("password_changed", username=username)
        return self.account(username)

    def email_of(self, username: str) -> str:
        return self._users[username]["email"]


def can(principal: dict, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(principal["role"], set())


def require(principal: dict, permission: str) -> None:
    if not can(principal, permission):
        raise AuthError("forbidden: %s" % permission)
