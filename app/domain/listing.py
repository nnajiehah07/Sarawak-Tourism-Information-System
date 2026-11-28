"""Listing classes (Nicholina). Follows PEP 8."""

from abc import ABC
from enum import Enum
from math import asin, cos, radians, sin, sqrt


class ListingCategory(Enum):
    ACCOMMODATION = "Accommodation"
    TRANSPORT = "Transport"
    DINING = "Dining"
    ATTRACTION = "Attraction"
    GENERAL = "General"


class ListingStatus(Enum):
    PENDING = "Pending"
    PUBLISHED = "Published"
    ARCHIVED = "Archived"


def distance_km(a, b):
    """Distance between two (lat, lng) points in km."""
    lat1, lng1, lat2, lng2 = map(radians, (*a, *b))
    h = (
        sin((lat2 - lat1) / 2) ** 2
        + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    )
    return 6371 * 2 * asin(sqrt(h))


class Permit:
    """Official permit needed to enter an attraction."""

    def __init__(
        self,
        authority,
        fee,
        processing_time,
        steps,
        application_link,
        arranged_by_provider=False,
    ):
        self.authority = authority
        self.fee = fee
        self.processing_time = processing_time
        self.steps = steps
        self.application_link = application_link
        self.arranged_by_provider = arranged_by_provider

    def is_included_by_provider(self):
        return self.arranged_by_provider


class Listing(ABC):
    """Parent of every listing."""

    def __init__(
        self, listing_id, names, category, location, status=ListingStatus.PUBLISHED
    ):
        self.listing_id = listing_id
        self.names = names  # {"en": ..., "ms": ..., "zh": ...}
        self.category = category  # ListingCategory
        self.status = status  # ListingStatus
        self.location = location  # (lat, lng)
        self.verified_by = None
        self.last_verified = None
        self._reviews = []
        self._average = 0.0
        self._count = 0

    def is_visible(self):
        return self.status == ListingStatus.PUBLISHED

    def _price(self):
        """Price used for price filtering. Subclasses override."""
        return None

    def matches(self, criteria):
        """Does this listing fit the search?"""
        if not self.is_visible():
            return False
        if criteria.category and criteria.category != self.category:
            return False
        if criteria.keywords:
            text = " ".join(self.names.values()).lower()
            if not all(k.lower() in text for k in criteria.keywords):
                return False
        if (
            criteria.near
            and distance_km(self.location, criteria.near) > criteria.radius_km
        ):
            return False
        price = self._price()
        if (
            criteria.max_price is not None
            and price is not None
            and price > criteria.max_price
        ):
            return False
        have = getattr(self, "accessibility_features", [])
        return all(a in have for a in criteria.accessibility)

    def comparison_attributes(self):
        """Attributes shown in a side-by-side comparison."""
        return {
            "name": self.names.get("en", ""),
            "category": self.category.value,
            "type": getattr(
                self, "type", getattr(self, "mode", getattr(self, "cuisine", "—"))
            ),
            "units": getattr(self, "units", "—"),
            "rating": self.rating_summary()["label"],
        }

    def apply_changes(self, fields, staff, date):
        """Update only the changed fields, record who verified."""
        for key, value in fields.items():
            if not hasattr(self, key):
                raise ValueError(f"Unknown field: {key}")
            setattr(self, key, value)
        self.verified_by = staff
        self.last_verified = date

    def recalculate_rating(self, reviews=None):
        """Recalculate from published reviews."""
        if reviews is not None:
            self._reviews = list(reviews)
        published = [
            r
            for r in self._reviews
            if str(getattr(r.status, "name", r.status)).upper() == "PUBLISHED"
        ]
        self._count = len(published)
        self._average = (
            sum(r.stars for r in published) / self._count if self._count else 0.0
        )

    def rating_summary(self):
        if self._count == 0:
            return {"label": "New member", "average": None, "count": 0}
        return {
            "label": f"{self._average:.1f}/5",
            "average": round(self._average, 1),
            "count": self._count,
        }

    @property
    def reviews(self):
        """Reviews currently used for the rating summary."""
        return list(self._reviews)


class Accommodation(Listing):
    def __init__(
        self,
        listing_id,
        names,
        location,
        type="Homestay",
        units=1,
        accessibility_features=None,
        reservation_ref=None,
        **kw,
    ):
        super().__init__(
            listing_id, names, ListingCategory.ACCOMMODATION, location, **kw
        )
        self.type = type
        self.units = units
        self.accessibility_features = accessibility_features or []
        self.reservation_ref = reservation_ref

    def is_bookable(self):
        return self.reservation_ref is not None

    def comparison_attributes(self):
        data = super().comparison_attributes()
        return data


class TransportService(Listing):
    def __init__(
        self,
        listing_id,
        names,
        location,
        mode="Bus",
        routes=None,
        fare=0.0,
        reservation_ref=None,
        **kw,
    ):
        super().__init__(listing_id, names, ListingCategory.TRANSPORT, location, **kw)
        self.mode = mode
        self.routes = routes or []
        self.fare = fare
        self.reservation_ref = reservation_ref

    def _price(self):
        return self.fare

    def is_bookable(self):
        return self.reservation_ref is not None

    def comparison_attributes(self):
        data = super().comparison_attributes()
        data.update({"mode": self.mode, "fare": f"RM{self.fare:.2f}"})
        return data


class DiningOutlet(Listing):
    def __init__(
        self,
        listing_id,
        names,
        location,
        cuisine="",
        dietary_info=None,
        price_range=(0, 0),
        hours="",
        **kw,
    ):
        super().__init__(listing_id, names, ListingCategory.DINING, location, **kw)
        self.cuisine = cuisine
        self.dietary_info = dietary_info or []  # e.g. ["halal"]
        self.price_range = price_range  # (min, max)
        self.hours = hours

    def _price(self):
        return self.price_range[0]

    def comparison_attributes(self):
        data = super().comparison_attributes()
        data.update(
            {
                "cuisine": self.cuisine,
                "price_range": f"RM{self.price_range[0]}-{self.price_range[1]}",
            }
        )
        return data


class Attraction(Listing):
    def __init__(
        self, listing_id, names, location, opening_hours="", advisories="", **kw
    ):
        super().__init__(listing_id, names, ListingCategory.ATTRACTION, location, **kw)
        self.opening_hours = opening_hours
        self.advisories = advisories
        self.permits = []

    def add_permit(self, permit):
        self.permits.append(permit)

    def permit_status(self):
        """'required', 'not_needed' or 'included'."""
        if not self.permits:
            return "not_needed"
        if any(p.is_included_by_provider() for p in self.permits):
            return "included"
        return "required"


class GeneralListing(Listing):
    """Any new category with no special behaviour (e.g. Events)."""

    def __init__(self, listing_id, names, location, attributes=None, **kw):
        super().__init__(listing_id, names, ListingCategory.GENERAL, location, **kw)
        self.attributes = attributes or {}
