"""ReviewManager: publishing and moderating tourist reviews (Scenario 3)."""

from typing import Dict, List, Optional, Tuple

from app.domain.review import MAX_TEXT, MIN_TEXT, Review, ReviewStatus
from app.domain.staff_member import StaffFunction
from app.domain.tourist import Tourist

DEFAULT_FLAGGED_TERMS = (
    "spam",
    "scam",
    "fake",
    "idiot",
    "stupid",
    "useless",
    "damn",
    "shit",
)

OUTCOME_EMAILS = {
    "en": {
        "published": (
            "Your review is now published",
            "Thank you for reviewing {listing}. Your review is now shown to "
            "other tourists.",
        ),
        "rejected": (
            "Your review was not published",
            "Your review of {listing} was not published. Reason: {reason}",
        ),
    },
    "ms": {
        "published": (
            "Ulasan anda telah diterbitkan",
            "Terima kasih kerana mengulas {listing}. Ulasan anda kini "
            "dipaparkan kepada pelancong lain.",
        ),
        "rejected": (
            "Ulasan anda tidak diterbitkan",
            "Ulasan anda tentang {listing} tidak diterbitkan. Sebab: {reason}",
        ),
    },
    "zh": {
        "published": (
            "您的评论已发布",
            "感谢您对{listing}的评价。您的评论现已向其他游客展示。",
        ),
        "rejected": (
            "您的评论未发布",
            "您对{listing}的评论未发布。原因：{reason}",
        ),
    },
}


class ReviewManager:
    """Checks reviews, publishes clean ones and queues doubtful ones for staff."""

    def __init__(
        self,
        data_store,
        audit_log,
        email_gateway,
        listing_store,
        flagged_terms: Optional[Tuple[str, ...]] = None,
    ):
        self._store = data_store
        self._audit = audit_log
        self._email = email_gateway
        self._listings = listing_store
        self._flagged_terms = tuple(flagged_terms or DEFAULT_FLAGGED_TERMS)

    def submit_review(
        self, tourist, listing_id, stars, text
    ) -> Tuple[Optional[Review], Dict[str, str]]:
        """Check a new review and publish or flag it, with field-keyed errors (PR2)."""
        if tourist is None:
            raise ValueError("A tourist must be signed in to write a review.")
        errors: Dict[str, str] = {}
        listing = self._find_listing(listing_id)
        if listing is None:
            errors["listing_id"] = "Choose a published listing to review."
        elif tourist.has_reviewed(listing) or self._already_reviewed(tourist, listing):
            errors["listing_id"] = (
                "You have already reviewed this listing; only one review per "
                "listing is allowed."
            )

        stars_value = self._parse_stars(stars)
        if stars_value is None or not 1 <= stars_value <= 5:
            errors["stars"] = "Stars must be a whole number from 1 to 5."

        cleaned = text.strip() if isinstance(text, str) else ""
        if len(cleaned) < MIN_TEXT:
            errors["text"] = (
                f"Write at least {MIN_TEXT} characters so the review is useful."
            )
        elif len(cleaned) > MAX_TEXT:
            errors["text"] = "Review text must be 20,000 characters or fewer."
        if errors:
            return None, errors

        matched = self._matched_terms(cleaned)
        review = Review(
            listing_id=listing.listing_id,
            tourist_id=tourist.entity_id,
            stars=stars_value,
            text=cleaned,
            tourist_name=tourist.display_name(),
            status=ReviewStatus.PENDING if matched else ReviewStatus.PUBLISHED,
        )
        if matched:
            # DA7: flag for staff but never reject automatically; the rating stays as it is.
            for term in matched:
                review.flag(f"possible abusive word: {term}")
        tourist.add_review(review.entity_id, review.listing_id)
        self._store.save_together([tourist, review])
        if review.status is ReviewStatus.PUBLISHED:
            self._refresh_rating(listing)
        return review, {}

    def moderation_queue(self) -> List[Review]:
        """Reviews still waiting for a staff decision, oldest first."""
        waiting = (ReviewStatus.PENDING, ReviewStatus.FLAGGED, ReviewStatus.ON_HOLD)
        found = self._store.find(Review, lambda r: r.status in waiting)
        return sorted(found, key=lambda r: (r.submitted_at, r.entity_id))

    def apply_decision(
        self, review_id: str, staff, decision: str, reason: str = ""
    ) -> Review:
        """Apply publish, reject or hold and audit the before and after status (S5)."""
        self._require_permission(staff)
        review = self._store.load(Review, review_id)
        if review is None:
            raise LookupError(f"Review {review_id} was not found.")
        before = review.status.value
        choice = (decision or "").strip().lower()
        if choice == "publish":
            review.publish(staff)
        elif choice == "reject":
            review.reject(staff, reason)
        elif choice == "hold":
            review.hold(staff)
        else:
            raise ValueError(f"Unknown review decision: {decision!r}")

        self._store.save(review)
        listing = self._find_listing(review.listing_id)
        if choice == "publish" and listing is not None:
            self._refresh_rating(listing)
        self._audit.record(
            staff.entity_id,
            f"{review.status.value} review",
            f"Review {review.entity_id} on Listing {review.listing_id}",
            {"status": before},
            {"status": review.status.value, "reason": review.rejection_reason or ""},
        )
        if choice in ("publish", "reject"):
            self._notify(review, "published" if choice == "publish" else "rejected")
        return review

    def recent_decisions(self, limit: int = 10) -> List[Review]:
        """Reviews already published or rejected by staff, newest first."""
        decided = self._store.find(
            Review,
            lambda r: (
                r.decided_by is not None
                and r.status in (ReviewStatus.PUBLISHED, ReviewStatus.REJECTED)
            ),
        )
        decided.sort(key=lambda r: (r.decided_at or "", r.entity_id), reverse=True)
        return decided[:limit]

    def published_reviews(self, listing_id) -> List[Review]:
        """Published reviews of one listing, newest first."""
        found = self._store.find(
            Review,
            lambda r: (
                r.listing_id == str(listing_id) and r.status is ReviewStatus.PUBLISHED
            ),
        )
        found.sort(
            key=lambda r: (r.decided_at or r.submitted_at, r.entity_id), reverse=True
        )
        return found

    def get_listing(self, listing_id):
        """Return a visible listing, or None, for the review pages."""
        return self._find_listing(listing_id)

    def listing_name(self, listing_id) -> str:
        """English name shown on the moderation pages."""
        listing = self._find_listing(listing_id)
        return listing.names.get("en", "") if listing else f"Listing {listing_id}"

    def _already_reviewed(self, tourist, listing) -> bool:
        existing = self._store.find(
            Review,
            lambda r: (
                r.listing_id == str(listing.listing_id)
                and r.tourist_id == tourist.entity_id
            ),
        )
        return bool(existing)

    def _matched_terms(self, text: str) -> List[str]:
        lowered = text.lower()
        return [
            term for term in self._flagged_terms if term and term.lower() in lowered
        ]

    def _refresh_rating(self, listing) -> None:
        stored = self._store.find(
            Review, lambda r: r.listing_id == str(listing.listing_id)
        )
        merged, seen = [], set()
        # Demo reviews live only on the in-memory listing, so keep them alongside stored ones.
        for review in listing.reviews + stored:
            key = getattr(review, "review_id", None) or id(review)
            if key not in seen:
                seen.add(key)
                merged.append(review)
        listing.recalculate_rating(merged)

    def _notify(self, review: Review, outcome: str) -> None:
        tourist = self._store.load(Tourist, review.tourist_id)
        if tourist is None or not tourist.email:
            return  # an anonymised tourist has no address left (S6)
        language = getattr(tourist, "preferred_language", "en")
        if language not in OUTCOME_EMAILS:
            language = "en"
        subject, body = OUTCOME_EMAILS[language][outcome]
        self._email.send(
            tourist.email,
            language,
            subject,
            body.format(
                listing=self.listing_name(review.listing_id),
                reason=review.rejection_reason or "",
            ),
        )

    @staticmethod
    def _require_permission(staff) -> None:
        if staff is None or not staff.is_allowed(StaffFunction.MODERATE_REVIEWS):
            role = getattr(getattr(staff, "role", None), "value", "unknown")
            raise PermissionError(
                f"The {role} role is not allowed to moderate reviews."
            )

    @staticmethod
    def _parse_stars(stars) -> Optional[int]:
        if isinstance(stars, bool):
            return None
        if isinstance(stars, int):
            return stars
        try:
            return int(str(stars).strip())
        except (TypeError, ValueError):
            return None

    def _catalogue_listings(self) -> list:
        return [
            listing
            for listing in self._listings.load_listings()
            if listing.is_visible()
        ]

    def _find_listing(self, listing_id):
        if listing_id in (None, "", "?"):
            return None
        for listing in self._catalogue_listings():
            if str(listing.listing_id) == str(listing_id):
                return listing
        return None
