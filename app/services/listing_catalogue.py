"""SearchCriteria and ListingCatalogue (Nicholina)."""
import copy


class SearchCriteria:
    def __init__(self, keywords=None, category=None, near=None, radius_km=10,
                 max_price=None, check_in=None, check_out=None,
                 accessibility=None, language="en"):
        self.keywords = keywords or []
        self.category = category
        self.near = near                  # (lat, lng)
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
        results = [l for l in listings if l.matches(criteria)]
        exact = bool(results)
        current = criteria
        for field in ("dates", "distance", "price"):
            if results:
                break
            current = current.relaxed(field)
            results = [l for l in listings if l.matches(current)]
        self._activity.record_search(criteria.category)
        return results, exact

    def build_comparison(self, listings):
        if len(listings) > 4:
            raise ValueError("You can compare at most 4 listings.")
        if len(listings) < 2:
            raise ValueError("Select at least 2 listings.")
        rows = [l.comparison_attributes() for l in listings]
        shared = set(rows[0]).intersection(*rows[1:])
        return [{k: r[k] for k in shared} for r in rows]
    
    def get_listing(self, listing_id):
        for listing in self._store.load_listings():
            if listing.listing_id == listing_id and listing.is_visible():
                return listing
        return None