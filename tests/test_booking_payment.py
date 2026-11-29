"""Unit and Scenario 2 tests using the real shared store and simulated gateways."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.domain.booking import Booking, BookingStatus
from app.domain.payment import Payment
from app.infrastructure.data_store import DataStore
from app.infrastructure.gateways import (
    SimulatedEmailGateway,
    SimulatedPaymentGateway,
    SimulatedReservationGateway,
)
from app.services.booking_manager import BookingManager
from app.services.payment_manager import PaymentManager


class ListingStub:
    """Stand-in until the actual Accommodation class is ready."""

    entity_id = "L1"
    reservation_ref = "R1"

    def is_visible(self):
        return True

    def is_bookable(self):
        return True


class CatalogueStub:
    def suggest_similar_listings(self, listing, dates):
        return ["L2"]


class CountingGateway(SimulatedReservationGateway):
    def __init__(self):
        super().__init__(default_price=360)
        self.confirmations = 0

    def confirm_hold(self, ref):
        self.confirmations += 1
        return super().confirm_hold(ref)


@pytest.fixture
def system():
    store = DataStore(":memory:")
    reservations = CountingGateway()
    payments = SimulatedPaymentGateway("test-secret")
    email = SimulatedEmailGateway()
    booking_manager = BookingManager(reservations, CatalogueStub(), store, 15, email)
    payment_manager = PaymentManager(payments, booking_manager, store, email)
    tourist = SimpleNamespace(
        entity_id="T1", email="test@example.com", preferred_language="en"
    )
    yield SimpleNamespace(
        store=store,
        reservations=reservations,
        payments=payments,
        email=email,
        bm=booking_manager,
        pm=payment_manager,
        tourist=tourist,
        listing=ListingStub(),
    )
    store.close()


def book(s):
    return s.bm.request_booking(s.tourist, s.listing, ("2026-12-15", "2026-12-17"))[
        "booking"
    ]


def payload(s, booking, ref, outcome, amount=360):
    data = dict(
        booking=booking.entity_id, gateway_ref=ref, outcome=outcome, amount=amount
    )
    data["signature"] = s.payments.sign(data)
    return data


def test_invalid_dates():
    with pytest.raises(ValueError):
        Booking("B1", "T1", "L1", ("2026-12-17", "2026-12-15"))


def test_payment_serialization():
    p = Payment("P1", "B1", 360, "paid", "G1")
    assert Payment.from_dict(p.to_dict()).is_successful()
    assert set(p.to_dict()) == {
        "payment_id",
        "booking_id",
        "amount",
        "outcome",
        "gateway_ref",
        "timestamp",
    }


def test_scenario_2(system):
    s = system
    s.reservations.blocked_dates.add("2026-12-12")
    unavailable = s.bm.request_booking(
        s.tourist, s.listing, ("2026-12-12", "2026-12-14")
    )
    assert unavailable == {"available": False, "alternatives": ["L2"]}
    assert s.store.find(Booking) == []
    b = book(s)
    assert b.status is BookingStatus.HELD and b.amount_due() == 360
    assert "amount=360.00" in s.pm.start_payment(b)
    assert s.pm.receive_outcome(payload(s, b, "G1", "declined")) == "declined"
    assert s.store.load(Booking, b.entity_id).status is BookingStatus.AWAITING_PAYMENT
    assert s.store.load(Booking, b.entity_id).amount_due() == 360
    s.pm.start_payment(b)
    paid = payload(s, b, "G2", "paid")
    assert s.pm.receive_outcome(paid) == "confirmed"
    assert s.pm.receive_outcome(paid) == "duplicate"
    saved = s.store.load(Booking, b.entity_id)
    assert saved.status is BookingStatus.CONFIRMED and saved.is_paid_in_full()
    assert [x["status"] for x in saved.status_history] == [
        "Held",
        "AwaitingPayment",
        "Confirmed",
    ]
    assert len(s.store.find(Payment)) == len(saved.payments) == 2
    assert s.reservations.confirmations == len(s.email.outbox) == 1


def test_invalid_signature(system):
    b = book(system)
    system.pm.start_payment(b)
    data = payload(system, b, "G1", "paid")
    data["signature"] = "invalid"
    with pytest.raises(ValueError):
        system.pm.receive_outcome(data)
    assert system.store.find(Payment) == []


def test_wrong_amount(system):
    b = book(system)
    system.pm.start_payment(b)
    with pytest.raises(ValueError):
        system.pm.receive_outcome(payload(system, b, "G1", "paid", 1))
    assert system.store.find(Payment) == []


def test_expired_hold(system):
    b = book(system)
    assert (
        system.bm.release_expired_holds(
            datetime.now(timezone.utc) + timedelta(minutes=16)
        )
        == 1
    )
    expired = system.store.load(Booking, b.entity_id)
    assert expired.status is BookingStatus.EXPIRED
    with pytest.raises(ValueError):
        expired.change_status(BookingStatus.CONFIRMED)
    with pytest.raises(ValueError):
        system.pm.start_payment(b)


def test_no_online_payment(system, monkeypatch):
    original = system.reservations.get_availability
    monkeypatch.setattr(
        system.reservations,
        "get_availability",
        lambda ref, dates: dict(original(ref, dates), requires_payment=False),
    )
    b = book(system)
    assert b.status is BookingStatus.CONFIRMED
    assert len(system.email.outbox) == 1
    assert system.store.find(Payment) == []


def test_non_bookable_listing(system, monkeypatch):
    monkeypatch.setattr(system.listing, "is_bookable", lambda: False)
    with pytest.raises(ValueError):
        book(system)


def test_real_listings_and_overlapping_dates(system):
    from app.services.sample_listings import build_listings

    listings = build_listings()
    first = system.bm.request_booking(
        system.tourist, listings[0], ("2026-12-15", "2026-12-17")
    )
    assert first["booking"].listing_id == 1
    for _ in range(3):
        assert system.bm.request_booking(
            system.tourist, listings[0], ("2026-12-16", "2026-12-18")
        )["available"]
    assert not system.bm.request_booking(
        system.tourist, listings[0], ("2026-12-16", "2026-12-18")
    )["available"]
    assert system.bm.request_booking(
        system.tourist, listings[0], ("2026-12-17", "2026-12-18")
    )["available"]
    with pytest.raises(ValueError, match="not bookable"):
        system.bm.request_booking(
            system.tourist, listings[5], ("2026-12-15", "2026-12-17")
        )


def test_expired_booking_does_not_block_new_hold(system):
    b = book(system)
    system.bm.release_expired_holds(datetime.now(timezone.utc) + timedelta(minutes=16))
    assert system.store.load(Booking, b.entity_id).status is BookingStatus.EXPIRED
    assert book(system).status is BookingStatus.HELD
