"""ServiceProvider: a business that offers tourism services.

A provider has no login (A1). It identifies itself by its business
registration number and contact email on the public submission form.

Coding standard: PEP 8 (https://peps.python.org/pep-0008/) with PEP 257
docstrings (https://peps.python.org/pep-0257/).
"""

import uuid
from typing import List, Optional

from app.domain.entity import Entity


class ServiceProvider(Entity):
    """Responsibilities (CRC card, Section 4).

    - knows its business registration number and contact email;
    - knows the listings it offers and the submissions it has sent;
    - knows whether it has been verified by staff.
    """

    def __init__(
        self,
        registration_no: str,
        contact_email: str,
        provider_id: Optional[str] = None,
        is_verified: bool = False,
        listing_ids: Optional[List[str]] = None,
        submission_ids: Optional[List[str]] = None,
    ):
        self._provider_id = provider_id or "P-" + uuid.uuid4().hex[:8]
        self._registration_no = registration_no.strip().upper()
        self._contact_email = contact_email.strip()
        self._is_verified = is_verified
        self._listing_ids = list(listing_ids or [])
        self._submission_ids = list(submission_ids or [])

    @property
    def entity_id(self) -> str:
        return self._provider_id

    @property
    def registration_no(self) -> str:
        return self._registration_no

    @property
    def contact_email(self) -> str:
        return self._contact_email

    @property
    def is_verified(self) -> bool:
        return self._is_verified

    def listings(self) -> List[str]:
        """Ids of the listings this provider offers."""
        return list(self._listing_ids)

    def submissions(self) -> List[str]:
        """Ids of the submissions this provider has sent, oldest first."""
        return list(self._submission_ids)

    def has_registration_no(self, registration_no: str) -> bool:
        """True if the number matches, ignoring case and spaces."""
        return self._registration_no == registration_no.strip().upper()

    def update_contact_email(self, email: str) -> None:
        """Keep the latest contact email the provider gave."""
        self._contact_email = email.strip()

    def add_submission(self, submission_id: str) -> None:
        if submission_id not in self._submission_ids:
            self._submission_ids.append(submission_id)

    def add_listing(self, listing_id: str) -> None:
        if str(listing_id) not in self._listing_ids:
            self._listing_ids.append(str(listing_id))

    def mark_verified(self) -> None:
        """Set once staff approve one of this provider's submissions."""
        self._is_verified = True

    def to_dict(self) -> dict:
        return {
            "provider_id": self._provider_id,
            "registration_no": self._registration_no,
            "contact_email": self._contact_email,
            "is_verified": self._is_verified,
            "listing_ids": self._listing_ids,
            "submission_ids": self._submission_ids,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ServiceProvider":
        return cls(
            registration_no=data["registration_no"],
            contact_email=data["contact_email"],
            provider_id=data["provider_id"],
            is_verified=data.get("is_verified", False),
            listing_ids=data.get("listing_ids", []),
            submission_ids=data.get("submission_ids", []),
        )
