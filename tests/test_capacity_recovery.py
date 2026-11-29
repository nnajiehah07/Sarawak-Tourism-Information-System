"""Capacity and atomic payment confirmation regression tests."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import sqlite3
from types import SimpleNamespace

import pytest

from app.bootstrap import SystemBootstrapper
from app.config import AppConfig
from app.domain.booking import Booking, BookingStatus
from app.domain.payment import Payment
from app.infrastructure.gateways import SimulatedReservationGateway
from app.infrastructure.reservation_record import ReservationRecord

DATES = ("2026-12-15", "2026-12-17")


@pytest.fixture
def ctx(tmp_path):
    context = SystemBootstrapper(
        AppConfig(db_path=str(tmp_path / "capacity.db"))
    ).start()
    yield context
    context.data_store.close()


def reserve(ctx, number=1):
    tourist = SimpleNamespace(
        entity_id=f"T{number}", email="demo@example.com", preferred_language="en"
    )
    return ctx.booking_manager.request_booking(
        tourist, ctx.catalogue.get_listing(1), DATES
    )


def signed(ctx, booking, ref="test-paid"):
    data = dict(booking=booking.entity_id, gateway_ref=ref, outcome="paid", amount=360)
    data["signature"] = ctx.payment_gateway.sign(data)
    return data


def test_four_units_then_full(ctx):
    gateway = ctx.reservation_gateway
    assert gateway.get_availability("R1", DATES)["remaining_units"] == 4
    for number in range(4):
        assert reserve(ctx, number)["available"]
        assert gateway.get_availability("R1", DATES)["remaining_units"] == 3 - number
    result = reserve(ctx, 5)
    assert not result["available"]
    assert [x.listing_id for x in result["alternatives"]] == [2]
    assert len(ctx.data_store.find(Booking)) == 4


def test_concurrent_capacity(ctx):
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda i: reserve(ctx, i), range(8)))
    assert sum(r["available"] for r in results) == 4
    assert len(ctx.data_store.find(ReservationRecord)) == 4


def test_capacity_counts_peak_not_total_overlaps():
    gateway = SimulatedReservationGateway()
    gateway.set_capacity("R1", 2)
    assert gateway.place_hold("R1", ("2026-12-15", "2026-12-16"))
    assert gateway.place_hold("R1", ("2026-12-16", "2026-12-17"))
    assert gateway.get_availability("R1", DATES)["remaining_units"] == 1
    assert gateway.place_hold("R1", DATES)
    assert not gateway.place_hold("R1", DATES)
    assert gateway.place_hold("R1", ("2026-12-17", "2026-12-18"))


def test_expiry_reopens_capacity(ctx):
    bookings = [reserve(ctx, i)["booking"] for i in range(4)]
    now = datetime.now(timezone.utc)
    first = bookings[0].to_dict()
    first["hold_expires_at"] = (now - timedelta(seconds=1)).isoformat()
    ctx.data_store.save(Booking.from_dict(first))
    assert ctx.booking_manager.release_expired_holds(now) == 1
    assert reserve(ctx, 5)["available"]
    assert not reserve(ctx, 6)["available"]


def test_atomic_rollback_and_retry(ctx, monkeypatch):
    booking = reserve(ctx)["booking"]
    ctx.payment_manager.start_payment(booking)
    notification = signed(ctx, booking)
    original = ctx.data_store._write

    def broken(obj):
        # Fail on the final write, after reservation and payment writes.
        if isinstance(obj, Booking):
            raise sqlite3.OperationalError("injected failure")
        return original(obj)

    monkeypatch.setattr(ctx.data_store, "_write", broken)
    with pytest.raises(RuntimeError, match="Replay the last notification"):
        ctx.payment_manager.receive_outcome(notification)
    assert ctx.data_store.load(ReservationRecord, booking.hold_ref).status == "Held"
    assert (
        ctx.data_store.load(Booking, booking.entity_id).status
        is BookingStatus.AWAITING_PAYMENT
    )
    assert not ctx.data_store.find(Payment)
    assert not ctx.email_gateway.outbox
    monkeypatch.setattr(ctx.data_store, "_write", original)
    assert ctx.payment_manager.receive_outcome(notification) == "confirmed"
    assert ctx.payment_manager.receive_outcome(notification) == "duplicate"
    assert (
        ctx.data_store.load(ReservationRecord, booking.hold_ref).status == "Confirmed"
    )
    assert (
        ctx.data_store.load(Booking, booking.entity_id).status
        is BookingStatus.CONFIRMED
    )
    assert len(ctx.data_store.find(Payment)) == len(ctx.email_gateway.outbox) == 1


def test_receipt_failure_does_not_reverse_payment(ctx, monkeypatch):
    booking = reserve(ctx)["booking"]
    ctx.payment_manager.start_payment(booking)
    notification = signed(ctx, booking)

    def fail(*args):
        raise RuntimeError("email unavailable")

    monkeypatch.setattr(ctx.email_gateway, "send", fail)
    assert ctx.payment_manager.receive_outcome(notification) == "confirmed"
    assert ctx.payment_manager.receive_outcome(notification) == "duplicate"
    assert len(ctx.data_store.find(Payment)) == 1
    assert (
        ctx.data_store.load(Booking, booking.entity_id).status
        is BookingStatus.CONFIRMED
    )


def test_capacity_restored_after_restart(tmp_path):
    config = AppConfig(db_path=str(tmp_path / "restart.db"))
    first = SystemBootstrapper(config).start()
    for i in range(3):
        reserve(first, i)
    first.data_store.close()
    second = SystemBootstrapper(config).start()
    try:
        assert (
            second.reservation_gateway.get_availability("R1", DATES)["remaining_units"]
            == 1
        )
        assert reserve(second, 4)["available"]
        assert not reserve(second, 5)["available"]
    finally:
        second.data_store.close()
