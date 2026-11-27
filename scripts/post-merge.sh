#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
pnpm install --frozen-lockfile
# Nix's system Python is immutable. Install into Replit's project-local
# site-packages, which its Python runtime already includes on sys.path.
python_packages=".pythonlibs/lib/$(python -c 'import sys; print(f"python{sys.version_info.major}.{sys.version_info.minor}")')/site-packages"
python -m pip install --disable-pip-version-check --no-input \
  --upgrade --target "$python_packages" -r requirements.txt
# This product uses SQLite, not the scaffold's PostgreSQL package.
# Data adoption happens safely on first startup in scripts/start-labels.sh.
