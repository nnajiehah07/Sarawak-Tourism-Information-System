"""Flask integration checks for the Scenario 2 browser workflow."""

import pytest

from app import create_app
from app.domain.booking import Booking, BookingStatus
from app.domain.payment import Payment
from app.domain.tourist import Tourist


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("TOURISM_DB", str(tmp_path / "scenario2.db"))
    app = create_app()
    app.config.update(TESTING=True)
    yield app
    app.extensions["tourism"].data_store.close()


def sign_in(client, name="Demo Tourist", email="demo@example.com"):
    return client.post("/tourist/sign-in", data={"name": name, "email": email})


def csrf(client):
    with client.session_transaction() as sess:
        return sess["booking_csrf"]


def request_booking(client, start="2026-12-15", end="2026-12-17"):
    return client.post(
        "/listing/1/book",
        data={
            "csrf": csrf(client),
            "name": "Demo Tourist",
            "email": "demo@example.com",
            "language": "en",
            "start": start,
            "end": end,
        },
    )


def test_full_scenario_2(app):
    client = app.test_client()
    ctx = app.extensions["tourism"]
    assert ctx.booking_manager and ctx.payment_manager
    assert b"Book now" in client.get("/listing/1").data
    assert client.get("/listing/1/book").status_code == 302
    assert sign_in(client).status_code == 302
    assert client.get("/listing/1/book").status_code == 200
    assert (
        b"end date must be after"
        in request_booking(client, "2026-12-17", "2026-12-15").data
    )
    unavailable = request_booking(client, "2026-12-12", "2026-12-14")
    assert b"dates are unavailable" in unavailable.data
    assert b"Kuching Riverside Hotel" in unavailable.data
    alternative = client.get("/listing/2/book?start=2026-12-12&end=2026-12-14")
    assert b'value="2026-12-12"' in alternative.data
    assert ctx.data_store.find(Booking) == []
    response = request_booking(client)
    assert response.status_code == 302
    summary = response.location
    booking_id = summary.rsplit("/", 1)[-1]
    assert b"RM360.00" in client.get(summary).data
    assert app.test_client().get(summary).status_code == 404
    for outcome, text in [
        ("declined", b"Payment declined"),
        ("paid", b"Booking confirmed"),
    ]:
        response = client.post(summary + "/pay", data={"csrf": csrf(client)})
        assert response.status_code == 302
        assert b"Simulated payment service" in client.get(response.location).data
        with client.session_transaction() as sess:
            ref = sess["booking_attempt"]["ref"]
        response = client.post(
            response.location,
            data={"csrf": csrf(client), "outcome": outcome, "attempt_ref": ref},
            follow_redirects=True,
        )
        assert text in response.data
    response = client.post(
        summary + "/replay", data={"csrf": csrf(client)}, follow_redirects=True
    )
    assert b"Duplicate notification ignored" in response.data
    booking = ctx.data_store.load(Booking, booking_id)
    assert booking.status is BookingStatus.CONFIRMED
    assert booking.amount_due() == 0
    assert len(ctx.data_store.find(Payment)) == 2
    assert len(ctx.email_gateway.outbox) == 1


def test_invalid_booking_and_form_token(app):
    client = app.test_client()
    assert client.get("/listing/6/book").status_code == 404
    assert client.get("/listing/3/book").status_code == 404
    assert client.post("/listing/1/book", data={"csrf": "missing"}).status_code == 400
    assert client.get("/listing/1/book").status_code == 302
    assert sign_in(client).status_code == 302
    assert client.get("/listing/1/book").status_code == 200
    response = client.post("/listing/1/book", data={"csrf": csrf(client)})
    assert response.status_code == 400
    assert b"end date must be after" in response.data
    assert app.extensions["tourism"].data_store.find(Booking) == []


def test_payment_write_failure_can_be_replayed(app, monkeypatch):
    import sqlite3
    from app.infrastructure.reservation_record import ReservationRecord

    client = app.test_client()
    ctx = app.extensions["tourism"]
    sign_in(client)
    client.get("/listing/1/book")
    summary = request_booking(client).location
    booking_id = summary.rsplit("/", 1)[-1]
    target = client.post(summary + "/pay", data={"csrf": csrf(client)}).location
    with client.session_transaction() as sess:
        ref = sess["booking_attempt"]["ref"]
    original = ctx.data_store._write

    def fail_booking(obj):
        if isinstance(obj, Booking):
            raise sqlite3.OperationalError("injected write failure")
        return original(obj)

    monkeypatch.setattr(ctx.data_store, "_write", fail_booking)
    result = client.post(
        target,
        data={"csrf": csrf(client), "outcome": "paid", "attempt_ref": ref},
        follow_redirects=True,
    )
    assert b"Payment outcome could not be completed" in result.data
    assert (
        b"Replay the last notification before starting another payment" in result.data
    )
    booking = ctx.data_store.load(Booking, booking_id)
    assert booking.status is BookingStatus.AWAITING_PAYMENT
    assert ctx.data_store.load(ReservationRecord, booking.hold_ref).status == "Held"
    assert not ctx.data_store.find(Payment)
    monkeypatch.setattr(ctx.data_store, "_write", original)
    result = client.post(
        summary + "/pay", data={"csrf": csrf(client)}, follow_redirects=True
    )
    assert (
        b"Replay the last notification before starting another payment" in result.data
    )
    result = client.post(
        summary + "/replay", data={"csrf": csrf(client)}, follow_redirects=True
    )
    assert b"Booking confirmed" in result.data
    assert len(ctx.data_store.find(Payment)) == len(ctx.email_gateway.outbox) == 1
    result = client.post(
        summary + "/replay", data={"csrf": csrf(client)}, follow_redirects=True
    )
    assert b"Duplicate notification ignored" in result.data
    assert len(ctx.data_store.find(Payment)) == 1


def test_account_history_and_review_coexist(app):
    client = app.test_client()
    ctx = app.extensions["tourism"]
    assert client.get("/tourist/bookings").status_code == 302
    assert sign_in(client).status_code == 302
    listing = client.get("/listing/1")
    assert b"Book now" in listing.data and b"Submit review" in listing.data
    assert client.get("/listing/1/book").status_code == 200
    response = request_booking(client)
    assert response.status_code == 302
    summary = response.location
    booking_id = summary.rsplit("/", 1)[-1]
    with client.session_transaction() as sess:
        tourist_id = sess["tourist_id"]
    assert ctx.data_store.load(Tourist, tourist_id).bookings == [booking_id]
    assert ctx.data_store.load(Booking, booking_id).tourist_id == tourist_id
    assert (
        client.post(
            "/listings/1/review",
            data={
                "stars": "5",
                "text": "The room was clean and the staff were very helpful.",
            },
        ).status_code
        == 302
    )
    assert ctx.data_store.load(Tourist, tourist_id).reviews
    assert ctx.data_store.load(Tourist, tourist_id).bookings == [booking_id]
    client.get("/tourist/sign-out")
    assert client.get(summary).status_code == 404
    assert sign_in(client, "Other tourist", "other@example.com").status_code == 302
    assert client.get(summary).status_code == 404
    assert b"You have no bookings yet" in client.get("/tourist/bookings").data
    client.get("/tourist/sign-out")
    assert sign_in(client).status_code == 302
    assert summary.encode() in client.get("/tourist/bookings").data
    assert client.get(summary).status_code == 200
    assert ctx.data_store.load(Tourist, tourist_id).reviews
