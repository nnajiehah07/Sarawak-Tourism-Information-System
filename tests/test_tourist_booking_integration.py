"""Persistent booking ownership and account integration."""

import pytest
from app.bootstrap import SystemBootstrapper
from app.config import AppConfig
from app.domain.booking import Booking
from app.domain.tourist import Tourist


def test_booking_and_review_share_persistent_tourist(tmp_path):
    config = AppConfig(db_path=str(tmp_path / "account.db"))
    ctx = SystemBootstrapper(config).start()
    tourist = Tourist(
        name="Demo Tourist",
        email="demo@example.com",
        external_identity="demo@example.com",
    )
    ctx.data_store.save(tourist)
    result = ctx.booking_manager.request_booking(
        tourist,
        ctx.catalogue.get_listing(1),
        ("2026-12-15", "2026-12-17"),
        receipt_language="ms",
    )
    assert result["available"]
    booking = result["booking"]
    assert (
        booking.tourist_id == tourist.entity_id and booking.preferred_language == "ms"
    )
    account = ctx.data_store.load(Tourist, tourist.entity_id)
    assert account.bookings == [booking.entity_id]
    review, errors = ctx.review_manager.submit_review(
        account, "1", "5", "The room was clean and the staff were very helpful."
    )
    assert not errors and review is not None
    ctx.data_store.close()
    restored = SystemBootstrapper(config).start()
    account = restored.data_store.load(Tourist, tourist.entity_id)
    assert account.bookings == [booking.entity_id] and account.reviews == [
        review.entity_id
    ]
    assert (
        restored.data_store.load(Booking, booking.entity_id).tourist_id
        == account.entity_id
    )
    restored.data_store.close()


def test_account_and_booking_rollback_together(tmp_path, monkeypatch):
    ctx = SystemBootstrapper(AppConfig(db_path=str(tmp_path / "account.db"))).start()
    tourist = Tourist(
        name="Demo Tourist",
        email="demo@example.com",
        external_identity="demo@example.com",
    )
    ctx.data_store.save(tourist)
    original = ctx.data_store._write

    def fail_booking(obj):
        if isinstance(obj, Booking):
            raise RuntimeError("injected failure")
        return original(obj)

    monkeypatch.setattr(ctx.data_store, "_write", fail_booking)
    with pytest.raises(RuntimeError, match="injected failure"):
        ctx.booking_manager.request_booking(
            tourist, ctx.catalogue.get_listing(1), ("2026-12-15", "2026-12-17")
        )
    assert not ctx.data_store.find(Booking)
    assert not ctx.data_store.load(Tourist, tourist.entity_id).bookings
    assert (
        ctx.reservation_gateway.get_availability("R1", ("2026-12-15", "2026-12-17"))[
            "remaining_units"
        ]
        == 4
    )
    ctx.data_store.close()
