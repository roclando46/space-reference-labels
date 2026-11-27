"""Regression checks for the production proxy, without live credentials."""
import pytest

from labels_app import create_app


@pytest.fixture
def production_proxy(tmp_path, monkeypatch):
    # Never read or replace the workspace's managed credentials.
    monkeypatch.setattr("labels_app.app.create_clerk_client", lambda _: None)
    app = create_app(str(tmp_path / "proxy.db"))
    app.config.update(
        CLERK_LIVE=True,
        CLERK_SECRET_KEY="synthetic-test-key",
        CLERK_AUTHORIZED_PARTIES=[
            "https://labels.example.org",
            "https://other.example.org",
        ],
    )
    return app.test_client()


@pytest.mark.parametrize("forwarded_scheme", [None, "http", "https, http"])
@pytest.mark.parametrize("host", ["labels.example.org", "other.example.org"])
def test_proxy_uses_approved_https_origin_behind_http_hops(
    production_proxy, monkeypatch, forwarded_scheme, host
):
    seen = []

    def proxy(request, secret_key, origin):
        seen.append(origin)
        assert secret_key == "synthetic-test-key"
        return 200, {"Content-Type": "application/json"}, [], b'{"ok":true}'

    monkeypatch.setattr("labels_app.app.proxy_clerk_frontend_api", proxy)
    headers = {
        "Host": host,
        "Clerk-Proxy-Url": "https://attacker.example/api/__clerk",
        "Origin": "https://attacker.example",
    }
    if forwarded_scheme:
        headers["X-Forwarded-Proto"] = forwarded_scheme
    response = production_proxy.get("/api/__clerk/v1/environment", headers=headers)
    assert response.status_code == 200
    assert seen == [f"https://{host}"]
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("host", ["attacker.example", "labels.example.org.attacker.example"])
def test_proxy_rejects_unapproved_hosts_before_contacting_clerk(
    production_proxy, monkeypatch, host
):
    def proxy(*args):
        pytest.fail("An unapproved host must never be forwarded to Clerk")

    monkeypatch.setattr("labels_app.app.proxy_clerk_frontend_api", proxy)
    response = production_proxy.get("/api/__clerk/v1/environment", headers={"Host": host})
    assert response.status_code == 400
    assert response.get_json() == {"error": "Sign-in is not configured for this address."}


def test_live_proxy_does_not_use_an_http_allowlisted_origin(production_proxy, monkeypatch):
    production_proxy.application.config["CLERK_AUTHORIZED_PARTIES"] = [
        "http://labels.example.org"
    ]

    def proxy(*args):
        pytest.fail("The live Clerk proxy must only advertise HTTPS")

    monkeypatch.setattr("labels_app.app.proxy_clerk_frontend_api", proxy)
    response = production_proxy.get(
        "/api/__clerk/v1/environment", headers={"Host": "labels.example.org"}
    )
    assert response.status_code == 400
