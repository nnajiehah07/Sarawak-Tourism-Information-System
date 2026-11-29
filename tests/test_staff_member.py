"""Tests for StaffMember: role permissions (S3) and sign-in lockout (S2)."""

from datetime import datetime, timedelta

import pytest

from app.domain.staff_member import StaffFunction, StaffMember, StaffRole
from app.infrastructure.data_store import DataStore

NOW = datetime(2026, 11, 26, 9, 0)


def manager():
    return StaffMember.create(
        "S1",
        "Aisyah",
        "aisyah@stis.my",
        StaffRole.MANAGEMENT_TEAM,
        "Kuching2026",
        "123456",
    )


def admin():
    return StaffMember.create(
        "S2",
        "Daniel",
        "daniel@stis.my",
        StaffRole.SYSTEM_ADMINISTRATOR,
        "Admin2026!",
        "654321",
    )


@pytest.fixture
def store(tmp_path):
    ds = DataStore(str(tmp_path / "test.db"))
    yield ds
    ds.close()


# ----------------------------------------------------------- is_allowed (S3)
def test_management_team_can_approve_and_moderate():
    staff = manager()
    assert staff.is_allowed(StaffFunction.APPROVE_SUBMISSIONS)
    assert staff.is_allowed(StaffFunction.MODERATE_REVIEWS)
    assert not staff.is_allowed(StaffFunction.MANAGE_STAFF_ACCOUNTS)


def test_administrator_cannot_approve_or_moderate():
    staff = admin()
    assert not staff.is_allowed(StaffFunction.APPROVE_SUBMISSIONS)
    assert not staff.is_allowed(StaffFunction.MODERATE_REVIEWS)
    assert staff.is_allowed(StaffFunction.MANAGE_STAFF_ACCOUNTS)


def test_function_can_be_given_by_name():
    assert manager().is_allowed("approve_submissions")
    assert not admin().is_allowed("moderate_reviews")


def test_unknown_function_name_raises():
    with pytest.raises(ValueError):
        manager().is_allowed("approve_submision")


# ------------------------------------------------------ check_credentials (S2)
def test_correct_password_and_code_sign_in():
    assert manager().check_credentials("Kuching2026", "123456", NOW)


def test_wrong_password_or_code_is_refused():
    staff = manager()
    assert not staff.check_credentials("wrong-pass", "123456", NOW)
    assert not staff.check_credentials("Kuching2026", "000000", NOW)
    assert staff.failed_attempts == 2


def test_locks_after_five_failures_even_with_right_details():
    staff = manager()
    for _ in range(5):
        staff.check_credentials("wrong-pass", "123456", NOW)
    assert staff.is_locked(NOW)
    assert not staff.check_credentials("Kuching2026", "123456", NOW)


def test_lock_expires_after_fifteen_minutes():
    staff = manager()
    for _ in range(5):
        staff.check_credentials("wrong-pass", "123456", NOW)
    later = NOW + timedelta(minutes=15)
    assert not staff.is_locked(later)
    assert staff.check_credentials("Kuching2026", "123456", later)
    assert staff.failed_attempts == 0


def test_success_resets_failed_attempts():
    staff = manager()
    staff.check_credentials("wrong-pass", "123456", NOW)
    staff.check_credentials("Kuching2026", "123456", NOW)
    assert staff.failed_attempts == 0


@pytest.mark.parametrize(
    "password, code",
    [
        ("short", "123456"),
        ("LongEnough1", "12345"),
        ("LongEnough1", "abcdef"),
    ],
)
def test_weak_credentials_are_rejected(password, code):
    with pytest.raises(ValueError):
        StaffMember.create(
            "S3", "Lee", "lee@stis.my", StaffRole.MANAGEMENT_TEAM, password, code
        )


def test_password_is_not_stored_in_plain_text():
    data = manager().to_dict()
    assert "Kuching2026" not in str(data) and "123456" not in str(data)


# --------------------------------------------------------------- persistence
def test_saved_and_loaded_through_data_store(store):
    staff = manager()
    for _ in range(5):
        staff.check_credentials("wrong-pass", "123456", NOW)
    store.save(staff)
    loaded = store.load(StaffMember, "S1")
    assert loaded.role is StaffRole.MANAGEMENT_TEAM
    assert loaded.is_locked(NOW)
    later = NOW + timedelta(minutes=16)
    assert loaded.check_credentials("Kuching2026", "123456", later)
