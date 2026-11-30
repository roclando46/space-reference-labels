"""Authentication helpers for the Trust-only labels application."""
import os
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from clerk_backend_api import AuthenticateRequestOptions, Clerk, authenticate_request

TRUST_EMAIL_DOMAIN = "nhs.net"
CLERK_PROXY_PATH = "/api/__clerk"
CLERK_FRONTEND_API = "https://frontend-api.clerk.dev"
MAX_PROXY_REQUEST_BYTES = 64 * 1024
MAX_PROXY_RESPONSE_BYTES = 8 * 1024 * 1024


class AuthUnavailable(Exception):
    """Raised when Clerk cannot be reached to verify an otherwise protected request."""


def allowed_origins(environ=None):
    """Return exact browser origins permitted to create Clerk sessions."""
    environ = environ or os.environ
    origins = set()
    for value in environ.get("CLERK_AUTHORIZED_PARTIES", "").split(","):
        origin = value.strip().rstrip("/")
        if not origin:
            continue
        try:
            parsed = urlsplit(origin)
            host = parsed.hostname
            port = parsed.port
        except ValueError:
            continue
        if (
            parsed.scheme not in {"http", "https"}
            or not host
            or parsed.username
            or parsed.password
            or parsed.path
            or parsed.query
            or parsed.fragment
            or (parsed.scheme == "http" and host not in {"localhost", "127.0.0.1", "::1"})
        ):
            continue
        origins.add(f"{parsed.scheme}://{parsed.netloc}")
    publishable_key = environ.get("CLERK_PUBLISHABLE_KEY", "")
    is_live = publishable_key.startswith("pk_live_")
    dev_host = environ.get("REPLIT_DEV_DOMAIN", "").strip()
    if dev_host and not is_live:
        origins.add(f"https://{dev_host}")
    if not is_live:
        origins.update({
            "http://localhost:8080",
            "http://127.0.0.1:8080",
            "http://localhost:5000",
            "http://127.0.0.1:5000",
        })
    return sorted(origins)


def clerk_frontend_api_host(publishable_key):
    """Decode the public Clerk key's Frontend API host without exposing the key."""
    import base64

    if not publishable_key or not publishable_key.startswith(("pk_test_", "pk_live_")):
        return None
    encoded = publishable_key.split("_", 2)[2]
    try:
        host = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode("ascii").lower().rstrip("$")
    except (ValueError, UnicodeDecodeError):
        return None
    labels = host.split(".")
    if (
        len(host) > 253
        or len(labels) < 2
        or any(
            not label
            or len(label) > 63
            or not label[0].isalnum()
            or not label[-1].isalnum()
            or not all(char.isalnum() or char == "-" for char in label)
            for label in labels
        )
    ):
        return None
    return host


def create_clerk_client(secret_key):
    """Create a shared Clerk client with a bounded upstream timeout."""
    return Clerk(bearer_auth=secret_key, timeout_ms=5000) if secret_key else None


def approved_staff_emails(value):
    """Parse operator-approved exact NHSmail addresses; never allow domain wildcards."""
    return frozenset(
        email
        for item in value.split(",")
        if (email := item.strip().casefold())
        and re.fullmatch(r"[a-z0-9.!#$%&'+/=?^_`{|}~-]+@nhs\.net", email)
    )


def _verified_trust_email(user, approved_emails):
    for address in getattr(user, "email_addresses", None) or []:
        email = getattr(address, "email_address", "") or ""
        verification = getattr(address, "verification", None)
        status = getattr(verification, "status", None)
        if (
            email.casefold().endswith(f"@{TRUST_EMAIL_DOMAIN}")
            and email.casefold() in approved_emails
            and status == "verified"
        ):
            return True
    return False


def _is_allowed_user(app, clerk, user_id):
    """Cache decisions bound to the current server-side approval policy."""
    approved_emails = app.config["TRUST_ALLOWED_EMAILS"]
    if not approved_emails:
        return False
    now = time.monotonic()
    cache = app.extensions["trust_email_cache"]
    lock = app.extensions["trust_email_cache_lock"]
    with lock:
        cached = cache.get(user_id)
        if cached and cached[0] > now and cached[2] == approved_emails:
            return cached[1]

    try:
        allowed = _verified_trust_email(clerk.users.get(user_id=user_id), approved_emails)
    except Exception as exc:
        raise AuthUnavailable from exc

    with lock:
        cache[user_id] = (now + 30, allowed, approved_emails)
        if len(cache) > 2048:
            expired = [key for key, value in cache.items() if value[0] <= now]
            for key in expired:
                cache.pop(key, None)
            while len(cache) > 2048:
                cache.pop(next(iter(cache)))
    return allowed


def authenticate_trust_user(app, request, clerk, authorized_parties):
    """Return an authorized Clerk session payload, or None for any denial."""
    if app.testing and app.config.get("AUTH_TESTING_ENABLED"):
        test_user = app.config.get("AUTH_TEST_USER")
        test_email = app.config.get("AUTH_TEST_EMAIL", "labels-test@nhs.net")
        if (
            not test_user
            or not test_email.casefold().endswith(f"@{TRUST_EMAIL_DOMAIN}")
            or test_email.casefold() not in app.config["TRUST_ALLOWED_EMAILS"]
        ):
            return None
        return {
            "sub": test_user,
            "exp": int(time.time()) + 60,
        }

    secret_key = app.config.get("CLERK_SECRET_KEY")
    if not secret_key or not authorized_parties:
        return None

    try:
        state = authenticate_request(
            request,
            AuthenticateRequestOptions(
                secret_key=secret_key,
                authorized_parties=authorized_parties,
                accepts_token=["session_token"],
            ),
        )
    except Exception as exc:
        raise AuthUnavailable from exc

    if not state.is_signed_in:
        return None
    payload = state.payload or {}
    user_id = payload.get("sub")
    if not user_id or not _is_allowed_user(app, clerk, user_id):
        return None
    return payload


def valid_origin(request, origins):
    return request.headers.get("Origin", "").rstrip("/") in origins


def clerk_proxy_origin(request, origins):
    """Use an approved public HTTPS origin, never the internal HTTP scheme."""
    host = request.host.casefold()
    for origin in origins:
        parsed = urlsplit(origin)
        if parsed.scheme == "https" and parsed.netloc.casefold() == host:
            return origin
    return None


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def proxy_clerk_frontend_api(request, secret_key, origin):
    """Forward only Clerk Frontend API requests through the fixed Clerk host."""
    if request.content_length and request.content_length > MAX_PROXY_REQUEST_BYTES:
        return None

    path = request.path[len(CLERK_PROXY_PATH):]
    if not path or path.startswith("//") or ".." in path.split("/") or "\\" in path:
        return None

    query = request.query_string.decode("latin-1")
    url = f"{CLERK_FRONTEND_API}/{path.lstrip('/')}"
    if query:
        url = f"{url}?{query}"

    body = request.get_data(cache=False)
    if len(body) > MAX_PROXY_REQUEST_BYTES:
        return None

    headers = {
        name: value
        for name, value in request.headers.items()
        if name.lower() not in {
            "host", "content-length", "connection", "transfer-encoding",
            "accept-encoding", "clerk-secret-key", "clerk-proxy-url",
        }
    }
    headers["Clerk-Proxy-Url"] = f"{origin}{CLERK_PROXY_PATH}"
    headers["Clerk-Secret-Key"] = secret_key
    outgoing = Request(
        url,
        data=body if request.method not in {"GET", "HEAD"} else None,
        headers=headers,
        method=request.method,
    )

    opener = build_opener(_NoRedirect)
    try:
        upstream = opener.open(outgoing, timeout=8)
    except HTTPError as exc:
        upstream = exc
    except (URLError, TimeoutError, OSError):
        raise AuthUnavailable

    try:
        response_body = upstream.read(MAX_PROXY_RESPONSE_BYTES + 1)
        status = getattr(upstream, "status", None) or getattr(upstream, "code", 502)
        response_headers = {
            name: value
            for name, value in upstream.headers.items()
            if name.lower() not in {
                "connection", "transfer-encoding", "keep-alive",
                "content-length", "set-cookie",
            }
        }
        cookies = upstream.headers.get_all("Set-Cookie") or []
    finally:
        upstream.close()

    if len(response_body) > MAX_PROXY_RESPONSE_BYTES:
        raise AuthUnavailable
    return status, response_headers, cookies, response_body
