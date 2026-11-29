"""Booking application service. Manager signatures are proposed for team review."""

from datetime import datetime, timedelta, timezone
from threading import RLock
from uuid import uuid4

from app.domain.booking import Booking, BookingStatus
from app.domain.tourist import Tourist


class BookingManager:
    """Coordinate the provider reservation service and booking persistence."""

    def __init__(
        self,
        reservation_gateway,
        catalogue,
        data_store,
        hold_minutes=15,
        email_gateway=None,
    ):
        self._reservation_gateway = reservation_gateway
        self._catalogue = catalogue
        self._data_store = data_store
        self._hold_minutes = hold_minutes
        self._email_gateway = email_gateway
        self._lock = RLock()  # shared with PaymentManager within this process

    @property
    def lock(self):
        return self._lock

    def request_booking(self, tourist, listing, dates, *, receipt_language=None):
        """Validate a request and place a hold only if the provider has availability."""
        if (
            not listing.is_visible()
            or not getattr(listing, "is_bookable", lambda: False)()
        ):
            raise ValueError("Listing is not bookable")
        listing_id = getattr(listing, "listing_id", getattr(listing, "entity_id", None))
        if listing_id is None:
            raise ValueError("Missing listing identifier")
        booking = Booking(
            uuid4().hex,
            tourist.entity_id,
            listing_id,
            dates,
            tourist.email,
            receipt_language or tourist.preferred_language,
        )
        # reservation_ref is the proposed public property of bookable listings.
        ref = listing.reservation_ref
        with self.lock:
            self.release_expired_holds()
            # The provider simulator owns inventory; use existing listing capacity.
            self.configure_capacity(listing)
            quote = self._reservation_gateway.get_availability(ref, booking.date_range)
            if not quote["available"]:
                return {
                    "available": False,
                    "alternatives": self._alternatives(listing, booking.date_range),
                }
            hold = self._reservation_gateway.place_hold(ref, booking.date_range)
            if not hold:
                return {
                    "available": False,
                    "alternatives": self._alternatives(listing, booking.date_range),
                }
            try:
                # Use the provider simulator deadline when exposed, so both
                # reservation and booking expire at the same instant.
                expiry = getattr(
                    self._reservation_gateway, "hold_expiry", lambda _: None
                )(hold)
                booking.record_hold(
                    quote,
                    hold,
                    expiry
                    or (
                        datetime.now(timezone.utc)
                        + timedelta(minutes=self._hold_minutes)
                    ),
                )
                if isinstance(tourist, Tourist):
                    account = self._data_store.load(Tourist, tourist.entity_id)
                    if account is None:
                        raise ValueError("Tourist account no longer exists")
                    account.add_booking(booking.entity_id)
                    self._data_store.save_together([account, booking])
                else:
                    self._data_store.save(booking)
            except Exception:
                self._reservation_gateway.release_hold(hold)
                raise
            if not booking.requires_payment:
                booking = self.confirm_reservation(booking, persist=True)
                if self._email_gateway:
                    self._email_gateway.send(
                        booking.tourist_email,
                        booking.preferred_language,
                        "Booking confirmed",
                        booking.entity_id,
                    )
            return {"available": True, "booking": booking}

    def configure_capacity(self, listing):
        """Sync accommodation units without changing the listing interface."""
        configure = getattr(self._reservation_gateway, "set_capacity", None)
        if configure and getattr(listing, "reservation_ref", None):
            configure(listing.reservation_ref, getattr(listing, "units", 1))

    def _alternatives(self, listing, dates):
        """Find other bookable listings in the same category; recheck the provider."""
        if not hasattr(self._catalogue, "find_listings") or not hasattr(
            listing, "category"
        ):
            suggest = getattr(self._catalogue, "suggest_similar_listings", None)
            return suggest(listing, dates) if suggest else []
        from app.services.listing_catalogue import SearchCriteria

        candidates, _ = self._catalogue.find_listings(
            SearchCriteria(category=listing.category)
        )
        alternatives = []
        for candidate in candidates:
            if (
                candidate.listing_id == listing.listing_id
                or not getattr(candidate, "is_bookable", lambda: False)()
                or candidate.reservation_ref == listing.reservation_ref
            ):
                continue
            self.configure_capacity(candidate)
            if self._reservation_gateway.get_availability(
                candidate.reservation_ref, dates
            )["available"]:
                alternatives.append(candidate)
                if len(alternatives) == 4:
                    break
        return alternatives

    def confirm_reservation(self, booking, *, persist=False, related=()):
        """Confirm a live paid hold; optionally persist related records atomically."""
        with self.lock:
            if booking.status is BookingStatus.CONFIRMED:
                return booking
            if (
                booking.status
                not in (BookingStatus.HELD, BookingStatus.AWAITING_PAYMENT)
                or booking.hold_expired(datetime.now(timezone.utc))
                or not booking.is_paid_in_full()
            ):
                raise ValueError("Booking cannot be confirmed")
            gateway = self._reservation_gateway
            atomic = getattr(gateway, "supports_atomic_confirmation", lambda _: False)
            if persist and atomic(self._data_store):
                # Mutate a copy: the caller's object stays unchanged if saving fails.
                confirmed = Booking.from_dict(booking.to_dict())
                confirmed.change_status(BookingStatus.CONFIRMED)
                if not gateway.confirm_with_records(
                    booking.hold_ref, [*related, confirmed], self._data_store
                ):
                    raise RuntimeError("Provider could not confirm hold")
                return confirmed
            else:
                # For external gateways the provider operation is not transactional.
                if not gateway.confirm_hold(booking.hold_ref):
                    raise RuntimeError("Provider could not confirm hold")
                booking.change_status(BookingStatus.CONFIRMED)
                if persist:
                    self._data_store.save_together([*related, booking])
                return booking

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
