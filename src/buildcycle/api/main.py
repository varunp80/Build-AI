"""FastAPI application - read-only API for frontend."""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date
import logging
import os
from pathlib import Path
import sys

_REPO_ROOT = Path(__file__).resolve().parents[3]
for _path in (_REPO_ROOT / "src", _REPO_ROOT, _REPO_ROOT / "backend"):
    if _path.exists() and str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, model_validator

logger = logging.getLogger("buildcycle.api")

from buildcycle.models import (
    FinalRecommendation,
)
from buildcycle.api import security
from buildcycle.api.jira_integration import create_jira_router
from buildcycle.api.workspace_service import (
    _row_to_project,
    create_workspace_router,
    ensure_workspace_seeded,
)
from buildcycle.orchestrator import Orchestrator
from buildcycle.orchestrator.dispatcher_invoker import create_dispatcher_invoker


class OrchestrateRequest(BaseModel):
    request_text: str
    receiving_project_id: str
    requirement_id: str | None = None
    equipment_class: str | None = None
    evidence_scope: list[str] = []
    policy_overrides: dict = {}
    idempotency_key: str | None = None
    required_on_site_date: date | None = None
    decision_by_date: date | None = None
    as_of_date: date | None = None
    priority: str | None = None

    @model_validator(mode="after")
    def _validate_dates(self) -> OrchestrateRequest:
        anchor = self.as_of_date or date.today()
        if self.decision_by_date is not None and self.decision_by_date < anchor:
            raise ValueError(f"decision_by_date ({self.decision_by_date}) cannot be earlier than as_of_date ({anchor})")
        if self.required_on_site_date is not None and self.required_on_site_date < anchor:
            raise ValueError(f"required_on_site_date ({self.required_on_site_date}) cannot be earlier than as_of_date ({anchor})")
        if (
            self.decision_by_date is not None
            and self.required_on_site_date is not None
            and self.decision_by_date > self.required_on_site_date
        ):
            raise ValueError(
                f"decision_by_date ({self.decision_by_date}) cannot be after required_on_site_date ({self.required_on_site_date})"
            )
        return self


class OrchestrateResponse(BaseModel):
    recommendation: FinalRecommendation


# Global orchestrator instance
orchestrator: Orchestrator | None = None


def _require_orchestrator() -> Orchestrator:
    if not orchestrator:
        raise HTTPException(503, "Orchestrator not initialized")
    return orchestrator


def _default_db_path() -> str:
    from backend.app.database.connection import clean_database_target, is_postgres_url

    env_url = os.getenv("DATABASE_URL", "").strip()
    if env_url:
        cleaned = clean_database_target(env_url)
        if not is_postgres_url(cleaned):
            raise RuntimeError(
                "DATABASE_URL is configured but is not a valid PostgreSQL connection URL "
                "(expected postgres:// or postgresql://); refusing to fall back to SQLite."
            )
        return cleaned
    env_db = os.getenv("BUILDCYCLE_DB_PATH")
    if env_db:
        return env_db
    default_path = Path(__file__).resolve().parents[3] / "backend" / "data" / "buildcycle_app.db"
    default_path.parent.mkdir(parents=True, exist_ok=True)
    return str(default_path)


_DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173,"
    "http://127.0.0.1:5173,"
    "http://localhost:4173,"
    "http://127.0.0.1:4173,"
    "https://buildcycle-ai3-6fxfuzgeu-build-ai6.vercel.app"
)


def _cors_config() -> tuple[list[str], str | None]:
    # Never allow a wildcard origin regex when allow_credentials=True.
    origins, regex = security.sanitized_cors_config()
    if not origins and not (os.getenv("BUILDCYCLE_CORS_ORIGINS") or os.getenv("CORS_ALLOW_ORIGINS")):
        origins = [o.strip().rstrip("/") for o in _DEFAULT_CORS_ORIGINS.split(",") if o.strip()]
    return origins, regex


@asynccontextmanager
async def lifespan(app: FastAPI):
    global orchestrator
    db_path = _default_db_path()
    # Use mock model call for deterministic behavior
    def mock_model_call(*args, **kwargs):
        return {}
    invoker = create_dispatcher_invoker(db_path, model_call=mock_model_call)
    if (
        db_path != ":memory:"
        and os.getenv("BUILDCYCLE_SEED_WORKSPACE", "true").lower() != "false"
        and hasattr(invoker, "raw_store")
    ):
        ensure_workspace_seeded(invoker.raw_store.conn, invoker.raw_store)
    from backend.app.database.connection import redact_database_url, safe_database_metadata

    safe_db_label = redact_database_url(db_path)
    db_meta = safe_database_metadata(db_path)
    app.state.db_meta = db_meta
    app.state.db_path = db_meta["db_name"]
    orchestrator = Orchestrator(invoker)
    logger.info("BuildCycle API initialized (db_path=%s)", safe_db_label)
    yield
    invoker.close()


app = FastAPI(
    title="BuildCycle API",
    description="BuildCycle AI equipment reuse, materials intelligence, and safety-gate decision API",
    version="0.2.0",
    lifespan=lifespan
)

_allow_origins, _allow_origin_regex = _cors_config()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allow_origins,
    allow_origin_regex=_allow_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_audit_middleware(request: Request, call_next):
    response = await call_next(request)
    if request.method.upper() in {"POST", "PUT", "PATCH", "DELETE"} and (
        response.status_code < 400 or response.status_code in {401, 403, 429}
    ):
        try:
            orch = _require_orchestrator()
            conn = orch.invoke.raw_store.conn
            token = request.headers.get("authorization", "")
            subject = "browser-session" if security.verify_session_token(token[7:].strip() if token.lower().startswith("bearer ") else "") else "operator"
            security.log_security_event(
                conn,
                "REST_MUTATION",
                request.url.path,
                subject,
                str(response.status_code),
                request.method.upper(),
            )
        except Exception as exc:  # pragma: no cover - audit must never break requests
            logger.debug("Security audit middleware skipped: %s", security.sanitize_detail(exc))
    return response


@app.exception_handler(Exception)
async def sanitized_server_error_handler(request: Request, exc: Exception):
    logger.error("Unhandled API error on %s: %s", request.url.path, security.sanitize_detail(exc))
    return security.security_error(500, "INTERNAL_ERROR", "An unexpected server error occurred")


@app.exception_handler(RequestValidationError)
async def sanitized_validation_handler(request: Request, exc: RequestValidationError):
    errors = [
        {"field": ".".join(str(p) for p in err.get("loc", [])), "message": security.sanitize_detail(err.get("msg", ""))}
        for err in exc.errors()[:8]
    ]
    return JSONResponse(status_code=422, content={"detail": {"code": "VALIDATION_ERROR", "message": "Request validation failed", "errors": errors}})


class SessionLoginRequest(BaseModel):
    username: str
    password: str


@app.post("/api/v1/auth/session", dependencies=[Depends(security.rate_limit("auth"))])
async def create_browser_session(payload: SessionLoginRequest):
    """Issue an HMAC-signed browser session token (separate from Forge auth)."""
    result = security.authenticate_operator(payload.username, payload.password)
    if not result or not result["configured"]:
        raise HTTPException(
            503,
            detail={"code": "SESSION_AUTH_NOT_CONFIGURED", "message": "Browser operator authentication is not configured on this backend"},
        )
    if not result["authenticated"]:
        raise HTTPException(401, detail={"code": "INVALID_CREDENTIALS", "message": "Invalid operator credentials"})
    token = security.create_session_token(payload.username.strip())
    return {"token": token, "tokenType": "bearer", "subject": payload.username.strip(), "scope": "browser"}


app.include_router(create_workspace_router(_require_orchestrator))
app.include_router(create_jira_router(_require_orchestrator))


@app.post(
    "/api/v1/equipment/decide",
    response_model=OrchestrateResponse,
    dependencies=[Depends(security.require_workspace_auth), Depends(security.rate_limit("orchestration"))],
)
async def orchestrate_decision(request: OrchestrateRequest):
    """Main endpoint: run full orchestration and return recommendation."""
    orch = _require_orchestrator()

    input_data = request.model_dump(mode="json")
    if not input_data.get("idempotency_key"):
        input_data["idempotency_key"] = f"api-{request.receiving_project_id}-{date.today().isoformat()}"

    recommendation = orch.run(input_data)
    return OrchestrateResponse(recommendation=recommendation)


@app.get("/api/v1/projects/{project_id}")
async def get_project(project_id: str):
    """Get project details from Dev 1 entity store or workspace projects table."""
    orch = _require_orchestrator()
    result = orch.invoke("get_record", {
        "entity_type": "Project",
        "entity_id": project_id
    })
    if "error_code" not in result:
        return result
    if hasattr(orch.invoke, "raw_store"):
        conn = orch.invoke.raw_store.conn
        row = conn.execute("SELECT * FROM workspace_projects WHERE id = ?", (project_id,)).fetchone()
        if row is not None:
            return _row_to_project(conn, row)
    raise HTTPException(404, result["message"])


@app.get("/api/v1/projects/{project_id}/requirements")
async def get_project_requirements(project_id: str):
    """Get requirements for a project."""
    result = _require_orchestrator().invoke("search_records", {
        "entity_type": "ProjectRequirement",
        "filters": {"project_id": project_id}
    })
    return result


@app.get("/api/v1/equipment/{equipment_id}")
async def get_equipment(equipment_id: str):
    """Get equipment details."""
    result = _require_orchestrator().invoke("get_record", {
        "entity_type": "Equipment",
        "entity_id": equipment_id
    })
    if "error_code" in result:
        raise HTTPException(404, result["message"])
    return result


@app.get("/api/v1/equipment/{equipment_id}/availability")
async def get_equipment_availability(equipment_id: str, as_of: str | None = None):
    """Get equipment availability."""
    result = _require_orchestrator().invoke("search_records", {
        "entity_type": "EquipmentAvailability",
        "filters": {"equipment_id": equipment_id}
    })
    return result


@app.get("/api/v1/equipment/{equipment_id}/condition")
async def get_equipment_condition(equipment_id: str):
    """Get equipment condition."""
    result = _require_orchestrator().invoke("search_records", {
        "entity_type": "EquipmentCondition",
        "filters": {"equipment_id": equipment_id}
    })
    return result


@app.get("/api/v1/equipment/{equipment_id}/ownership")
async def get_equipment_ownership(equipment_id: str):
    """Get equipment ownership."""
    result = _require_orchestrator().invoke("search_records", {
        "entity_type": "OwnershipRecord",
        "filters": {"equipment_id": equipment_id},
    })
    records = result.get("records", []) if isinstance(result, dict) else []
    if not records:
        raise HTTPException(404, f"OwnershipRecord for '{equipment_id}' not found")
    return {
        "record_version": records[0].get("record_version", 1),
        "record": records[0],
        "records": records,
    }


@app.get("/api/v1/equipment/{equipment_id}/authorization")
async def get_transfer_authorization(equipment_id: str, to_project: str):
    """Get transfer authorization."""
    result = _require_orchestrator().invoke("search_records", {
        "entity_type": "TransferAuthorization",
        "filters": {"equipment_id": equipment_id, "to_project_id": to_project}
    })
    return result


@app.get("/api/v1/quotations")
async def get_quotations(
    project_id: str | None = None,
    requirement_id: str | None = None
):
    """Get supplier quotations."""
    filters = {}
    if project_id:
        filters["project_id"] = project_id
    if requirement_id:
        filters["requirement_id"] = requirement_id

    result = _require_orchestrator().invoke("search_records", {
        "entity_type": "SupplierQuotation",
        "filters": filters
    })
    return result


@app.get("/api/v1/evidence")
async def search_evidence(
    document_ids: list[str] = Query([]),
    query: str | None = None,
    limit: int = 20
):
    """Search evidence passages."""
    orch = _require_orchestrator()
    if not document_ids and not query:
        raise HTTPException(400, "document_ids or query required")

    doc_ids = list(document_ids)
    if not doc_ids and hasattr(orch.invoke, "raw_store"):
        rows = orch.invoke.raw_store.conn.execute("SELECT document_id FROM documents ORDER BY document_id LIMIT 100").fetchall()
        doc_ids = [r[0] for r in rows]
    if not doc_ids:
        return {"passages": []}

    result = orch.invoke("search_passages", {
        "document_ids": doc_ids,
        "query": query or "",
        "limit": limit
    })
    if isinstance(result, dict) and "error_code" in result:
        status = 404 if result["error_code"] == "UNKNOWN_ENTITY" else 400
        raise HTTPException(status, result.get("message", "Evidence search failed"))
    return result


@app.get("/api/v1/evidence/{evidence_id}")
async def get_evidence(evidence_id: str):
    """Get single evidence record."""
    result = _require_orchestrator().invoke("get_record", {
        "entity_type": "Evidence",
        "entity_id": evidence_id
    })
    if "error_code" in result:
        raise HTTPException(404, result["message"])
    return result


@app.get("/api/v1/schema/{schema_name}")
async def get_schema(schema_name: str):
    """Get JSON schema for a model."""
    _require_orchestrator()
    try:
        from backend.app.schemas import get_def_schema
        schema_def = get_def_schema(schema_name)
    except KeyError as exc:
        raise HTTPException(404, f"Unknown schema: {schema_name}") from exc
    return {"schema_ref": schema_name, "schema": schema_def, "valid": True, "errors": []}


@app.get("/api/v1/policy/gates")
async def get_gate_policy():
    """Get gate policy (option-applicability matrix and evidence standards)."""
    return {
        "option_applicability": {
            "REUSE": {"G1": "required", "G2": "required", "G3": "required", "G4": "conditional", "C": "required"},
            "TRANSFER_AND_REUSE": {"G1": "required", "G2": "required", "G3": "required", "G4": "required", "C": "required"},
            "REFURBISH_AND_REUSE": {"G1": "required", "G2": "required", "G3": "required", "G4": "required", "C": "required"},
            "PROCURE_NEW": {"G1": "N/A", "G2": "required", "G3": "N/A", "G4": "N/A", "C": "required"}
        },
        "gate_evidence_standards": {
            "G1_AVAILABILITY": "PASS requires IDENTITY_CORROBORATED + VERIFIED existence + RELEASE_CONFIRMED availability",
            "G2_TECHNICAL": "PASS requires all mandatory MATCH on T1/T2 unit-level + engineering sign-off if required class",
            "G3_CONDITION": "PASS requires READY_FOR_REUSE or evidence-backed refurbishment scope with re-test",
            "G4_AUTHORIZATION": "PASS requires T2 ownership + T2 transfer conditions + GRANTED approvals",
            "C_COMMERCIAL": "PASS requires compute_cost_schedule COMPLETE with schedule met and budget not exceeded"
        }
    }


@app.get("/api/v1/policy/confidence")
async def get_confidence_policy():
    """Get confidence scoring policy."""
    return {
        "tier_weight": {"T1": 1.0, "T2": 0.85, "T3": 0.40, "T4": 0.10},
        "reliability_multiplier": {"HIGH": 1.0, "MEDIUM": 0.8, "LOW": 0.5},
        "flag_penalty": {"LOW": 0.05, "MEDIUM": 0.15, "HIGH": 0.30},
        "exponents": {"evidence_quality": 0.35, "completeness": 0.30, "agreement": 0.15, "uncertainty": 0.20},
        "bands": {"HIGH_min": 0.80, "MEDIUM_min": 0.55},
        "caps": [
            {"id": "MISSING_MANDATORY_ITEM", "max": 0.49},
            {"id": "NO_T1_T2_EVIDENCE", "max": 0.30},
            {"id": "UNRESOLVED_CONFLICT", "max": 0.40},
            {"id": "G1_NO_T1_VERIFICATION", "max": 0.35},
            {"id": "G2_NO_UNIT_LEVEL_EVIDENCE", "max": 0.50}
        ]
    }


@app.get("/")
async def root_status():
    return {
        "status": "healthy",
        "service": "buildcycle-api",
        "health": "/api/v1/health",
        "docs": "/docs",
    }


@app.get("/api/v1/health")
@app.get("/health")
async def health_check():
    db_meta = getattr(app.state, "db_meta", None) or {}
    return {
        "status": "healthy",
        "service": "buildcycle-api",
        "db_path": getattr(app.state, "db_path", None),
        "db_backend": db_meta.get("db_backend"),
        "db_name": db_meta.get("db_name"),
        "workspace_enabled": True,
    }


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)