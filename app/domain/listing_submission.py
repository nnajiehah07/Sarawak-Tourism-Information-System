"""ListingSubmission: a provider's request to add or change a listing.

Implements Task 6.3.1 of the SRS.

A submission is held as Pending until a staff member decides on it, so nothing
a provider sends goes live without approval (Task 6.3.1, critical). On approval
the submission hands only the changed fields to Listing.apply_changes(), which
also records who verified the listing and when (DL3).

Coding standard: PEP 8 (https://peps.python.org/pep-0008/) with PEP 257
docstrings (https://peps.python.org/pep-0257/).
"""

import re
import uuid
from datetime import date
from enum import Enum
from typing import Any, Dict, Optional

from app.domain.entity import Entity


class SubmissionStatus(Enum):
    """Life cycle of a submission. Only Pending submissions can be decided."""

    PENDING = "Pending"
    APPROVED = "Approved"
    REJECTED = "Rejected"


class SubmissionError(Exception):
    """Raised when a submission is used in a way its state does not allow."""


class ListingSubmission(Entity):
    """Details for a new listing, or the changed fields of an existing one.

    Responsibilities (CRC card, Section 4):
    - knows its provider and, for an update, the listing it changes;
    - knows the proposed details and which fields changed (variant 2a);
    - checks its required fields and formats, with a reason for each error
      (PR2);
    - knows its status, the staff decision and any rejection reason.
    """

    EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    REGISTRATION_PATTERN = re.compile(r"^[A-Za-z0-9-]{6,20}$")
    NON_NEGATIVE_NUMBERS = ("fare",)
    POSITIVE_WHOLE_NUMBERS = ("units",)
    REQUIRED_FOR_NEW_LISTING = ("names", "category")

    def __init__(
        self,
        registration_no: str,
        provider_email: str,
        proposed_changes: Dict[str, Any],
        listing_id: Optional[str] = None,
        submission_id: Optional[str] = None,
        provider_id: str = "",
        submitted_on: Optional[date] = None,
        status: SubmissionStatus = SubmissionStatus.PENDING,
        decided_by: str = "",
        decided_on: Optional[date] = None,
        rejection_reason: str = "",
    ):
        self._submission_id = submission_id or "SUB-" + uuid.uuid4().hex[:8]
        self._registration_no = (registration_no or "").strip()
        self._provider_email = (provider_email or "").strip()
        self._proposed_changes = dict(proposed_changes or {})
        self._listing_id = listing_id  # None means a new listing
        self._provider_id = (
            provider_id  # set by ListingManager once identified
        )
        self._submitted_on = submitted_on or date.today()
        self._status = status
        self._decided_by = decided_by
        self._decided_on = decided_on
        self._rejection_reason = rejection_reason

    # ------------------------------------------------------------------ data
    @property
    def entity_id(self) -> str:
        return self._submission_id

    @property
    def listing_id(self) -> Optional[str]:
        """Id of the listing being changed; None for a new listing."""
        return self._listing_id

    @property
    def is_new_listing(self) -> bool:
        return self._listing_id is None

    @property
    def registration_no(self) -> str:
        return self._registration_no

    @property
    def provider_email(self) -> str:
        return self._provider_email

    @property
    def provider_id(self) -> str:
        return self._provider_id

    @property
    def changed_fields(self) -> Dict[str, Any]:
        """A copy of the proposed fields, so callers cannot alter them."""
        return dict(self._proposed_changes)

    @property
    def status(self) -> SubmissionStatus:
        return self._status

    @property
    def decided_by(self) -> str:
        return self._decided_by

    @property
    def decided_on(self) -> Optional[date]:
        return self._decided_on

    @property
    def rejection_reason(self) -> str:
        return self._rejection_reason

    @property
    def submitted_on(self) -> date:
        return self._submitted_on

    def is_pending(self) -> bool:
        return self._status is SubmissionStatus.PENDING

    def link_provider(self, provider_id: str) -> None:
        """Record which ServiceProvider sent this submission.

        ListingManager finds the provider by its registration number.
        """
        self._provider_id = provider_id

    # ------------------------------------------------------------ validation
    def validate(self) -> Dict[str, str]:
        """Check required fields and formats (PR2).

        Returns a dictionary of field name -> reason, so the form can show each
        error next to its field. An empty dictionary means the submission is
        valid.
        """
        errors: Dict[str, str] = {}
        if not self._registration_no:
            errors["registration_no"] = (
                "Business registration number is required."
            )
        elif not self.REGISTRATION_PATTERN.match(self._registration_no):
            errors["registration_no"] = (
                "Registration number must be 6 to 20 letters, "
                "digits or hyphens."
            )
        if not self._provider_email:
            errors["provider_email"] = "Contact email is required."
        elif not self.EMAIL_PATTERN.match(self._provider_email):
            errors["provider_email"] = (
                "Enter a valid email address, for example name@example.com."
            )

        if not self._proposed_changes:
            errors["changes"] = "Enter at least one detail to add or change."
        if self.is_new_listing:
            for field in self.REQUIRED_FOR_NEW_LISTING:
                if field not in self._proposed_changes:
                    errors[field] = f"'{field}' is required for a new listing."

        for field, value in self._proposed_changes.items():
            message = self._check_value(field, value)
            if message:
                errors[field] = message
        return errors

    def is_valid(self) -> bool:
        return not self.validate()

    def _check_value(self, field: str, value: Any) -> str:
        """Return a reason if one proposed value is unacceptable, else ''."""
        if value is None or (isinstance(value, str) and not value.strip()):
            return f"'{field}' cannot be blank."
        if field == "names":
            if (
                not isinstance(value, dict)
                or not str(value.get("en", "")).strip()
            ):
                return "An English name is required."
        if field in self.NON_NEGATIVE_NUMBERS:
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or value < 0
            ):
                return f"'{field}' must be a number of 0 or more."
        if field in self.POSITIVE_WHOLE_NUMBERS:
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or value < 1
            ):
                return f"'{field}' must be a whole number of 1 or more."
        return ""

    # -------------------------------------------------------------- decisions
    def approve(
        self, listing, staff_id: str, decided_on: Optional[date] = None
    ):
        """Apply the approved fields to the listing and mark this Approved.

        Calls listing.apply_changes(fields, staff, date), which updates only
        the changed fields and records the verifier and last-verified date
        (Task 6.2.1 variant 1a, DL3). The caller (ListingManager) then saves
        the listing and this submission together. If apply_changes fails,
        the submission stays Pending and the error is passed on, so nothing
        is half-approved.
        """
        self._require_pending()
        if listing is None:
            raise SubmissionError(
                "A listing is needed to approve a submission."
            )
        if not staff_id:
            raise SubmissionError(
                "The deciding staff member must be recorded (S5)."
            )
        if not self.is_new_listing and str(_listing_id_of(listing)) != str(
            self._listing_id
        ):
            raise SubmissionError(
                f"Submission {self._submission_id} changes listing "
                f"{self._listing_id}, "
                f"not listing {_listing_id_of(listing)}."
            )
        errors = self.validate()
        if errors:
            raise SubmissionError(
                "An invalid submission cannot be approved: "
                + "; ".join(errors.values())
            )

        when = decided_on or date.today()
        listing.apply_changes(self.changed_fields, staff_id, when)
        self._status = SubmissionStatus.APPROVED
        self._decided_by = staff_id
        self._decided_on = when
        if self.is_new_listing:
            self._listing_id = _listing_id_of(listing)
        return listing

    def reject(
        self, staff_id: str, reason: str, decided_on: Optional[date] = None
    ) -> None:
        """Mark this submission Rejected; the listing is unchanged (3a)."""
        self._require_pending()
        if not staff_id:
            raise SubmissionError(
                "The deciding staff member must be recorded (S5)."
            )
        if not reason or not reason.strip():
            raise ValueError(
                "A reason is required when rejecting a submission."
            )
        self._status = SubmissionStatus.REJECTED
        self._decided_by = staff_id
        self._decided_on = decided_on or date.today()
        self._rejection_reason = reason.strip()

    def _require_pending(self) -> None:
        if not self.is_pending():
            raise SubmissionError(
                f"Submission {self._submission_id} has already been "
                f"{self._status.value.lower()}."
            )

    # ----------------------------------------------------------- persistence
    def to_dict(self) -> dict:
        return {
            "submission_id": self._submission_id,
            "registration_no": self._registration_no,
            "provider_email": self._provider_email,
            "proposed_changes": self._proposed_changes,
            "listing_id": self._listing_id,
            "provider_id": self._provider_id,
            "submitted_on": self._submitted_on.isoformat(),
            "status": self._status.value,
            "decided_by": self._decided_by,
            "decided_on": (
                self._decided_on.isoformat() if self._decided_on else None
            ),
            "rejection_reason": self._rejection_reason,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ListingSubmission":
        return cls(
            registration_no=data["registration_no"],
            provider_email=data["provider_email"],
            proposed_changes=data["proposed_changes"],
            listing_id=data.get("listing_id"),
            submission_id=data["submission_id"],
            provider_id=data.get("provider_id", ""),
            submitted_on=date.fromisoformat(data["submitted_on"]),
            status=SubmissionStatus(data["status"]),
            decided_by=data.get("decided_by", ""),
            decided_on=(
                date.fromisoformat(data["decided_on"])
                if data.get("decided_on")
                else None
            ),
            rejection_reason=data.get("rejection_reason", ""),
        )


def _listing_id_of(listing) -> Any:
    """Read a listing's id from either Listing version.

    The main branch uses entity_id; the listing branch uses listing_id.
    """
    return getattr(listing, "entity_id", None) or getattr(
        listing, "listing_id", None
    )
