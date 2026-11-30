import io
import sqlite3
import base64
from types import SimpleNamespace

import pytest
from flask import request
from openpyxl import load_workbook

from labels_app import create_app
from labels_app.db import (
    FAULT_REPORTING_BASE_URL,
    DataError,
    Store,
    backup_database,
    restore_database,
    validate_database,
)
from labels_app.auth import (
    _verified_trust_email,
    approved_staff_emails,
    allowed_origins,
    clerk_frontend_api_host,
    proxy_clerk_frontend_api,
)
from labels_app.label_svg import qr_matrix, render_svg


@pytest.fixture
def client(tmp_path):
    app = create_app(str(tmp_path / "t.db"))
    app.testing = True
    app.config.update(
        AUTH_TESTING_ENABLED=True, AUTH_TEST_USER="test-user",
        TRUST_ALLOWED_EMAILS=frozenset({"labels-test@nhs.net"}),
    )
    return app.test_client()


@pytest.fixture
def anonymous_client(tmp_path):
    app = create_app(str(tmp_path / "anonymous.db"))
    app.testing = True
    app.config.update(AUTH_TESTING_ENABLED=True)
    return app.test_client()


def job(client, **kw):
    body = {"site": "ST", "bld": "050", "job": "Range", "from": 1, "to": 3, "user": "Tester", "size": "Pharmacy 80 x 35"}
    body.update(kw)
    return client.post("/api/jobs", json=body)


def test_online_backup_and_restore_copy_preserve_active_database(tmp_path):
    active_path = tmp_path / "labels.db"
    backup_path = tmp_path / "backups" / "labels-copy.db"
    backup_path.parent.mkdir()
    active = Store(str(active_path))
    active.save_settings({"base_url": "https://before.example/"})
    active.create_job(
        "ST", "050", "Range",
        [(1, "ST05000001", "https://before.example/ST05000001", False)],
        "Operator", "Printer", "Pharmacy 80 x 35")

    # The live Store remains usable while the online snapshot is taken.
    assert backup_database(active_path, backup_path) == backup_path
    assert validate_database(backup_path)
    active.save_settings({"base_url": "https://after.example/"})
    active.create_job(
        "ST", "050", "Single new",
        [(2, "ST05000002", "https://after.example/ST05000002", False)],
        "Operator", "Printer", "Pharmacy 80 x 35")

    restored_path = tmp_path / "restored.db"
    assert restore_database(backup_path, restored_path) == restored_path
    restored = Store(str(restored_path))
    assert restored.settings()["base_url"] == "https://before.example/"
    assert len(restored.jobs()) == 1
    assert active.settings()["base_url"] == "https://after.example/"
    assert len(active.jobs()) == 2

    # Restoring directly onto the open/live database is rejected without changes.
    with pytest.raises(DataError, match="already exists"):
        restore_database(backup_path, active_path)
    assert active.settings()["base_url"] == "https://after.example/"
    assert len(active.jobs()) == 2


def test_database_validation_rejects_corrupt_backup_and_restore_wont_overwrite(tmp_path):
    corrupt = tmp_path / "corrupt.db"
    corrupt.write_bytes(b"not a sqlite database")
    with pytest.raises(DataError):
        validate_database(corrupt)
    with pytest.raises(DataError):
        restore_database(corrupt, tmp_path / "restored.db")

    source = Store(str(tmp_path / "source.db"))
    backup = tmp_path / "backup.db"
    backup_database(source.path, backup)
    existing = tmp_path / "existing.db"
    existing.write_bytes(b"keep this file")
    with pytest.raises(DataError, match="already exists"):
        restore_database(backup, existing)
    assert existing.read_bytes() == b"keep this file"


def test_anonymous_requests_cannot_read_pages_api_or_exports(anonymous_client, client):
    job_id = job(client, to=1).get_json()["job_id"]
    homepage = anonymous_client.get("/")
    assert homepage.status_code == 200
    assert b"verified NHSmail address" in homepage.data
    assert b'data-auth-page="login"' in homepage.data
    assert b'data-auth-page="app"' not in homepage.data
    assert homepage.headers["Cache-Control"] == "no-store, private"

    for path in (f"/print/{job_id}", "/export.xlsx"):
        response = anonymous_client.get(path)
        assert response.status_code == 302
        assert response.headers["Location"].startswith("/login?next=")

    for path in ("/api/state", "/api/buildings/ST/050", "/api/jobs", "/api/label.svg"):
        assert anonymous_client.get(path).status_code == 401
    assert anonymous_client.post("/api/settings", json={"base_url": "https://example.org"}).status_code == 401
    assert anonymous_client.post("/api/jobs", json={}).status_code == 401


def test_authentication_fails_closed_when_runtime_configuration_is_missing(tmp_path):
    app = create_app(str(tmp_path / "unconfigured.db"))
    app.config["CLERK_AUTH_CONFIGURED"] = False
    response = app.test_client().get("/")
    assert response.status_code == 503
    assert b"Label pages and data remain unavailable" in response.data
    assert app.test_client().get("/api/state").status_code == 503


def test_health_check_is_public_and_does_not_return_app_data(anonymous_client):
    response = anonymous_client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_login_page_is_public_and_identifies_allowed_email_scope(anonymous_client):
    response = anonymous_client.get("/login")
    assert response.status_code == 200
    assert "verified NHSmail address" in response.get_data(as_text=True)
    assert 'next=%2F%2Fevil.com' not in anonymous_client.get("/login?next=//evil.com").get_data(as_text=True)

def test_sign_up_page_is_public_and_mounts_the_sign_up_flow(anonymous_client):
    response = anonymous_client.get("/sign-up")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'data-auth-page="signup"' in html
    assert "Create your account" in html
    assert 'signUpUrl: "/sign-up"' in html
    assert response.headers["Cache-Control"] == "no-store, private"


def test_trust_allowlist_requires_an_exact_verified_nhs_domain():
    def address(email, status):
        return SimpleNamespace(
            email_address=email,
            verification=SimpleNamespace(status=status),
        )

    approved = frozenset({"staff@nhs.net"})
    assert _verified_trust_email(SimpleNamespace(
        email_addresses=[address("staff@nhs.net", "verified")]
    ), approved)
    assert not _verified_trust_email(SimpleNamespace(
        email_addresses=[address("staff@nhs.net.attacker.com", "verified")]
    ), approved)
    assert not _verified_trust_email(SimpleNamespace(
        email_addresses=[address("staff@nhs.net", "unverified")]
    ), approved)


def test_authorized_origins_require_exact_https_origins():
    origins = allowed_origins({
        "CLERK_AUTHORIZED_PARTIES": "https://labels.example.org, http://external.example.org, https://labels.example.org/path",
        "CLERK_PUBLISHABLE_KEY": "pk_live_example",
    })
    assert origins == ["https://labels.example.org"]


def test_clerk_publishable_key_host_parser_accepts_provider_host_only():
    encoded_host = base64.urlsafe_b64encode(b"tenant.clerk.accounts.dev$").decode().rstrip("=")
    assert clerk_frontend_api_host(f"pk_test_{encoded_host}") == "tenant.clerk.accounts.dev"
    unsafe_host = base64.urlsafe_b64encode(b"attacker.example/path$").decode().rstrip("=")
    assert clerk_frontend_api_host(f"pk_test_{unsafe_host}") is None


def test_clerk_proxy_uses_only_the_fixed_upstream(monkeypatch, tmp_path):
    class FakeHeaders(dict):
        def get_all(self, name):
            return []

    class FakeResponse:
        status = 200
        headers = FakeHeaders({"Content-Type": "application/javascript"})

        def read(self, _limit):
            return b"clerk frontend"

        def close(self):
            pass

    class FakeOpener:
        def open(self, outgoing, timeout):
            assert outgoing.full_url == (
                "https://frontend-api.clerk.dev/npm/@clerk/clerk-js@6.48.0/dist/clerk.browser.js?x=1"
            )
            assert outgoing.get_header("Clerk-secret-key") == "server-only-test-value"
            assert outgoing.get_header("Clerk-proxy-url") == "https://labels.example.org/api/__clerk"
            assert timeout == 8
            return FakeResponse()

    monkeypatch.setattr("labels_app.auth.build_opener", lambda _handler: FakeOpener())
    app = create_app(str(tmp_path / "proxy.db"))
    with app.test_request_context(
        "/api/__clerk/npm/@clerk/clerk-js@6.48.0/dist/clerk.browser.js?x=1",
        headers={"Accept": "application/javascript"},
    ):
        result = proxy_clerk_frontend_api(
            request,
            "server-only-test-value",
            "https://labels.example.org",
        )
    assert result[0] == 200
    assert result[1]["Content-Type"] == "application/javascript"
    assert result[3] == b"clerk frontend"


def test_session_handoff_sets_short_lived_httponly_secure_cookie(client):
    response = client.post("/auth/session", headers={"Authorization": "Bearer test-session"})
    assert response.status_code == 200
    cookie = response.headers["Set-Cookie"]
    assert "__session=test-session" in cookie
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=Lax" in cookie


def test_non_nhs_account_cannot_establish_a_session(tmp_path):
    app = create_app(str(tmp_path / "outside-domain.db"))
    app.testing = True
    app.config.update(
        AUTH_TESTING_ENABLED=True,
        AUTH_TEST_USER="other-user",
        AUTH_TEST_EMAIL="staff@example.com",
    )
    response = app.test_client().post(
        "/auth/session", headers={"Authorization": "Bearer test-session"}
    )
    assert response.status_code == 403
    assert response.headers.get("Set-Cookie") is None


def test_state_has_seed_site_and_base_url(client):
    s = client.get("/api/state").get_json()
    assert s["settings"]["base_url"] == FAULT_REPORTING_BASE_URL
    assert s["sites"][0]["code"] == "ST" and s["sites"][0]["buildings"][0]["code"] == "050"


def test_range_print_then_next_number_autofills(client):
    r = job(client)
    assert r.status_code == 200, r.get_json()
    assert r.get_json()["count"] == 3
    b = client.get("/api/buildings/ST/050").get_json()
    assert b["last"] == 3 and b["next"] == 4


def test_qr_url_is_base_plus_ref(client):
    job_id = job(client, to=1).get_json()["job_id"]
    page = client.get(f"/print/{job_id}").get_data(as_text=True)
    assert "ST05000001" in page
    j = client.application.config["STORE"].job(job_id)
    assert j["labels"][0]["url"] == (
        "https://essential.com/space_reference/faultreporting/ST05000001"
    )


def test_reporting_placeholder_can_be_selected_without_changing_existing_records(client):
    first_job = job(client, to=1).get_json()["job_id"]
    store = client.application.config["STORE"]
    existing_url = store.job(first_job)["labels"][0]["url"]

    saved = client.post(
        "/api/settings",
        json={"base_url": "https://essential.com/space_reference/faultreporting/"},
    )
    assert saved.status_code == 200
    assert saved.get_json()["settings"]["base_url"] == (
        "https://essential.com/space_reference/faultreporting/"
    )

    next_job = job(client, job="Single new", **{"from": 4, "to": 4}).get_json()["job_id"]
    assert store.job(next_job)["labels"][0]["url"] == (
        "https://essential.com/space_reference/faultreporting/ST05000004"
    )
    assert store.job(first_job)["labels"][0]["url"] == existing_url


def test_settings_explain_the_placeholder_and_offer_explicit_switch(client):
    html = client.get("/").get_data(as_text=True)
    assert "QR fault reporting is not live." in html
    assert "This app does not accept fault reports." in html
    assert "Scanning a label will not send a report." in html
    assert 'id="btnUseFaultReportingBase"' in html
    assert f'data-base-url="{FAULT_REPORTING_BASE_URL}"' in html
    assert "Placeholder only; no fault-reporting form is hosted here yet." in html
    assert "final space reference" in html


def test_initial_print_dialog_is_one_time_and_old_job_pages_do_not_auto_print(client):
    job_id = job(client, to=1).get_json()["job_id"]
    assert "printLabelsOnly();" not in client.get(f"/print/{job_id}").get_data(as_text=True)
    initial_page = client.get(f"/print/{job_id}?initial=1").get_data(as_text=True)
    assert "printLabelsOnly();" in initial_page
    revisited_page = client.get(f"/print/{job_id}?initial=1").get_data(as_text=True)
    assert "printLabelsOnly();" not in revisited_page


def test_print_job_outputs_only_label_svg_to_the_printer(client):
    job_id = job(client).get_json()["job_id"]
    page = client.get(f"/print/{job_id}").get_data(as_text=True)
    assert "body > :not(.sheet)" in page
    assert 'document.querySelectorAll(".sheet svg")' in page
    assert 'frame.srcdoc = `<!doctype html>' in page
    assert "Printable labels" in page
    assert "printWindow.print();" in page


def test_print_page_shows_setup_and_requires_explicit_undo_confirmation(client):
    job_id = job(client, **{"from": 11, "to": 12}).get_json()["job_id"]
    page = client.get(f"/print/{job_id}").get_data(as_text=True)
    assert "Print setup" in page
    assert "80 × 35 mm" in page
    assert "The browser print dialog opens automatically" in page
    assert 'id="undoDialog"' in page
    assert 'id="confirmUndo"' in page

    assert client.post(f"/api/jobs/{job_id}/undo").status_code == 200
    undone_page = client.get(f"/print/{job_id}").get_data(as_text=True)
    assert "This job was undone." in undone_page
    assert 'id="printBtn"' not in undone_page
    assert 'id="undo"' not in undone_page


def test_reprint_creates_a_linked_job_and_is_in_excel_log(client):
    original_id = job(client).get_json()["job_id"]
    path = f"/api/jobs/{original_id}/reprint"
    body = {"user": "Second printer"}

    needs_confirmation = client.post(path, json=body)
    assert needs_confirmation.status_code == 409
    assert needs_confirmation.get_json()["needs_confirm"] is True

    result = client.post(path, json={**body, "reprint": "all"})
    assert result.status_code == 200, result.get_json()
    reprint_id = result.get_json()["job_id"]
    repeated = client.application.config["STORE"].job(reprint_id)
    assert repeated["source_job_id"] == original_id
    assert repeated["job_type"] == "Reprint"
    assert repeated["count"] == 3 and repeated["reprints"] == 3
    assert all(label["reprint"] for label in repeated["labels"])
    assert client.application.config["STORE"].print_counts("ST", "050", [1, 2, 3])[1][0] == 2

    jobs = client.get("/api/jobs").get_json()["jobs"]
    assert jobs[0]["source_job_id"] == original_id
    assert jobs[0]["label_refs"] == ["ST05000001", "ST05000002", "ST05000003"]
    assert jobs[0]["skipped_refs"] == []
    page = client.get(result.get_json()["print_url"]).get_data(as_text=True)
    assert f"Reprint of job {original_id}" in page
    assert "ST05000001, ST05000002, ST05000003" in page

    wb = load_workbook(io.BytesIO(client.get("/export.xlsx").data))
    log = wb["Print Log"]
    assert log["K3"].value == "Reprint"
    assert log["P3"].value == original_id
    assert log["Q2"].value == "ST05000001, ST05000002, ST05000003"


def test_reprint_selected_labels_preserves_selection_through_confirmation_and_log(client):
    original_id = job(client, **{"from": 1, "to": 5}).get_json()["job_id"]
    path = f"/api/jobs/{original_id}/reprint"
    refs = ["ST05000002", "ST05000005"]
    body = {"user": "Second printer", "refs": refs}

    page = client.get(f"/print/{original_id}").get_data(as_text=True)
    assert 'name="reprintRefs" value="ST05000001" checked' in page
    assert 'name="reprintRefs" value="ST05000005" checked' in page
    assert "Select all" in page and "Clear" in page

    needs_confirmation = client.post(path, json=body)
    assert needs_confirmation.status_code == 409
    confirmation = needs_confirmation.get_json()
    assert confirmation["count"] == 2
    assert confirmation["printed"] == 2
    assert confirmation["selected_summary"] == "ST05000002, ST05000005"
    assert confirmation["printed_summary"] == "ST05000002, ST05000005"

    result = client.post(path, json={**body, "reprint": "all"})
    assert result.status_code == 200, result.get_json()
    reprint_id = result.get_json()["job_id"]
    repeated = client.application.config["STORE"].job(reprint_id)
    assert repeated["source_job_id"] == original_id
    assert [label["ref"] for label in repeated["labels"]] == refs
    assert repeated["count"] == 2 and repeated["reprints"] == 2

    page = client.get(result.get_json()["print_url"]).get_data(as_text=True)
    assert "ST05000002, ST05000005" in page
    jobs = client.get("/api/jobs").get_json()["jobs"]
    assert jobs[0]["label_refs"] == refs

    wb = load_workbook(io.BytesIO(client.get("/export.xlsx").data))
    log = wb["Print Log"]
    assert log["P3"].value == original_id
    assert log["Q3"].value == "ST05000002, ST05000005"


@pytest.mark.parametrize("refs", [[], ["ST05000999"], ["ST05000001", 2]])
def test_reprint_rejects_empty_or_foreign_label_selection(client, refs):
    original_id = job(client).get_json()["job_id"]
    response = client.post(f"/api/jobs/{original_id}/reprint",
                           json={"user": "Tester", "refs": refs, "reprint": "all"})
    assert response.status_code == 400
    assert "Choose" in response.get_json()["error"]


def test_exact_label_references_include_partial_jobs_in_api_and_excel(client):
    job(client)
    partial = job(client, **{"from": 2, "to": 5, "reprint": "skip"})
    assert partial.status_code == 200
    partial_id = partial.get_json()["job_id"]

    recent_job = client.get("/api/jobs").get_json()["jobs"][0]
    assert recent_job["id"] == partial_id
    assert recent_job["label_refs"] == ["ST05000004", "ST05000005"]
    assert recent_job["skipped"] == 2
    assert recent_job["skipped_refs"] == ["ST05000002", "ST05000003"]
    assert client.application.config["STORE"].job(partial_id)["skipped_refs"] == [
        "ST05000002", "ST05000003"]
    page = client.get(f"/print/{partial_id}").get_data(as_text=True)
    assert "ST05000004, ST05000005" in page
    assert "Skipped label references:" in page
    assert "ST05000002, ST05000003" in page
    assert 'name="reprintRefs" value="ST05000002"' not in page
    assert 'name="reprintRefs" value="ST05000003"' not in page

    wb = load_workbook(io.BytesIO(client.get("/export.xlsx").data))
    log = wb["Print Log"]
    assert log["Q3"].value == "ST05000004, ST05000005"
    assert log["R3"].value == "ST05000002, ST05000003"


def test_undone_job_reprint_must_use_the_normal_print_flow(client):
    original_id = job(client).get_json()["job_id"]
    assert client.post(f"/api/jobs/{original_id}/undo").status_code == 200
    undone_page = client.get(f"/print/{original_id}").get_data(as_text=True)
    assert 'id="reprintBtn"' not in undone_page
    before = len(client.get("/api/jobs").get_json()["jobs"])

    # A new active print makes these numbers duplicates again. The old undone
    # job cannot be used to bypass the normal duplicate confirmation.
    assert job(client).status_code == 200
    blocked = client.post(f"/api/jobs/{original_id}/reprint", json={"user": "Tester", "reprint": "all"})
    assert blocked.status_code == 400
    assert "Start a new job" in blocked.get_json()["error"]
    assert len(client.get("/api/jobs").get_json()["jobs"]) == before + 1
    assert job(client).status_code == 409


def test_reprint_needs_confirmation_and_skip_works(client):
    job(client)
    chk = client.post("/api/check", json={"site": "ST", "bld": "050", "job": "Range", "from": 2, "to": 5}).get_json()
    assert chk["printed"] == 2 and chk["count"] == 4
    assert job(client, **{"from": 2, "to": 5}).status_code == 409
    r = job(client, **{"from": 2, "to": 5, "reprint": "skip"}).get_json()
    assert r["count"] == 2
    r = job(client, **{"from": 2, "to": 2, "job": "Single new", "reprint": "all"}).get_json()
    assert r["count"] == 1


def test_undo_frees_the_numbers(client):
    job_id = job(client).get_json()["job_id"]
    assert client.post(f"/api/jobs/{job_id}/undo").status_code == 200
    assert client.get("/api/buildings/ST/050").get_json()["next"] == 1


def test_manual_url_must_contain_ref_and_source(client):
    base = {"job": "Single new", "from": 7, "to": 7}
    r = job(client, **base, manual_url="https://other.com/x", manual_src="ticket 1")
    assert r.status_code == 400 and "ST05000007" in r.get_json()["error"]
    r = job(client, **base, manual_url="https://other.com/ST05000007")
    assert r.status_code == 400
    r = job(client, **base, manual_url="https://other.com/ST05000007", manual_src="Estates ticket 1")
    assert r.status_code == 200
    # a replacement reuses the stored manual URL
    r = job(client, job="Replacement", ref="ST05000007", reprint="all").get_json()
    j = client.application.config["STORE"].job(r["job_id"])
    assert j["labels"][0]["url"] == "https://other.com/ST05000007"


def test_edit_base_url(client):
    r = client.post("/api/settings", json={"base_url": "https://report.essentia.com/space"})
    assert r.status_code == 200
    jid = job(client, to=1).get_json()["job_id"]
    assert client.application.config["STORE"].job(jid)["labels"][0]["url"] == "https://report.essentia.com/space/ST05000001"
    assert client.post("/api/settings", json={"base_url": "essentia.com"}).status_code == 400


def test_add_site_and_building(client):
    r = client.post("/api/sites", json={"site": "gh", "site_name": "Guy's", "bld": "010", "bld_name": "Tower"})
    assert r.status_code == 200
    assert client.post("/api/sites", json={"site": "GH", "bld": "010", "bld_name": "Tower"}).status_code == 400
    assert client.post("/api/sites", json={"site": "GH", "bld": "020", "bld_name": "Wing"}).status_code == 200
    assert client.post("/api/sites", json={"site": "GH1", "bld": "020", "bld_name": "x"}).status_code == 400


def test_max_job_limit(client):
    r = job(client, **{"from": 1, "to": 5000})
    assert r.status_code == 400 and "1,000" in r.get_json()["error"]


def test_excel_export(client):
    job(client)
    data = client.get("/export.xlsx").data
    wb = load_workbook(io.BytesIO(data))
    assert {"Settings", "Sites", "ST-050", "Print Log"} <= set(wb.sheetnames)
    ws = wb["ST-050"]
    assert ws["A2"].value == "ST05000001" and ws["C2"].value == (
        "https://essential.com/space_reference/faultreporting/ST05000001"
    )
    assert wb["Print Log"]["H2"].value == "ST05000001"


def test_excel_download_keeps_staff_entered_formulas_as_text(client):
    payload = '=HYPERLINK("https://example.invalid","click")'
    assert client.post("/api/settings", json={"label_printer": payload}).status_code == 200
    response = job(
        client, job="Single new", to=1, user=payload,
        manual_url="https://example.org/ST05000001", manual_src=payload,
    )
    assert response.status_code == 200
    download = client.get("/export.xlsx")
    assert download.status_code == 200
    wb = load_workbook(io.BytesIO(download.data), data_only=False)
    for sheet, addresses in {
        "Settings": ["B3"],
        "ST-050": ["E2", "J2", "K2"],
        "Print Log": ["C2", "D2"],
    }.items():
        for address in addresses:
            assert wb[sheet][address].value == payload
            assert wb[sheet][address].data_type == "s"


def test_existing_partial_jobs_migrate_without_inventing_skipped_refs(tmp_path):
    db_path = tmp_path / "legacy.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute("""CREATE TABLE jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, user TEXT, printer TEXT, size TEXT,
            site TEXT, bld TEXT, job_type TEXT, first_ref TEXT, last_ref TEXT, count INTEGER,
            reprints INTEGER, skipped INTEGER, status TEXT NOT NULL DEFAULT 'Sent', undone_at TEXT,
            source_job_id INTEGER REFERENCES jobs(id), initial_print_opened INTEGER NOT NULL DEFAULT 0)""")
        conn.execute(
            "INSERT INTO jobs (at, user, site, bld, first_ref, last_ref, count, skipped) "
            "VALUES ('2026-01-01 12:00:00', 'Tester', 'ST', '050', 'ST05000003', "
            "'ST05000003', 1, 2)")

    app = create_app(str(db_path))
    app.testing = True
    app.config.update(
        AUTH_TESTING_ENABLED=True, AUTH_TEST_USER="test-user",
        TRUST_ALLOWED_EMAILS=frozenset({"labels-test@nhs.net"}),
    )
    client = app.test_client()
    old_job = client.get("/api/jobs").get_json()["jobs"][0]
    assert old_job["skipped"] == 2
    assert old_job["skipped_refs"] == []
    old_job_page = client.get(f"/print/{old_job['id']}").get_data(as_text=True)
    assert "Skipped label references:" in old_job_page
    assert "References unavailable for this older job" in old_job_page
    wb = load_workbook(io.BytesIO(client.get("/export.xlsx").data))
    assert wb["Print Log"]["R2"].value == "References unavailable for this older job"

    store = app.config["STORE"]
    with store.conn() as conn:
        conn.execute("UPDATE jobs SET skipped_refs = ? WHERE id = ?",
                     ('["ST05000002"]', old_job["id"]))
    partial_job_page = client.get(f"/print/{old_job['id']}").get_data(as_text=True)
    assert "ST05000002 (some references unavailable)" in partial_job_page


def test_svg_scales_to_other_sizes():
    url = "https://essentia.com/ST05000491"
    for w, h in [(80, 35), (100, 50), (60, 30)]:
        svg = render_svg("ST05000491", url, w, h)
        assert f'width="{w}mm"' in svg and "SCAN ME" in svg
    assert len(qr_matrix(url)) in (25, 29)
