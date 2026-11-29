"""Booking domain rules and status history (Figure 3.2, PR6, DA2)."""

from datetime import date, datetime, timezone
from enum import Enum

from app.domain.entity import Entity
from app.domain.payment import Payment, money


class BookingStatus(Enum):
    HELD = "Held"
    AWAITING_PAYMENT = "AwaitingPayment"
    CONFIRMED = "Confirmed"
    EXPIRED = "Expired"
    CANCELLED = "Cancelled"


class Booking(Entity):
    """A reservation for one tourist, listing and date range."""

    _TRANSITIONS = {
        None: {BookingStatus.HELD},
        BookingStatus.HELD: {
            BookingStatus.AWAITING_PAYMENT,
            BookingStatus.CONFIRMED,
            BookingStatus.EXPIRED,
            BookingStatus.CANCELLED,
        },
        BookingStatus.AWAITING_PAYMENT: {
            BookingStatus.CONFIRMED,
            BookingStatus.EXPIRED,
            BookingStatus.CANCELLED,
        },
        BookingStatus.CONFIRMED: {BookingStatus.CANCELLED},
        BookingStatus.EXPIRED: set(),
        BookingStatus.CANCELLED: set(),
    }

    def __init__(
        self,
        booking_id,
        tourist_id,
        listing_id,
        date_range,
        tourist_email="",
        preferred_language="en",
    ):
        self._booking_id = booking_id
        self._tourist_id = tourist_id
        self._listing_id = listing_id
        self._tourist_email = tourist_email
        self._preferred_language = preferred_language
        self._status = None  # transient, not saved before the provider grants a hold
        self._status_history = []
        self._payments = []
        self._quote = {}
        self._hold_ref = None
        self._hold_expires_at = None
        self.change_dates(date_range)

    @property
    def entity_id(self):
        return self._booking_id

    @property
    def listing_id(self):
        return self._listing_id

    @property
    def tourist_id(self):
        return self._tourist_id

    @property
    def date_range(self):
        return self._date_range

    @property
    def status(self):
        return self._status

    @property
    def status_history(self):
        return [dict(item) for item in self._status_history]

    @property
    def hold_ref(self):
        return self._hold_ref

    @property
    def payments(self):
        return tuple(self._payments)

    @property
    def tourist_email(self):
        return self._tourist_email

    @property
    def preferred_language(self):
        return self._preferred_language

    @property
    def requires_payment(self):
        return self._quote.get("requires_payment", True)

    def change_dates(self, range):
        """Validate and change dates before a provider hold exists."""
        if self._status is not None:
            raise ValueError("Dates cannot change after a hold has been placed")
        start, end = (date.fromisoformat(str(d)) for d in range)
        if end <= start:
            raise ValueError("End date must be after start date")
        self._date_range = (start.isoformat(), end.isoformat())

    def record_hold(self, quote, ref, expiry):
        """Store the provider quote, hold reference and UTC expiry."""
        if self._status is not None or not ref or expiry.tzinfo is None:
            raise ValueError("Invalid hold")
        self._quote = {
            "price": str(money(quote["price"])),
            "cancellation_policy": quote.get("cancellation_policy", ""),
            "requires_payment": quote.get("requires_payment", True),
        }
        self._hold_ref = ref
        self._hold_expires_at = expiry.isoformat()
        self.change_status(BookingStatus.HELD)

    def amount_due(self):
        """Subtract successful payments from the quoted total."""
        if not self._quote:
            raise ValueError("Booking has no quote")
        if not self.requires_payment:
            return money(0)
        paid = sum((p.amount for p in self._payments if p.is_successful()), money(0))
        return max(money(0), money(self._quote["price"]) - paid)

    def change_status(self, new):
        """Enforce allowed transitions and append a timestamped history entry."""
        new = BookingStatus(new)
        if self._status == new:
            return
        if new not in self._TRANSITIONS[self._status]:
            raise ValueError("Invalid booking status transition")
        if new is BookingStatus.CONFIRMED and not self.is_paid_in_full():
            raise ValueError("Payment is still due")
        self._status = new
        self._status_history.append(
            {"status": new.value, "timestamp": datetime.now(timezone.utc).isoformat()}
        )

    def add_payment(self, p):
        """Associate one attempt with this booking without counting duplicates."""
        if p.booking_id != self.entity_id:
            raise ValueError("Payment belongs to another booking")
        if any(old.gateway_ref == p.gateway_ref for old in self._payments):
            return
        if self._status is not BookingStatus.AWAITING_PAYMENT:
            raise ValueError("Booking is not awaiting payment")
        self._payments.append(p)

    def is_paid_in_full(self):
        """Return whether the amount due in the system is zero."""
        return self.amount_due() == money(0)

    def hold_expired(self, now):
        """Determine whether an active hold has reached its expiry."""
        return self._status in (
            BookingStatus.HELD,
            BookingStatus.AWAITING_PAYMENT,
        ) and now >= datetime.fromisoformat(self._hold_expires_at)

    def to_dict(self):
        """Serialize references, dates, status history and payment snapshots."""
        if self._status is None:
            raise ValueError("Cannot persist a booking before a hold")
        return dict(
            booking_id=self.entity_id,
            tourist_id=self._tourist_id,
            listing_id=self._listing_id,
            date_range=list(self.date_range),
            tourist_email=self.tourist_email,
            preferred_language=self.preferred_language,
            quote=dict(self._quote),
            hold_ref=self.hold_ref,
            hold_expires_at=self._hold_expires_at,
            status=self.status.value,
            status_history=self.status_history,
            payments=[p.to_dict() for p in self.payments],
        )

    @classmethod
    def from_dict(cls, data):
        """Restore a booking using the shared Entity serialization contract."""
        b = cls(
            data["booking_id"],
            data["tourist_id"],
            data["listing_id"],
            data["date_range"],
            data["tourist_email"],
            data["preferred_language"],
        )
        b._quote = dict(data["quote"])
        b._hold_ref = data["hold_ref"]
        b._hold_expires_at = data["hold_expires_at"]
        b._status = BookingStatus(data["status"])
        b._status_history = [dict(x) for x in data["status_history"]]
        b._payments = [Payment.from_dict(x) for x in data["payments"]]
        return b
