"""Read-only Jira integration endpoint with explicit Jira-to-Nexus mappings.

Flow:
  Forge resolver -> POST /api/v1/jira/recommendation
  -> resolve (jira_site, jira_project_id) through jira_project_mappings
  -> validate the linked Nexus project
  -> run the existing eight-agent orchestrator

Security/data-quality rules:
- Server-to-server shared-secret authentication is required for every route in
  this router. Credentials stay server-side (Forge variable on the resolver,
  backend environment variable on Nexus) and are never sent through @forge/bridge.
- Jira issues are unverified free text, not construction material records.
- No quantities, costs, supplier quotations, equipment condition, or financial
  values are inferred from Jira text.
- Only display names are used for assignee/reporter.
- The endpoint is read-only with respect to Jira (no Jira writes).
- Mappings are explicit, validated records; this endpoint never creates Nexus
  projects and never trusts a client-supplied Nexus project ID.
"""
from __future__ import annotations

import hmac
import os
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from buildcycle.models import FinalRecommendation

MAX_ISSUES = 200
MAX_DESCRIPTION_LENGTH = 2000
MAX_REQUEST_TEXT_LENGTH = 120_000
MAPPING_TABLE = "jira_project_mappings"


class JiraProjectIn(BaseModel):
    id: str
    key: str
    name: str
    projectType: str | None = None
    url: str | None = None
    description: str | None = None


class JiraIssueIn(BaseModel):
    id: str
    key: str
    summary: str
    description: str | None = None
    issueType: str | None = None
    status: str | None = None
    priority: str | None = None
    assignee: str | None = None
    reporter: str | None = None
    created: str | None = None
    updated: str | None = None
    labels: list[str] = Field(default_factory=list)


class DataQualityIn(BaseModel):
    verified: list[str] = Field(default_factory=list)
    extractedUnverified: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    insufficientEvidence: list[str] = Field(default_factory=list)


class JiraMappingIn(BaseModel):
    source: str = "jira"
    extractionNotes: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    unverifiedTextFields: list[str] = Field(default_factory=list)
    structuredDataExtracted: list[str] = Field(default_factory=list)


class JiraRecommendationRequest(BaseModel):
    # Extra fields are rejected so a caller cannot smuggle in a Nexus project
    # override or other unverified request data.
    model_config = ConfigDict(extra="forbid")

    jiraSite: str = Field(min_length=1)
    jiraProject: JiraProjectIn
    issues: list[JiraIssueIn] = Field(default_factory=list)
    evidenceScope: list[str] = Field(default_factory=list)
    dataQuality: DataQualityIn | None = None
    mapping: JiraMappingIn | None = None


class JiraRecommendationResponse(BaseModel):
    source: str = "jira"
    recommendation: FinalRecommendation
    jiraSite: str
    jiraProjectKey: str
    nexusProjectId: str
    nexusProjectName: str | None = None
    issueCount: int
    evidenceScope: list[str]
    dataQuality: DataQualityIn
    mapping: JiraMappingIn
    warnings: list[str] = Field(default_factory=list)


class JiraMappingCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    jiraSite: str = Field(min_length=1)
    jiraProjectId: str = Field(min_length=1)
    jiraProjectKey: str | None = None
    nexusProjectId: str = Field(min_length=1)


class JiraMappingOut(BaseModel):
    id: str
    jiraSite: str
    jiraProjectId: str
    jiraProjectKey: str | None = None
    nexusProjectId: str
    isActive: bool
    createdAt: str
    updatedAt: str


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _require_bearer(authorization: str | None = Header(default=None)) -> None:
    """Enforce the server-to-server shared secret for every Jira route."""
    expected = (os.getenv("BACKEND_SHARED_SECRET") or "").strip()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "AUTHENTICATION_NOT_CONFIGURED",
                "message": (
                    "BACKEND_SHARED_SECRET is not configured on the Nexus backend. "
                    "Set it server-side before using the Jira integration."
                ),
            },
        )
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail={"code": "UNAUTHORIZED", "message": "A Bearer token is required."},
        )
    provided = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=401,
            detail={"code": "UNAUTHORIZED", "message": "Invalid credentials."},
        )


def _raw_store_conn(orchestrator: Any) -> Any | None:
    raw_store = getattr(orchestrator.invoke, "raw_store", None)
    return getattr(raw_store, "conn", None)


def _project_exists(orchestrator: Any, project_id: str) -> bool:
    conn = _raw_store_conn(orchestrator)
    if conn is not None:
        row = conn.execute(
            "SELECT id FROM workspace_projects WHERE id = ?", (project_id,)
        ).fetchone()
        if row is not None:
            return True
    result = orchestrator.invoke(
        "get_record", {"entity_type": "Project", "entity_id": project_id}
    )
    return isinstance(result, dict) and "error_code" not in result


def _project_display_name(orchestrator: Any, project_id: str) -> str:
    conn = _raw_store_conn(orchestrator)
    if conn is not None:
        row = conn.execute(
            "SELECT name FROM workspace_projects WHERE id = ?", (project_id,)
        ).fetchone()
        if row is not None:
            return str(row[0])
    result = orchestrator.invoke(
        "get_record", {"entity_type": "Project", "entity_id": project_id}
    )
    if isinstance(result, dict):
        return str(
            result.get("name")
            or result.get("project_name")
            or result.get("projectId")
            or project_id
        )
    return project_id


def _resolve_requirement(orchestrator: Any, project_id: str) -> tuple[str | None, str | None]:
    """Find an existing project requirement, or return (None, None) for a draft."""
    result = orchestrator.invoke(
        "search_records",
        {"entity_type": "ProjectRequirement", "filters": {"project_id": project_id}},
    )
    records = result.get("records", []) if isinstance(result, dict) else []
    if not records:
        return None, None
    requirement = records[0]
    requirement_id = requirement.get("requirement_id") or requirement.get("id")
    equipment_class = requirement.get("equipment_class")
    return (
        str(requirement_id) if requirement_id else None,
        str(equipment_class) if equipment_class else None,
    )


def _default_evidence_scope(orchestrator: Any, limit: int = 500) -> list[str]:
    """Use the Nexus store's documents when the client does not provide a scope."""
    conn = _raw_store_conn(orchestrator)
    if conn is None:
        return []
    try:
        rows = conn.execute(
            "SELECT document_id FROM documents ORDER BY document_id LIMIT ?",
            (limit,),
        ).fetchall()
    except Exception:
        return []
    return [str(row[0]) for row in rows]


def _get_active_mapping(conn: Any, jira_site: str, jira_project_id: str) -> Any | None:
    return conn.execute(
        f"""
        SELECT * FROM {MAPPING_TABLE}
        WHERE jira_site = ? AND jira_project_id = ? AND is_active = 1
        ORDER BY updated_at DESC
        LIMIT 1
        """,
        (jira_site, jira_project_id),
    ).fetchone()


def _mapping_exists(conn: Any, jira_site: str, jira_project_id: str) -> Any | None:
    return conn.execute(
        f"""
        SELECT * FROM {MAPPING_TABLE}
        WHERE jira_site = ? AND jira_project_id = ?
        ORDER BY is_active DESC, updated_at DESC
        LIMIT 1
        """,
        (jira_site, jira_project_id),
    ).fetchone()


def _mapping_out(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "jiraSite": row["jira_site"],
        "jiraProjectId": row["jira_project_id"],
        "jiraProjectKey": row["jira_project_key"],
        "nexusProjectId": row["nexus_project_id"],
        "isActive": bool(row["is_active"]),
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


def _create_mapping(
    conn: Any,
    orchestrator: Any,
    payload: JiraMappingCreateIn,
) -> dict[str, Any]:
    site = payload.jiraSite.strip()
    project_id = payload.jiraProjectId.strip()
    if not site or not project_id:
        raise HTTPException(
            status_code=422,
            detail={"code": "VALIDATION_ERROR", "message": "jiraSite and jiraProjectId are required."},
        )

    existing = _mapping_exists(conn, site, project_id)
    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "MAPPING_DUPLICATE",
                "message": (
                    f"An existing mapping uses Jira site '{site}' and project ID "
                    f"'{project_id}' (id: {existing['id']}). Deactivate or update it "
                    "before creating a new mapping."
                ),
            },
        )

    if not _project_exists(orchestrator, payload.nexusProjectId):
        raise HTTPException(
            status_code=422,
            detail={
                "code": "NEXUS_PROJECT_NOT_FOUND",
                "message": f"Nexus project '{payload.nexusProjectId}' was not found.",
            },
        )

    now = _utc_now()
    mapping_id = f"JM-{uuid4().hex[:12].upper()}"
    conn.execute(
        f"""
        INSERT INTO {MAPPING_TABLE}
          (id, jira_site, jira_project_id, jira_project_key, nexus_project_id,
           is_active, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, 1, ?, ?)
        """,
        (
            mapping_id,
            site,
            project_id,
            payload.jiraProjectKey,
            payload.nexusProjectId,
            now,
            now,
        ),
    )
    conn.commit()
    row = conn.execute(f"SELECT * FROM {MAPPING_TABLE} WHERE id = ?", (mapping_id,)).fetchone()
    return _mapping_out(row)


def _deactivate_mapping(conn: Any, mapping_id: str) -> dict[str, Any]:
    row = conn.execute(f"SELECT * FROM {MAPPING_TABLE} WHERE id = ?", (mapping_id,)).fetchone()
    if row is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "MAPPING_NOT_FOUND", "message": f"Mapping '{mapping_id}' was not found."},
        )
    conn.execute(
        f"UPDATE {MAPPING_TABLE} SET is_active = 0, updated_at = ? WHERE id = ?",
        (_utc_now(), mapping_id),
    )
    conn.commit()
    updated = conn.execute(f"SELECT * FROM {MAPPING_TABLE} WHERE id = ?", (mapping_id,)).fetchone()
    return _mapping_out(updated)


def _list_mappings(
    conn: Any,
    jira_site: str | None = None,
    jira_project_id: str | None = None,
    nexus_project_id: str | None = None,
    include_inactive: bool = False,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if jira_site:
        clauses.append("jira_site = ?")
        params.append(jira_site)
    if jira_project_id:
        clauses.append("jira_project_id = ?")
        params.append(jira_project_id)
    if nexus_project_id:
        clauses.append("nexus_project_id = ?")
        params.append(nexus_project_id)
    if not include_inactive:
        clauses.append("is_active = 1")
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"SELECT * FROM {MAPPING_TABLE} {where} ORDER BY updated_at DESC",
        params,
    ).fetchall()
    return [_mapping_out(row) for row in rows]


def _build_request_text(
    project: JiraProjectIn,
    issues: list[JiraIssueIn],
    data_quality: DataQualityIn,
    mapping: JiraMappingIn,
    jira_site: str,
    nexus_project_id: str,
    nexus_project_name: str,
) -> str:
    lines = [
        "Jira-derived context — UNVERIFIED free text. This is not a construction material record.",
        f"Jira site: {jira_site}",
        f"Jira project: {project.key} — {project.name} (id: {project.id}).",
        f"Mapped Nexus project: {nexus_project_id} — {nexus_project_name}.",
        f"Issues retrieved: {len(issues)} (bounded by the Forge integration limit).",
        "",
    ]

    tail: list[str] = ["", "Mapping notes:"]
    for note in mapping.extractionNotes:
        tail.append(f"- {note}")
    tail.append("Limitations:")
    for limit in mapping.limitations:
        tail.append(f"- {limit}")
    tail.append("Missing information:")
    for item in data_quality.missing:
        tail.append(f"- {item}")
    tail.append("Insufficient evidence:")
    for item in data_quality.insufficientEvidence:
        tail.append(f"- {item}")

    base_len = len("\n".join(lines + tail))
    budget = max(0, MAX_REQUEST_TEXT_LENGTH - base_len)
    issue_lines: list[str] = []
    used = 0
    omitted = False

    for issue in issues:
        meta: list[str] = []
        for field_name, raw_value in (
            ("type", issue.issueType),
            ("status", issue.status),
            ("priority", issue.priority),
            ("updated", issue.updated),
        ):
            if raw_value is not None:
                normalized = str(raw_value).strip()
                if normalized:
                    meta.append(f"{field_name}: {normalized}")
        labels = [
            str(label).strip()
            for label in (issue.labels or [])
            if label is not None and str(label).strip()
        ]
        if labels:
            meta.append(f"labels: {', '.join(labels)}")
        suffix = f" ({'; '.join(meta)})" if meta else ""
        block = [f"- {issue.key} — {issue.summary}{suffix}"]
        if issue.description:
            block.append(f"  Description: {issue.description[:MAX_DESCRIPTION_LENGTH]}")
        block_len = sum(len(line) + 1 for line in block)
        if used + block_len > budget:
            omitted = True
            break
        issue_lines.extend(block)
        used += block_len

    if omitted:
        issue_lines.append(
            "...[remaining Jira issue descriptions omitted to respect the request size limit]"
        )

    lines.extend(issue_lines)
    lines.extend(tail)
    return "\n".join(lines)


def _default_data_quality(issue_count: int) -> DataQualityIn:
    missing: list[str] = []
    insufficient: list[str] = []
    if issue_count == 0:
        missing.append("No Jira issues were retrieved")
        insufficient.append("No issues were retrieved; agents should report insufficient evidence.")
    return DataQualityIn(
        verified=["Jira site and project resolved through active mapping"],
        extractedUnverified=["Issue summaries and descriptions (free text)"],
        missing=missing,
        insufficientEvidence=insufficient,
    )


def _default_mapping() -> JiraMappingIn:
    return JiraMappingIn(
        source="jira",
        extractionNotes=[
            "Issue summaries and descriptions are preserved as unverified free text."
        ],
        limitations=["Jira issues are not automatically construction material records."],
        unverifiedTextFields=["summary", "description"],
        structuredDataExtracted=[],
    )


def create_jira_router(get_orchestrator: Callable[[], Any]) -> APIRouter:
    """Create the read-only Jira recommendation and mapping-management routes."""
    router = APIRouter(prefix="/api/v1", dependencies=[Depends(_require_bearer)])

    @router.post("/jira/mappings", response_model=JiraMappingOut, status_code=201)
    def create_jira_mapping(payload: JiraMappingCreateIn):
        orchestrator = get_orchestrator()
        conn = _raw_store_conn(orchestrator)
        if conn is None:
            raise HTTPException(
                status_code=503,
                detail={"code": "STORE_UNAVAILABLE", "message": "Nexus store is unavailable."},
            )
        return JiraMappingOut(**_create_mapping(conn, orchestrator, payload))

    @router.get("/jira/mappings", response_model=list[JiraMappingOut])
    def list_jira_mappings(
        jiraSite: str | None = None,
        jiraProjectId: str | None = None,
        nexusProjectId: str | None = None,
        includeInactive: bool = False,
    ):
        orchestrator = get_orchestrator()
        conn = _raw_store_conn(orchestrator)
        if conn is None:
            raise HTTPException(
                status_code=503,
                detail={"code": "STORE_UNAVAILABLE", "message": "Nexus store is unavailable."},
            )
        return [
            JiraMappingOut(**item)
            for item in _list_mappings(
                conn,
                jira_site=jiraSite,
                jira_project_id=jiraProjectId,
                nexus_project_id=nexusProjectId,
                include_inactive=includeInactive,
            )
        ]

    @router.delete("/jira/mappings/{mapping_id}", response_model=JiraMappingOut)
    def deactivate_jira_mapping(mapping_id: str):
        orchestrator = get_orchestrator()
        conn = _raw_store_conn(orchestrator)
        if conn is None:
            raise HTTPException(
                status_code=503,
                detail={"code": "STORE_UNAVAILABLE", "message": "Nexus store is unavailable."},
            )
        return JiraMappingOut(**_deactivate_mapping(conn, mapping_id))

    @router.post("/jira/recommendation", response_model=JiraRecommendationResponse)
    async def jira_recommendation(payload: JiraRecommendationRequest):
        orchestrator = get_orchestrator()
        conn = _raw_store_conn(orchestrator)
        if conn is None:
            raise HTTPException(
                status_code=503,
                detail={"code": "STORE_UNAVAILABLE", "message": "Nexus store is unavailable."},
            )

        if len(payload.issues) > MAX_ISSUES:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "JIRA_ISSUES_EXCEEDED",
                    "message": f"At most {MAX_ISSUES} Jira issues may be submitted per request.",
                },
            )

        site = payload.jiraSite.strip()
        jira_project_id = payload.jiraProject.id.strip()
        mapping_row = _get_active_mapping(conn, site, jira_project_id)
        if mapping_row is None:
            raise HTTPException(
                status_code=404,
                detail={
                    "code": "JIRA_PROJECT_NOT_MAPPED",
                    "message": (
                        f"No active mapping exists for Jira site '{site}' and Jira "
                        f"project ID '{jira_project_id}'. Link the Jira project to a "
                        "Nexus project before running the engine."
                    ),
                },
            )

        nexus_project_id = str(mapping_row["nexus_project_id"])
        if not _project_exists(orchestrator, nexus_project_id):
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "MAPPING_INVALID_NEXUS_PROJECT",
                    "message": (
                        f"Mapping '{mapping_row['id']}' points to Nexus project "
                        f"'{nexus_project_id}', which no longer exists or is not accessible."
                    ),
                },
            )
        nexus_project_name = _project_display_name(orchestrator, nexus_project_id)

        data_quality = payload.dataQuality or _default_data_quality(len(payload.issues))
        mapping = payload.mapping or _default_mapping()
        request_text = _build_request_text(
            payload.jiraProject,
            payload.issues,
            data_quality,
            mapping,
            site,
            nexus_project_id,
            nexus_project_name,
        )
        requirement_id, equipment_class = _resolve_requirement(orchestrator, nexus_project_id)
        evidence_scope = payload.evidenceScope or _default_evidence_scope(orchestrator)

        today = date.today()
        input_data = {
            "request_text": request_text,
            "receiving_project_id": nexus_project_id,
            "requirement_id": requirement_id,
            "equipment_class": equipment_class,
            "evidence_scope": evidence_scope,
            "policy_overrides": {},
            "priority": None,
            "as_of_date": today.isoformat(),
            "required_on_site_date": (today + timedelta(days=180)).isoformat(),
            "decision_by_date": (today + timedelta(days=14)).isoformat(),
        }

        try:
            recommendation = orchestrator.run(input_data)
        except ValueError as exc:
            message = str(exc)
            if "not found" in message.lower():
                raise HTTPException(
                    status_code=422,
                    detail={"code": "NEXUS_PROJECT_NOT_FOUND", "message": message},
                ) from exc
            raise

        warnings = [
            "Jira issues are unverified free text; no quantities, costs, supplier quotes, equipment condition, or financial values were inferred.",
        ]
        if not payload.issues:
            warnings.append("No Jira issues were retrieved; agents should report insufficient evidence.")
        warnings.append(f"Jira site '{site}' resolved through mapping '{mapping_row['id']}'; Jira was not modified.")

        return JiraRecommendationResponse(
            source="jira",
            recommendation=recommendation,
            jiraSite=site,
            jiraProjectKey=payload.jiraProject.key,
            nexusProjectId=nexus_project_id,
            nexusProjectName=nexus_project_name,
            issueCount=len(payload.issues),
            evidenceScope=evidence_scope,
            dataQuality=data_quality,
            mapping=mapping,
            warnings=warnings,
        )

    return router