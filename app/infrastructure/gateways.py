"""Abstract gateways to external services, with simulated versions (SP2, C10).

Managers depend only on the abstract classes, so a real service can replace a
simulated one without changing any manager.
"""

import hashlib
import hmac
import json
import uuid
from abc import ABC, abstractmethod
from datetime import date, datetime, timedelta, timezone
from threading import RLock
from typing import List, Set

from app.infrastructure.reservation_record import ReservationRecord


# ---------------------------------------------------------------- abstract
class PaymentGateway(ABC):
    """Hosted payment page and signed outcome notifications (A3, S4, DA4)."""

    @abstractmethod
    def open_hosted_page(self, amount: float, booking_ref: str) -> str:
        """Return the link of the external page where the tourist pays."""

    @abstractmethod
    def verify_signature(self, payload: dict) -> bool:
        """Return True if the notification really came from the payment service."""


class ReservationGateway(ABC):
    """The provider's reservation system, the source of truth for availability (DA1)."""

    @abstractmethod
    def get_availability(self, reservation_ref: str, dates: tuple) -> dict:
        """Return {"available": bool, "price": float, "cancellation_policy": str}."""

    @abstractmethod
    def place_hold(self, reservation_ref: str, dates: tuple) -> str:
        """Place a provisional hold and return its hold reference."""

    @abstractmethod
    def confirm_hold(self, hold_ref: str) -> bool:
        """Turn a hold into a confirmed reservation."""

    @abstractmethod
    def release_hold(self, hold_ref: str) -> None:
        """Give a hold back (for example when it expires)."""


class EmailGateway(ABC):
    """Sends emails to tourists, providers and staff."""

    @abstractmethod
    def send(self, address: str, language: str, subject: str, body: str) -> None:
        """Send one email."""


class IdentityGateway(ABC):
    """External sign-in service for tourists (A4)."""

    @abstractmethod
    def authenticate(self, token: str) -> dict:
        """Return {"identity": str, "email": str, "name": str} for a valid token."""


# --------------------------------------------------------------- simulated
class SimulatedPaymentGateway(PaymentGateway):
    """Signs and verifies notifications with a shared secret."""

    def __init__(self, secret: str):
        self._secret = secret.encode()

    def open_hosted_page(self, amount: float, booking_ref: str) -> str:
        return f"/simulated-payment/{booking_ref}?amount={amount:.2f}"

    def sign(self, payload: dict) -> str:
        """Create the signature the real service would add (used by tests and demos)."""
        body = json.dumps(
            {k: v for k, v in payload.items() if k != "signature"}, sort_keys=True
        )
        return hmac.new(self._secret, body.encode(), hashlib.sha256).hexdigest()

    def verify_signature(self, payload: dict) -> bool:
        return hmac.compare_digest(
            self.sign(payload), str(payload.get("signature", ""))
        )


class SimulatedReservationGateway(ReservationGateway):
    """Configurable unit capacity per provider reference, with half-open date ranges.

    Use the shared DataStore for restart persistence; standalone tests may use
    in-memory records. A single application process owns this simulator.
    """

    def __init__(self, default_price: float = 180.0, data_store=None, hold_minutes=15):
        if hold_minutes <= 0:
            raise ValueError("Hold duration must be positive")
        self._default_price = default_price
        self._store = data_store
        self._hold_minutes = hold_minutes
        self.blocked_dates: Set[str] = set()
        self.blocked_dates_by_ref: dict[str, set[str]] = {}
        self._holds = {}
        self._capacities: dict[str, int] = {}
        self._lock = RLock()

    @staticmethod
    def _dates(dates):
        start, end = (date.fromisoformat(str(d)) for d in dates)
        if end <= start:
            raise ValueError("End date must be after start date")
        return start.isoformat(), end.isoformat()

    def _records(self):
        return (
            self._store.find(ReservationRecord)
            if self._store is not None
            else list(self._holds.values())
        )

    def _get(self, ref):
        return (
            self._store.load(ReservationRecord, ref)
            if self._store is not None
            else self._holds.get(ref)
        )

    def _save(self, record):
        if self._store is not None:
            self._store.save(record)
        else:
            self._holds[record.hold_ref] = record

    def set_capacity(self, reservation_ref: str, units: int) -> None:
        """Configure the number of interchangeable units available each night."""
        if isinstance(units, bool) or not isinstance(units, int) or units < 0:
            raise ValueError("Reservation capacity must be a non-negative integer")
        with self._lock:
            self._capacities[reservation_ref] = units

    def _remaining(self, ref, start, end, now):
        # Sweep overlapping reservation boundaries to find peak simultaneous use.
        blocked_dates = self.blocked_dates | self.blocked_dates_by_ref.get(ref, set())
        if any(start <= blocked < end for blocked in blocked_dates):
            return 0
        events = {}
        for record in self._records():
            if (
                record.reservation_ref != ref
                or record.expired(now)
                or record.status not in ("Held", "Confirmed")
                or not (start < record.end and record.start < end)
            ):
                continue
            arrival, departure = max(start, record.start), min(end, record.end)
            events[arrival] = events.get(arrival, 0) + 1
            events[departure] = events.get(departure, 0) - 1
        peak = active = 0
        for day in sorted(events):
            active += events[day]
            peak = max(peak, active)
        return max(0, self._capacities.get(ref, 1) - peak)

    def _available(self, ref, start, end, now):
        return self._remaining(ref, start, end, now) > 0

    def get_availability(self, reservation_ref: str, dates: tuple) -> dict:
        start, end = self._dates(dates)
        with self._lock:
            remaining = self._remaining(
                reservation_ref, start, end, datetime.now(timezone.utc)
            )
        return {
            "available": remaining > 0,
            "remaining_units": remaining,
            "price": self._default_price,
            "cancellation_policy": "Free cancellation up to 48 hours before",
        }

    def place_hold(self, reservation_ref: str, dates: tuple) -> str:
        start, end = self._dates(dates)
        with self._lock:
            now = datetime.now(timezone.utc)
            # Recheck inside the lock: a previous availability result is not a guarantee.
            if not self._available(reservation_ref, start, end, now):
                return ""
            ref = "HOLD-" + uuid.uuid4().hex
            self._save(
                ReservationRecord(
                    ref,
                    reservation_ref,
                    start,
                    end,
                    (now + timedelta(minutes=self._hold_minutes)).isoformat(),
                )
            )
            return ref

    def hold_expiry(self, hold_ref):
        """Return the exact expiry used by the simulator for this hold."""
        with self._lock:
            record = self._get(hold_ref)
            return datetime.fromisoformat(record.expires_at) if record else None

    def confirm_hold(self, hold_ref: str) -> bool:
        with self._lock:
            record = self._get(hold_ref)
            if record is None or record.expired(datetime.now(timezone.utc)):
                return False
            record.status = "Confirmed"
            self._save(record)
            return True

    def supports_atomic_confirmation(self, data_store) -> bool:
        """Only the local simulator sharing this exact store can commit atomically."""
        return self._store is not None and self._store is data_store

    def confirm_with_records(self, hold_ref, objects, data_store) -> bool:
        """Commit the reservation and related entities in a single SQLite transaction."""
        if not self.supports_atomic_confirmation(data_store):
            raise ValueError("Atomic confirmation requires the shared data store")
        with self._lock:
            record = self._get(hold_ref)
            if record is None or record.expired(datetime.now(timezone.utc)):
                return False
            record.status = "Confirmed"
            data_store.save_together([record, *objects])
            return True

    def release_hold(self, hold_ref: str) -> None:
        with self._lock:
            if self._store is not None:
                self._store.delete(ReservationRecord, hold_ref)
            else:
                self._holds.pop(hold_ref, None)

    def restore_booking(self, booking, reservation_ref):
        """Recover simulator records for bookings saved before this upgrade.

        The booking is authoritative for this local simulator at startup.
        No external provider operation is performed.
        """
        data = booking.to_dict()
        with self._lock:
            if data["status"] in ("Expired", "Cancelled"):
                self.release_hold(booking.hold_ref)
                return
            if booking.hold_expired(datetime.now(timezone.utc)):
                self.release_hold(booking.hold_ref)
                return
            start, end = booking.date_range
            self._save(
                ReservationRecord(
                    booking.hold_ref,
                    reservation_ref,
                    start,
                    end,
                    data["hold_expires_at"],
                    "Confirmed" if data["status"] == "Confirmed" else "Held",
                )
            )


class SimulatedEmailGateway(EmailGateway):
    """Keeps sent emails in a list so pages and tests can show them."""

    def __init__(self):
        self.outbox: List[dict] = []

    def send(self, address: str, language: str, subject: str, body: str) -> None:
        self.outbox.append(
            {"to": address, "language": language, "subject": subject, "body": body}
        )


class SimulatedIdentityGateway(IdentityGateway):
    """Accepts tokens of the form "name:email", for example "Aisha:aisha@example.com"."""

    def authenticate(self, token: str) -> dict:
        name, _, email = token.partition(":")
        if not name or not email:
            raise ValueError("Invalid sign-in token")
        return {"identity": email, "email": email, "name": name}
