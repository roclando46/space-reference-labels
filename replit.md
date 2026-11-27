# Running this app on Replit

## Start the app

Use the **Start application** workflow. It runs:

```sh
python -m labels_app --host 0.0.0.0 --port 5000
```

The app is served on port 5000 for the Replit preview. For local development, see the commands in `README.md`.

## Data

The app uses `labels.db` in the project root by default. Keep this database backed up; do not delete or replace it when restarting the workflow. To use another database file, set `LABELS_DB`.

## Access

This app does not have a login. The project README says to use it only on the Trust network. Do not publish it or share access outside that network without adding suitable access controls.
