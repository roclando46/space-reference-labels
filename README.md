# Space Reference Labels (web app)

A small web app to print Space Reference Number labels for Essentia across the estate, as a range or as one-off labels.

Each label shows the title "Space Reference Number", the space ref (site code + 3 digit building code + 5 digit sequence, for example ST05000491) and a monochrome QR code with a SCAN ME border. The QR code holds the base URL plus the space ref, for example https://essentia.com/ST05000491.

## What it does

- Pick a site and building from drop-down lists, or add a new site or building.
- Print a Range (for example 1 to 100), a Single new label, or a Replacement for an existing label.
- From fills with the next unused number for the building.
- Asks for confirmation before any label is printed again. For a range you can reprint all or skip the printed ones.
- Edit the QR base URL in Settings. Every QR code is the base URL plus the space ref.
- Give a single label a manual QR URL, with a source (for example an Estates ticket). The URL must contain the space ref. Replacements reuse it.
- Label sizes are set in Settings. The layout scales to the size, starting with the Pharmacy label, 80 x 35 mm.
- Every print job is logged with who printed it. If a job did not print, undo it from its print page and its numbers become free again.
- Export to Excel at any time: Settings, Sites, one sheet per site and building (for example ST-050) and the Print Log.

## How it is built

- Python 3.10 or newer, Flask, Clerk sign-in, and a SQLite database file (labels.db). Everyone using the app shares the same data.
- The label is drawn as SVG in mm, so it prints sharp at any printer resolution. QR codes come from segno, error correction M.
- Printing uses the browser's print box. The print page sets the page size to the label size.

## Run it

On Windows:

1. Install Python 3.11 or newer.
2. Double-click `install.bat` once.
3. Double-click `run.bat`. Open http://localhost:8080 in Edge or Chrome.

On any system:

```
pip install -r requirements.txt
python -m labels_app --port 8080
```

## Back up and restore the database

The shared database contains sites, settings, label details and print history. Make backups to a separate, access-controlled folder. The backup command uses SQLite's online backup API, so the app can keep serving label work while the snapshot is created.

Create a backup (create the folder once first):

```
mkdir backups
python -m labels_app.backup backup labels.db backups/labels-YYYY-MM-DD.db
```

If the app uses a different file, pass that path instead of `labels.db` (or the path configured in `LABELS_DB`). The command validates the completed backup before reporting success. Keep multiple dated copies rather than reusing one file.

Before restoring, validate the backup:

```
python -m labels_app.backup verify backups/labels-YYYY-MM-DD.db
```

Restore it to a **new path** and validate that copy too. Restore does not overwrite an existing file:

```
python -m labels_app.backup restore-copy backups/labels-YYYY-MM-DD.db labels-restored.db
python -m labels_app.backup verify labels-restored.db
```

To replace the live database, first stop the app so no one can write to it. Keep the current database as a separate dated file, and move any `labels.db-wal` or `labels.db-shm` sidecar files alongside it if present. Then move the validated `labels-restored.db` into the configured live database path and start the app. Verify the sites, settings and print history in the app. Do not delete the previous database until the restored app has been checked.

## Access and sign-in

The app uses Clerk for sign-in. Only accounts with a **verified exact `@nhs.net` email address listed in `TRUST_ALLOWED_EMAILS`** can view label pages, call the API, open print jobs, or download the Excel workbook. The server enforces this boundary for every protected request, with Clerk verification results cached for up to 30 seconds; hiding the sign-in page or calling an API directly does not bypass it. Authentication credentials and passwords are handled by Clerk and are not stored in `labels.db`. The sign-in email is sent to the Replit-managed Clerk service for verification; the app does not store emails in SQLite or log them. Obtain the Trust's privacy/security approval for that processing before wider sharing.

Set the server-only `TRUST_ALLOWED_EMAILS` configuration to comma-separated, explicitly approved staff NHSmail addresses. Matching is case-insensitive and requires the **same address** to be both listed and verified by Clerk. Domain entries and wildcards do not grant access. An empty, missing, or entirely invalid list denies everyone access to label data; the public sign-in page and health check remain available. Do not infer approval from an existing account or previous sign-in. The Trust must confirm membership and approve each person before adding them. Approved staff retain the existing shared read/write permissions; this is not a role-management system or NHS single sign-on. Account registration alone never grants access.

Configure the list separately for each intended environment, keep it out of source control and browser code, and restart the app after additions or removals. Restarting also clears cached decisions, so a removed address cannot continue using an existing session. If an approved account loses email verification at Clerk, cached verification can last up to 30 seconds. No staff are approved by default. Use HTTPS whenever the app is reachable from another device; authentication cookies are Secure and HttpOnly.

The Replit-managed Clerk keys are supplied as Replit Secrets (`CLERK_SECRET_KEY` and `CLERK_PUBLISHABLE_KEY`). For a deployment or a non-local network installation, set `CLERK_AUTHORIZED_PARTIES` to the exact browser origin(s), comma-separated, for example `https://labels.example.org`. Do not include a path. The development preview origin and loopback origins are allowed automatically during development; they are not a substitute for configuring the production origin.

To let other PCs on the Trust network use a local installation, run `python -m labels_app --host 0.0.0.0 --port 8080` behind an HTTPS reverse proxy and set `CLERK_AUTHORIZED_PARTIES` to that HTTPS origin. Keep `labels.db` backed up. Do not expose the app over plain HTTP or publish/share it until the permitted email scope and HTTPS origin have been reviewed.

## Printing and the printer choice

A web page cannot pick the printer by itself. Each print opens the browser's print box. To stop My Print being picked by mistake:

- Put the label printer's name in Settings. The print page shows it in a pastel red bar above the labels.
- In the print box set paper size to the label size, margins None, scale 100%. Chrome and Edge remember this for the printer.
- On a PC used only for labels, make the label printer the Windows default and start Chrome or Edge with `--kiosk-printing`. Labels then go straight to the default printer with no print box.

## Tests

```
pip install pytest
python -m pytest
```
