# Running this app on Replit

## Start the app

Use the **Start application** workflow. It runs:

```sh
python -m labels_app --host 0.0.0.0 --port 5000
```

The app is served on port 5000 for the Replit preview. For local development, see the commands in `README.md`.

## Data

The app uses `labels.db` in the project root by default. Keep this database backed up; do not delete or replace it when restarting the workflow. To use another database file, set `LABELS_DB`.

Create a consistent backup without stopping the app with `python -m labels_app.backup backup labels.db backups/labels-YYYY-MM-DD.db` (make the `backups` folder first). Validate it with `python -m labels_app.backup verify <backup-file>`. For recovery, use `python -m labels_app.backup restore-copy <backup-file> labels-restored.db`, verify the restored copy, then stop the app and follow the replacement steps in `README.md`. Restore commands never overwrite an existing database file.

## Access

The app requires Clerk sign-in. Only a verified email address ending exactly in `@nhs.net` is authorized. The server applies this check to all label pages, APIs, print-job pages, and Excel exports. An unauthenticated visitor is redirected to sign-in; direct API or workbook requests are not public.

This permits any verified `@nhs.net` account; it is not NHS single sign-on and does not prove Trust membership. Review that access scope with the Trust before sharing the preview or publishing. Keep the app behind HTTPS.

The sign-in email is processed by the Replit-managed Clerk service for verification; it is not stored in the local database or written to app logs. Obtain the Trust's privacy/security approval before wider sharing.

Replit-managed Clerk credentials are stored in Secrets as `CLERK_SECRET_KEY` and `CLERK_PUBLISHABLE_KEY`. For a published or separately hosted deployment, set `CLERK_AUTHORIZED_PARTIES` to its exact origin (or comma-separated origins, with no paths); the server fails closed when credentials or allowed origins are missing. Production Clerk frontend requests use the same-origin `/api/__clerk` proxy, which forwards only to Clerk's fixed Frontend API host.
