#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

# A pre-existing active database (or explicit LABELS_DB) always takes priority.
# Restore to a NEW file only; never replace the migration source or live data.
if [[ -z "${LABELS_DB:-}" && ! -e labels.db && -f .migration-backup/labels.db ]]; then
  python -m labels_app.backup restore-copy .migration-backup/labels.db labels.db
fi

exec python -m labels_app --host 0.0.0.0 --port "${PORT:?The artifact workflow must supply PORT}"
