"""Tests for the skeleton: DataStore, simulated gateways and the web app."""

import pytest

from app import create_app
from app.domain.user_account import UserAccount
from app.infrastructure.data_store import DataStore
from app.infrastructure.gateways import (
    SimulatedIdentityGateway,
    SimulatedPaymentGateway,
    SimulatedReservationGateway,
)


class Person(UserAccount):
    """Minimal concrete user, only for these tests."""

    @classmethod
    def from_dict(cls, data):
        return cls(
            data["user_id"], data["name"], data["email"], data["preferred_language"]
        )


@pytest.fixture
def store(tmp_path):
    ds = DataStore(str(tmp_path / "test.db"))
    yield ds
    ds.close()


def test_save_and_load(store):
    store.save(Person("u1", "Aisha", "aisha@example.com"))
    loaded = store.load(Person, "u1")
    assert loaded.name == "Aisha" and loaded.email == "aisha@example.com"


def test_load_missing_returns_none(store):
    assert store.load(Person, "nope") is None


def test_find_with_predicate(store):
    store.save(Person("u1", "Aisha", "a@example.com"))
    store.save(Person("u2", "Ben", "b@example.com"))
    names = [p.name for p in store.find(Person, lambda p: p.name.startswith("B"))]
    assert names == ["Ben"]


def test_save_together_is_all_or_nothing(store):
    class Broken(Person):
        def to_dict(self):
            raise RuntimeError("cannot save")

    with pytest.raises(RuntimeError):
        store.save_together(
            [
                Person("u1", "Aisha", "a@example.com"),
                Broken("u2", "Ben", "b@example.com"),
            ]
        )
    assert store.find(Person) == []


def test_payment_signature():
    gw = SimulatedPaymentGateway("secret")
    payload = {"booking": "B1", "outcome": "paid"}
    payload["signature"] = gw.sign(payload)
    assert gw.verify_signature(payload)
    payload["outcome"] = "declined"
    assert not gw.verify_signature(payload)


def test_reservation_hold_and_confirm():
    gw = SimulatedReservationGateway()
    gw.blocked_dates.add("2026-12-12")
    assert not gw.get_availability("R1", ("2026-12-12", "2026-12-14"))["available"]
    assert gw.get_availability("R1", ("2026-12-15", "2026-12-17"))["available"]
    hold = gw.place_hold("R1", ("2026-12-15", "2026-12-17"))
    assert gw.confirm_hold(hold)


def test_identity_gateway():
    assert (
        SimulatedIdentityGateway().authenticate("Aisha:a@example.com")["email"]
        == "a@example.com"
    )


def test_home_page_loads(tmp_path, monkeypatch):
    monkeypatch.setenv("TOURISM_DB", str(tmp_path / "app.db"))
    client = create_app().test_client()
    assert b"Welcome to Sarawak Tourism" in client.get("/").data
