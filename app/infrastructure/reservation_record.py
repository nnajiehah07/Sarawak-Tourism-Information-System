"""Persistent state of a simulated provider reservation (not a real reservation)."""

from dataclasses import asdict, dataclass
from datetime import datetime

from app.domain.entity import Entity


@dataclass
class ReservationRecord(Entity):
    hold_ref: str
    reservation_ref: str
    start: str
    end: str
    expires_at: str
    status: str = "Held"

    @property
    def entity_id(self):
        return self.hold_ref

    def expired(self, now: datetime) -> bool:
        return self.status == "Held" and now >= datetime.fromisoformat(self.expires_at)

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        return cls(**data)
