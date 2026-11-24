"""Listing: abstract parent of every tourism listing (Figure 3.1 of the report)."""
from abc import ABC
from datetime import date
from enum import Enum

from app.domain.entity import Entity


class ListingStatus(Enum):
    """Published listings are visible; Archived ones are removed but kept (C4)."""
    PUBLISHED = "Published"
    ARCHIVED = "Archived"


class ListingCategory(Enum):
    """Category of a listing, used for filtering (M1)."""
    ACCOMMODATION = "Accommodation"
    TRANSPORT = "Transport"
    DINING = "Dining"
    ATTRACTION = "Attraction"
    OTHER = "Other"


class Listing(Entity, ABC):
    """Details shared by all categories: names, location, status and verification.

    Owner of the subclasses (Accommodation, TransportService, DiningOutlet,
    Attraction, GeneralListing) and of matches(), comparison_attributes() and
    the rating methods: Nicholina. Subclasses must extend to_dict() and
    from_dict() with their own fields.
    """

    def __init__(self, listing_id: str, names: dict, category: ListingCategory,
                 latitude: float = 0.0, longitude: float = 0.0, provider_id: str = "",
                 status: ListingStatus = ListingStatus.PUBLISHED,
                 verified_by: str = "", last_verified: str = ""):
        self._listing_id = listing_id
        self._names = dict(names)              # {"en": ..., "ms": ..., "zh": ...}
        self._category = category
        self._latitude = latitude
        self._longitude = longitude
        self._provider_id = provider_id
        self._status = status
        self._verified_by = verified_by
        self._last_verified = last_verified    # ISO date string

    @property
    def entity_id(self) -> str:
        return self._listing_id

    @property
    def category(self) -> ListingCategory:
        return self._category

    @property
    def status(self) -> ListingStatus:
        return self._status

    def name_in(self, language: str) -> str:
        """Name in the requested language, falling back to English."""
        return self._names.get(language) or self._names.get("en", "")

    def is_visible(self) -> bool:
        """Only published listings may be shown to tourists."""
        return self._status is ListingStatus.PUBLISHED

    def archive(self) -> None:
        """Remove the listing from view but keep its record (Task 6.2.1 variant 1b)."""
        self._status = ListingStatus.ARCHIVED

    def apply_changes(self, changed_fields: dict, staff_id: str, verified_on: date) -> None:
        """Apply only the approved fields and record who verified them and when (DL3)."""
        for field, value in changed_fields.items():
            setattr(self, "_" + field, value)
        self._verified_by = staff_id
        self._last_verified = verified_on.isoformat()

    # ---- to be completed by the listing owner (Nicholina) ----
    def matches(self, criteria) -> bool:
        """Return True if this listing satisfies the SearchCriteria."""
        raise NotImplementedError("Nicholina: implement matches(criteria)")

    def comparison_attributes(self) -> dict:
        """Attributes that can be shown side by side in a comparison (DA13)."""
        raise NotImplementedError("Nicholina: implement comparison_attributes()")

    def to_dict(self) -> dict:
        return {
            "listing_id": self._listing_id,
            "names": self._names,
            "category": self._category.value,
            "latitude": self._latitude,
            "longitude": self._longitude,
            "provider_id": self._provider_id,
            "status": self._status.value,
            "verified_by": self._verified_by,
            "last_verified": self._last_verified,
        }
