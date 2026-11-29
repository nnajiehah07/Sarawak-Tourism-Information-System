"""Base class for every object that DataStore can save and load."""

from abc import ABC, abstractmethod


class Entity(ABC):
    """A domain object with an id that can be turned into a dictionary and back.

    DataStore stores each entity as JSON under its class name and id, so every
    saved class only has to implement to_dict() and from_dict().
    """

    @property
    @abstractmethod
    def entity_id(self) -> str:
        """Unique id of this object within its class."""

    @abstractmethod
    def to_dict(self) -> dict:
        """Return the object's data as JSON-friendly values."""

    @classmethod
    @abstractmethod
    def from_dict(cls, data: dict) -> "Entity":
        """Rebuild an object from the dictionary produced by to_dict()."""
