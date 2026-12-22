"""Centralized security controls for the Nexus Cycle AI REST API.

Browser sessions and Forge service-to-service authentication are deliberately
separate:

* Forge -> Nexus uses ``BACKEND_SHARED_SECRET`` in ``jira_integration.py``.
* Browser -> Nexus uses short-lived HMAC-signed session tokens issued by
  ``POST /api/v1/auth/session`` using ``WORKSPACE_SESSION_SECRET`` (or an
  ephemeral per-process secret when unset). The Forge shared secret is NEVER
  accepted as a browser session token, and never shipped to the frontend.
* Optional admin bearer ``WORKSPACE_API_SECRET`` is available for scripted
  clients via ``require_workspace_auth``.

All controls are configured through environment variables so the existing Forge
integration and local development remain compatible while production can
enforce them without code changes.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse

logger = logging.getLogger("buildcycle.security")

# Ephemeral process-local signing key. Never derived from BACKEND_SHARED_SECRET.
_EPHEMERAL_SESSION_SECRET = secrets.token_hex(32)
_SESSION_TTL_SECONDS = 8 * 60 * 60

_SECRET_PATTERNS = (
    re.compile(r"postgresql(?:\+[a-z0-9]+)?://[^\s\"'<>]+", re.I),
    re.compile(r"(?i)\b(?:password|passwd|secret|token|api[_-]?key|authorization)\b\s*[:=]\s*\S+"),
    re.compile(r"\b(?:ghp|sk|eyJ)[A-Za-z0-9._-]{12,}\b"),
)
_PATH_PATTERN = re.compile(r"(?:[A-Za-z]:\\|/)[^\s\"'<>]{8,}")


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.getenv(name, "").strip()))
    except (TypeError, ValueError):
        return default


def sanitize_detail(text: Any) -> str:
    """Remove credentials, connection strings and local paths from error text."""
    out = str(text or "Request could not be completed")
    for pattern in _SECRET_PATTERNS:
        out = pattern.sub("[REDACTED]", out)
    out = _PATH_PATTERN.sub("[REDACTED]", out)
    return out[:400]


def security_error(status_code: int, code: str, message: str, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"detail": {"code": code, "message": sanitize_detail(message)}},
        headers=headers,
    )


def _session_secret() -> str:
    return (os.getenv("WORKSPACE_SESSION_SECRET") or "").strip() or _EPHEMERAL_SESSION_SECRET


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _sign(payload_b64: str) -> str:
    return _b64url(hmac.new(_session_secret().encode(), payload_b64.encode(), hashlib.sha256).digest())


def create_session_token(username: str, ttl_seconds: int = _SESSION_TTL_SECONDS) -> str:
    now = int(time.time())
    payload = {
        "sub": username,
        "scope": "browser",
        "iat": now,
        "exp": now + int(ttl_seconds),
        "nonce": secrets.token_hex(8),
    }
    encoded = _b64url(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    return f"{encoded}.{_sign(encoded)}"


def verify_session_token(token: str) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    encoded, signature = token.rsplit(".", 1)
    expected = _sign(encoded)
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
    except (ValueError, TypeError):
        return None
    if not isinstance(payload, dict) or payload.get("scope") != "browser":
        return None
    exp = payload.get("exp")
    if not isinstance(exp, (int, float)) or exp < time.time():
        return None
    return payload


def authenticate_operator(username: str, password: str) -> dict[str, Any] | None:
    """Verify configured browser operator credentials (constant-time)."""
    expected_user = (os.getenv("NEXUS_WORKSPACE_USERNAME") or "").strip()
    expected_pass = os.getenv("NEXUS_WORKSPACE_PASSWORD") or ""
    if not expected_user or not expected_pass:
        return {"configured": False, "authenticated": False}
    user_ok = hmac.compare_digest(username or "", expected_user)
    pass_ok = hmac.compare_digest(password or "", expected_pass)
    return {"configured": True, "authenticated": user_ok and pass_ok}


def _bearer_token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return ""


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]


def auth_enforced() -> bool:
    return _env_bool("BUILDCYCLE_ENFORCE_WORKSPACE_AUTH", False)


def demo_reset_allowed() -> bool:
    return _env_bool("BUILDCYCLE_ALLOW_DEMO_RESET", False)


def require_workspace_auth(request: Request) -> dict[str, Any]:
    """FastAPI dependency for workspace mutations.

    Transition mode (``BUILDCYCLE_ENFORCE_WORKSPACE_AUTH=false``) keeps existing
    browser clients working; setting it to ``true`` requires a valid browser
    session token or ``WORKSPACE_API_SECRET`` (never the Forge shared secret).
    """
    if not auth_enforced():
        return {"subject": "transition-operator", "auth": "transition"}

    token = _bearer_token(request)
    session = verify_session_token(token)
    if session:
        return {"subject": session.get("sub"), "auth": "browser-session"}

    admin_secret = (os.getenv("WORKSPACE_API_SECRET") or "").strip()
    if admin_secret and token and hmac.compare_digest(token, admin_secret):
        return {"subject": "workspace-admin", "auth": "admin-bearer"}

    raise _http_error(401, "UNAUTHORIZED", "A valid browser session token is required for workspace mutations")


def require_demo_reset_guard(request: Request) -> dict[str, Any]:
    """Destructive demo reset is disabled by default (never touches prod accidentally)."""
    if not demo_reset_allowed():
        raise _http_error(
            403,
            "DEMO_RESET_DISABLED",
            "Demo reset is disabled on this deployment. Restore the demo dataset in Demo Mode instead.",
        )
    return require_workspace_auth(request)


def _http_error(status_code: int, code: str, message: str, headers: dict[str, str] | None = None):
    from fastapi import HTTPException

    return HTTPException(status_code=status_code, detail={"code": code, "message": sanitize_detail(message)}, headers=headers)


class SlidingWindowLimiter:
    """Zero-dependency in-memory sliding-window limiter keyed by client + bucket."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def check(self, key: str, bucket: str, max_requests: int, window_seconds: int) -> None:
        if not _env_bool("BUILDCYCLE_RATE_LIMIT_ENABLED", True):
            return
        now = time.monotonic()
        cache_key = (key, bucket)
        with self._lock:
            hits = self._hits[cache_key]
            while hits and hits[0] <= now - window_seconds:
                hits.popleft()
            if len(hits) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - hits[0])) + 1)
                raise _http_error(
                    429,
                    "RATE_LIMITED",
                    "Too many requests. Please retry after the indicated interval.",
                    headers={"Retry-After": str(retry_after)},
                )
            hits.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindowLimiter()


def rate_limit(bucket: str, max_requests: int | None = None, window_seconds: int = 60):
    """FastAPI dependency factory for rate-limited route groups."""
    defaults = {
        "read": (10000, 60),
        "mutation": (10000, 60),
        "orchestration": (120, 60),
        "reset": (5, 60),
        "auth": (30, 60),
    }
    default_max, default_window = defaults.get(bucket, (1000, 60))

    async def dependency(request: Request) -> None:
        env_key = {
            "read": "BUILDCYCLE_RATE_LIMIT_READ",
            "mutation": "BUILDCYCLE_RATE_LIMIT_MUTATION",
            "orchestration": "BUILDCYCLE_RATE_LIMIT_ORCHESTRATION",
            "reset": "BUILDCYCLE_RATE_LIMIT_RESET",
            "auth": "BUILDCYCLE_RATE_LIMIT_AUTH",
        }.get(bucket)
        limit = _env_int(env_key, default_max) if env_key else default_max
        if max_requests is not None:
            limit = max_requests
        limiter.check(_client_ip(request), bucket, limit, _env_int("BUILDCYCLE_RATE_LIMIT_WINDOW", window_seconds))

    return dependency


def log_security_event(
    conn: Any,
    event_type: str,
    route: str,
    subject: str,
    status: str,
    detail: str = "",
) -> None:
    """Record security-relevant REST mutations without storing credentials or payloads."""
    try:
        from backend.app.database.connection import _is_pg_adapter

        is_pg = _is_pg_adapter(conn)
        id_col = "BIGSERIAL PRIMARY KEY" if is_pg else "INTEGER PRIMARY KEY AUTOINCREMENT"
        default_ts = (
            "(to_char(NOW() AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"'))"
            if is_pg
            else "(datetime('now'))"
        )
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS workspace_security_audit (
                id {id_col},
                event_type TEXT NOT NULL,
                route TEXT NOT NULL,
                subject TEXT NOT NULL,
                status TEXT NOT NULL,
                detail TEXT,
                created_at TEXT NOT NULL DEFAULT {default_ts}
            )
            """
        )
        conn.execute(
            "INSERT INTO workspace_security_audit (event_type, route, subject, status, detail) VALUES (?, ?, ?, ?, ?)",
            (event_type[:64], route[:200], subject[:64], status[:32], sanitize_detail(detail)[:400]),
        )
        conn.commit()
    except Exception as exc:  # pragma: no cover - audit must never break a request
        logger.warning("Security audit write failed: %s", sanitize_detail(exc))


def verify_project_scope(conn: Any, project_id: str | None) -> None:
    """Reject project-scoped mutations referencing unknown/foreign workspace IDs."""
    if not project_id:
        return
    row = conn.execute("SELECT 1 FROM workspace_projects WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        raise _http_error(404, "PROJECT_NOT_FOUND", "Referenced project does not exist in this workspace")


def sanitized_cors_config() -> tuple[list[str], str | None]:
    """Harden CORS: never emit a wildcard origin regex together with credentials."""
    raw = os.getenv("BUILDCYCLE_CORS_ORIGINS") or os.getenv("CORS_ALLOW_ORIGINS") or ""
    origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip() and o.strip() != "*"]
    regex = (os.getenv("BUILDCYCLE_CORS_ORIGIN_REGEX") or "").strip() or None
    if regex == ".*":
        regex = r"^https://.*\.vercel\.app$"
    return origins, regex
