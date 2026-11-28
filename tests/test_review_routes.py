"""Web tests for Scenario 3: tourist reviews and staff moderation."""

import re

import pytest

from app import create_app

GOOD_TEXT = "The room was clean and the staff were very helpful."
FLAGGED_TEXT = "This is a total scam run by idiots, do not book here."


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TOURISM_DB", str(tmp_path / "app.db"))
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def sign_in_tourist(client, name="Aisha", email="aisha@example.com"):
    return client.post("/tourist/sign-in", data={"name": name, "email": email})


def sign_in_staff(client, email="aisyah@stb.my", password="Kuching2026", code="123456"):
    return client.post(
        "/staff/sign-in", data={"email": email, "password": password, "code": code}
    )


def submit_review(client, listing_id="6", stars="5", text=GOOD_TEXT):
    return client.post(
        f"/listings/{listing_id}/review", data={"stars": stars, "text": text}
    )


def review_id_from(page):
    return re.search(rb"(REV-[0-9a-f]{8})", page).group(1).decode()


def test_listing_page_shows_the_review_prompt_when_signed_out(client):
    page = client.get("/listing/6")
    assert page.status_code == 200
    assert b"Write a review" in page.data
    assert b"Tourist sign-in" in page.data


def test_tourist_sign_in_creates_an_account_and_shows_the_form(client):
    response = sign_in_tourist(client)
    assert response.status_code == 302
    page = client.get("/listing/6")
    assert b"Signed in as" in page.data and b"Submit review" in page.data


def test_bad_identity_input_is_refused(client):
    response = client.post("/tourist/sign-in", data={"name": "", "email": ""})
    assert response.status_code == 401
    assert b"Enter your name and email" in response.data


def test_review_requires_tourist_sign_in(client):
    response = submit_review(client)
    assert response.status_code == 302
    assert "/tourist/sign-in" in response.headers["Location"]


def test_published_review_appears_on_the_listing_with_the_new_rating(client):
    sign_in_tourist(client)
    response = submit_review(client)
    assert response.status_code == 302
    page = client.get("/listing/6")
    assert GOOD_TEXT.encode() in page.data
    assert b"4.5/5" in page.data
    assert b"Your review is published" in page.data


def test_invalid_review_shows_field_errors_and_keeps_the_text(client):
    sign_in_tourist(client)
    page = submit_review(client, stars="9", text="too short")
    assert page.status_code == 400
    assert b"Stars must be a whole number from 1 to 5" in page.data
    assert b"Write at least 20 characters" in page.data
    assert b"too short" in page.data


def test_flagged_review_is_held_back_from_the_listing(client):
    sign_in_tourist(client)
    response = submit_review(client, stars="1", text=FLAGGED_TEXT)
    assert response.status_code == 302
    page = client.get("/listing/6")
    assert FLAGGED_TEXT.encode() not in page.data
    assert b"waiting for the Sarawak Tourism team" in page.data
    assert b"4.3/5" in page.data


def test_one_review_per_listing(client):
    sign_in_tourist(client)
    submit_review(client)
    page = submit_review(client, stars="4")
    assert page.status_code == 400
    assert b"already reviewed this listing" in page.data


def test_moderation_page_requires_staff_sign_in(client):
    response = client.get("/staff/reviews")
    assert response.status_code == 302
    assert "/staff/sign-in" in response.headers["Location"]


def test_administrator_is_forbidden_from_moderation(client):
    sign_in_staff(client, "daniel@stb.my", "Admin2026!", "654321")
    page = client.get("/staff/reviews")
    assert page.status_code == 403
    assert b"System Administrator" in page.data


def test_management_team_can_publish_a_flagged_review(client):
    sign_in_tourist(client)
    submit_review(client, stars="1", text=FLAGGED_TEXT)
    sign_in_staff(client)
    queue = client.get("/staff/reviews")
    assert queue.status_code == 200
    assert b"possible abusive word" in queue.data
    assert b"Kuching Laksa Stall" in queue.data and b"Aisha" in queue.data
    review_id = review_id_from(queue.data)
    done = client.post(f"/staff/reviews/{review_id}/publish", follow_redirects=True)
    assert b"is now Published" in done.data
    assert b"Audit log" in done.data
    assert b"Your review is now published" in done.data
    listing = client.get("/listing/6").data
    assert FLAGGED_TEXT.encode() in listing
    assert b"3.5/5" in listing


def test_reject_requires_a_reason_and_emails_it(client):
    sign_in_tourist(client)
    submit_review(client, stars="1", text=FLAGGED_TEXT)
    sign_in_staff(client)
    review_id = review_id_from(client.get("/staff/reviews").data)
    missing = client.post(
        f"/staff/reviews/{review_id}/reject", data={"reason": ""}, follow_redirects=True
    )
    assert b"A reason is required" in missing.data
    done = client.post(
        f"/staff/reviews/{review_id}/reject",
        data={"reason": "Abusive language"},
        follow_redirects=True,
    )
    assert b"is now Rejected" in done.data
    assert b"Abusive language" in done.data
    assert b"Your review was not published" in done.data
    assert FLAGGED_TEXT.encode() not in client.get("/listing/6").data


def test_hold_keeps_the_review_in_the_queue(client):
    sign_in_tourist(client)
    submit_review(client, stars="1", text=FLAGGED_TEXT)
    sign_in_staff(client)
    review_id = review_id_from(client.get("/staff/reviews").data)
    done = client.post(f"/staff/reviews/{review_id}/hold", follow_redirects=True)
    assert b"is now OnHold" in done.data
    assert b"Waiting for a decision (1)" in done.data
    assert FLAGGED_TEXT.encode() not in client.get("/listing/6").data
