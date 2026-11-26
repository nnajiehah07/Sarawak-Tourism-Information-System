"""Tests for ListingSubmission (Task 6.3.1 and Task 6.2.1 variant 1a)."""

from datetime import date

import pytest

from app.domain.listing_submission import (
    ListingSubmission,
    SubmissionError,
    SubmissionStatus,
)
from app.infrastructure.data_store import DataStore


class FakeListing:
    """Stands in for Listing: records what apply_changes received."""

    def __init__(self, listing_id="L1", fail=False):
        self.listing_id = listing_id
        self.fail = fail
        self.calls = []

    def apply_changes(self, fields, staff, when):
        if self.fail:
            raise ValueError("Unknown field: colour")
        self.calls.append((fields, staff, when))


def update(**changes):
    """A valid update to listing L1 unless the test overrides something."""
    return ListingSubmission(
        "SSM-202401",
        "owner@laksa.my",
        changes or {"hours": "7am-3pm"},
        listing_id="L1",
    )


@pytest.fixture
def store(tmp_path):
    ds = DataStore(str(tmp_path / "test.db"))
    yield ds
    ds.close()


# ------------------------------------------------------------ validation (PR2)
def test_valid_update_has_no_errors():
    assert update().validate() == {}


def test_blank_and_badly_formatted_fields_are_reported_by_field():
    sub = ListingSubmission(
        "  ", "not-an-email", {"hours": " ", "fare": -5}, listing_id="L1"
    )
    errors = sub.validate()
    assert set(errors) == {
        "registration_no",
        "provider_email",
        "hours",
        "fare",
    }


def test_submission_with_no_changes_is_invalid():
    assert (
        "changes" in ListingSubmission(
            "SSM-202401", "a@b.my", {}, listing_id="L1"
        ).validate()
    )


def test_new_listing_needs_names_and_category():
    errors = ListingSubmission(
        "SSM-202401", "a@b.my", {"hours": "9am-5pm"}
    ).validate()
    assert "names" in errors and "category" in errors


def test_names_need_an_english_name():
    assert "names" in update(names={"ms": "Gerai Laksa"}).validate()


def test_units_must_be_a_positive_whole_number():
    assert "units" in update(units=0).validate()
    assert "units" in update(units=2.5).validate()
    assert update(units=3).validate() == {}


# ----------------------------------------------------------------- approval
def test_approve_calls_apply_changes_with_only_the_changed_fields():
    listing, sub = FakeListing(), update(hours="7am-3pm")
    sub.approve(listing, "staff-01", date(2026, 11, 26))
    assert listing.calls == [
        ({"hours": "7am-3pm"}, "staff-01", date(2026, 11, 26))
    ]
    assert sub.status is SubmissionStatus.APPROVED
    assert (sub.decided_by, sub.decided_on) == ("staff-01", date(2026, 11, 26))


def test_approve_defaults_to_today():
    sub = update()
    sub.approve(FakeListing(), "staff-01")
    assert sub.decided_on == date.today()


def test_cannot_approve_twice():
    listing, sub = FakeListing(), update()
    sub.approve(listing, "staff-01")
    with pytest.raises(SubmissionError):
        sub.approve(listing, "staff-01")
    assert len(listing.calls) == 1


def test_cannot_approve_against_the_wrong_listing():
    other, sub = FakeListing("L2"), update()
    with pytest.raises(SubmissionError):
        sub.approve(other, "staff-01")
    assert other.calls == [] and sub.is_pending()


def test_invalid_submission_cannot_be_approved():
    listing = FakeListing()
    sub = ListingSubmission(
        "SSM-202401", "bad email", {"hours": "7am-3pm"}, listing_id="L1"
    )
    with pytest.raises(SubmissionError):
        sub.approve(listing, "staff-01")
    assert listing.calls == []


def test_failed_apply_changes_leaves_submission_pending():
    sub = update()
    with pytest.raises(ValueError):
        sub.approve(FakeListing(fail=True), "staff-01")
    assert sub.is_pending() and sub.decided_by == ""


def test_approving_a_new_listing_records_its_id():
    sub = ListingSubmission(
        "SSM-202401",
        "a@b.my",
        {"names": {"en": "Bako Homestay"}, "category": "Accommodation"},
    )
    sub.approve(FakeListing("L9"), "staff-01")
    assert sub.listing_id == "L9"


def test_listing_ids_of_different_types_still_match():
    sub = ListingSubmission(
        "SSM-202401", "a@b.my", {"hours": "7am-3pm"}, listing_id="6"
    )
    sub.approve(FakeListing(6), "staff-01")
    assert sub.status is SubmissionStatus.APPROVED


# ---------------------------------------------------------------- rejection
def test_reject_records_reason_and_does_not_touch_the_listing():
    sub = update()
    sub.reject(
        "staff-01", "  Photo does not match the business  ", date(2026, 11, 26)
    )
    assert sub.status is SubmissionStatus.REJECTED
    assert sub.rejection_reason == "Photo does not match the business"


def test_reject_needs_a_reason():
    with pytest.raises(ValueError):
        update().reject("staff-01", "   ")


def test_rejected_submission_cannot_be_approved():
    listing, sub = FakeListing(), update()
    sub.reject("staff-01", "Duplicate submission")
    with pytest.raises(SubmissionError):
        sub.approve(listing, "staff-01")
    assert listing.calls == []


# -------------------------------------------------------------- persistence
def test_changed_fields_is_a_copy():
    sub = update(hours="7am-3pm")
    sub.changed_fields["hours"] = "changed"
    assert sub.changed_fields == {"hours": "7am-3pm"}


def test_saved_and_loaded_through_data_store(store):
    sub = update(hours="7am-3pm", fare=12.5)
    sub.link_provider("P1")
    sub.approve(FakeListing(), "staff-01", date(2026, 11, 26))
    store.save(sub)
    loaded = store.load(ListingSubmission, sub.entity_id)
    assert loaded.to_dict() == sub.to_dict()
    assert (
        loaded.status is SubmissionStatus.APPROVED
        and loaded.provider_id == "P1"
    )


def test_pending_submissions_can_be_found(store):
    pending, decided = update(), update()
    decided.reject("staff-01", "Incomplete")
    store.save_together([pending, decided])
    found = store.find(ListingSubmission, lambda s: s.is_pending())
    assert [s.entity_id for s in found] == [pending.entity_id]
