---
name: Python port constraints
description: Product constraints for adding artifacts alongside the existing labels application.
---

Preserve the Python Flask runtime, SQLite database, backup and restore support,
Clerk authentication, SVG labels, Excel exports, print layouts, and history when
adding other artifacts. Do not rewrite the product into another language or
replace SQLite with PostgreSQL.

**Why:** The user explicitly required behavior and visual parity for the real
product, including all uncommitted publishing fixes, when preparing for a slide deck.

**How to apply:** Treat workspace scaffolding as infrastructure, not permission to
rebuild the app. Never overwrite or delete the database or backups, and do not
publish during the port. Keep new slides and other artifacts separate from the app.

Production-build and post-merge dependency installation must target Replit's project-local Python
site-packages rather than the system Python installation.

**Why:** The Nix-provided Python is externally managed and rejects ordinary
system-level pip installs with PEP 668. This caused setup to fail after the port
even though the application itself could run. Fixing post-merge setup alone does
not fix an artifact's separate production build command.

**How to apply:** Preserve a project-local installation target when changing
automated setup; do not use virtual environments or bypass system protections.
