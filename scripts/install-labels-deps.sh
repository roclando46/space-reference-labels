#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

# Replit adds this project-local site-packages directory to Python's path.
# Never install into immutable Nix system directories.
python_packages=".pythonlibs/lib/$(python -c 'import sys; print(f"python{sys.version_info.major}.{sys.version_info.minor}")')/site-packages"
python -m pip install --disable-pip-version-check --no-input \
  --upgrade --target "$python_packages" -r requirements.txt
