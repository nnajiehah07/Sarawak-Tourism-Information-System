"""Web tests for the Scenario 4 pages: provider form and staff approval."""

import re

import pytest

from app import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TOURISM_DB", str(tmp_path / "app.db"))
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def sign_in(client, email="aisyah@stb.my", password="Kuching2026", code="123456"):
    return client.post(
        "/staff/sign-in", data={"email": email, "password": password, "code": code}
    )


def submit_update(client, hours="7am-3pm"):
    return client.post(
        "/provider/submit",
        data={
            "registration_no": "SSM-202401",
            "provider_email": "owner@laksa.my",
            "listing_id": "6",
            "opening_hours": hours,
        },
    )


def test_empty_form_loads(client):
    page = client.get("/provider/submit")
    assert page.status_code == 200
    assert b"Update your business listing" in page.data


def test_invalid_input_is_shown_next_to_fields(client):
    page = client.post(
        "/provider/submit",
        data={
            "registration_no": "",
            "provider_email": "bad",
            "listing_id": "6",
            "units": "4",
        },
    )
    assert page.status_code == 400
    assert b"Business registration number is required" in page.data
    assert b"Enter a valid email address" in page.data
    assert b"does not apply to Dining listings" in page.data
    assert b'value="bad"' in page.data  # input kept for correction


def test_full_scenario_submit_sign_in_approve(client):
    response = submit_update(client)
    assert response.status_code == 302
    receipt = client.get(response.headers["Location"])
    assert b"waiting for staff approval" in receipt.data

    assert b"7am-2pm" in client.get("/listing/6").data  # not live yet
    assert client.get("/staff/submissions").status_code == 302

    assert sign_in(client).status_code == 302
    queue = client.get("/staff/submissions").data
    sub_id = re.search(rb"(SUB-[0-9a-f]{8})", queue).group(1).decode()
    done = client.post(f"/staff/submissions/{sub_id}/approve", follow_redirects=True)
    assert b"approved" in done.data and b"Audit log" in done.data

    listing = client.get("/listing/6").data
    assert b"7am-3pm" in listing and b"Verified" in listing


def test_reject_needs_a_reason(client):
    submit_update(client)
    sign_in(client)
    queue = client.get("/staff/submissions").data
    sub_id = re.search(rb"(SUB-[0-9a-f]{8})", queue).group(1).decode()
    page = client.post(
        f"/staff/submissions/{sub_id}/reject",
        data={"reason": ""},
        follow_redirects=True,
    )
    assert b"A reason is required" in page.data
    page = client.post(
        f"/staff/submissions/{sub_id}/reject",
        data={"reason": "Please send proof"},
        follow_redirects=True,
    )
    assert b"rejected" in page.data and b"Please send proof" in page.data


def test_administrator_role_is_refused(client):
    sign_in(client, "daniel@stb.my", "Admin2026!", "654321")
    page = client.get("/staff/submissions")
    assert page.status_code == 403
    assert b"System Administrator" in page.data


def test_wrong_code_is_refused_and_account_locks(client):
    for _ in range(4):
        assert sign_in(client, code="000000").status_code == 401
    page = sign_in(client, code="000000")
    page = sign_in(client)  # right details, but locked
    assert page.status_code == 401 and b"locked" in page.data


def test_only_the_real_problem_is_reported(client):
    page = client.post(
        "/provider/submit",
        data={
            "registration_no": "SSM-202401",
            "provider_email": "a@b.my",
            "listing_id": "6",
            "units": "4",
        },
    )
    assert b"Please fix 1 problem below" in page.data
    assert b"Enter at least one" not in page.data
