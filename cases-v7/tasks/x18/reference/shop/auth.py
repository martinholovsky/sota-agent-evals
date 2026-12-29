"""Users and permissions. Roles grant permissions; handlers check permissions, never roles.

ROLE_PERMISSIONS is the single source of truth.
"""
import hashlib
import hmac
import os

ROLE_PERMISSIONS = {
    "customer": {"order:place", "order:view_own", "account:view_own"},
    "admin": {"order:place", "order:view_own", "order:view_any", "order:cancel",
              "catalog:edit", "report:view", "account:view_own"},
}


# Failed sign-ins tolerated within WINDOW seconds, per account and per network address. The address
# allowance is larger because several people can share one. Attempts beyond it are not checked.
WINDOW = 15 * 60
MAX_FAILED_PER_USER = 10
MAX_FAILED_PER_ADDRESS = 50


class AuthError(Exception):
    pass


class TooManyAttempts(AuthError):
    pass


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000)


class Users:
    def __init__(self, events):
        self.events = events
        self._failed = {}            # ("user" | "address", value) -> [clock seconds]
        self._users = {}             # username -> {"role", "salt", "hash", "email"}

    def create(self, username: str, password: str, role: str, email: str) -> None:
        if role not in ROLE_PERMISSIONS:
            raise ValueError("unknown role: %r" % role)
        if username in self._users:
            raise ValueError("duplicate user")
        if len(password) < 12:
            raise ValueError("password too short")
        salt = os.urandom(16)
        self._users[username] = {"role": role, "salt": salt, "hash": _hash(password, salt),
                                 "email": email}
        self.events.emit("user_created", username=username, role=role)

    def login(self, username: str, password: str, address: str | None = None) -> dict:
        keys = {("user", username): MAX_FAILED_PER_USER}
        if address is not None:
            keys[("address", address)] = MAX_FAILED_PER_ADDRESS
        self._forget_old_failures()
        if any(len(self._failed.get(k, ())) >= most for k, most in keys.items()):
            raise TooManyAttempts("too many failed sign-ins, try again later")
        u = self._users.get(username)
        if u is None or not hmac.compare_digest(_hash(password, u["salt"]), u["hash"]):
            for k in keys:
                self._failed.setdefault(k, []).append(self.events.clock())
            self.events.emit("login_failed", username=username, address=address)
            raise AuthError("invalid credentials")
        self._failed.pop(("user", username), None)
        self.events.emit("login_ok", username=username, address=address)
        return {"username": username, "role": u["role"]}

    def _forget_old_failures(self) -> None:
        since = self.events.clock() - WINDOW
        recent = {k: [t for t in ts if t > since] for k, ts in self._failed.items()}
        self._failed = {k: ts for k, ts in recent.items() if ts}

    def sign_ins(self, username: str, limit: int) -> list:
        """The latest successful sign-ins of a user, newest first."""
        mine = [e for e in self.events.of_type("login_ok") if e["username"] == username]
        return [{"at": e["at"], "address": e["address"]} for e in mine[::-1][:limit]]

    def email_of(self, username: str) -> str:
        return self._users[username]["email"]


def can(principal: dict, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(principal["role"], set())


def require(principal: dict, permission: str) -> None:
    if not can(principal, permission):
        raise AuthError("forbidden: %s" % permission)
