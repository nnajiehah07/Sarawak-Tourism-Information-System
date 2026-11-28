"""Tests for Tourist: DA6 tracking and personal data deletion (S6)."""

import pytest

from app.domain.listing import Accommodation
from app.domain.tourist import Tourist
from app.infrastructure.data_store import DataStore


@pytest.fixture
def store(tmp_path):
    ds = DataStore(str(tmp_path / "tourist.db"))
    yield ds
    ds.close()


def aisha(language="en"):
    return Tourist(
        name="Aisha",
        email="aisha@example.com",
        external_identity="aisha@example.com",
        preferred_language=language,
    )


def test_new_tourist_has_no_reviews_or_bookings():
    tourist = aisha()
    assert tourist.reviews == [] and tourist.bookings == []
    assert tourist.reviewed_listings == []
    assert tourist.entity_id.startswith("T-")


def test_has_reviewed_accepts_a_listing_or_a_listing_id():
    tourist = aisha()
    listing = Accommodation(6, {"en": "Kuching Laksa Stall"}, (1.55, 110.34))
    tourist.add_review("REV-0001", listing)
    assert tourist.has_reviewed(listing)
    assert tourist.has_reviewed(6)
    assert tourist.has_reviewed("6")
    assert not tourist.has_reviewed(7)


def test_review_and_booking_ids_are_not_duplicated():
    tourist = aisha()
    tourist.add_review("REV-0001", "6")
    tourist.add_review("REV-0001", "6")
    tourist.add_booking("B-1")
    tourist.add_booking("B-1")
    assert tourist.reviews == ["REV-0001"]
    assert tourist.reviewed_listings == ["6"]
    assert tourist.bookings == ["B-1"]


def test_data_deletion_anonymises_but_keeps_references():
    tourist = aisha("ms")
    tourist.add_review("REV-0001", "6")
    tourist.add_booking("B-1")
    tourist.request_data_deletion()
    assert tourist.name == "Deleted tourist"
    assert tourist.email == ""
    assert tourist.external_identity == ""
    assert tourist.preferred_language == "en"
    assert tourist.reviews == ["REV-0001"] and tourist.bookings == ["B-1"]
    assert tourist.entity_id


def test_saved_and_loaded_through_data_store(store):
    tourist = aisha("zh")
    tourist.add_review("REV-0009", "7")
    tourist.add_booking("B-7")
    store.save(tourist)
    loaded = store.load(Tourist, tourist.entity_id)
    assert loaded.name == "Aisha"
    assert loaded.preferred_language == "zh"
    assert loaded.external_identity == "aisha@example.com"
    assert loaded.reviews == ["REV-0009"]
    assert loaded.reviewed_listings == ["7"]
    assert loaded.bookings == ["B-7"]


def test_data_deletion_survives_a_round_trip(store):
    tourist = aisha()
    tourist.request_data_deletion()
    store.save(tourist)
    loaded = store.load(Tourist, tourist.entity_id)
    assert loaded.name == "Deleted tourist"
    assert loaded.email == "" and loaded.external_identity == ""
