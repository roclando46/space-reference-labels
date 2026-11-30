"""Space Reference Labels web app.

Run with:  python -m labels_app   (see README.md)
"""
import datetime as dt
import os
import re
import threading
import time
import uuid
from collections import OrderedDict, deque
from urllib.parse import urlsplit

from flask import Flask, Response, abort, g, jsonify, make_response, redirect, render_template, request, send_from_directory, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

from .auth import (
    CLERK_PROXY_PATH,
    AuthUnavailable,
    allowed_origins,
    approved_staff_emails,
    authenticate_trust_user,
    clerk_frontend_api_host,
    clerk_proxy_origin,
    create_clerk_client,
    proxy_clerk_frontend_api,
    valid_origin,
)
from .db import FAULT_REPORTING_BASE_URL, MAX_SEQ, DataError, Store, join_url, ref_for
from .excel import build_workbook
from .label_svg import label_info, render_svg

JOB_TYPES = ("Range", "Single new", "Replacement")
CLERK_JS_VERSION = "6.48.0"
CLERK_UI_VERSION = "1.46.0"


def create_app(db_path=None):
    app = Flask(__name__)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    db_path = db_path or os.environ.get("LABELS_DB") or os.path.join(os.getcwd(), "labels.db")
    store = Store(db_path)
    app.config["STORE"] = store
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
    app.config["CLERK_SECRET_KEY"] = os.environ.get("CLERK_SECRET_KEY")
    app.config["TRUST_ALLOWED_EMAILS"] = approved_staff_emails(
        os.environ.get("TRUST_ALLOWED_EMAILS", "")
    )
    if not app.config["TRUST_ALLOWED_EMAILS"]:
        app.logger.warning("trust_staff_allowlist_empty access_to_label_data_disabled")
    app.config["CLERK_PUBLISHABLE_KEY"] = os.environ.get("CLERK_PUBLISHABLE_KEY")
    app.config["CLERK_FAPI_HOST"] = clerk_frontend_api_host(app.config["CLERK_PUBLISHABLE_KEY"])
    app.config["CLERK_AUTHORIZED_PARTIES"] = allowed_origins()
    app.config["CLERK_LIVE"] = bool(
        app.config["CLERK_PUBLISHABLE_KEY"] and app.config["CLERK_PUBLISHABLE_KEY"].startswith("pk_live_")
    )
    app.config["CLERK_AUTH_CONFIGURED"] = bool(
        app.config["CLERK_SECRET_KEY"]
        and app.config["CLERK_PUBLISHABLE_KEY"]
        and app.config["CLERK_FAPI_HOST"]
        and app.config["CLERK_AUTHORIZED_PARTIES"]
    )
    if not app.config["CLERK_AUTH_CONFIGURED"]:
        app.logger.error(
            "trust_auth_configuration_incomplete secret_present=%s publishable_key_present=%s "
            "publishable_key_prefix_valid=%s frontend_api_host_valid=%s allowed_origin_count=%d",
            bool(app.config["CLERK_SECRET_KEY"]),
            bool(app.config["CLERK_PUBLISHABLE_KEY"]),
            bool(app.config["CLERK_PUBLISHABLE_KEY"] and app.config["CLERK_PUBLISHABLE_KEY"].startswith(("pk_test_", "pk_live_"))),
            bool(app.config["CLERK_FAPI_HOST"]),
            len(app.config["CLERK_AUTHORIZED_PARTIES"]),
        )
    clerk = create_clerk_client(app.config["CLERK_SECRET_KEY"])
    app.extensions["clerk_client"] = clerk
    app.extensions["trust_email_cache"] = OrderedDict()
    app.extensions["trust_email_cache_lock"] = threading.Lock()
    app.extensions["auth_rate_buckets"] = {}
    app.extensions["auth_rate_lock"] = threading.Lock()

    @app.context_processor
    def auth_template_context():
        fapi_host = app.config["CLERK_FAPI_HOST"]
        live = app.config["CLERK_LIVE"]
        proxy_url = CLERK_PROXY_PATH if live else ""
        if live:
            script_url = f"{CLERK_PROXY_PATH}/npm/@clerk/clerk-js@{CLERK_JS_VERSION}/dist/clerk.browser.js"
        elif fapi_host:
            script_url = f"https://{fapi_host}/npm/@clerk/clerk-js@{CLERK_JS_VERSION}/dist/clerk.browser.js"
        else:
            script_url = ""
        ui_script_url = (
            f"{CLERK_PROXY_PATH if live else f'https://{fapi_host}'}/npm/@clerk/ui@{CLERK_UI_VERSION}/dist/ui.browser.js"
            if live or fapi_host else ""
        )
        return {
            "clerk_publishable_key": app.config["CLERK_PUBLISHABLE_KEY"] or "",
            "clerk_script_url": script_url,
            "clerk_proxy_url": proxy_url,
            "clerk_ui_script_url": ui_script_url,
        }

    def auth_is_configured():
        if app.testing and app.config.get("AUTH_TESTING_ENABLED"):
            return True
        return app.config["CLERK_AUTH_CONFIGURED"]

    def rate_limited(bucket, limit, window_seconds):
        now = time.monotonic()
        client = request.remote_addr or "unknown"
        key = (bucket, client)
        with app.extensions["auth_rate_lock"]:
            buckets = app.extensions["auth_rate_buckets"]
            hits = buckets.setdefault(key, deque())
            while hits and hits[0] <= now - window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                return True
            hits.append(now)
            if len(buckets) > 2048:
                for old_key in list(buckets):
                    if not buckets[old_key] or buckets[old_key][-1] <= now - window_seconds:
                        buckets.pop(old_key, None)
                    if len(buckets) <= 2048:
                        break
            return False

    def request_identity():
        return authenticate_trust_user(
            app, request, clerk, app.config["CLERK_AUTHORIZED_PARTIES"]
        )

    def auth_failure(status, message):
        if request.path.startswith("/api/") or request.path.startswith("/auth/"):
            return jsonify(error=message), status
        if status == 401:
            # Replit probes "/" at startup and requires HTTP 200. Only render
            # the public sign-in form here; protected data still requires auth.
            if request.path == "/":
                return render_template("login.html", next_url="/")
            target = request.full_path.rstrip("?")
            return redirect(url_for("login", next=target))
        return make_response(render_template("auth_unavailable.html", message=message), status)

    @app.before_request
    def require_trust_access():
        g.request_id = uuid.uuid4().hex
        path = request.path
        if path.startswith("/static/") or path in {"/health", "/login", "/sign-up", "/auth/session", "/auth/logout"}:
            return None
        if path == CLERK_PROXY_PATH or path.startswith(CLERK_PROXY_PATH + "/"):
            if not app.config["CLERK_LIVE"] or not app.config["CLERK_SECRET_KEY"]:
                abort(404)
            if rate_limited("clerk-proxy", 240, 60):
                return jsonify(error="Too many requests. Try again shortly."), 429, {"Retry-After": "60"}
            return None
        if not auth_is_configured():
            return auth_failure(503, "Trust sign-in is not configured for this app.")

        if not app.testing and request.method not in {"GET", "HEAD", "OPTIONS"}:
            if not valid_origin(request, app.config["CLERK_AUTHORIZED_PARTIES"]):
                return auth_failure(403, "This request could not be verified.")
        g.trust_auth_required = True
        try:
            identity = request_identity()
        except AuthUnavailable as exc:
            app.logger.warning(
                "trust_auth_verification_failed request_id=%s error_type=%s",
                g.request_id, type(exc).__name__,
            )
            return auth_failure(503, "Sign-in verification is temporarily unavailable.")
        if not identity:
            return auth_failure(401, "Sign in with an approved, verified @nhs.net account to continue.")
        g.trust_identity = identity
        return None

    @app.after_request
    def secure_protected_responses(response):
        if (
            getattr(g, "trust_auth_required", False)
            or request.path == "/login"
            or request.path == "/sign-up"
            or request.path.startswith("/auth/")
        ):
            response.headers["Cache-Control"] = "no-store, private"
            response.headers["Vary"] = "Cookie, Authorization"
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if getattr(g, "request_id", None):
            response.headers.setdefault("X-Request-ID", g.request_id)
        return response

    @app.get("/health")
    def health():
        try:
            store.settings()
        except Exception as exc:
            app.logger.error(
                "health_check_failed request_id=%s error_type=%s",
                g.request_id, type(exc).__name__,
            )
            return jsonify(status="unavailable"), 503
        return jsonify(status="ok")

    @app.get("/login")
    def login():
        return render_auth_page("login")

    @app.get("/sign-up")
    def signup():
        return render_auth_page("signup")

    def render_auth_page(auth_mode):
        if not auth_is_configured():
            return auth_failure(503, "Trust sign-in is not configured for this app.")
        next_url = request.args.get("next", "/")
        parsed = urlsplit(next_url)
        if not next_url.startswith("/") or next_url.startswith("//") or parsed.scheme or parsed.netloc or "\\" in next_url:
            next_url = "/"
        try:
            identity = request_identity()
        except AuthUnavailable as exc:
            app.logger.warning(
                "trust_auth_login_check_failed request_id=%s error_type=%s",
                g.request_id, type(exc).__name__,
            )
            identity = None
        if identity:
            return redirect(next_url)
        return render_template("login.html", next_url=next_url, auth_mode=auth_mode)

    @app.post("/auth/session")
    def establish_session():
        if not auth_is_configured():
            return jsonify(error="Trust sign-in is not configured for this app."), 503
        if rate_limited("session", 12, 60):
            return jsonify(error="Too many sign-in attempts. Try again shortly."), 429, {"Retry-After": "60"}
        if not app.testing and not valid_origin(request, app.config["CLERK_AUTHORIZED_PARTIES"]):
            return jsonify(error="This request could not be verified."), 403
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer ") or len(auth_header) > 8192:
            return jsonify(error="Sign in to continue."), 401
        try:
            identity = request_identity()
        except AuthUnavailable as exc:
            app.logger.warning(
                "trust_auth_session_failed request_id=%s error_type=%s",
                g.request_id, type(exc).__name__,
            )
            return jsonify(error="Sign-in verification is temporarily unavailable."), 503
        if not identity:
            return jsonify(error="Access is limited to approved staff with a verified @nhs.net address. Contact the app administrator."), 403
        expires = identity.get("exp")
        try:
            max_age = min(300, int(expires) - int(time.time()))
        except (TypeError, ValueError):
            return jsonify(error="Your sign-in expired. Sign in again."), 401
        if max_age <= 0:
            return jsonify(error="Your sign-in expired. Sign in again."), 401
        response = jsonify(ok=True)
        response.set_cookie(
            "__session",
            auth_header[len("Bearer "):],
            max_age=max_age,
            httponly=True,
            secure=True,
            samesite="Lax",
            path="/",
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/auth/logout")
    def clear_session():
        if not app.testing and not valid_origin(request, app.config["CLERK_AUTHORIZED_PARTIES"]):
            return jsonify(error="This request could not be verified."), 403
        response = jsonify(ok=True)
        response.delete_cookie("__session", path="/", secure=True, httponly=True, samesite="Lax")
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.route(f"{CLERK_PROXY_PATH}/", defaults={"proxy_path": ""}, methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
    @app.route(f"{CLERK_PROXY_PATH}/<path:proxy_path>", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
    def clerk_proxy(proxy_path):
        if not app.config["CLERK_LIVE"] or not app.config["CLERK_SECRET_KEY"]:
            abort(404)
        origin = clerk_proxy_origin(request, app.config["CLERK_AUTHORIZED_PARTIES"])
        if not origin:
            app.logger.warning("clerk_proxy_origin_rejected request_id=%s", g.request_id)
            return jsonify(error="Sign-in is not configured for this address."), 400
        try:
            result = proxy_clerk_frontend_api(
                request, app.config["CLERK_SECRET_KEY"], origin
            )
        except AuthUnavailable as exc:
            app.logger.warning(
                "clerk_frontend_proxy_failed request_id=%s error_type=%s",
                g.request_id, type(exc).__name__,
            )
            return jsonify(error="Sign-in service is temporarily unavailable."), 502
        if result is None:
            return jsonify(error="The sign-in request is too large or invalid."), 413
        status, headers, cookies, body_bytes = result
        response = Response(body_bytes, status=status)
        for name, value in headers.items():
            response.headers[name] = value
        for cookie in cookies:
            response.headers.add("Set-Cookie", cookie)
        response.headers["Content-Length"] = str(len(body_bytes))
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(DataError)
    def data_error(e):
        return jsonify(error=str(e)), 400

    def body():
        return request.get_json(silent=True) or {}

    def site_bld(d):
        site, bld = str(d.get("site", "")).strip().upper(), str(d.get("bld", "")).strip()
        if not store.building(site, bld):
            raise DataError("Pick a site and building.")
        return site, bld

    def plan(d):
        """Work out the sequence numbers and checks for a job request. Raises DataError."""
        site, bld = site_bld(d)
        job = d.get("job")
        if job not in JOB_TYPES:
            raise DataError("Pick Range, Single new or Replacement.")
        if job == "Replacement":
            ref = str(d.get("ref", "")).strip().upper()
            m = re.fullmatch(re.escape(site + bld) + r"(\d{5})", ref)
            if not m or int(m.group(1)) < 1:
                raise DataError(f"Enter a space ref such as {site}{bld}00491.")
            seqs = [int(m.group(1))]
        else:
            try:
                a = int(d.get("from"))
                z = a if job == "Single new" else int(d.get("to"))
            except (TypeError, ValueError):
                raise DataError("Enter whole numbers for From and To.")
            if a < 1 or z > MAX_SEQ or z < a:
                raise DataError(f"Enter numbers from 1 to {MAX_SEQ}, with To not less than From.")
            seqs = list(range(a, z + 1))
        settings = store.settings()
        if len(seqs) > settings["max_job"]:
            raise DataError(f"This job has {len(seqs):,} labels. Print up to {settings['max_job']:,} at a time "
                            f"(change this in Settings).")
        manual = None
        if job != "Range" and d.get("manual_url"):
            url, src = str(d["manual_url"]).strip(), str(d.get("manual_src", "")).strip()
            ref = ref_for(site, bld, seqs[0])
            if not re.match(r"^https?://\S+$", url, re.I):
                raise DataError("The manual URL must start with https:// and have no spaces.")
            if ref.lower() not in url.lower():
                raise DataError(f"The manual URL must contain {ref}.")
            if not src:
                raise DataError("Enter the source of the manual URL, for example Estates ticket 1234.")
            manual = (seqs[0], url, src)
        return site, bld, job, seqs, manual, settings

    def describe(site, bld, seqs):
        return ref_for(site, bld, seqs[0]) + (f" to {ref_for(site, bld, seqs[-1])}" if len(seqs) > 1 else "")

    def describe_labels(labels):
        refs = [lb["ref"] for lb in labels]
        seqs = [lb["seq"] for lb in labels]
        if len(seqs) < 2 or seqs[-1] - seqs[0] + 1 == len(seqs):
            return refs[0] + (f" to {refs[-1]}" if len(refs) > 1 else "")
        return ", ".join(refs)

    # ---------- pages ----------
    @app.get("/")
    def index():
        return render_template(
            "index.html",
            fault_reporting_base_url=FAULT_REPORTING_BASE_URL,
        )

    @app.get("/help/guide")
    def staff_guide():
        return send_from_directory(
            os.path.join(os.path.dirname(__file__), "documents"),
            "staff-guide.pdf",
            mimetype="application/pdf",
            as_attachment=False,
            download_name="space-reference-labels-staff-guide.pdf",
        )

    @app.get("/print/<int:job_id>")
    def print_page(job_id):
        job = store.job(job_id)
        if not job:
            abort(404)
        auto_print = request.args.get("initial") == "1" and store.claim_initial_print(job_id)
        size = store.size(job["size"])
        labels = [render_svg(lb["ref"], lb["url"], size["w"], size["h"]) for lb in job["labels"]]
        return render_template("print.html", job=job, size=size, labels=labels,
                               printer=store.settings().get("label_printer", ""), auto_print=auto_print)

    # ---------- API ----------
    @app.get("/api/state")
    def state():
        return jsonify(settings=store.settings(), sites=store.sites())

    @app.post("/api/settings")
    def save_settings():
        return jsonify(settings=store.save_settings(body()))

    @app.post("/api/sites")
    def add_site():
        d = body()
        out = store.add_site_building(d.get("site"), d.get("site_name"), d.get("bld"), d.get("bld_name"))
        return jsonify(**out, sites=store.sites())

    @app.get("/api/buildings/<site>/<bld>")
    def building(site, bld):
        site, bld = site_bld({"site": site, "bld": bld})
        last = store.last_used(site, bld)
        return jsonify(last=last, next=min(last + 1, MAX_SEQ), recent=store.recent(site, bld))

    @app.get("/api/label.svg")
    def label_svg():
        a = request.args
        site, bld = site_bld(a)
        try:
            n = int(a.get("seq", "1"))
        except ValueError:
            raise DataError("Bad sequence number.")
        if not 1 <= n <= MAX_SEQ:
            raise DataError("Bad sequence number.")
        size = store.size(a.get("size", ""))
        manual = (a.get("manual_url") or "").strip() or None
        url = store.url_for(site, bld, n, a.get("base_url") or None, manual)
        svg = render_svg(ref_for(site, bld, n), url, size["w"], size["h"])
        return Response(svg, mimetype="image/svg+xml", headers={"X-Label-URL": url, "X-Label-Info": label_info(url, size["w"], size["h"])})

    @app.post("/api/preview")
    def preview():
        d = body()
        site, bld, job, seqs, manual, settings = plan(d)
        n = seqs[0]
        url = manual[1] if manual else store.url_for(site, bld, n, settings["base_url"])
        size = store.size(d.get("size", ""))
        return jsonify(ref=ref_for(site, bld, n), url=url, count=len(seqs), summary=describe(site, bld, seqs),
                       info=label_info(url, size["w"], size["h"]), svg=render_svg(ref_for(site, bld, n), url, size["w"], size["h"]))

    @app.post("/api/check")
    def check():
        """Tell the page which labels in the job are already printed, so it can ask before a reprint."""
        site, bld, job, seqs, manual, settings = plan(body())
        done = store.print_counts(site, bld, seqs)
        printed = sorted(done)
        out = dict(count=len(seqs), summary=describe(site, bld, seqs), printed=len(printed))
        if printed:
            out["printed_summary"] = describe(site, bld, printed) if len(printed) < 2 or printed[-1] - printed[0] + 1 == len(printed) \
                else f"{len(printed):,} labels between {ref_for(site, bld, printed[0])} and {ref_for(site, bld, printed[-1])}"
            if len(seqs) == 1:
                cnt, last = done[seqs[0]]
                out["last_printed"] = last
                out["times"] = cnt
        return jsonify(out)

    @app.post("/api/jobs")
    def create_job():
        d = body()
        site, bld, job, seqs, manual, settings = plan(d)
        done = store.print_counts(site, bld, seqs)
        choice = d.get("reprint")  # None, "all" or "skip"
        if done and choice not in ("all", "skip"):
            return jsonify(error="Some labels in this job are already printed. Confirm the reprint first.", needs_confirm=True), 409
        todo = [n for n in seqs if not (choice == "skip" and n in done)]
        if not todo:
            raise DataError("Every label in this job is already printed, so nothing is left to print.")
        user = str(d.get("user", "")).strip()[:60]
        if not user:
            raise DataError("Enter your name so the print log shows who printed.")
        size = store.size(d.get("size", ""))
        printer = settings.get("label_printer", "") or "Chosen in print box"
        manuals = store.manual_urls(site, bld, todo)
        labels = []
        for n in todo:
            ref = ref_for(site, bld, n)
            if manual and n == manual[0]:
                url = manual[1]
            elif n in manuals:
                url = manuals[n][0]
            else:
                url = join_url(settings["base_url"], ref)
            if ref.lower() not in url.lower():
                raise DataError(f"The QR URL for {ref} does not contain the space ref.")
            labels.append((n, ref, url, n in done))
        job_id = store.create_job(site, bld, job, labels, user, printer, size["name"], manual)
        if choice == "skip":
            store.set_skipped(job_id, [ref_for(site, bld, n) for n in seqs if n not in todo])
        return jsonify(job_id=job_id, count=len(labels), print_url=f"/print/{job_id}?initial=1")

    @app.post("/api/jobs/<int:job_id>/reprint")
    def reprint_job(job_id):
        source = store.job(job_id)
        if not source:
            abort(404)
        if source["status"] == "Undone":
            raise DataError("This job was undone. Start a new job from the labels page to confirm and log the print.")

        data = body()
        user = str(data.get("user", "")).strip()[:60]
        if not user:
            raise DataError("Enter your name so the print log shows who printed.")

        labels_by_ref = {lb["ref"].upper(): lb for lb in source["labels"]}
        requested_refs = data.get("refs")
        if requested_refs is None:
            labels = source["labels"]
        else:
            if not isinstance(requested_refs, list) or not requested_refs:
                raise DataError("Choose at least one label from this job to reprint.")
            normalized_refs = []
            for ref in requested_refs:
                if not isinstance(ref, str):
                    raise DataError("Choose labels from this job to reprint.")
                normalized_refs.append(ref.strip().upper())
            if any(ref not in labels_by_ref for ref in normalized_refs):
                raise DataError("Choose labels from this job to reprint.")
            selected_refs = set(normalized_refs)
            labels = [lb for lb in source["labels"] if lb["ref"].upper() in selected_refs]
        if not labels:
            raise DataError("Choose at least one label from this job to reprint.")

        seqs = [lb["seq"] for lb in labels]
        done = store.print_counts(source["site"], source["bld"], seqs)
        choice = data.get("reprint")
        if done and choice not in ("all", "skip"):
            return jsonify(error="Some labels in this job are already printed. Confirm the reprint first.",
                           needs_confirm=True, count=len(labels), printed=len(done),
                           selected_summary=describe_labels(labels),
                           printed_summary=describe_labels([lb for lb in labels if lb["seq"] in done])), 409

        todo = [lb for lb in labels if not (choice == "skip" and lb["seq"] in done)]
        if not todo:
            raise DataError("Every label in this job is already printed, so nothing is left to print.")

        settings = store.settings()
        printer = settings.get("label_printer", "") or source["printer"] or "Chosen in print box"
        repeated_labels = [(lb["seq"], lb["ref"], lb["url"], True) for lb in todo]
        new_job_id = store.create_job(source["site"], source["bld"], "Reprint", repeated_labels,
                                      user, printer, source["size"], source_job_id=job_id)
        if choice == "skip":
            skipped_refs = [lb["ref"] for lb in labels if lb["seq"] in done]
            store.set_skipped(new_job_id, skipped_refs)
        return jsonify(job_id=new_job_id, count=len(todo), print_url=f"/print/{new_job_id}?initial=1")

    @app.post("/api/jobs/<int:job_id>/undo")
    def undo(job_id):
        store.undo_job(job_id)
        return jsonify(ok=True)

    @app.get("/api/jobs")
    def jobs():
        return jsonify(jobs=store.jobs(limit=20))

    @app.get("/export.xlsx")
    def export():
        data = build_workbook(store)
        name = f"SpaceReferenceLabels-{dt.date.today():%Y-%m-%d}.xlsx"
        return Response(data, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    return app
