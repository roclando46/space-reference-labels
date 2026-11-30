# Threat Model

## Project Overview

Space Reference Labels is a single-tenant Flask (Python 3.11) web app that generates
and prints building "space reference" QR labels and keeps a print history. It stores
data in a local SQLite file (`labels.db`), renders labels as server-generated SVG,
and exports an Excel workbook. It is served by waitress on port 5000 (Replit preview /
external port 80). Authentication is delegated to Replit-managed Clerk; access is
restricted server-side to an explicit allowlist of verified `@nhs.net` addresses.

Users are NHS Trust staff. There is a single shared dataset with no per-user or
per-tenant data partitioning and no role separation — every authenticated user has
full read/write access to all sites, buildings, jobs, settings and exports.

## Assets

- **Label and print history data** — sites, buildings, QR URLs, print jobs, and the
  names of staff who printed each job (mild PII). Stored in `labels.db`.
- **App settings** — base QR URL, printer name, max job size. Tampering with `base_url`
  changes the QR target of all newly printed labels.
- **Clerk credentials** — `CLERK_SECRET_KEY` and `CLERK_PUBLISHABLE_KEY` in Secrets.
  The secret key is injected into upstream requests by the Clerk frontend proxy.
- **Session tokens** — Clerk session JWT stored in the `__session` cookie.

## Trust Boundaries

- **Browser → Flask API** — every request crosses this boundary. `before_request`
  (`require_trust_access`) authenticates all paths except an explicit allowlist
  (`/static/`, `/health`, `/login`, `/sign-up`, `/auth/session`, `/auth/logout`, Clerk proxy).
- **Flask → SQLite** — all queries use parameterized statements (`db.py`).
- **Flask → Clerk** — `authenticate_request` verifies session tokens; the
  `/api/__clerk` proxy forwards only to the fixed Clerk Frontend API host.
- **Public / Authenticated** — enforced server-side via Clerk + exact-email allowlist.
- **No User / Admin boundary** — all authenticated users are equivalent (see below).

## Scan Anchors

- Production entry points: `labels_app/app.py` (all routes), `labels_app/__main__.py`.
  The web artifact (`artifacts/space-reference-labels`) owns `/` and `/api`; the
  Express `api-server` artifact owns only `/api/healthz` (non-sensitive).
- Auth enforcement: `labels_app/app.py` (`require_trust_access`) and
  `labels_app/auth.py` (`authenticate_trust_user`, `_verified_trust_email`,
  `_is_allowed_user`, `valid_origin`, Clerk proxy).
- Data layer (all parameterized): `labels_app/db.py`.
- SVG rendering (escapes `ref`/`title`; URL only goes into QR matrix): `labels_app/label_svg.py`.
- Excel export: `labels_app/excel.py` (writes user-influenced free text into cells;
  no formula-injection neutralization — see new finding).
- CLI backup/restore (operator-only, not web-reachable): `labels_app/backup.py`.
- Dev-only: `tests/`, `artifacts/mockup-sandbox` (Canvas mockup).

## Threat Categories

### Spoofing / Improper Authentication

Authentication is handled by Clerk and enforced on every non-allowlisted path.
Session tokens are verified server-side (`authenticate_request`) with
`authorized_parties` bound to configured origins; the app fails closed when Clerk
config is incomplete. The `__session` cookie is `HttpOnly`, `Secure`, `SameSite=Lax`.
This mechanism is sound.

### Elevation of Privilege / Broken Access Control

Access to label data now requires the signed-in, verified `@nhs.net` address to be
present in the server-side `TRUST_ALLOWED_EMAILS` exact allowlist
(`_verified_trust_email` / `_is_allowed_user` in `auth.py`); registration alone and a
verified NHSmail address alone are not sufficient, and an empty allowlist denies all
access (fail closed). This closes the earlier "any NHSmail user nationwide" exposure.
A residual, accepted design limitation remains: there is no admin/user role
separation, so every approved staff member has full read/write access to all data,
settings and exports (tracked as task #15). Required guarantee: the allowlist must be
maintained accurately and a restart applied after revocations.

### Tampering / CSRF

State-changing requests (non GET/HEAD/OPTIONS) require a matching `Origin` header
against the allowlist (`valid_origin`), providing CSRF protection without tokens.
Inputs are validated server-side (sequence ranges, URL format, size bounds). QR URLs
are checked to contain the expected space ref.

### Injection

All SQL uses parameterized queries. SVG output escapes text; user-controlled URLs are
encoded only into the QR matrix (numeric modules), not into HTML/attributes. The
frontend renders stored user data via `textContent`, not `innerHTML`. No shell or
template injection paths. The Clerk proxy pins the upstream host and blocks path
traversal, preventing SSRF. One residual weakness: the Excel export does not
neutralize leading formula characters in user-influenced cells (spreadsheet formula
injection; LOW, insider-constrained — see new finding).

### Information Disclosure

`@nhs.net` sign-in emails are not stored or logged (only allow/deny cached). Error
handlers return generic messages. Protected responses set `Cache-Control: no-store`.
Access is constrained to the approved staff allowlist; within that group the single
shared dataset is fully readable (print history including staff names).

### Denial of Service

Auth/session and Clerk-proxy endpoints are rate-limited. Request bodies are capped
(`MAX_CONTENT_LENGTH` 64 KiB; proxy request/response size limits). Job size is bounded
by `max_job` (<= 5000). Upstream Clerk calls use bounded timeouts.
