"""Payment coordination using signed simulated gateway notifications."""

import logging
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4

from app.domain.booking import Booking, BookingStatus
from app.domain.payment import Payment, money


class PaymentManager:
    """Start hosted payments and record verified outcomes exactly once per reference."""

    def __init__(self, payment_gateway, booking_manager, data_store, email_gateway):
        self._payment_gateway = payment_gateway
        self._booking_manager = booking_manager
        self._data_store = data_store
        self._email_gateway = email_gateway

    def _load(self, booking_id):
        """Reload current persisted state instead of using a stale booking object."""
        booking = self._data_store.load(Booking, booking_id)
        if booking is None:
            raise ValueError("Unknown booking")
        return booking

    def start_payment(self, booking):
        """Open an external page for the current outstanding amount."""
        with self._booking_manager.lock:
            booking = self._load(booking.entity_id)
            if (
                booking.status
                not in (BookingStatus.HELD, BookingStatus.AWAITING_PAYMENT)
                or booking.hold_expired(datetime.now(timezone.utc))
                or booking.is_paid_in_full()
            ):
                raise ValueError("Booking cannot be paid")
            booking.change_status(BookingStatus.AWAITING_PAYMENT)
            self._data_store.save(booking)
            return self._payment_gateway.open_hosted_page(
                float(booking.amount_due()), booking.entity_id
            )

    def receive_outcome(self, payload):
        """Verify, deduplicate, record and confirm a full successful payment.

        Proposed payload: booking, gateway_ref, outcome, amount, signature.
        A reference uniquely identifies a final outcome for one payment attempt.
        """
        if not self._payment_gateway.verify_signature(payload):
            raise ValueError("Invalid payment signature")
        with self._booking_manager.lock:
            booking_id, ref = payload["booking"], payload["gateway_ref"]
            if not isinstance(ref, str) or not ref:
                raise ValueError("Missing gateway reference")
            previous = self._data_store.find(Payment, lambda p: p.gateway_ref == ref)
            if previous:
                p = previous[0]
                if (
                    p.booking_id != booking_id
                    or p.amount != money(payload["amount"])
                    or p.to_dict()["outcome"] != payload["outcome"]
                ):
                    raise ValueError("Conflicting duplicate notification")
                return "duplicate"
            booking = self._load(booking_id)
            if (
                booking.status is not BookingStatus.AWAITING_PAYMENT
                or booking.hold_expired(datetime.now(timezone.utc))
            ):
                raise ValueError(
                    "No live payable hold; manual reconciliation required for late payments"
                )
            if money(payload["amount"]) != booking.amount_due():
                raise ValueError("Amount does not match outstanding balance")
            payment = Payment(
                uuid4().hex, booking_id, payload["amount"], payload["outcome"], ref
            )
            booking.add_payment(payment)
            try:
                if payment.is_successful() and booking.is_paid_in_full():
                    self._booking_manager.confirm_reservation(
                        booking, persist=True, related=[payment]
                    )
                else:
                    self._data_store.save_together([payment, booking])
            except (sqlite3.Error, RuntimeError) as error:
                # With the shared SQLite simulator, none of the three records
                # has committed. The same signed notification can be replayed.
                logging.getLogger(__name__).exception("Payment outcome not completed")
                raise RuntimeError(
                    "Payment outcome could not be completed. "
                    "Replay the last notification before starting another payment."
                ) from error
            if payment.is_successful():
                try:
                    self._email_gateway.send(
                        booking.tourist_email,
                        booking.preferred_language,
                        "Payment receipt",
                        f"Booking {booking_id}: RM {payment.amount}",
                    )
                except Exception:
                    # A failed email must not make an already committed payment look failed.
                    logging.getLogger(__name__).exception(
                        "Receipt delivery failed for %s", booking_id
                    )
                return "confirmed"
            return "declined"
