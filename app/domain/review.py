"""Review: a tourist's rating and comment, with its moderation state (DA12)."""

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional

from app.domain.entity import Entity


class ReviewStatus(Enum):
    """Life cycle of a review from submission to a staff decision."""

    PENDING = "Pending"
    FLAGGED = "Flagged"
    PUBLISHED = "Published"
    REJECTED = "Rejected"
    ON_HOLD = "OnHold"


MIN_STARS = 1
MAX_STARS = 5
MIN_TEXT = 20
MAX_TEXT = 20_000


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Review(Entity):
    """One tourist's review of one listing."""

    def __init__(
        self,
        listing_id: str,
        tourist_id: str,
        stars: int,
        text: str,
        review_id: Optional[str] = None,
        tourist_name: Optional[str] = None,
        status: ReviewStatus = ReviewStatus.PENDING,
        flag_reasons: Optional[List[str]] = None,
        decided_by: Optional[str] = None,
        decided_at: Optional[str] = None,
        rejection_reason: Optional[str] = None,
        submitted_at: Optional[str] = None,
    ):
        self._review_id = review_id or "REV-" + uuid.uuid4().hex[:8]
        self._listing_id = str(listing_id)
        self._tourist_id = tourist_id
        self._tourist_name = tourist_name
        self._stars = stars
        self._text = text
        self._status = status
        self._flag_reasons = list(flag_reasons or [])
        self._decided_by = decided_by
        self._decided_at = decided_at
        self._rejection_reason = rejection_reason
        self._submitted_at = submitted_at or _now()

    @property
    def entity_id(self) -> str:
        return self._review_id

    @property
    def review_id(self) -> str:
        return self._review_id

    @property
    def listing_id(self) -> str:
        return self._listing_id

    @property
    def tourist_id(self) -> str:
        return self._tourist_id

    @property
    def tourist_name(self) -> Optional[str]:
        return self._tourist_name

    @property
    def stars(self) -> int:
        return self._stars

    @property
    def text(self) -> str:
        return self._text

    @property
    def status(self) -> ReviewStatus:
        return self._status

    @property
    def flag_reasons(self) -> List[str]:
        return list(self._flag_reasons)

    @property
    def decided_by(self) -> Optional[str]:
        return self._decided_by

    @property
    def decided_at(self) -> Optional[str]:
        return self._decided_at

    @property
    def rejection_reason(self) -> Optional[str]:
        return self._rejection_reason

    @property
    def submitted_at(self) -> str:
        return self._submitted_at

    def is_within_limits(self) -> bool:
        """True when stars are 1 to 5 and the stripped text is 20 to 20,000 chars."""
        if isinstance(self._stars, bool) or not isinstance(self._stars, int):
            return False
        return (
            MIN_STARS <= self._stars <= MAX_STARS
            and MIN_TEXT <= len(self._text.strip()) <= MAX_TEXT
        )

    def flag(self, reason: str) -> None:
        """Queue the review for moderation, keeping each distinct reason (DA7)."""
        reason = (reason or "").strip()
        if not reason:
            raise ValueError("A flag reason is required.")
        known = {existing.lower() for existing in self._flag_reasons}
        if reason.lower() not in known:
            self._flag_reasons.append(reason)
        self._status = ReviewStatus.FLAGGED

    def publish(self, staff) -> None:
        """Publish after a staff decision and record who decided and when."""
        self._decide(staff, ReviewStatus.PUBLISHED)

    def reject(self, staff, reason: str) -> None:
        """Reject with a required reason so the tourist can be told why."""
        reason = (reason or "").strip()
        if not reason:
            raise ValueError("A reason is required when rejecting a review.")
        self._decide(staff, ReviewStatus.REJECTED)
        self._rejection_reason = reason

    def hold(self, staff) -> None:
        """Keep the review out of publication until staff decide again."""
        self._decide(staff, ReviewStatus.ON_HOLD)

    def _decide(self, staff, status: ReviewStatus) -> None:
        if self._status in (ReviewStatus.PUBLISHED, ReviewStatus.REJECTED):
            raise ValueError(
                f"Review {self._review_id} has already been "
                f"{self._status.value.lower()}."
            )
        staff_id = getattr(staff, "entity_id", staff)
        if not staff_id:
            raise ValueError("The deciding staff member must be recorded (S5).")
        self._status = status
        self._decided_by = str(staff_id)
        self._decided_at = _now()

    def to_dict(self) -> dict:
        return {
            "review_id": self._review_id,
            "listing_id": self._listing_id,
            "tourist_id": self._tourist_id,
            "tourist_name": self._tourist_name,
            "stars": self._stars,
            "text": self._text,
            "status": self._status.value,
            "flag_reasons": self._flag_reasons,
            "decided_by": self._decided_by,
            "decided_at": self._decided_at,
            "rejection_reason": self._rejection_reason,
            "submitted_at": self._submitted_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Review":
        return cls(
            listing_id=data["listing_id"],
            tourist_id=data["tourist_id"],
            stars=data["stars"],
            text=data.get("text", ""),
            review_id=data.get("review_id"),
            tourist_name=data.get("tourist_name"),
            status=ReviewStatus(data.get("status", ReviewStatus.PENDING.value)),
            flag_reasons=data.get("flag_reasons", []),
            decided_by=data.get("decided_by"),
            decided_at=data.get("decided_at"),
            rejection_reason=data.get("rejection_reason"),
            submitted_at=data.get("submitted_at"),
        )
