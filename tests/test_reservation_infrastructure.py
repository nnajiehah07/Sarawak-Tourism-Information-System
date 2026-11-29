"""Reservation conflicts, persisted holds and periodic expiry regression tests."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Event
from types import SimpleNamespace

from app.bootstrap import SystemBootstrapper
from app.config import AppConfig
from app.domain.booking import Booking, BookingStatus
from app.domain.payment import Payment
from app.infrastructure.data_store import DataStore
from app.infrastructure.gateways import SimulatedReservationGateway
from app.infrastructure.reservation_record import ReservationRecord

DATES = ("2026-12-15", "2026-12-17")


def test_interior_blocked_date_and_checkout():
    gateway = SimulatedReservationGateway()
    gateway.blocked_dates.add("2026-12-16")
    assert not gateway.get_availability("R1", ("2026-12-15", "2026-12-18"))["available"]
    assert gateway.get_availability("R1", ("2026-12-15", "2026-12-16"))["available"]
    assert not gateway.place_hold("R1", DATES)


def test_conflict_is_rechecked_and_scoped_to_reference():
    gateway = SimulatedReservationGateway()
    hold = gateway.place_hold("R1", DATES)
    assert hold
    assert not gateway.place_hold("R1", ("2026-12-16", "2026-12-18"))
    assert gateway.place_hold("R2", DATES)
    assert gateway.place_hold("R1", ("2026-12-17", "2026-12-18"))
    assert gateway.confirm_hold(hold)
    assert not gateway.get_availability("R1", DATES)["available"]
    gateway.release_hold(hold)
    assert gateway.get_availability("R1", DATES)["available"]


def test_concurrent_holds_accept_one():
    gateway = SimulatedReservationGateway()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: gateway.place_hold("R1", DATES), range(8)))
    assert sum(bool(r) for r in results) == 1


def test_gateway_persists_and_rejects_expired_hold(tmp_path):
    path = str(tmp_path / "provider.db")
    store = DataStore(path)
    gateway = SimulatedReservationGateway(data_store=store)
    ref = gateway.place_hold("R1", DATES)
    store.close()
    store = DataStore(path)
    try:
        gateway = SimulatedReservationGateway(data_store=store)
        assert not gateway.get_availability("R1", DATES)["available"]
        record = store.load(ReservationRecord, ref)
        record.expires_at = (
            datetime.now(timezone.utc) - timedelta(seconds=1)
        ).isoformat()
        store.save(record)
        assert not gateway.confirm_hold(ref)
        assert gateway.get_availability("R1", DATES)["available"]
    finally:
        store.close()


def make_context(tmp_path):
    return SystemBootstrapper(
        AppConfig(db_path=str(tmp_path / "app.db"), hold_check_seconds=0.02)
    ).start()


def make_booking(ctx):
    tourist = SimpleNamespace(
        entity_id="T1", email="demo@example.com", preferred_language="en"
    )
    return ctx.booking_manager.request_booking(
        tourist, ctx.catalogue.get_listing(1), DATES
    )["booking"]


def test_booking_payment_survives_restart(tmp_path):
    ctx = make_context(tmp_path)
    booking = make_booking(ctx)
    ctx.payment_manager.start_payment(booking)
    ctx.data_store.close()
    ctx = make_context(tmp_path)
    try:
        assert (
            ctx.reservation_gateway.get_availability("R1", DATES)["remaining_units"]
            == 3
        )
        payload = dict(
            booking=booking.entity_id,
            gateway_ref="payment-restart",
            outcome="paid",
            amount=360,
        )
        payload["signature"] = ctx.payment_gateway.sign(payload)
        assert ctx.payment_manager.receive_outcome(payload) == "confirmed"
        assert (
            ctx.data_store.load(Booking, booking.entity_id).status
            is BookingStatus.CONFIRMED
        )
    finally:
        ctx.data_store.close()
    ctx = make_context(tmp_path)
    try:
        assert (
            ctx.reservation_gateway.get_availability("R1", DATES)["remaining_units"]
            == 3
        )
        assert ctx.payment_manager.receive_outcome(payload) == "duplicate"
        assert len(ctx.data_store.find(Payment)) == 1
        assert not ctx.email_gateway.outbox
    finally:
        ctx.data_store.close()


def test_legacy_booking_restored(tmp_path):
    ctx = make_context(tmp_path)
    booking = make_booking(ctx)
    ctx.data_store.delete(ReservationRecord, booking.hold_ref)
    ctx.data_store.close()
    ctx = make_context(tmp_path)
    try:
        assert ctx.data_store.load(ReservationRecord, booking.hold_ref).status == "Held"
        assert (
            ctx.reservation_gateway.get_availability("R1", DATES)["remaining_units"]
            == 3
        )
    finally:
        ctx.data_store.close()


def test_background_worker_expires_without_request(tmp_path, monkeypatch):
    ctx = make_context(tmp_path)
    worker = ctx.extras["hold_expiry_worker"]
    try:
        booking = make_booking(ctx)
        data = booking.to_dict()
        data["hold_expires_at"] = (
            datetime.now(timezone.utc) - timedelta(seconds=1)
        ).isoformat()
        ctx.data_store.save(Booking.from_dict(data))
        completed = Event()
        release = ctx.booking_manager.release_expired_holds

        def observe():
            release()
            completed.set()

        monkeypatch.setattr(ctx.booking_manager, "release_expired_holds", observe)
        worker.start()
        assert completed.wait(2)
        assert (
            ctx.data_store.load(Booking, booking.entity_id).status
            is BookingStatus.EXPIRED
        )
        assert ctx.reservation_gateway.get_availability("R1", DATES)["available"]
    finally:
        worker.stop()
        ctx.data_store.close()


def test_actual_catalogue_suggests_available_alternative(tmp_path):
    ctx = make_context(tmp_path)
    try:
        tourist = SimpleNamespace(
            entity_id="T1", email="demo@example.com", preferred_language="en"
        )
        result = ctx.booking_manager.request_booking(
            tourist, ctx.catalogue.get_listing(1), ("2026-12-12", "2026-12-14")
        )
        assert not result["available"]
        assert [listing.listing_id for listing in result["alternatives"]] == [2]
        assert not ctx.data_store.find(Booking)
    finally:
        ctx.data_store.close()
