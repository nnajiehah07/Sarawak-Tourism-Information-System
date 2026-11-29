"""Payment: record of one gateway outcome, without card details."""

from datetime import datetime, timezone
from decimal import Decimal

from app.domain.entity import Entity


def money(value):
    """Convert a non-negative amount to exact cents, rejecting fractional cents."""
    amount = Decimal(str(value))
    if (
        not amount.is_finite()
        or amount < 0
        or amount != amount.quantize(Decimal("0.01"))
    ):
        raise ValueError("Invalid monetary amount")
    return amount.quantize(Decimal("0.01"))


class Payment(Entity):
    """One successful or declined payment attempt for a booking."""

    def __init__(
        self, payment_id, booking_id, amount, outcome, gateway_ref, timestamp=None
    ):
        if not payment_id or not booking_id or not gateway_ref:
            raise ValueError("Payment, booking and gateway references are required")
        if outcome not in ("paid", "declined"):
            raise ValueError("Unknown payment outcome")
        self._payment_id = payment_id
        self._booking_id = booking_id
        self._amount = money(amount)
        self._outcome = outcome
        self._gateway_ref = gateway_ref
        self._timestamp = timestamp or datetime.now(timezone.utc).isoformat()

    @property
    def entity_id(self):
        return self._payment_id

    @property
    def booking_id(self):
        return self._booking_id

    @property
    def amount(self):
        return self._amount

    @property
    def gateway_ref(self):
        return self._gateway_ref

    def is_successful(self):
        """Return whether this attempt was paid."""
        return self._outcome == "paid"

    def to_dict(self):
        """Serialize only the permitted payment data."""
        return dict(
            payment_id=self.entity_id,
            booking_id=self.booking_id,
            amount=str(self.amount),
            outcome=self._outcome,
            gateway_ref=self.gateway_ref,
            timestamp=self._timestamp,
        )

    @classmethod
    def from_dict(cls, data):
        """Restore a saved attempt."""
        return cls(**data)
