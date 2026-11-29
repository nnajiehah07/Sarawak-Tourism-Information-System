"""UserAccount: abstract parent of Tourist and StaffMember (change C1)."""

from abc import ABC

from app.domain.entity import Entity


class UserAccount(Entity, ABC):
    """Identity data shared by every signed-in person.

    Tourist and StaffMember (owner: Muzamil) extend this class and add their own
    data. They must extend to_dict() and from_dict() with their extra fields.
    """

    def __init__(
        self, user_id: str, name: str, email: str, preferred_language: str = "en"
    ):
        self._user_id = user_id
        self._name = name
        self._email = email
        self._preferred_language = preferred_language  # "en", "ms" or "zh"

    @property
    def entity_id(self) -> str:
        return self._user_id

    @property
    def name(self) -> str:
        return self._name

    @property
    def email(self) -> str:
        return self._email

    @property
    def preferred_language(self) -> str:
        return self._preferred_language

    def display_name(self) -> str:
        """Name shown on pages and in emails."""
        return self._name

    def to_dict(self) -> dict:
        return {
            "user_id": self._user_id,
            "name": self._name,
            "email": self._email,
            "preferred_language": self._preferred_language,
        }
