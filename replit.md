# Space Reference Labels

The existing Python Flask app has been preserved in the multi-artifact workspace.
This task only ports the app; the project overview slides are separate work.

## Run and test

- Start **artifacts/space-reference-labels: web** in Workflows. Its managed service
  runs `bash scripts/start-labels.sh` with the allocated `PORT`.
- Local CLI: `python -m labels_app --port 8080`.
- Tests: `python -m pytest tests`.
- Python dependencies: `requirements.txt`, also tracked by `pyproject.toml`.
- Original Python source, templates, scripts, and styles live in
  `artifacts/space-reference-labels/labels_app`. The root `labels_app` symlink
  preserves the existing CLI and imports.

## Data and routing

The app still uses SQLite. Do not push the scaffold's PostgreSQL schema or replace
SQLite. `labels.db` in the workspace root remains the default; `LABELS_DB` overrides
it. On first migrated startup only, if no active database or override exists, the
launcher creates a validated, non-overwriting copy of `.migration-backup/labels.db`.
It never overwrites or deletes the original database or backups.

Keep the Reserved VM hosting setting: local SQLite must not be put behind multiple
autoscaled instances. Local data is not a durable deployment backup; the existing
backup/restore procedures in `README.md` still apply.

The web artifact serves Flask at `/`, including its `/api`, `/auth`, `/static`,
`/print`, and `/export.xlsx` routes. The unused Express scaffold only owns its
existing `/api/healthz` endpoint so it cannot intercept the Flask APIs or Clerk
proxy. The scaffold packages remain available for future work, not for this app's
data.

## Fault-reporting workflow

The QR destination is a reserved placeholder; no fault-reporting form or intake
route is live. Keep submissions disabled until the Trust approves the destination
system, receiving Estates/Facilities queue, and exact retention period.

When approved, the proposed minimum fields are the prefilled space reference,
issue category, issue description, and urgency/impact. Limit report access to the
designated Estates team; verified `@nhs.net` sign-in alone does not establish
team membership. If email alerts are enabled, send only the reference to an
approved queue, not report details. Follow the Trust records-retention policy
once its exact period is confirmed. Do not add fault reports to the existing
label SQLite database. Do not collect reporter contact details, photos, or
patient details without separate approval.

## Access and publishing constraints

Preserve Clerk sign-in, verified exact `@nhs.net` email checking, the server-only
`TRUST_ALLOWED_EMAILS` exact staff allowlist, and the existing same-origin production
Clerk proxy. Missing/empty allowlists deny all label-data access. Registration alone
does not grant access. The Trust must approve each listed staff member; this is not
NHS single sign-on or automatic proof of Trust membership. Approved staff retain
shared read/write permissions. Restart after allowlist changes to apply revocations.

Credentials remain in Secrets. Production requires `CLERK_AUTHORIZED_PARTIES` with
the exact approved HTTPS origin; the existing production setting is retained.
Keep the anonymous-safe root response at HTTP 200 when auth is configured, without
exposing label data. Missing auth configuration must still fail closed.

Backup/restore CLI, SVG labels, Excel workbooks, label dimensions, print/reprint,
undo, and job history are unchanged. Do not publish as part of the port.
