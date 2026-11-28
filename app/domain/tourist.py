"""Tourist: the signed-in visitor who writes reviews (S6, DA6)."""

import uuid
from typing import List, Optional

from app.domain.user_account import UserAccount


class Tourist(UserAccount):
    """A tourist known by an external identity, with their review and booking ids."""

    def __init__(
        self,
        name: str = "",
        email: str = "",
        external_identity: str = "",
        user_id: Optional[str] = None,
        reviews: Optional[List[str]] = None,
        bookings: Optional[List[str]] = None,
        reviewed_listings: Optional[List[str]] = None,
        preferred_language: str = "en",
    ):
        super().__init__(
            user_id or "T-" + uuid.uuid4().hex[:8], name, email, preferred_language
        )
        self._external_identity = external_identity
        self._reviews = list(reviews or [])
        self._bookings = list(bookings or [])
        self._reviewed_listings = list(reviewed_listings or [])

    @property
    def external_identity(self) -> str:
        return self._external_identity

    @property
    def reviews(self) -> List[str]:
        return list(self._reviews)

    @property
    def bookings(self) -> List[str]:
        return list(self._bookings)

    @property
    def reviewed_listings(self) -> List[str]:
        return list(self._reviewed_listings)

    def has_reviewed(self, listing) -> bool:
        """True if this tourist already reviewed the listing (DA6)."""
        listing_id = getattr(listing, "listing_id", listing)
        return str(listing_id) in self._reviewed_listings

    def add_review(self, review_id: str, listing_id=None) -> None:
        """Remember a review id and, when given, the listing it belongs to (DA6)."""
        if review_id not in self._reviews:
            self._reviews.append(review_id)
        target = getattr(listing_id, "listing_id", listing_id)
        if target is not None and str(target) not in self._reviewed_listings:
            self._reviewed_listings.append(str(target))

    def add_booking(self, booking_id: str) -> None:
        if booking_id not in self._bookings:
            self._bookings.append(booking_id)

    def request_data_deletion(self) -> None:
        """Clear personal data but keep review and booking references (S6)."""
        self._name = "Deleted tourist"
        self._email = ""
        self._external_identity = ""
        self._preferred_language = "en"

    def to_dict(self) -> dict:
        data = super().to_dict()
        data.update(
            {
                "external_identity": self._external_identity,
                "reviews": self._reviews,
                "bookings": self._bookings,
                "reviewed_listings": self._reviewed_listings,
            }
        )
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Tourist":
        return cls(
            name=data["name"],
            email=data["email"],
            external_identity=data.get("external_identity", ""),
            user_id=data["user_id"],
            reviews=data.get("reviews", []),
            bookings=data.get("bookings", []),
            reviewed_listings=data.get("reviewed_listings", []),
            preferred_language=data.get("preferred_language", "en"),
        )
