import io
import sqlite3

import pytest
from openpyxl import load_workbook

from labels_app import create_app
from labels_app.label_svg import qr_matrix, render_svg


@pytest.fixture
def client(tmp_path):
    app = create_app(str(tmp_path / "t.db"))
    return app.test_client()


def job(client, **kw):
    body = {"site": "ST", "bld": "050", "job": "Range", "from": 1, "to": 3, "user": "Tester", "size": "Pharmacy 80 x 35"}
    body.update(kw)
    return client.post("/api/jobs", json=body)


def test_state_has_seed_site_and_base_url(client):
    s = client.get("/api/state").get_json()
    assert s["settings"]["base_url"] == "https://essentia.com/"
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
    assert j["labels"][0]["url"] == "https://essentia.com/ST05000001"


def test_initial_print_dialog_is_one_time_and_old_job_pages_do_not_auto_print(client):
    job_id = job(client, to=1).get_json()["job_id"]
    assert "window.print()" not in client.get(f"/print/{job_id}").get_data(as_text=True)
    initial_page = client.get(f"/print/{job_id}?initial=1").get_data(as_text=True)
    assert "window.print()" in initial_page
    revisited_page = client.get(f"/print/{job_id}?initial=1").get_data(as_text=True)
    assert "window.print()" not in revisited_page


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
    assert ws["A2"].value == "ST05000001" and ws["C2"].value == "https://essentia.com/ST05000001"
    assert wb["Print Log"]["H2"].value == "ST05000001"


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
    client = app.test_client()
    old_job = client.get("/api/jobs").get_json()["jobs"][0]
    assert old_job["skipped"] == 2
    assert old_job["skipped_refs"] == []

    wb = load_workbook(io.BytesIO(client.get("/export.xlsx").data))
    assert wb["Print Log"]["R2"].value == "References unavailable for this older job"


def test_svg_scales_to_other_sizes():
    url = "https://essentia.com/ST05000491"
    for w, h in [(80, 35), (100, 50), (60, 30)]:
        svg = render_svg("ST05000491", url, w, h)
        assert f'width="{w}mm"' in svg and "SCAN ME" in svg
    assert len(qr_matrix(url)) in (25, 29)
