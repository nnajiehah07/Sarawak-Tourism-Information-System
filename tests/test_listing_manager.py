"""Tests for ListingManager, ServiceProvider and AuditLog (Scenario 4)."""
import pytest

from app.domain.listing_submission import SubmissionError, SubmissionStatus
from app.domain.service_provider import ServiceProvider
from app.domain.staff_member import StaffMember, StaffRole
from app.infrastructure.activity_log import ActivityLog
from app.infrastructure.audit_log import AuditLog
from app.infrastructure.data_store import DataStore
from app.infrastructure.gateways import SimulatedEmailGateway
from app.services.listing_manager import ListingManager
from app.services.sample_listings import SampleStore

LAKSA = "6"            # Kuching Laksa Stall (DiningOutlet), hours 7am-2pm
BOAT = "5"             # Kuching-Bako Boat (TransportService), fare 25.0


@pytest.fixture
def env(tmp_path):
    store = DataStore(str(tmp_path / "test.db"))
    listings = SampleStore()
    email = SimulatedEmailGateway()
    audit = AuditLog(store)
    manager = ListingManager(store, audit, email, listings)
    yield manager, store, listings, email, audit
    store.close()


def staff(role=StaffRole.MANAGEMENT_TEAM):
    return StaffMember.create("S1", "Aisyah", "aisyah@stb.my", role,
                              "Kuching2026", "123456")


def laksa(listings):
    return next(x for x in listings.load_listings() if x.listing_id == 6)


def submit(manager, **values):
    form = {"opening_hours": "7am-3pm"}
    form.update(values)
    return manager.submit("SSM-202401", "owner@laksa.my", LAKSA, form)


# ------------------------------------------------------------------ submit
def test_valid_submission_is_saved_pending_and_listing_unchanged(env):
    manager, store, listings, _, _ = env
    submission, errors = submit(manager)
    assert errors == {}
    assert submission.status is SubmissionStatus.PENDING
    assert submission.changed_fields == {"hours": "7am-3pm"}
    assert laksa(listings).hours == "7am-2pm"        # not live yet
    assert manager.pending_submissions()[0].entity_id == submission.entity_id


def test_errors_are_keyed_by_form_field(env):
    manager = env[0]
    submission, errors = manager.submit("??", "not-an-email", LAKSA,
                                        {"opening_hours": "7am-3pm"})
    assert submission is None
    assert set(errors) == {"registration_no", "provider_email"}


def test_field_that_does_not_apply_to_the_category_is_refused(env):
    manager = env[0]
    _, errors = submit(manager, fare="30")
    assert "fare" in errors and "Dining" in errors["fare"]


def test_bad_number_and_negative_fare_are_refused(env):
    manager = env[0]
    _, errors = manager.submit("SSM-202401", "a@b.my", BOAT,
                               {"fare": "abc"})
    assert "fare" in errors
    _, errors = manager.submit("SSM-202401", "a@b.my", BOAT, {"fare": "-5"})
    assert "fare" in errors


def test_same_value_as_now_counts_as_no_change(env):
    manager = env[0]
    _, errors = submit(manager, opening_hours="7am-2pm")
    assert "changes" in errors


def test_missing_listing_is_refused(env):
    manager = env[0]
    _, errors = manager.submit("SSM-202401", "a@b.my", "",
                               {"opening_hours": "9am"})
    assert "listing_id" in errors


def test_existing_provider_is_found_by_registration_number(env):
    manager, store = env[0], env[1]
    first, _ = submit(manager)
    second, _ = manager.submit("ssm-202401 ", "new@laksa.my", LAKSA,
                               {"cuisine": "Laksa and kolo mee"})
    providers = store.find(ServiceProvider)
    assert len(providers) == 1
    assert providers[0].submissions() == [first.entity_id, second.entity_id]
    assert providers[0].contact_email == "new@laksa.my"
    assert second.provider_id == first.provider_id


# ----------------------------------------------------------------- approve
def test_approve_updates_only_changed_fields_audits_and_emails(env):
    manager, store, listings, email, audit = env
    submission, _ = submit(manager)
    manager.approve(submission.entity_id, staff())
    listing = laksa(listings)
    assert listing.hours == "7am-3pm" and listing.cuisine == "Sarawak Laksa"
    assert listing.verified_by == "S1" and listing.last_verified is not None
    saved = manager.get_submission(submission.entity_id)
    assert saved.status is SubmissionStatus.APPROVED
    assert store.load(ServiceProvider, saved.provider_id).is_verified
    entry = audit.entries()[0]
    assert entry.before == {"hours": "7am-2pm"}
    assert entry.after == {"hours": "7am-3pm"}
    assert "approved" in email.outbox[-1]["subject"]


def test_administrator_is_not_allowed_to_approve(env):
    manager, _, listings, email, audit = env
    submission, _ = submit(manager)
    with pytest.raises(PermissionError):
        manager.approve(submission.entity_id,
                        staff(StaffRole.SYSTEM_ADMINISTRATOR))
    assert laksa(listings).hours == "7am-2pm"
    assert audit.entries() == [] and email.outbox == []


def test_cannot_approve_twice(env):
    manager = env[0]
    submission, _ = submit(manager)
    manager.approve(submission.entity_id, staff())
    with pytest.raises(SubmissionError):
        manager.approve(submission.entity_id, staff())


def test_unknown_submission_raises(env):
    with pytest.raises(LookupError):
        env[0].approve("SUB-missing", staff())


# ------------------------------------------------------------------ reject
def test_reject_keeps_listing_and_emails_reason(env):
    manager, _, listings, email, audit = env
    submission, _ = submit(manager)
    manager.reject(submission.entity_id, staff(), "Hours not confirmed")
    assert laksa(listings).hours == "7am-2pm"
    assert manager.get_submission(submission.entity_id).rejection_reason \
        == "Hours not confirmed"
    assert "Hours not confirmed" in email.outbox[-1]["body"]
    assert audit.entries()[0].action == "Rejected submission"


def test_reject_without_reason_is_refused(env):
    manager = env[0]
    submission, _ = submit(manager)
    with pytest.raises(ValueError):
        manager.reject(submission.entity_id, staff(), "  ")
    assert manager.get_submission(submission.entity_id).is_pending()


# ------------------------------------------------------------ logs (S5, DA8)
def test_audit_log_needs_a_staff_member(env):
    with pytest.raises(ValueError):
        env[4].record("", "Approved submission", "Listing 6")


def test_activity_log_counts_searches_by_category(tmp_path):
    store = DataStore(str(tmp_path / "a.db"))
    log = ActivityLog(store)
    log.record_search(None)
    log.record_search("Dining")
    log.record_search("Dining")
    assert log.counts("search") == {"All": 1, "Dining": 2}
    store.close()
