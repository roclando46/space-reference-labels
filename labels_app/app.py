"""Space Reference Labels web app.

Run with:  python -m labels_app   (see README.md)
"""
import datetime as dt
import os
import re

from flask import Flask, Response, abort, jsonify, render_template, request

from .db import MAX_SEQ, DataError, Store, join_url, ref_for
from .excel import build_workbook
from .label_svg import label_info, render_svg

JOB_TYPES = ("Range", "Single new", "Replacement")


def create_app(db_path=None):
    app = Flask(__name__)
    db_path = db_path or os.environ.get("LABELS_DB") or os.path.join(os.getcwd(), "labels.db")
    store = Store(db_path)
    app.config["STORE"] = store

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
        return render_template("index.html")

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
