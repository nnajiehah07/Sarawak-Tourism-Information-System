"""Booking application service. Manager signatures are proposed for team review."""
from datetime import datetime, timedelta, timezone
from threading import RLock
from uuid import uuid4

from app.domain.booking import Booking, BookingStatus


class BookingManager:
    """Coordinate the provider reservation service and booking persistence."""

    def __init__(self, reservation_gateway, catalogue, data_store, hold_minutes=15,
                 email_gateway=None):
        self._reservation_gateway = reservation_gateway
        self._catalogue = catalogue
        self._data_store = data_store
        self._hold_minutes = hold_minutes
        self._email_gateway = email_gateway
        self._lock = RLock()  # shared with PaymentManager within this process

    @property
    def lock(self):
        return self._lock

    def request_booking(self, tourist, listing, dates):
        """Validate a request and place a hold only if the provider has availability."""
        if not listing.is_visible() or not listing.is_bookable():
            raise ValueError('Listing is not bookable')
        booking = Booking(uuid4().hex, tourist.entity_id, listing.entity_id, dates,
                          tourist.email, tourist.preferred_language)
        # reservation_ref is the proposed public property of bookable listings.
        ref = listing.reservation_ref
        with self.lock:
            quote = self._reservation_gateway.get_availability(ref, booking.date_range)
            if not quote['available']:
                # This optional catalogue method still needs agreement with its owner.
                suggest = getattr(self._catalogue, 'suggest_similar_listings', None)
                return {'available': False, 'alternatives': suggest(listing, dates) if suggest else []}
            hold = self._reservation_gateway.place_hold(ref, booking.date_range)
            if not hold:
                return {'available': False, 'alternatives': []}
            try:
                booking.record_hold(quote, hold, datetime.now(timezone.utc)
                                    + timedelta(minutes=self._hold_minutes))
                self._data_store.save(booking)
            except Exception:
                self._reservation_gateway.release_hold(hold)
                raise
            if not booking.requires_payment:
                self.confirm_reservation(booking)
                self._data_store.save(booking)
                if self._email_gateway:
                    self._email_gateway.send(booking.tourist_email, booking.preferred_language,
                                             'Booking confirmed', booking.entity_id)
            return {'available': True, 'booking': booking}

    def confirm_reservation(self, booking):
        """Confirm a paid, live hold; caller persists the changed booking."""
        with self.lock:
            if booking.status is BookingStatus.CONFIRMED:
                return
            if (booking.status not in (BookingStatus.HELD, BookingStatus.AWAITING_PAYMENT)
                    or booking.hold_expired(datetime.now(timezone.utc))
                    or not booking.is_paid_in_full()):
                raise ValueError('Booking cannot be confirmed')
            if not self._reservation_gateway.confirm_hold(booking.hold_ref):
                raise RuntimeError('Provider could not confirm hold')
            booking.change_status(BookingStatus.CONFIRMED)

    def release_expired_holds(self, now=None):
        """Release expired holds; invoked periodically by SystemBootstrapper."""
        now = now or datetime.now(timezone.utc)
        with self.lock:
            expired = self._data_store.find(Booking, lambda b: b.hold_expired(now))
            for booking in expired:
                self._reservation_gateway.release_hold(booking.hold_ref)
                booking.change_status(BookingStatus.EXPIRED)
                self._data_store.save(booking)
            return len(expired)
