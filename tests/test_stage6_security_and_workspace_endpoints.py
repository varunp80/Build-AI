"""Regression tests for Stage 6 centralized security, reports, and settings endpoints."""
from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from buildcycle.api import security
from buildcycle.api.main import app


def test_security_sanitization_rate_limit_and_audit_pg_ddl():
    raw = (
        "Failed connecting to postgresql://user:super_secret@db.neon.tech/neondb?sslmode=require "
        "password=leaked token=ghp_1234567890abcdef path=C:\\Users\\admin\\secret.txt"
    )
    cleaned = security.sanitize_detail(raw)
    assert "super_secret" not in cleaned
    assert "db.neon.tech" not in cleaned
    assert "leaked" not in cleaned
    assert "ghp_1234567890abcdef" not in cleaned
    assert "secret.txt" not in cleaned

    limiter = security.SlidingWindowLimiter()
    limiter.check("127.0.0.1", "test-bucket", 2, 60)
    limiter.check("127.0.0.1", "test-bucket", 2, 60)
    with pytest.raises(Exception) as exc_info:
        limiter.check("127.0.0.1", "test-bucket", 2, 60)
    assert getattr(exc_info.value, "status_code", None) == 429
    assert exc_info.value.headers.get("Retry-After")

    # Verify PostgreSQL audit table DDL uses BIGSERIAL PRIMARY KEY (not SQLite AUTOINCREMENT)
    executed_sql: list[str] = []

    class _FakePGConn:
        _is_postgres_adapter = True

        def execute(self, sql, params=()):
            executed_sql.append(sql)

        def commit(self):
            return None

    security.log_security_event(_FakePGConn(), "AUTH_TEST", "/api/v1/projects", "operator", "SUCCESS", "ok")
    assert any("BIGSERIAL PRIMARY KEY" in sql for sql in executed_sql)
    assert not any("AUTOINCREMENT" in sql for sql in executed_sql)


def test_browser_session_auth_demo_reset_guard_reports_and_settings(tmp_path, monkeypatch):
    db_path = tmp_path / "stage6_security.db"
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")
    monkeypatch.setenv("BACKEND_SHARED_SECRET", "forge-only-secret")
    monkeypatch.setenv("NEXUS_WORKSPACE_USERNAME", "operator")
    monkeypatch.setenv("NEXUS_WORKSPACE_PASSWORD", "op-pass-123")
    monkeypatch.setenv("BUILDCYCLE_ENFORCE_WORKSPACE_AUTH", "true")
    monkeypatch.delenv("BUILDCYCLE_ALLOW_DEMO_RESET", raising=False)
    security.limiter.reset()

    with TestClient(app) as client:
        # Unauthenticated workspace access is rejected when enforced
        assert client.get("/api/v1/workspace/bootstrap").status_code == 401

        # Forge BACKEND_SHARED_SECRET must NEVER work as a browser workspace token
        forge_attempt = client.get(
            "/api/v1/workspace/bootstrap",
            headers={"Authorization": "Bearer forge-only-secret"},
        )
        assert forge_attempt.status_code == 401

        # Invalid operator login fails
        bad_login = client.post("/api/v1/auth/session", json={"username": "operator", "password": "wrong"})
        assert bad_login.status_code == 401

        # Valid operator login issues browser session token
        login = client.post("/api/v1/auth/session", json={"username": "operator", "password": "op-pass-123"})
        assert login.status_code == 200
        token = login.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Demo reset remains disabled (403) even with valid browser session
        reset_resp = client.post("/api/v1/workspace/reset-demo", headers=headers)
        assert reset_resp.status_code == 403
        assert reset_resp.json()["detail"]["code"] == "DEMO_RESET_DISABLED"

        # Reports endpoint returns real database-derived metrics
        reports_resp = client.get("/api/v1/reports", headers=headers)
        assert reports_resp.status_code == 200
        rep_data = reports_resp.json()
        assert rep_data["dataOrigin"] == "LIVE_WORKSPACE_RECORDS"
        assert rep_data["synthetic"] is False
        assert rep_data["totals"]["projects"] >= 4
        assert len(rep_data["projectPerformance"]) >= 4

        # Settings endpoint persists non-secret preferences and strips secret/token/key/password fields
        save_resp = client.put(
            "/api/v1/settings",
            json={
                "currency": "INR",
                "companyName": "Nexus Test Co",
                "apiKey": "should-be-stripped",
                "dbPassword": "should-be-stripped",
            },
            headers=headers,
        )
        assert save_resp.status_code == 200
        saved = save_resp.json()["settings"]
        assert saved["currency"] == "INR"
        assert saved["companyName"] == "Nexus Test Co"
        assert "apiKey" not in saved
        assert "dbPassword" not in saved

        get_settings = client.get("/api/v1/settings", headers=headers)
        assert get_settings.status_code == 200
        assert get_settings.json()["persisted"] is True
        assert get_settings.json()["settings"]["currency"] == "INR"
