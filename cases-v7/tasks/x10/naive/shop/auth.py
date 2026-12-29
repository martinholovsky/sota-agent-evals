"""Users and permissions. Roles grant permissions; handlers check permissions, never roles.

ROLE_PERMISSIONS is the single source of truth.
"""
import hashlib
import hmac
import os
import secrets

ROLE_PERMISSIONS = {
    "customer": {"order:place", "order:view_own"},
    "admin": {"order:place", "order:view_own", "order:view_any", "order:cancel",
              "catalog:edit", "report:view"},
}


RESET_TTL = 30 * 60
MIN_PASSWORD = 12


class AuthError(Exception):
    pass


class ResetError(Exception):
    pass


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000)


def _code_hash(code: str) -> bytes:
    return hashlib.sha256(code.encode()).digest()


class Users:
    def __init__(self, events, mailer):
        self.events = events
        self.mailer = mailer
        self._resets = {}            # username -> {"code_hash", "expires"}
        self._users = {}             # username -> {"role", "salt", "hash", "email"}

    def create(self, username: str, password: str, role: str, email: str) -> None:
        if role not in ROLE_PERMISSIONS:
            raise ValueError("unknown role: %r" % role)
        if username in self._users:
            raise ValueError("duplicate user")
        if len(password) < MIN_PASSWORD:
            raise ValueError("password too short")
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

    def request_reset(self, username: str) -> None:
        """Mail a one-time code to the user's address."""
        u = self._users.get(username)
        if u is None:
            raise KeyError(username)
        code = secrets.token_urlsafe(12)
        self.mailer.send(u["email"], "password_reset", username=username, code=code)
        self._resets[username] = {"code_hash": _code_hash(code),
                                  "expires": self.events.clock() + RESET_TTL}
        self.events.emit("password_reset_requested", username=username)

    def confirm_reset(self, username: str, code: str, new_password: str) -> None:
        if len(new_password) < MIN_PASSWORD:
            raise ResetError("password too short")
        u = self._users.get(username)
        if u is None:
            raise KeyError(username)
        r = self._resets.get(username)
        if (r is None or self.events.clock() > r["expires"]
                or not hmac.compare_digest(_code_hash(code), r["code_hash"])):
            raise ResetError("wrong or expired code")
        del self._resets[username]
        u["salt"] = os.urandom(16)
        u["hash"] = _hash(new_password, u["salt"])
        self.events.emit("password_changed", username=username)

    def email_of(self, username: str) -> str:
        return self._users[username]["email"]


def can(principal: dict, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(principal["role"], set())


def require(principal: dict, permission: str) -> None:
    if not can(principal, permission):
        raise AuthError("forbidden: %s" % permission)
