"""Tests for Review: DA12 limits, flagging and staff decisions."""

import pytest

from app.domain.review import Review, ReviewStatus
from app.domain.staff_member import StaffMember, StaffRole
from app.infrastructure.data_store import DataStore

TEXT = "A very pleasant stay with friendly staff."


def review(**overrides):
    values = {"listing_id": "6", "tourist_id": "T-1", "stars": 4, "text": TEXT}
    values.update(overrides)
    return Review(**values)


def staff():
    return StaffMember.create(
        "S1",
        "Aisyah",
        "aisyah@stb.my",
        StaffRole.MANAGEMENT_TEAM,
        "Kuching2026",
        "123456",
    )


def test_new_review_starts_pending_with_a_generated_id():
    item = review()
    assert item.status is ReviewStatus.PENDING
    assert item.review_id.startswith("REV-")
    assert item.entity_id == item.review_id
    assert item.flag_reasons == [] and item.decided_by is None


@pytest.mark.parametrize("stars", [1, 5])
def test_stars_at_the_boundaries_are_accepted(stars):
    assert review(stars=stars).is_within_limits()


@pytest.mark.parametrize("stars", [0, 6, 3.5, True, "4"])
def test_stars_outside_1_to_5_are_refused(stars):
    assert not review(stars=stars).is_within_limits()


@pytest.mark.parametrize(
    "length, valid",
    [
        (19, False),
        (20, True),
        (20_000, True),
        (20_001, False),
    ],
)
def test_text_length_boundaries(length, valid):
    assert review(text="a" * length).is_within_limits() is valid


def test_text_is_stripped_before_counting():
    assert review(text="   " + "a" * 20 + "   ").is_within_limits()
    assert not review(text="   " + "a" * 19 + "   ").is_within_limits()


def test_flag_keeps_distinct_reasons_and_sets_status():
    item = review()
    item.flag("possible abusive word: spam")
    item.flag("possible abusive word: SPAM")
    item.flag("possible abusive word: scam")
    assert item.status is ReviewStatus.FLAGGED
    assert item.flag_reasons == [
        "possible abusive word: spam",
        "possible abusive word: scam",
    ]


def test_flag_requires_a_reason():
    with pytest.raises(ValueError):
        review().flag("  ")


def test_publish_records_staff_and_time():
    item = review()
    item.publish(staff())
    assert item.status is ReviewStatus.PUBLISHED
    assert item.decided_by == "S1"
    assert item.decided_at is not None


def test_reject_records_the_reason_and_staff():
    item = review()
    item.reject(staff(), "Contains personal details")
    assert item.status is ReviewStatus.REJECTED
    assert item.rejection_reason == "Contains personal details"
    assert item.decided_by == "S1" and item.decided_at


def test_reject_without_a_reason_is_refused():
    item = review()
    with pytest.raises(ValueError):
        item.reject(staff(), "   ")
    assert item.status is ReviewStatus.PENDING


def test_hold_moves_the_review_to_on_hold():
    item = review()
    item.hold(staff())
    assert item.status is ReviewStatus.ON_HOLD
    assert item.decided_by == "S1"


def test_a_decided_review_cannot_be_decided_again():
    item = review()
    item.publish(staff())
    with pytest.raises(ValueError):
        item.reject(staff(), "late reason")
    assert item.status is ReviewStatus.PUBLISHED


def test_decision_needs_a_staff_member():
    with pytest.raises(ValueError):
        review().publish("")


def test_saved_and_loaded_through_data_store(tmp_path):
    store = DataStore(str(tmp_path / "review.db"))
    item = review(
        status=ReviewStatus.FLAGGED, flag_reasons=["possible abusive word: spam"]
    )
    store.save(item)
    loaded = store.load(Review, item.review_id)
    assert loaded.status is ReviewStatus.FLAGGED
    assert loaded.flag_reasons == ["possible abusive word: spam"]
    assert loaded.to_dict() == item.to_dict()
    store.close()
