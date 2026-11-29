"""ActivityLog: anonymous record of searches and listing views (DA8).

No personal identifiers are stored, only what was searched and when. The
counts are the input for activity reports (Task 6.2.2).

Coding standard: PEP 8 (https://peps.python.org/pep-0008/) with PEP 257
docstrings (https://peps.python.org/pep-0257/).
"""

import uuid
from collections import Counter
from datetime import datetime
from typing import Dict, Optional

from app.domain.entity import Entity


class ActivityEvent(Entity):
    """One anonymous search or view."""

    def __init__(
        self,
        kind: str,
        category: str,
        occurred_at: Optional[datetime] = None,
        event_id: Optional[str] = None,
    ):
        self._event_id = event_id or "E-" + uuid.uuid4().hex[:10]
        self._kind = kind
        self._category = category
        self._occurred_at = occurred_at or datetime.now()

    @property
    def entity_id(self) -> str:
        return self._event_id

    @property
    def kind(self) -> str:
        return self._kind

    @property
    def category(self) -> str:
        return self._category

    @property
    def occurred_at(self) -> datetime:
        return self._occurred_at

    def to_dict(self) -> dict:
        return {
            "event_id": self._event_id,
            "kind": self._kind,
            "category": self._category,
            "occurred_at": self._occurred_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ActivityEvent":
        return cls(
            data["kind"],
            data["category"],
            datetime.fromisoformat(data["occurred_at"]),
            data["event_id"],
        )


class ActivityLog:
    """Records searches and views and counts them by category."""

    def __init__(self, data_store):
        self._store = data_store

    def record_search(self, category=None) -> None:
        """Record a search. Called by ListingCatalogue with the category."""
        self._record("search", category)

    def record_view(self, category=None) -> None:
        """Record that a listing's page was viewed."""
        self._record("view", category)

    def counts(self, kind: str, since: Optional[datetime] = None) -> Dict[str, int]:
        """Count events of one kind per category, optionally since a time."""
        events = self._store.find(
            ActivityEvent,
            lambda e: e.kind == kind and (since is None or e.occurred_at >= since),
        )
        return dict(Counter(e.category for e in events))

    def _record(self, kind: str, category) -> None:
        name = getattr(category, "value", category) or "All"
        self._store.save(ActivityEvent(kind, str(name)))
