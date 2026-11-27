"""Regression checks for the production proxy, without live credentials."""
import pytest
from html.parser import HTMLParser

from labels_app import create_app
from labels_app.app import CLERK_JS_VERSION, CLERK_UI_VERSION


@pytest.mark.parametrize("live", [False, True])
def test_auth_pages_load_supported_sdk_and_separate_ui(production_proxy, live):
    app = production_proxy.application
    app.testing = True
    app.config.update(
        AUTH_TESTING_ENABLED=True,
        CLERK_LIVE=live,
        CLERK_FAPI_HOST="synthetic.clerk.accounts.dev",
    )
    prefix = "/api/__clerk" if live else "https://synthetic.clerk.accounts.dev"
    for path in ("/login", "/sign-up"):
        html = production_proxy.get(path).get_data(as_text=True)
        assert f'{prefix}/npm/@clerk/clerk-js@{CLERK_JS_VERSION}/dist/clerk.browser.js' in html
        assert f'{prefix}/npm/@clerk/ui@{CLERK_UI_VERSION}/dist/ui.browser.js' in html
        assert "clerk-js@5/" not in html


@pytest.mark.parametrize("template", ["login.html", "index.html", "print.html"])
def test_clerk_bootstrap_receives_proxy_before_async_sdk_starts(production_proxy, template):
    """Clerk auto-initializes before auth_client.js can call Clerk.load."""
    class Scripts(HTMLParser):
        def __init__(self):
            super().__init__()
            self.clerk_scripts = []

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "script" and "data-clerk-publishable-key" in attrs:
                self.clerk_scripts.append(attrs)

    app = production_proxy.application
    with app.test_request_context("/login"):
        html = app.jinja_env.get_template(template).render(
            clerk_publishable_key="synthetic-public-key",
            clerk_proxy_url="https://labels.example.org/api/__clerk",
            clerk_script_url="/api/__clerk/npm/@clerk/clerk-js@6.48.0/dist/clerk.browser.js",
            next_url="/",
            labels=[],
            job={"id": 1, "labels": [], "first_ref": "TEST", "last_ref": "TEST"},
            size={"w": 80, "h": 35},
        )
    parser = Scripts()
    parser.feed(html)
    assert len(parser.clerk_scripts) == 1
    assert parser.clerk_scripts[0]["data-clerk-proxy-url"] == (
        "https://labels.example.org/api/__clerk"
    )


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
