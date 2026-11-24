"""Abstract gateways to external services, with simulated versions (SP2, C10).

Managers depend only on the abstract classes, so a real service can replace a
simulated one without changing any manager.
"""
import hashlib
import hmac
import json
import uuid
from abc import ABC, abstractmethod
from typing import Dict, List, Set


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
        body = json.dumps({k: v for k, v in payload.items() if k != "signature"}, sort_keys=True)
        return hmac.new(self._secret, body.encode(), hashlib.sha256).hexdigest()

    def verify_signature(self, payload: dict) -> bool:
        return hmac.compare_digest(self.sign(payload), str(payload.get("signature", "")))


class SimulatedReservationGateway(ReservationGateway):
    """In-memory reservation system. Dates listed in blocked_dates are unavailable."""

    def __init__(self, default_price: float = 180.0):
        self._default_price = default_price
        self.blocked_dates: Set[str] = set()   # ISO dates, set by demo data or tests
        self._holds: Dict[str, str] = {}       # hold_ref -> "Held" or "Confirmed"

    def get_availability(self, reservation_ref: str, dates: tuple) -> dict:
        start, end = dates
        available = not (str(start) in self.blocked_dates or str(end) in self.blocked_dates)
        return {"available": available, "price": self._default_price,
                "cancellation_policy": "Free cancellation up to 48 hours before"}

    def place_hold(self, reservation_ref: str, dates: tuple) -> str:
        hold_ref = "HOLD-" + uuid.uuid4().hex[:8]
        self._holds[hold_ref] = "Held"
        return hold_ref

    def confirm_hold(self, hold_ref: str) -> bool:
        if hold_ref not in self._holds:
            return False
        self._holds[hold_ref] = "Confirmed"
        return True

    def release_hold(self, hold_ref: str) -> None:
        self._holds.pop(hold_ref, None)


class SimulatedEmailGateway(EmailGateway):
    """Keeps sent emails in a list so pages and tests can show them."""

    def __init__(self):
        self.outbox: List[dict] = []

    def send(self, address: str, language: str, subject: str, body: str) -> None:
        self.outbox.append({"to": address, "language": language, "subject": subject, "body": body})


class SimulatedIdentityGateway(IdentityGateway):
    """Accepts tokens of the form "name:email", for example "Aisha:aisha@example.com"."""

    def authenticate(self, token: str) -> dict:
        name, _, email = token.partition(":")
        if not name or not email:
            raise ValueError("Invalid sign-in token")
        return {"identity": email, "email": email, "name": name}
