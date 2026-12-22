"""Integration tests for the read-only Jira recommendation endpoint with
server-side Jira-to-Nexus mappings and shared-secret authentication."""
from __future__ import annotations

from datetime import datetime, timezone

import sqlite3

from fastapi.testclient import TestClient

from buildcycle.api.main import app, orchestrator


JIRA_SITE = "https://buildcycle-ai-dev.atlassian.net"
JIRA_PROJECT = {"id": "10001", "key": "ABC", "name": "Alpha Bridge"}
JIRA_PROJECT_2 = {"id": "10002", "key": "XYZ", "name": "Zeta Bridge"}
NEXUS_PROJECT = "PRJ-TX-RECV"

ISSUES = [
    {
        "id": "10002",
        "key": "ABC-1",
        "summary": "Replace main beam",
        "description": "Unverified note about the beam.",
        "issueType": "Task",
        "status": "In Progress",
        "priority": "High",
        "assignee": "Alice",
        "reporter": "Bob",
        "created": "2026-01-01T00:00:00.000Z",
        "updated": "2026-02-01T00:00:00.000Z",
        "labels": ["structural"],
    }
]

EXPECTED_AGENT_IDS = {
    "discover_assets",
    "assess_interoperability",
    "assess_condition",
    "assess_transfer_authorization",
    "analyse_procurement",
    "waste_intelligence",
    "project_risk",
    "construction_memory",
}

VALID_DECISIONS = {
    "TRANSFER_AND_REUSE",
    "REQUEST_HUMAN_APPROVAL",
    "REQUEST_ENGINEERING_REVIEW",
    "PROCURE_NEW",
    "ELIMINATED",
}

SHARED_SECRET = "test-shared-secret-value"


def _payload(jira_project=JIRA_PROJECT, **overrides):
    payload = {
        "jiraSite": JIRA_SITE,
        "jiraProject": jira_project,
        "issues": ISSUES,
        "dataQuality": {
            "verified": ["Jira project id/key/name"],
            "extractedUnverified": ["Issue summaries and descriptions (free text)"],
            "missing": ["Structured quantities and units"],
            "insufficientEvidence": [],
        },
        "mapping": {
            "source": "jira",
            "extractionNotes": [
                "Issue summaries and descriptions are preserved as unverified free text."
            ],
            "limitations": ["Jira issues are not automatically construction material records."],
            "unverifiedTextFields": ["summary", "description"],
            "structuredDataExtracted": [],
        },
    }
    payload.update(overrides)
    return payload


def _headers(secret: str = SHARED_SECRET):
    return {"Authorization": f"Bearer {secret}"}


def _client(tmp_path, monkeypatch, secret: str = SHARED_SECRET):
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(tmp_path / "jira_integration.db"))
    monkeypatch.setenv("BUILDCYCLE_SEED_WORKSPACE", "true")
    monkeypatch.setenv("BACKEND_SHARED_SECRET", secret)
    return TestClient(app)


def _raw_conn():
    import buildcycle.api.main as main_mod

    orch = getattr(main_mod, "orchestrator", None)
    conn = getattr(getattr(orch, "invoke", None), "raw_store", None)
    return getattr(conn, "conn", None)


def _create_mapping(client, site=JIRA_SITE, project_id="10001", nexus_project_id=NEXUS_PROJECT, key=None):
    return client.post(
        "/api/v1/jira/mappings",
        json={
            "jiraSite": site,
            "jiraProjectId": project_id,
            "jiraProjectKey": key,
            "nexusProjectId": nexus_project_id,
        },
        headers=_headers(),
    )


def _insert_direct_mapping(conn, mapping_id, site, project_id, nexus_project_id, is_active=1):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn.execute(
        """
        INSERT INTO jira_project_mappings
          (id, jira_site, jira_project_id, jira_project_key, nexus_project_id,
           is_active, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (mapping_id, site, project_id, "ZZ", nexus_project_id, is_active, now, now),
    )
    conn.commit()


def test_jira_recommendation_runs_with_active_mapping(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        create_resp = _create_mapping(client)
        assert create_resp.status_code == 201, create_resp.text
        mapping_id = create_resp.json()["id"]

        resp = client.post("/api/v1/jira/recommendation", json=_payload(), headers=_headers())
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["source"] == "jira"
        assert body["jiraSite"] == JIRA_SITE
        assert body["jiraProjectKey"] == "ABC"
        assert body["issueCount"] == 1
        assert body["nexusProjectId"] == NEXUS_PROJECT

        recommendation = body["recommendation"]
        assert recommendation["decision"] in VALID_DECISIONS
        assert {c["agent_id"] for c in recommendation["agent_contributions"]} == EXPECTED_AGENT_IDS
        assert "DOC-TX-ENGSIGN" in body["evidenceScope"]
        assert any("unverified" in warning.lower() for warning in body["warnings"])
        assert body["dataQuality"]["missing"] == ["Structured quantities and units"]
        assert body["mapping"]["structuredDataExtracted"] == []


def test_jira_recommendation_requires_active_mapping(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        resp = client.post(
            "/api/v1/jira/recommendation", json=_payload(), headers=_headers()
        )
        assert resp.status_code == 404, resp.text
        detail = resp.json()["detail"]
        assert detail["code"] == "JIRA_PROJECT_NOT_MAPPED"
        assert "No active mapping exists" in detail["message"]


def test_jira_recommendation_mapping_points_to_missing_nexus_project(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        conn = _raw_conn()
        assert conn is not None
        _insert_direct_mapping(
            conn, "JM-MISSINGNEXUS01", JIRA_SITE, "10001", "DOES-NOT-EXIST"
        )

        resp = client.post(
            "/api/v1/jira/recommendation", json=_payload(), headers=_headers()
        )
        assert resp.status_code == 422, resp.text
        detail = resp.json()["detail"]
        assert detail["code"] == "MAPPING_INVALID_NEXUS_PROJECT"


def test_jira_recommendation_missing_auth_header(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        resp = client.post("/api/v1/jira/recommendation", json=_payload())
        assert resp.status_code == 401, resp.text
        detail = resp.json()["detail"]
        assert detail["code"] == "UNAUTHORIZED"


def test_jira_recommendation_wrong_auth(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        resp = client.post(
            "/api/v1/jira/recommendation", json=_payload(), headers=_headers("bad-secret")
        )
        assert resp.status_code == 401, resp.text
        detail = resp.json()["detail"]
        assert detail["code"] == "UNAUTHORIZED"


def test_jira_recommendation_secret_not_configured(tmp_path, monkeypatch):
    monkeypatch.delenv("BACKEND_SHARED_SECRET", raising=False)
    with _client(tmp_path, monkeypatch, secret="") as client:
        resp = client.post(
            "/api/v1/jira/recommendation", json=_payload(), headers=_headers(SHARED_SECRET)
        )
        assert resp.status_code == 503, resp.text
        detail = resp.json()["detail"]
        assert detail["code"] == "AUTHENTICATION_NOT_CONFIGURED"


def test_jira_recommendation_rejects_extra_field(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        _create_mapping(client)
        payload = _payload()
        payload["nexusProjectId"] = "PRJ-TX-RECV"  # client must not supply Nexus ID
        resp = client.post(
            "/api/v1/jira/recommendation", json=payload, headers=_headers()
        )
        assert resp.status_code == 422, resp.text


def test_jira_recommendation_bounds_issue_count(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        _create_mapping(client)
        many = [
            {"id": str(index), "key": f"ABC-{index}", "summary": f"Issue {index}"}
            for index in range(201)
        ]
        resp = client.post(
            "/api/v1/jira/recommendation",
            json=_payload(issues=many),
            headers=_headers(),
        )
        assert resp.status_code == 422, resp.text
        assert resp.json()["detail"]["code"] == "JIRA_ISSUES_EXCEEDED"


def test_jira_recommendation_missing_jira_site(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        _create_mapping(client)
        payload = _payload()
        del payload["jiraSite"]
        resp = client.post(
            "/api/v1/jira/recommendation", json=payload, headers=_headers()
        )
        assert resp.status_code == 422, resp.text


def test_jira_recommendation_empty_issues(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        _create_mapping(client)
        resp = client.post(
            "/api/v1/jira/recommendation",
            json=_payload(issues=[], dataQuality=None, mapping=None),
            headers=_headers(),
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["issueCount"] == 0
        assert body["nexusProjectId"] == NEXUS_PROJECT
        assert any("No Jira issues" in warning for warning in body["warnings"])


def test_jira_recommendation_workspace_project_does_not_short_circuit(tmp_path, monkeypatch):
    """Mapped project prj-beta lives in workspace_projects, not entities_current."""
    import buildcycle.api.main as main_mod

    captured = {}

    with _client(tmp_path, monkeypatch) as client:
        original_intake = main_mod.orchestrator._phase_intake

        def intake_spy(state):
            original_intake(state)
            captured["project"] = dict(state.intake.get("project") or {})

        monkeypatch.setattr(main_mod.orchestrator, "_phase_intake", intake_spy)

        mapping_resp = _create_mapping(client, nexus_project_id="prj-beta")
        assert mapping_resp.status_code == 201, mapping_resp.text

        resp = client.post(
            "/api/v1/jira/recommendation", json=_payload(), headers=_headers()
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["source"] == "jira"
        assert body["nexusProjectId"] == "prj-beta"
        assert body["nexusProjectName"] == "Project Beta"

        assert captured["project"]["id"] == "prj-beta"
        assert captured["project"]["name"] == "Project Beta"

        recommendation = body["recommendation"]
        assert "Orchestration failed: Project prj-beta not found" not in recommendation["rationale"]
        assert recommendation["no_action_authorised"] is True


def test_jira_mapping_create_duplicate(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        first = _create_mapping(client)
        assert first.status_code == 201, first.text
        second = _create_mapping(client)
        assert second.status_code == 409, second.text
        detail = second.json()["detail"]
        assert detail["code"] == "MAPPING_DUPLICATE"


def test_jira_mapping_create_missing_nexus_project(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        resp = _create_mapping(client, nexus_project_id="DOES-NOT-EXIST")
        assert resp.status_code == 422, resp.text
        detail = resp.json()["detail"]
        assert detail["code"] == "NEXUS_PROJECT_NOT_FOUND"


def test_jira_mapping_list_and_delete(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        create_resp = _create_mapping(client)
        assert create_resp.status_code == 201
        mapping_id = create_resp.json()["id"]

        list_resp = client.get("/api/v1/jira/mappings", headers=_headers())
        assert list_resp.status_code == 200
        assert any(item["id"] == mapping_id for item in list_resp.json())
        assert all(item["isActive"] for item in list_resp.json())

        del_resp = client.delete(
            f"/api/v1/jira/mappings/{mapping_id}", headers=_headers()
        )
        assert del_resp.status_code == 200, del_resp.text
        assert del_resp.json()["isActive"] is False

        list_resp = client.get("/api/v1/jira/mappings", headers=_headers())
        assert not any(item["id"] == mapping_id for item in list_resp.json())

        inactive_resp = client.get(
            "/api/v1/jira/mappings?includeInactive=true", headers=_headers()
        )
        assert any(item["id"] == mapping_id for item in inactive_resp.json())

        # Soft-delete is idempotent: deactivating an already-inactive mapping
        # returns the inactive row rather than 404.
        again = client.delete(
            f"/api/v1/jira/mappings/{mapping_id}", headers=_headers()
        )
        assert again.status_code == 200
        assert again.json()["isActive"] is False


def test_jira_recommendation_after_mapping_deactivated(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        create_resp = _create_mapping(client)
        assert create_resp.status_code == 201
        mapping_id = create_resp.json()["id"]

        client.delete(f"/api/v1/jira/mappings/{mapping_id}", headers=_headers())

        resp = client.post(
            "/api/v1/jira/recommendation", json=_payload(), headers=_headers()
        )
        assert resp.status_code == 404, resp.text
        assert resp.json()["detail"]["code"] == "JIRA_PROJECT_NOT_MAPPED"


def test_multiple_jira_projects_share_one_nexus_project(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        _create_mapping(client, project_id="10001")
        _create_mapping(client, project_id="10002", nexus_project_id=NEXUS_PROJECT)

        list_resp = client.get("/api/v1/jira/mappings", headers=_headers())
        active = [item for item in list_resp.json() if item["isActive"]]
        assert len(active) == 2

        resp_a = client.post(
            "/api/v1/jira/recommendation",
            json=_payload(jira_project=JIRA_PROJECT),
            headers=_headers(),
        )
        assert resp_a.status_code == 200
        assert resp_a.json()["nexusProjectId"] == NEXUS_PROJECT

        resp_b = client.post(
            "/api/v1/jira/recommendation",
            json=_payload(jira_project=JIRA_PROJECT_2),
            headers=_headers(),
        )
        assert resp_b.status_code == 200
        assert resp_b.json()["nexusProjectId"] == NEXUS_PROJECT


def test_jira_mapping_create_then_same_pair_after_deactivate_blocked(tmp_path, monkeypatch):
    """Soft-delete is a tombstone: recreating the same (site, project) pair is
    rejected because the duplicate check includes inactive rows."""
    with _client(tmp_path, monkeypatch) as client:
        first = _create_mapping(client)
        assert first.status_code == 201
        mapping_id = first.json()["id"]

        client.delete(f"/api/v1/jira/mappings/{mapping_id}", headers=_headers())

        retry = _create_mapping(client)
        assert retry.status_code == 409, retry.text
        assert retry.json()["detail"]["code"] == "MAPPING_DUPLICATE"


def test_health_endpoint_remains_public(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        resp = client.get("/api/v1/health")
        assert resp.status_code in (200, 404), resp.text


def test_build_request_text_handles_missing_and_empty_issue_metadata():
    from buildcycle.api.jira_integration import (
        DataQualityIn,
        JiraIssueIn,
        JiraMappingIn,
        JiraProjectIn,
        _build_request_text,
    )

    project = JiraProjectIn(id="10000", key="KAN", name="My Kanban Space")
    issues = [
        JiraIssueIn(
            id="10001",
            key="KAN-1",
            summary="Missing labels field",
            issueType="Task",
            status="To Do",
            priority="Medium",
            updated="2026-12-22T11:10:00.000Z",
        ),
        JiraIssueIn(
            id="10002",
            key="KAN-2",
            summary="Empty labels list",
            issueType="Task",
            status="To Do",
            labels=[],
        ),
        JiraIssueIn(
            id="10003",
            key="KAN-3",
            summary="All optional metadata missing",
            issueType=None,
            status=None,
            priority=None,
            updated=None,
            labels=["", "  "],
        ),
        JiraIssueIn(
            id="10004",
            key="KAN-4",
            summary="Populated metadata",
            issueType="Task",
            status="In Progress",
            priority="High",
            updated="2026-12-22T11:12:00.000Z",
            labels=["structural", " urgent "],
        ),
    ]

    text = _build_request_text(
        project=project,
        issues=issues,
        data_quality=DataQualityIn(),
        mapping=JiraMappingIn(),
        jira_site="https://example.atlassian.net",
        nexus_project_id="prj-beta",
        nexus_project_name="Project Beta",
    )

    assert (
        "- KAN-1 — Missing labels field (type: Task; status: To Do; priority: Medium; updated: 2026-12-22T11:10:00.000Z)"
        in text
    )
    assert "- KAN-2 — Empty labels list (type: Task; status: To Do)" in text
    assert "- KAN-3 — All optional metadata missing\n" in text
    assert "- KAN-3 — All optional metadata missing ()" not in text
    assert (
        "- KAN-4 — Populated metadata (type: Task; status: In Progress; priority: High; updated: 2026-12-22T11:12:00.000Z; labels: structural, urgent)"
        in text
    )


def test_jira_recommendation_succeeds_with_missing_labels_and_optional_metadata(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as client:
        assert _create_mapping(client).status_code == 201

        issues_with_gaps = [
            {
                "id": "10010",
                "key": "ABC-10",
                "summary": "Issue with missing labels",
                "issueType": "Task",
                "status": "To Do",
                "priority": "Medium",
                "updated": "2026-12-22T11:10:00.000Z",
            },
            {
                "id": "10011",
                "key": "ABC-11",
                "summary": "Issue with empty labels and missing optional fields",
                "labels": [],
            },
            {
                "id": "10012",
                "key": "ABC-12",
                "summary": "Normal populated issue",
                "issueType": "Task",
                "status": "In Progress",
                "priority": "High",
                "updated": "2026-12-22T11:12:00.000Z",
                "labels": ["cement", "reuse"],
            },
        ]

        resp = client.post(
            "/api/v1/jira/recommendation",
            json=_payload(issues=issues_with_gaps),
            headers=_headers(),
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["nexusProjectId"] == NEXUS_PROJECT
        assert body["recommendation"]["decision"] in VALID_DECISIONS
