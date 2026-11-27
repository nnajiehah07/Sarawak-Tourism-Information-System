"""Tests for search validation and comparison rules."""

from datetime import date

import pytest
from werkzeug.datastructures import MultiDict

from app.domain.listing import Accommodation
from app.services.listing_catalogue import ListingCatalogue, SearchCriteria
from app.services.search_options import MAX_COMPARE_ITEMS, MIN_COMPARE_ITEMS
from app.web.search_routes import _parse


class FakeStore:
    """Provide a small in-memory set of listings to the catalogue."""

    def __init__(self, listings):
        self.listings = listings

    def load_listings(self):
        """Return the configured listings."""
        return self.listings


class FakeLog:
    """No-op activity log for catalogue unit tests."""

    def record_search(self, _category):
        """Accept a recorded search without external side effects."""


def test_valid_search_returns_results():
    """A matching keyword returns its listing."""
    catalogue = ListingCatalogue(
        FakeStore([Accommodation(1, {"en": "Bako Homestay"}, (1.7, 110.4))]),
        FakeLog(),
    )
    results, exact = catalogue.find_listings(SearchCriteria(keywords=["Bako"]))
    assert exact is True
    assert [item.listing_id for item in results] == [1]


@pytest.mark.parametrize("check_out", [date(2026, 5, 1), date(2026, 5, 2)])
def test_check_out_must_be_after_check_in(check_out):
    """A same-day or earlier check-out is rejected by criteria validation."""
    criteria = SearchCriteria(check_in=date(2026, 5, 2), check_out=check_out)
    assert "Check-out must be after check-in." in criteria.validate()


@pytest.mark.parametrize("price", ["-2", "nope"])
def test_invalid_price_is_rejected(price):
    """Negative and non-numeric price input produces inline validation errors."""
    _, errors = _parse(
        MultiDict([("max_price", price)])
    )
    assert any("Max price" in error for error in errors)


@pytest.mark.parametrize("count", [MIN_COMPARE_ITEMS - 1, MAX_COMPARE_ITEMS + 1])
def test_compare_rejects_invalid_selection_size(count):
    """Selections below two or above four listings are rejected."""
    catalogue = ListingCatalogue(FakeStore([]), FakeLog())
    listings = [
        Accommodation(i, {"en": f"Stay {i}"}, (1.7, 110.4)) for i in range(count)
    ]
    with pytest.raises(ValueError):
        catalogue.build_comparison(listings)


def test_no_match_has_empty_results():
    """A search with no matching keyword produces an empty result set."""
    catalogue = ListingCatalogue(
        FakeStore([Accommodation(1, {"en": "Bako Homestay"}, (1.7, 110.4))]),
        FakeLog(),
    )
    results, _ = catalogue.find_listings(SearchCriteria(keywords=["missing"]))
    assert results == []
