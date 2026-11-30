"""Exercise the production authorization path with only Clerk's network calls stubbed."""
import base64
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from labels_app import create_app
from labels_app.auth import approved_staff_emails


def address(email, status="verified"):
    return SimpleNamespace(
        email_address=email, verification=SimpleNamespace(status=status)
    )


@pytest.fixture
def staff_client(tmp_path, monkeypatch):
    host = base64.urlsafe_b64encode(b"synthetic.clerk.accounts.dev$").decode().rstrip("=")
    monkeypatch.setenv("CLERK_SECRET_KEY", "synthetic-secret")
    monkeypatch.setenv("CLERK_PUBLISHABLE_KEY", f"pk_test_{host}")
    monkeypatch.setenv("TRUST_ALLOWED_EMAILS", "approved@nhs.net")
    monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", "https://labels.example.org")
    clerk = SimpleNamespace(users=SimpleNamespace(get=Mock(return_value=SimpleNamespace(
        email_addresses=[address("approved@nhs.net")]
    ))))
    monkeypatch.setattr("labels_app.app.create_clerk_client", lambda _: clerk)
    monkeypatch.setattr("labels_app.auth.authenticate_request", lambda *args: SimpleNamespace(
        is_signed_in=True, payload={"sub": "synthetic-user", "exp": 9999999999}
    ))
    app = create_app(str(tmp_path / "access.db"))
    assert not app.testing  # No test-identity or same-origin bypass.
    client = app.test_client()
    client.environ_base["HTTP_ORIGIN"] = "https://labels.example.org"
    client.set_cookie("__session", "existing-session")
    return client, clerk


@pytest.mark.parametrize("value, expected", [
    ("", set()),
    (" @nhs.net, *.nhs.net, *@nhs.net, staff@nhs.net.attacker.org, staff@example.org", set()),
    (" Approved@NHS.NET, second@nhs.net, approved@nhs.net ", {"approved@nhs.net", "second@nhs.net"}),
    ("staff@other@nhs.net, staff @nhs.net", set()),
])
def test_allowlist_only_accepts_exact_nhs_addresses(value, expected):
    assert approved_staff_emails(value) == expected


@pytest.mark.parametrize("addresses", [
    [address("outsider@nhs.net")],
    [address("approved@nhs.net", "unverified")],
    [address("approved@nhs.net.attacker.org")],
    [address("approved@nhs.net", "unverified"), address("outsider@nhs.net")],
    [],
])
def test_unapproved_sessions_cannot_read_or_modify_any_label_route(staff_client, addresses):
    client, clerk = staff_client
    clerk.users.get.return_value = SimpleNamespace(email_addresses=addresses)
    store = client.application.config["STORE"]
    before = (store.settings(), store.jobs(), store.sites())
    for path in (
        "/api/state", "/api/jobs", "/api/buildings/ST/050", "/api/label.svg",
    ):
        response = client.get(path)
        assert response.status_code == 401
        assert response.headers["Cache-Control"] == "no-store, private"
    for path in (
        "/api/settings", "/api/sites", "/api/preview", "/api/check", "/api/jobs",
        "/api/jobs/1/reprint", "/api/jobs/1/undo",
    ):
        assert client.post(path, json={"base_url": "https://attacker.example/"}).status_code == 401
    for path in ("/print/1", "/export.xlsx", "/help/guide"):
        assert client.get(path).status_code == 302
    home = client.get("/")
    assert home.status_code == 200
    assert b'data-auth-page="app"' not in home.data
    session = client.post("/auth/session", headers={"Authorization": "Bearer synthetic-session"})
    assert session.status_code == 403
    assert session.headers.get("Set-Cookie") is None
    assert (store.settings(), store.jobs(), store.sites()) == before


def test_approved_staff_keep_existing_read_write_and_export_access(staff_client):
    client, clerk = staff_client
    clerk.users.get.return_value = SimpleNamespace(
        email_addresses=[address("APPROVED@NHS.NET")]
    )
    assert client.get("/api/state").status_code == 200
    homepage = client.get("/")
    assert b'data-auth-page="app"' in homepage.data
    assert b'href="/help/guide" aria-label="Open the staff guide PDF">Help</a>' in homepage.data
    guide = client.get("/help/guide")
    assert guide.status_code == 200
    assert guide.mimetype == "application/pdf"
    assert guide.headers["Content-Disposition"] == "inline; filename=space-reference-labels-staff-guide.pdf"
    assert guide.data.startswith(b"%PDF-")
    assert client.post("/api/settings", json={"base_url": "https://approved.example/"}).status_code == 200
    created = client.post("/api/jobs", json={
        "site": "ST", "bld": "050", "job": "Range", "from": 1, "to": 1,
        "user": "Test operator", "size": "Pharmacy 80 x 35",
    })
    assert created.status_code == 200
    job_id = created.get_json()["job_id"]
    assert client.get(f"/print/{job_id}").status_code == 200
    assert client.get("/export.xlsx").status_code == 200
    assert client.get("/api/jobs").status_code == 200
    assert client.post(f"/api/jobs/{job_id}/undo", json={}).status_code == 200
    assert client.post("/auth/session", headers={"Authorization": "Bearer synthetic-session"}).status_code == 200


def test_empty_allowlist_denies_even_previously_cached_approved_sessions(staff_client):
    client, clerk = staff_client
    assert client.get("/api/state").status_code == 200
    client.application.config["TRUST_ALLOWED_EMAILS"] = frozenset()
    assert client.get("/api/state").status_code == 401
    client.application.config["TRUST_ALLOWED_EMAILS"] = approved_staff_emails("another@nhs.net")
    assert client.get("/api/state").status_code == 401
    assert clerk.users.get.call_count == 2


def test_clerk_lookup_failure_fails_closed(staff_client):
    client, clerk = staff_client
    clerk.users.get.side_effect = RuntimeError("synthetic outage")
    assert client.get("/api/state").status_code == 503
