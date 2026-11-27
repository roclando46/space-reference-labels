#!/bin/bash
set -e
pnpm install --frozen-lockfile
python -m pip install -r requirements.txt
# This product uses SQLite, not the scaffold's PostgreSQL package.
# Data adoption happens safely on first startup in scripts/start-labels.sh.
