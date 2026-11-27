#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
pnpm install --frozen-lockfile
bash scripts/install-labels-deps.sh
# This product uses SQLite, not the scaffold's PostgreSQL package.
# Data adoption happens safely on first startup in scripts/start-labels.sh.
