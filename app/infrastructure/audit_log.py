"""AuditLog: record of every listing change and staff decision (S5).

Entries are kept for at least 12 months; this prototype never deletes them.

Coding standard: PEP 8 (https://peps.python.org/pep-0008/) with PEP 257
docstrings (https://peps.python.org/pep-0257/).
"""

import uuid
from datetime import datetime
from typing import List, Optional

from app.domain.entity import Entity


class AuditEntry(Entity):
    """One line of the audit log: who did what, when, and the values."""

    def __init__(
        self,
        staff_id: str,
        action: str,
        target: str,
        before: Optional[dict] = None,
        after: Optional[dict] = None,
        recorded_at: Optional[datetime] = None,
        entry_id: Optional[str] = None,
    ):
        self._entry_id = entry_id or "A-" + uuid.uuid4().hex[:10]
        self._staff_id = staff_id
        self._action = action
        self._target = target
        self._before = dict(before or {})
        self._after = dict(after or {})
        self._recorded_at = recorded_at or datetime.now()

    @property
    def entity_id(self) -> str:
        return self._entry_id

    @property
    def staff_id(self) -> str:
        return self._staff_id

    @property
    def action(self) -> str:
        return self._action

    @property
    def target(self) -> str:
        return self._target

    @property
    def before(self) -> dict:
        return dict(self._before)

    @property
    def after(self) -> dict:
        return dict(self._after)

    @property
    def recorded_at(self) -> datetime:
        return self._recorded_at

    def to_dict(self) -> dict:
        return {
            "entry_id": self._entry_id,
            "staff_id": self._staff_id,
            "action": self._action,
            "target": self._target,
            "before": self._before,
            "after": self._after,
            "recorded_at": self._recorded_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AuditEntry":
        return cls(
            staff_id=data["staff_id"],
            action=data["action"],
            target=data["target"],
            before=data.get("before"),
            after=data.get("after"),
            recorded_at=datetime.fromisoformat(data["recorded_at"]),
            entry_id=data["entry_id"],
        )


class AuditLog:
    """Records entries through DataStore and returns them newest first."""

    def __init__(self, data_store):
        self._store = data_store

    def record(
        self,
        staff_id: str,
        action: str,
        target: str,
        before: Optional[dict] = None,
        after: Optional[dict] = None,
    ) -> AuditEntry:
        """Record one change or decision with the staff member responsible."""
        if not staff_id:
            raise ValueError("Every audit entry needs a staff member (S5).")
        entry = AuditEntry(staff_id, action, target, before, after)
        self._store.save(entry)
        return entry

    def entries(
        self, target: Optional[str] = None, limit: Optional[int] = None
    ) -> List[AuditEntry]:
        """Return entries, newest first, optionally only for one target."""
        found = self._store.find(
            AuditEntry, lambda e: target is None or e.target == target
        )
        found.sort(key=lambda e: e.recorded_at, reverse=True)
        return found[:limit] if limit else found
