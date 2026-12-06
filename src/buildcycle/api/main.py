"""FastAPI application - read-only API for frontend."""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date
import os

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

from buildcycle.models import (
    FinalRecommendation,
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


class OrchestrateResponse(BaseModel):
    recommendation: FinalRecommendation


# Global orchestrator instance
orchestrator: Orchestrator | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global orchestrator
    db_path = os.getenv("BUILDCYCLE_DB_PATH", ":memory:")
    # Use mock model call for deterministic behavior
    def mock_model_call(*args, **kwargs):
        return {}
    invoker = create_dispatcher_invoker(db_path, model_call=mock_model_call)
    orchestrator = Orchestrator(invoker)
    yield
    invoker.close()


app = FastAPI(
    title="BuildCycle API",
    description="Read-only API for equipment reuse decision system",
    version="0.1.0",
    lifespan=lifespan
)


@app.post("/api/v1/equipment/decide", response_model=OrchestrateResponse)
async def orchestrate_decision(request: OrchestrateRequest):
    """Main endpoint: run full orchestration and return recommendation."""
    if not orchestrator:
        raise HTTPException(503, "Orchestrator not initialized")

    input_data = request.model_dump()
    if not input_data.get("idempotency_key"):
        input_data["idempotency_key"] = f"api-{request.receiving_project_id}-{date.today().isoformat()}"

    recommendation = orchestrator.run(input_data)
    return OrchestrateResponse(recommendation=recommendation)


@app.get("/api/v1/projects/{project_id}")
async def get_project(project_id: str):
    """Get project details."""
    result = orchestrator.invoke("get_record", {
        "entity_type": "Project",
        "entity_id": project_id
    })
    if "error_code" in result:
        raise HTTPException(404, result["message"])
    return result


@app.get("/api/v1/projects/{project_id}/requirements")
async def get_project_requirements(project_id: str):
    """Get requirements for a project."""
    result = orchestrator.invoke("search_records", {
        "entity_type": "ProjectRequirement",
        "filters": {"project_id": project_id}
    })
    return result


@app.get("/api/v1/equipment/{equipment_id}")
async def get_equipment(equipment_id: str):
    """Get equipment details."""
    result = orchestrator.invoke("get_record", {
        "entity_type": "Equipment",
        "entity_id": equipment_id
    })
    if "error_code" in result:
        raise HTTPException(404, result["message"])
    return result


@app.get("/api/v1/equipment/{equipment_id}/availability")
async def get_equipment_availability(equipment_id: str, as_of: str | None = None):
    """Get equipment availability."""
    result = orchestrator.invoke("search_records", {
        "entity_type": "EquipmentAvailability",
        "filters": {"equipment_id": equipment_id}
    })
    return result


@app.get("/api/v1/equipment/{equipment_id}/condition")
async def get_equipment_condition(equipment_id: str):
    """Get equipment condition."""
    result = orchestrator.invoke("search_records", {
        "entity_type": "EquipmentCondition",
        "filters": {"equipment_id": equipment_id}
    })
    return result


@app.get("/api/v1/equipment/{equipment_id}/ownership")
async def get_equipment_ownership(equipment_id: str):
    """Get equipment ownership."""
    result = orchestrator.invoke("get_record", {
        "entity_type": "OwnershipRecord",
        "entity_id": equipment_id
    })
    if "error_code" in result:
        raise HTTPException(404, result["message"])
    return result


@app.get("/api/v1/equipment/{equipment_id}/authorization")
async def get_transfer_authorization(equipment_id: str, to_project: str):
    """Get transfer authorization."""
    result = orchestrator.invoke("search_records", {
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

    result = orchestrator.invoke("search_records", {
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
    if not document_ids and not query:
        raise HTTPException(400, "document_ids or query required")

    result = orchestrator.invoke("search_passages", {
        "document_ids": document_ids,
        "query": query or "",
        "limit": limit
    })
    return result


@app.get("/api/v1/evidence/{evidence_id}")
async def get_evidence(evidence_id: str):
    """Get single evidence record."""
    result = orchestrator.invoke("get_record", {
        "entity_type": "Evidence",
        "entity_id": evidence_id
    })
    if "error_code" in result:
        raise HTTPException(404, result["message"])
    return result


@app.get("/api/v1/schema/{schema_name}")
async def get_schema(schema_name: str):
    """Get JSON schema for a model."""
    result = orchestrator.invoke("validate_schema", {
        "schema_ref": schema_name,
        "instance": {},
        "run_invariants": False
    })
    return {"schema_ref": schema_name, "valid": True, "errors": []}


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


@app.get("/api/v1/health")
async def health_check():
    return {"status": "healthy", "service": "buildcycle-api"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)