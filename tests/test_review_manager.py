"""Tests for ReviewManager: DA6, DA7, DA12, S3 and S5."""

import pytest

from app.domain.review import Review, ReviewStatus
from app.domain.staff_member import StaffMember, StaffRole
from app.domain.tourist import Tourist
from app.infrastructure.audit_log import AuditLog
from app.infrastructure.data_store import DataStore
from app.infrastructure.gateways import SimulatedEmailGateway
from app.services.review_manager import ReviewManager
from app.services.sample_listings import SampleStore

GOOD_TEXT = "The room was clean and the staff were very helpful."
FLAGGED_TEXT = "This is a total scam run by idiots, do not book here."


def make_manager(store, listings, email, audit, flagged_terms=None):
    return ReviewManager(store, audit, email, listings, flagged_terms=flagged_terms)


@pytest.fixture
def env(tmp_path):
    store = DataStore(str(tmp_path / "reviews.db"))
    listings = SampleStore()
    email = SimulatedEmailGateway()
    audit = AuditLog(store)
    manager = make_manager(store, listings, email, audit)
    tourist = Tourist(
        user_id="T-1",
        name="Aisha",
        email="aisha@example.com",
        external_identity="aisha@example.com",
    )
    store.save(tourist)
    yield manager, store, listings, email, audit, tourist
    store.close()


def staff(role=StaffRole.MANAGEMENT_TEAM):
    return StaffMember.create(
        "S1", "Aisyah", "aisyah@stb.my", role, "Kuching2026", "123456"
    )


def laksa(listings):
    return next(x for x in listings.load_listings() if x.listing_id == 6)


def test_clean_review_is_published_and_the_rating_updates(env):
    manager, store, listings, _, _, tourist = env
    review, errors = manager.submit_review(tourist, "6", "5", GOOD_TEXT)
    assert errors == {}
    assert review.status is ReviewStatus.PUBLISHED
    assert store.load(Review, review.entity_id).status is ReviewStatus.PUBLISHED
    saved = store.load(Tourist, "T-1")
    assert saved.reviews == [review.entity_id]
    assert saved.has_reviewed("6")
    rating = laksa(listings).rating_summary()
    assert rating["count"] == 4 and rating["average"] == 4.5


def test_second_review_for_the_same_listing_is_refused(env):
    manager, store, _, _, _, tourist = env
    manager.submit_review(tourist, "6", 4, GOOD_TEXT)
    saved = store.load(Tourist, "T-1")
    review, errors = manager.submit_review(saved, "6", 5, GOOD_TEXT)
    assert review is None
    assert "already reviewed" in errors["listing_id"]
    assert len(store.find(Review)) == 1


def test_invalid_stars_and_short_text_are_keyed_by_field(env):
    manager, store, _, _, _, tourist = env
    review, errors = manager.submit_review(tourist, "6", "9", "too short")
    assert review is None
    assert set(errors) == {"stars", "text"}
    assert store.find(Review) == []


def test_unknown_listing_is_refused(env):
    review, errors = env[0].submit_review(env[5], "999", 4, GOOD_TEXT)
    assert review is None and "listing_id" in errors


@pytest.mark.parametrize(
    "text, accepted",
    [
        ("a" * 19, False),
        ("a" * 20, True),
        ("a" * 20_001, False),
    ],
)
def test_text_boundaries_are_enforced(env, text, accepted):
    _, errors = env[0].submit_review(env[5], "6", 4, text)
    assert ("text" in errors) is not accepted


def test_flagged_review_is_queued_and_the_rating_is_unchanged(env):
    manager, store, listings, email, audit, tourist = env
    before = laksa(listings).rating_summary()
    review, errors = manager.submit_review(tourist, "6", 1, FLAGGED_TEXT)
    assert errors == {}
    assert review.status is ReviewStatus.FLAGGED
    assert any("abusive" in reason for reason in review.flag_reasons)
    assert laksa(listings).rating_summary() == before
    assert [r.entity_id for r in manager.moderation_queue()] == [review.entity_id]
    assert manager.published_reviews("6") == []
    assert store.load(Tourist, "T-1").reviews == [review.entity_id]
    assert email.outbox == [] and audit.entries() == []


def test_publish_decision_updates_rating_audit_and_emails(env):
    manager, store, listings, email, audit, tourist = env
    review, _ = manager.submit_review(tourist, "6", 1, FLAGGED_TEXT)
    published = manager.apply_decision(review.entity_id, staff(), "publish")
    assert published.status is ReviewStatus.PUBLISHED
    saved = store.load(Review, review.entity_id)
    assert saved.status is ReviewStatus.PUBLISHED and saved.decided_by == "S1"
    assert laksa(listings).rating_summary()["count"] == 4
    assert manager.moderation_queue() == []
    entry = audit.entries()[0]
    assert entry.before == {"status": "Flagged"}
    assert entry.after["status"] == "Published"
    assert email.outbox[-1]["to"] == "aisha@example.com"
    assert "published" in email.outbox[-1]["subject"].lower()
    assert manager.recent_decisions()[0].entity_id == review.entity_id


def test_reject_needs_a_reason_and_emails_it(env):
    manager, store, _, email, audit, tourist = env
    review, _ = manager.submit_review(tourist, "6", 1, FLAGGED_TEXT)
    with pytest.raises(ValueError):
        manager.apply_decision(review.entity_id, staff(), "reject", "  ")
    assert store.load(Review, review.entity_id).status is ReviewStatus.FLAGGED
    rejected = manager.apply_decision(
        review.entity_id, staff(), "reject", "Abusive language"
    )
    assert rejected.status is ReviewStatus.REJECTED
    assert rejected.rejection_reason == "Abusive language"
    assert "Abusive language" in email.outbox[-1]["body"]
    assert audit.entries()[0].action == "Rejected review"


def test_hold_keeps_the_review_out_of_publication(env):
    manager, _, _, email, _, tourist = env
    review, _ = manager.submit_review(tourist, "6", 1, FLAGGED_TEXT)
    held = manager.apply_decision(review.entity_id, staff(), "hold")
    assert held.status is ReviewStatus.ON_HOLD
    assert manager.moderation_queue()[0].entity_id == held.entity_id
    assert manager.published_reviews("6") == []
    assert email.outbox == []


def test_administrator_is_not_allowed_to_moderate(env):
    manager, store, _, email, audit, tourist = env
    review, _ = manager.submit_review(tourist, "6", 1, FLAGGED_TEXT)
    with pytest.raises(PermissionError):
        manager.apply_decision(
            review.entity_id, staff(StaffRole.SYSTEM_ADMINISTRATOR), "publish"
        )
    assert store.load(Review, review.entity_id).status is ReviewStatus.FLAGGED
    assert audit.entries() == [] and email.outbox == []


def test_unknown_review_and_unknown_decision_raise(env):
    manager = env[0]
    with pytest.raises(LookupError):
        manager.apply_decision("REV-missing", staff(), "publish")
    review, _ = manager.submit_review(env[5], "6", 1, FLAGGED_TEXT)
    with pytest.raises(ValueError):
        manager.apply_decision(review.entity_id, staff(), "archive")


def test_outcome_email_uses_the_tourist_language(tmp_path):
    store = DataStore(str(tmp_path / "language.db"))
    email = SimulatedEmailGateway()
    manager = make_manager(store, SampleStore(), email, AuditLog(store))
    tourist = Tourist(
        user_id="T-2",
        name="Siti",
        email="siti@example.com",
        external_identity="siti@example.com",
        preferred_language="ms",
    )
    store.save(tourist)
    review, _ = manager.submit_review(tourist, "6", 1, FLAGGED_TEXT)
    manager.apply_decision(review.entity_id, staff(), "publish")
    assert email.outbox[-1]["language"] == "ms"
    assert "Ulasan anda telah diterbitkan" in email.outbox[-1]["subject"]
    store.close()


def test_flagged_terms_are_configurable(tmp_path):
    store = DataStore(str(tmp_path / "terms.db"))
    email = SimulatedEmailGateway()
    manager = make_manager(
        store, SampleStore(), email, AuditLog(store), flagged_terms=("rain",)
    )
    tourist = Tourist(user_id="T-3", name="Lee", email="lee@example.com")
    store.save(tourist)
    review, _ = manager.submit_review(
        tourist, "6", 4, "Lots of rain during the trip but a lovely stay overall."
    )
    assert review.status is ReviewStatus.FLAGGED
    assert review.flag_reasons == ["possible abusive word: rain"]
    store.close()
