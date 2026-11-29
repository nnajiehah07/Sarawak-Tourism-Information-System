"""DataStore: the only class that talks to the database (DA9, SP3)."""

import json
import sqlite3
from threading import RLock
from typing import Callable, Iterable, List, Optional, Type

from app.domain.entity import Entity


class DataStore:
    """Saves and loads Entity objects as JSON rows in SQLite.

    Each row is keyed by (class name, id). Other classes never use SQL; they call
    save, load, find or save_together.
    """

    def __init__(self, db_path: str):
        self._lock = RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS objects ("
            "type TEXT NOT NULL, id TEXT NOT NULL, data TEXT NOT NULL, "
            "PRIMARY KEY (type, id))"
        )
        self._conn.commit()

    def save(self, obj: Entity) -> None:
        """Insert or replace one object."""
        with self._lock, self._conn:
            self._write(obj)

    def save_together(self, objects: Iterable[Entity]) -> None:
        """Save several objects as one unit: all are saved or none are (C7, R4)."""
        with self._lock, self._conn:  # rolls back automatically if any write fails
            for obj in objects:
                self._write(obj)

    def load(self, cls: Type[Entity], entity_id: str) -> Optional[Entity]:
        """Return the object of the given class and id, or None."""
        with self._lock:
            row = self._conn.execute(
                "SELECT data FROM objects WHERE type = ? AND id = ?",
                (cls.__name__, entity_id),
            ).fetchone()
        return cls.from_dict(json.loads(row[0])) if row else None

    def find(
        self, cls: Type[Entity], predicate: Optional[Callable[[Entity], bool]] = None
    ) -> List[Entity]:
        """Return all objects of a class, optionally keeping those where predicate(obj) is True."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT data FROM objects WHERE type = ?", (cls.__name__,)
            ).fetchall()
        objects = [cls.from_dict(json.loads(r[0])) for r in rows]
        return [o for o in objects if predicate is None or predicate(o)]

    def delete(self, cls: Type[Entity], entity_id: str) -> None:
        """Remove one object (used for personal data deletion, S6)."""
        with self._lock, self._conn:
            self._conn.execute(
                "DELETE FROM objects WHERE type = ? AND id = ?",
                (cls.__name__, entity_id),
            )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _write(self, obj: Entity) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO objects (type, id, data) VALUES (?, ?, ?)",
            (type(obj).__name__, obj.entity_id, json.dumps(obj.to_dict())),
        )
