"""Focused production-readiness checks for the Nexus backend.

Covers: health endpoint, shared-secret requirement, absence of secret
leakage in responses, and that non-Jira routes remain public.
"""
from __future__ import annotations

import os

from fastapi.testclient import TestClient

import buildcycle.api.main as m


def _fresh_client(tmp_path, monkeypatch, secret: str | None = "prod-secret"):
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(tmp_path / "prod.db"))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")
    if secret is None:
        monkeypatch.delenv("BACKEND_SHARED_SECRET", raising=False)
    else:
        monkeypatch.setenv("BACKEND_SHARED_SECRET", secret)
    return TestClient(m.app)


def test_health_endpoint_is_public_and_healthy(tmp_path, monkeypatch):
    with _fresh_client(tmp_path, monkeypatch) as client:
        resp = client.get("/api/v1/health")
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["status"] == "healthy"
        assert body["service"] == "buildcycle-api"
        # No secrets may appear in any response body.
        assert "prod-secret" not in resp.text


def test_jira_routes_require_shared_secret(tmp_path, monkeypatch):
    with _fresh_client(tmp_path, monkeypatch, secret=None) as client:
        resp = client.post("/api/v1/jira/recommendation", json={})
        assert resp.status_code == 503, resp.text
        assert resp.json()["detail"]["code"] == "AUTHENTICATION_NOT_CONFIGURED"


def test_shared_secret_not_echoed_on_error(tmp_path, monkeypatch):
    with _fresh_client(tmp_path, monkeypatch, secret="prod-secret") as client:
        resp = client.post("/api/v1/jira/recommendation", json={})
        assert resp.status_code in (401, 404, 422, 503), resp.text
        assert "prod-secret" not in resp.text


def test_jira_routes_reject_missing_and_wrong_bearer(tmp_path, monkeypatch):
    with _fresh_client(tmp_path, monkeypatch, secret="prod-secret") as client:
        no_auth = client.post("/api/v1/jira/recommendation", json={})
        assert no_auth.status_code == 401
        assert no_auth.json()["detail"]["code"] == "UNAUTHORIZED"

        wrong = client.post(
            "/api/v1/jira/recommendation",
            json={},
            headers={"Authorization": "Bearer wrong-secret"},
        )
        assert wrong.status_code == 401
        assert wrong.json()["detail"]["code"] == "UNAUTHORIZED"
