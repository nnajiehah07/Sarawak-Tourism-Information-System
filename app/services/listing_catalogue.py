"""SearchCriteria and ListingCatalogue (Nicholina)."""

import copy

from app.services.search_options import MAX_COMPARE_ITEMS, MIN_COMPARE_ITEMS


class SearchCriteria:
    def __init__(
        self,
        keywords=None,
        category=None,
        near=None,
        radius_km=10,
        max_price=None,
        check_in=None,
        check_out=None,
        accessibility=None,
        language="en",
    ):
        self.keywords = keywords or []
        self.category = category
        self.near = near  # (lat, lng)
        self.radius_km = radius_km
        self.max_price = max_price
        self.check_in = check_in
        self.check_out = check_out
        self.accessibility = accessibility or []
        self.language = language

    def validate(self):
        errors = []
        if self.max_price is not None and self.max_price < 0:
            errors.append("Price cannot be negative.")
        if self.check_in and self.check_out and self.check_out <= self.check_in:
            errors.append("Check-out must be after check-in.")
        if self.language not in ("en", "ms", "zh"):
            errors.append("Unsupported language.")
        return errors

    def relaxed(self, field):
        c = copy.deepcopy(self)
        if field == "dates":
            c.check_in = c.check_out = None
        elif field == "distance":
            c.near = None
        elif field == "price":
            c.max_price = None
        return c


class ListingCatalogue:
    def __init__(self, data_store, activity_log):
        self._store = data_store
        self._activity = activity_log

    def find_listings(self, criteria):
        """Return (results, exact). exact=False means nearest matches."""
        errors = criteria.validate()
        if errors:
            raise ValueError(" ".join(errors))
        listings = self._store.load_listings()
        results = [listing for listing in listings if listing.matches(criteria)]
        exact = bool(results)
        current = criteria
        for field in ("dates", "distance", "price"):
            if results:
                break
            current = current.relaxed(field)
            results = [listing for listing in listings if listing.matches(current)]
        self._activity.record_search(criteria.category)
        return results, exact

    def build_comparison(self, listings):
        """Build comparable rows or reject a selection outside the limits."""
        if len(listings) > MAX_COMPARE_ITEMS:
            raise ValueError(f"You can compare at most {MAX_COMPARE_ITEMS} listings.")
        if len(listings) < MIN_COMPARE_ITEMS:
            raise ValueError(f"Select at least {MIN_COMPARE_ITEMS} listings.")
        return [listing.comparison_attributes() for listing in listings]

    def get_listing(self, listing_id):
        for listing in self._store.load_listings():
            if listing.listing_id == listing_id and listing.is_visible():
                return listing
        return None
