"""StaffMember: one member of the association's staff (DA5).

Each staff member has an individual account so that every change can be
traced to a person (S5). A staff member knows its role and decides whether a
function is allowed for that role (S3), and checks its own password and
second factor, locking after repeated failures (S2).

Coding standard: PEP 8 (https://peps.python.org/pep-0008/) with PEP 257
docstrings (https://peps.python.org/pep-0257/).
"""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, FrozenSet, Optional, Union

from app.domain.user_account import UserAccount


class StaffRole(Enum):
    """The two staff roles in DA5."""

    MANAGEMENT_TEAM = "Management Team"
    SYSTEM_ADMINISTRATOR = "System Administrator"


class StaffFunction(Enum):
    """Protected functions of the management console (S3)."""

    APPROVE_SUBMISSIONS = "approve_submissions"
    MODERATE_REVIEWS = "moderate_reviews"
    MANAGE_LISTINGS = "manage_listings"
    VIEW_REPORTS = "view_reports"
    VIEW_AUDIT_LOG = "view_audit_log"
    MANAGE_STAFF_ACCOUNTS = "manage_staff_accounts"


# Which role may use which function (S3). The System Administrator only does
# technical work and creates staff accounts (SP5, DA5), so it cannot approve
# submissions or moderate reviews.
PERMISSIONS: Dict[StaffRole, FrozenSet[StaffFunction]] = {
    StaffRole.MANAGEMENT_TEAM: frozenset(
        {
            StaffFunction.APPROVE_SUBMISSIONS,
            StaffFunction.MODERATE_REVIEWS,
            StaffFunction.MANAGE_LISTINGS,
            StaffFunction.VIEW_REPORTS,
            StaffFunction.VIEW_AUDIT_LOG,
        }
    ),
    StaffRole.SYSTEM_ADMINISTRATOR: frozenset(
        {
            StaffFunction.MANAGE_STAFF_ACCOUNTS,
            StaffFunction.VIEW_AUDIT_LOG,
        }
    ),
}


class StaffMember(UserAccount):
    """A staff member with a role, a password and a second factor.

    Responsibilities (CRC card, Section 4):
    - knows its role;
    - checks its password and second factor, and locks for 15 minutes
      after 5 failed attempts (S2);
    - decides whether a function is allowed for its role (S3).

    Passwords and second-factor codes are stored only as salted hashes.
    The second factor is simulated by a fixed six-digit code per account,
    standing in for an authenticator app.
    """

    MAX_FAILED_ATTEMPTS = 5
    LOCK_DURATION = timedelta(minutes=15)
    HASH_ITERATIONS = 100_000

    def __init__(
        self,
        user_id: str,
        name: str,
        email: str,
        role: StaffRole,
        password_hash: str = "",
        code_hash: str = "",
        salt: str = "",
        failed_attempts: int = 0,
        locked_until: Optional[datetime] = None,
        preferred_language: str = "en",
    ):
        super().__init__(user_id, name, email, preferred_language)
        self._role = role
        self._password_hash = password_hash
        self._code_hash = code_hash
        self._salt = salt or secrets.token_hex(16)
        self._failed_attempts = failed_attempts
        self._locked_until = locked_until

    @classmethod
    def create(
        cls,
        user_id: str,
        name: str,
        email: str,
        role: StaffRole,
        password: str,
        second_factor_code: str,
    ) -> "StaffMember":
        """Make a new staff account (done by the System Administrator)."""
        staff = cls(user_id, name, email, role)
        staff.set_credentials(password, second_factor_code)
        return staff

    # ------------------------------------------------------------------ role
    @property
    def role(self) -> StaffRole:
        return self._role

    def is_allowed(self, function: Union[StaffFunction, str]) -> bool:
        """Return True if this staff member's role may use the function (S3).

        The function can be a StaffFunction or its value, for example
        "approve_submissions". An unknown name raises ValueError, so a typo
        in a caller is found instead of silently refusing.
        """
        return _as_function(function) in PERMISSIONS[self._role]

    # --------------------------------------------------------------- sign-in
    def set_credentials(self, password: str, second_factor_code: str) -> None:
        """Store a new password and second-factor code as salted hashes."""
        if len(password or "") < 8:
            raise ValueError("Password must be at least 8 characters.")
        code = (second_factor_code or "").strip()
        if len(code) != 6 or not code.isdigit():
            raise ValueError("Second-factor code must be exactly 6 digits.")
        self._password_hash = self._hash(password)
        self._code_hash = self._hash(code)
        self._failed_attempts = 0
        self._locked_until = None

    def is_locked(self, now: Optional[datetime] = None) -> bool:
        """True while the account is locked after too many failures (S2)."""
        now = now or datetime.now()
        return self._locked_until is not None and now < self._locked_until

    def check_credentials(
        self, password: str, code: str, now: Optional[datetime] = None
    ) -> bool:
        """Check the password and second factor, applying the lockout (S2).

        A locked account is refused even with the right details. After the
        fifth failure in a row the account locks for 15 minutes; a success
        resets the count.
        """
        now = now or datetime.now()
        if self.is_locked(now):
            return False
        if self._locked_until is not None:  # an old lock has expired
            self._locked_until = None
            self._failed_attempts = 0
        password_ok = hmac.compare_digest(
            self._hash(password or ""), self._password_hash
        )
        code_ok = hmac.compare_digest(self._hash((code or "").strip()), self._code_hash)
        if password_ok and code_ok:
            self._failed_attempts = 0
            return True
        self._failed_attempts += 1
        if self._failed_attempts >= self.MAX_FAILED_ATTEMPTS:
            self._locked_until = now + self.LOCK_DURATION
        return False

    @property
    def failed_attempts(self) -> int:
        return self._failed_attempts

    @property
    def locked_until(self) -> Optional[datetime]:
        return self._locked_until

    def _hash(self, secret: str) -> str:
        return hashlib.pbkdf2_hmac(
            "sha256", secret.encode(), self._salt.encode(), self.HASH_ITERATIONS
        ).hex()

    # ----------------------------------------------------------- persistence
    def to_dict(self) -> dict:
        data = super().to_dict()
        data.update(
            {
                "role": self._role.value,
                "password_hash": self._password_hash,
                "code_hash": self._code_hash,
                "salt": self._salt,
                "failed_attempts": self._failed_attempts,
                "locked_until": (
                    self._locked_until.isoformat() if self._locked_until else None
                ),
            }
        )
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "StaffMember":
        locked = data.get("locked_until")
        return cls(
            user_id=data["user_id"],
            name=data["name"],
            email=data["email"],
            role=StaffRole(data["role"]),
            password_hash=data.get("password_hash", ""),
            code_hash=data.get("code_hash", ""),
            salt=data.get("salt", ""),
            failed_attempts=data.get("failed_attempts", 0),
            locked_until=datetime.fromisoformat(locked) if locked else None,
            preferred_language=data.get("preferred_language", "en"),
        )


def _as_function(function: Union[StaffFunction, str]) -> StaffFunction:
    """Turn a StaffFunction or its string value into a StaffFunction."""
    if isinstance(function, StaffFunction):
        return function
    try:
        return StaffFunction(function)
    except ValueError:
        raise ValueError(f"Unknown staff function: {function!r}") from None
