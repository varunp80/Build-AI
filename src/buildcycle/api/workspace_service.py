"""SQLite-backed workspace service powering BuildCycle AI frontend-backend workflows."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import sys
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

_REPO_ROOT = Path(__file__).resolve().parents[3]
for _path in (_REPO_ROOT, _REPO_ROOT / "backend"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from backend.app.evidence.tiers import classify_document_tier
from buildcycle.api import security
from buildcycle.api.scenario_seeding import _seed_transformer_db
from buildcycle.mcp_server.registry import AGENT_DESCRIPTIONS, AGENT_RUNNERS


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _today_iso() -> str:
    return date.today().isoformat()


_DEFAULT_MATERIAL_RATES = {
    "Cement": 350.0,
    "Steel": 64.0,
    "Sand": 1500.0,
    "Aggregate": 1100.0,
    "Bricks": 9.0,
}

_MATERIAL_HIST_RATES = {
    "Cement": (0.24, "bags/sq.ft", "Binder", "OPC 53 Grade"),
    "Steel": (0.9, "kg/sq.ft", "Reinforcement", "TMT Fe500D"),
    "Sand": (0.045, "tons/sq.ft", "Aggregate", "Zone II River Sand"),
    "Aggregate": (0.077, "tons/sq.ft", "Aggregate", "20mm Crushed Stone"),
    "Bricks": (8.6, "nos/sq.ft", "Masonry", "Red Clay Class A"),
}

_MATERIAL_SUPPLIERS = [
    {"id": "sup-1", "name": "UltraTech Depot", "material": "cement", "unit": "bag", "price": 342, "transportCost": 4200, "leadTimeDays": 2, "deliveryWindow": "2 days", "reliability": 96, "reliabilityScore": 96, "paymentTerms": "Net 30", "warranty": "OPC 53 IS:12269 Batch Cert", "location": "Pithampur, MP", "rating": 4.8},
    {"id": "sup-2", "name": "Shree Cement Hub", "material": "cement", "unit": "bag", "price": 335, "transportCost": 5600, "leadTimeDays": 4, "deliveryWindow": "4 days", "reliability": 91, "reliabilityScore": 91, "paymentTerms": "50% Advance", "warranty": "PPC Standard Test Cert", "location": "Dewas Road, MP", "rating": 4.5},
    {"id": "sup-3", "name": "Nuvoco Direct", "material": "cement", "unit": "bag", "price": 350, "transportCost": 2800, "leadTimeDays": 1, "deliveryWindow": "1 day", "reliability": 94, "reliabilityScore": 94, "paymentTerms": "Net 15", "warranty": "Manufacturer Mill Cert", "location": "Sanwer, Indore", "rating": 4.7},
    {"id": "sup-4", "name": "Jindal Steel Works", "material": "steel", "unit": "kg", "price": 62, "transportCost": 6500, "leadTimeDays": 3, "deliveryWindow": "3 days", "reliability": 95, "reliabilityScore": 95, "paymentTerms": "Net 30", "warranty": "Fe500D Mill Test Cert", "location": "Indore Bypass", "rating": 4.8},
    {"id": "sup-5", "name": "Kamdhenu Yard", "material": "steel", "unit": "kg", "price": 60, "transportCost": 8200, "leadTimeDays": 5, "deliveryWindow": "5 days", "reliability": 89, "reliabilityScore": 89, "paymentTerms": "Net 15", "warranty": "IS:1786 Batch Cert", "location": "Bhopal Yard", "rating": 4.4},
]


# ---------------------------------------------------------------------------
# Seeding & reset helpers (never overwrites user-modified rows)
# ---------------------------------------------------------------------------

def ensure_workspace_seeded(conn: sqlite3.Connection, raw_store: Any) -> None:
    """Seed baseline projects, materials, recovery lots, and transformer evidence if empty."""
    count = conn.execute("SELECT COUNT(*) FROM workspace_projects").fetchone()[0]
    if count == 0:
        _seed_workspace_tables(conn, db_path=getattr(raw_store, "db_path", None))
    _ensure_transformer_baseline(raw_store)


def reset_workspace_demo(conn: sqlite3.Connection, raw_store: Any) -> dict[str, Any]:
    """Reset workspace operational tables to clean baseline demo records."""
    for tbl in (
        "workspace_recovery_transfers",
        "workspace_recovery_items",
        "workspace_recommendations",
        "workspace_materials",
        "workspace_activities",
        "workspace_projects",
    ):
        conn.execute(f"DELETE FROM {tbl}")
    conn.commit()
    _seed_workspace_tables(conn, db_path=getattr(raw_store, "db_path", None))
    _ensure_transformer_baseline(raw_store)
    return {"status": "reset", "projects": conn.execute("SELECT COUNT(*) FROM workspace_projects").fetchone()[0]}


def _seed_workspace_tables(conn: sqlite3.Connection, db_path: Any = None) -> None:
    now = _utc_now()
    today = _today_iso()

    projects = [
        ("prj-alpha", "BC-1001", "Project Alpha", "Indore, Madhya Pradesh", 2000, 2, "Residential", "completed", 100, "Aarav Mehta", 3500000, 3410000, "2025-01-12", "2025-10-30", "2025-10-24", "Raft Foundation", "RCC Frame", ["Excavation", "Foundation", "RCC Structure", "Brickwork", "Plastering", "Finishing"], "OPC 53 Cement, TMT Fe500D Steel", "Completed residential duplex with 40 bags verified surplus OPC 53 cement."),
        ("prj-beta", "BC-1002", "Project Beta", "Bhopal, Madhya Pradesh", 2500, 3, "Residential", "active", 68, "Aarav Mehta", 4375000, 2890000, "2026-02-03", "2026-12-28", None, "Raft Foundation", "RCC Frame", ["Foundation", "RCC Structure", "Brickwork", "Plastering", "MEP"], "OPC 53 Cement, TMT Fe500D Steel", "G+2 residential apartment block evaluating leftover cement reuse vs fresh PO."),
        ("prj-gamma", "BC-1003", "Project Gamma", "Ujjain, Madhya Pradesh", 3000, 4, "Commercial", "active", 54, "Aarav Mehta", 5400000, 2940000, "2026-03-21", "2027-02-28", None, "Pile Foundation", "Composite Structure", ["Piling", "RCC Structure", "Facade", "MEP", "Interior Fit-out"], "Composite RCC + Structural Steel", "Four-storey retail & office complex near ring road."),
        ("prj-zeta", "BC-1004", "Project Zeta", "Gwalior, Madhya Pradesh", 2200, 2, "Commercial", "completed", 100, "Aarav Mehta", 3850000, 3760000, "2024-11-05", "2025-07-20", "2025-07-12", "Isolated Footing", "RCC Frame", ["Foundation", "RCC Structure", "Facade", "MEP"], "Commercial retail showroom", "Completed retail showroom with unverified steel surplus pending inspection."),
    ]
    for row in projects:
        conn.execute(
            """
            INSERT OR IGNORE INTO workspace_projects (
              id, code, name, location, area, floors, construction_type, status, progress,
              manager, budget, spent, start_date, expected_completion, completed_date,
              foundation_type, structural_system, activities_json, material_specifications,
              description, data_origin, last_updated, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'SYNTHETIC', ?, ?)
            """,
            (*row[:17], json.dumps(row[17]), row[18], row[19], today, now),
        )

    materials = [
        ("mat-cement", "prj-beta", "Cement", "Binder", "bags", "OPC 53", "UltraTech Depot", "Bhopal Site Store", 500, 40, 20, 60, 420, 40, 500, 350, 120, 0.24, "per bag"),
        ("mat-steel", "prj-beta", "Steel", "Reinforcement", "kg", "TMT Fe500D", "Jindal Steel Works", "Bhopal Site Store", 2100, 320, 150, 400, 1630, 0, 2250, 64, 500, 0.9, "per kg"),
        ("mat-sand", "prj-beta", "Sand", "Aggregate", "tons", "Zone II", "Narmada Quarry", "Bhopal Yard", 110, 18, 0, 20, 92, 0, 112.5, 1500, 25, 0.045, "per ton"),
        ("mat-aggregate", "prj-beta", "Aggregate", "Aggregate", "tons", "20mm", "Dewas Crushers", "Bhopal Yard", 170, 25, 0, 30, 145, 0, 180, 1100, 40, 0.077, "per ton"),
        ("mat-bricks", "prj-beta", "Bricks", "Masonry", "nos", "Class A Red", "Indore Kilns", "Bhopal Yard", 16000, 2400, 500, 3000, 13600, 0, 18000, 9, 4000, 8.6, "per brick"),
        ("mat-alpha-cement", "prj-alpha", "Cement", "Binder", "bags", "OPC 53", "UltraTech Depot", "Indore Yard A", 480, 40, 0, 0, 440, 40, 480, 350, 50, 0.24, "per bag"),
        ("mat-zeta-steel", "prj-zeta", "Steel", "Reinforcement", "kg", "TMT Fe500D", "Jindal Steel Works", "Gwalior Yard", 1980, 120, 0, 0, 1860, 120, 1980, 64, 200, 0.9, "per kg"),
    ]
    for m in materials:
        conn.execute(
            """
            INSERT OR IGNORE INTO workspace_materials (
              id, project_id, name, category, unit, grade, supplier, location,
              purchased_qty, available_qty, reserved_qty, incoming_qty, consumed_qty,
              leftover_qty, required_qty, rate, reorder_level, historical_rate,
              rate_unit, data_origin, last_updated
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'SYNTHETIC', ?)
            """,
            (*m, today),
        )

    recovery_items = [
        ("rec-avail-alpha-cement", "AVAILABLE", "prj-alpha", "Project Alpha", "Cement", "bags", "OPC 53", 40, 350, "READY_FOR_REUSE", 1, 1, "VE-WORKSPACE-01", "DOC-WS-CONSENT-01", json.dumps([]), "Indore Yard A"),
        ("rec-avail-zeta-steel", "AVAILABLE", "prj-zeta", "Project Zeta", "Steel", "kg", "TMT Fe500D", 120, 64, "INSPECTION_REQUIRED", 0, 0, None, None, json.dumps([]), "Gwalior Yard"),
        ("rec-req-beta-cement", "REQUIRED", "prj-beta", "Project Beta", "Cement", "bags", "OPC 53", 500, 350, "READY_FOR_REUSE", 1, 1, None, None, json.dumps([]), "Bhopal Site"),
        ("rec-req-beta-steel", "REQUIRED", "prj-beta", "Project Beta", "Steel", "kg", "TMT Fe500D", 450, 64, "READY_FOR_REUSE", 1, 1, None, None, json.dumps([]), "Bhopal Site"),
    ]
    for r in recovery_items:
        conn.execute(
            """
            INSERT OR IGNORE INTO workspace_recovery_items (
              id, kind, project_id, project_name, material_name, unit, grade,
              quantity, rate, condition_status, physical_verified, authorization_granted,
              verification_event_id, authorization_doc_id, evidence_ids_json, location,
              data_origin, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'SYNTHETIC', ?)
            """,
            (*r, now),
        )

    from backend.app.database.connection import safe_database_metadata

    db_target = db_path or getattr(conn, "database_url", None) or ":memory:"
    db_meta = safe_database_metadata(db_target)
    db_backend = db_meta.get("db_backend") or "Database"
    conn.execute(
        """
        INSERT OR IGNORE INTO workspace_activities (id, icon, tone, title, detail, created_at)
        VALUES (?, 'sparkles', 'blue', ?, 'Projects, leftover stock, and specialist agent store initialized.', ?)
        """,
        ("act-init-1", f"Workspace synchronized with {db_backend}", now),
    )
    conn.commit()


def _ensure_transformer_baseline(raw_store: Any) -> None:
    """Seed canonical synthetic transformer records into Dev 1 SQLite if absent (idempotent)."""
    conn = raw_store.conn
    existing = conn.execute(
        "SELECT 1 FROM entities_current WHERE entity_type = 'ProjectRequirement' AND entity_id = 'REQ-TX-RECV-01'"
    ).fetchone()
    if existing is not None:
        return

    ts = "2026-12-01T09:00:00Z"

    def ingest(doc_id: str, doc_type: str, fmt: str, content: str, **kwargs: Any) -> list[str]:
        existing_doc = raw_store.get_document(doc_id)
        if existing_doc is None:
            raw_store.ingest_document(
                document_id=doc_id,
                doc_type=doc_type,
                file_format=fmt,
                content=content,
                data_origin="SYNTHETIC",
                **kwargs,
            )
        p_rows = raw_store.conn.execute(
            "SELECT location_json FROM passages WHERE document_id = ? ORDER BY passage_id ASC",
            (doc_id,),
        ).fetchall()
        eids = [
            raw_store.register_evidence(document_id=doc_id, location=json.loads(r["location_json"]))["evidence_id"]
            for r in p_rows
        ]
        if not eids:
            ev = raw_store.register_evidence(
                document_id=doc_id,
                location={"clause": "body", "char_start": 0, "char_end": min(len(content), 120)},
            )
            eids = [ev["evidence_id"]]
        return eids

    ev_req = ingest("DOC-TX-REQ", "DESIGN_SPECIFICATION", "json", json.dumps({"rated_power_kva": 2500, "primary_voltage_kv": 11, "secondary_voltage_v": 415, "frequency_hz": 50, "vector_group": "Dyn11", "budget_limit_usd": 250000}), issuer="Receiving Project Eng", issued_at="2026-11-15", signed=True)
    ev_ar = ingest("DOC-TX-AR", "ASSET_REGISTER", "json", json.dumps({"equipment_id": "EQ-TX-2500-01", "manufacturer": "TrafoSyn", "model": "TX-2500-11", "serial_number": "SN-TX-2500-001", "tag_number": "TX-B01", "recorded_location": "Donor Yard 1"}), issuer="Synthetic ERP", issued_at="2026-11-10")
    ev_po = ingest("DOC-TX-PO", "PURCHASE_ORDER", "json", json.dumps({"equipment_id": "EQ-TX-2500-01", "manufacturer": "TrafoSyn", "model": "TX-2500-11", "serial_number": "SN-TX-2500-001"}), issuer="Synthetic Procurement", issued_at="2025-05-01")
    ev_verif = ingest("DOC-TX-VERIF", "PHYSICAL_VERIFICATION_RECORD", "json", json.dumps({"equipment_id": "EQ-TX-2500-01", "serial_observed": "SN-TX-2500-001", "location_observed": "Donor Yard 1", "rated_power_kva": 2500, "primary_voltage_kv": 11, "frequency_hz": 50, "observed_in_person": True}), issuer="Synthetic Site Operations", issued_at="2026-11-28", signed=True, observed_in_person=True, verifier={"name": "Priya Nair (SYNTHETIC)", "role": "SITE_ENGINEER"}, location="Donor Yard 1", observed_serial="SN-TX-2500-001")
    ev_rel = ingest("DOC-TX-REL", "CUSTODIAN_LETTER", "markdown", "# Custodian Release\nEQ-TX-2500-01 at PRJ-TX-SRC is released and unallocated for transfer to PRJ-TX-RECV.", issuer="Synthetic Donor Custodian", issued_at="2026-11-29", signed=True)
    ev_fat = ingest("DOC-TX-FAT", "FAT", "json", json.dumps({"equipment_id": "EQ-TX-2500-01", "rated_power_kva": 2500, "primary_voltage_kv": 11, "secondary_voltage_v": 415, "frequency_hz": 50, "vector_group": "Dyn11"}), issuer="TrafoSyn Factory Test", issued_at="2026-03-10", signed=True)
    ev_eng = ingest("DOC-TX-ENGSIGN", "DESIGN_SPECIFICATION", "markdown", "# Engineering Sign-Off\nAccepted EQ-TX-2500-01 for PRJ-TX-RECV after post-verification review.", issuer="Lead Electrical Engineer (SYNTHETIC)", issued_at="2026-11-29", signed=True)
    ev_insp = ingest("DOC-TX-INSP", "INSPECTION_REPORT", "markdown", "# Pre-Reuse Inspection\nEQ-TX-2500-01 serial SN-TX-2500-001 READY_FOR_REUSE PASS.", issuer="Arjun Mehta (SYNTHETIC)", issued_at="2026-11-29", signed=True, observed_in_person=True, verifier={"name": "Arjun Mehta (SYNTHETIC)", "role": "ELECTRICAL_ENGINEER", "location_observed": "Donor Yard 1", "serial_observed": "SN-TX-2500-001"})
    ev_maint = ingest("DOC-TX-MAINT", "MAINTENANCE_RECORD", "markdown", "# Maintenance Record\nEQ-TX-2500-01 silica gel breather serviced PASS.", issuer="Donor Maintenance", issued_at="2026-11-15", signed=True)
    ev_test = ingest("DOC-TX-TEST", "ROUTINE_TEST", "markdown", "# Routine Insulation & DGA Test\nEQ-TX-2500-01 dielectric and DGA PASS.", issuer="Testing Lab (SYNTHETIC)", issued_at="2026-11-20", signed=True)
    ev_stor = ingest("DOC-TX-STOR", "STORAGE_LOG", "markdown", "# Storage Preservation Log\nEQ-TX-2500-01 indoor storage space heater active PASS.", issuer="Donor Stores", issued_at="2026-11-25", signed=True)
    ev_own = ingest("DOC-TX-OWN", "OWNERSHIP_RECORD", "json", json.dumps({"ownership_record_id": "OWN-TX-001", "equipment_id": "EQ-TX-2500-01", "ownership_class": "OWNER_FURNISHED", "title_holder": "Synthetic Owner Corp"}), issuer="Synthetic Asset Legal", issued_at="2026-11-26", signed=True)
    ev_contract = ingest("DOC-TX-CONTRACT", "CONTRACT", "markdown", "# Transfer Clause 14.2\nOwner Representative written consent required for inter-project transfer of EQ-TX-2500-01.", issuer="Synthetic Contracts", issued_at="2026-01-15", signed=True)
    ev_consent = ingest("DOC-TX-CONSENT", "AUTHORIZATION_OR_CONSENT", "markdown", "# Signed Transfer Consent\nOwner Representative grants consent for EQ-TX-2500-01 transfer from PRJ-TX-SRC to PRJ-TX-RECV.", issuer="Owner Representative (SYNTHETIC)", issued_at="2026-12-02", signed=True)
    ev_freight = ingest("DOC-TX-FREIGHT", "CARRIER_QUOTATION", "json", json.dumps({"carrier_id": "CAR-SYN-01", "equipment_id": "EQ-TX-2500-01", "cost_usd": 18500, "duration_weeks": 3}), issuer="HeavyMove-SYN", issued_at="2026-12-01", signed=True)
    ev_svc = ingest("DOC-TX-SVC", "SERVICE_ESTIMATE", "json", json.dumps({"supplier_id": "SUP-TXSVC-SYN", "equipment_id": "EQ-TX-2500-01", "cost_usd": 9500, "duration_weeks": 2}), issuer="TrafoSyn Field Services", issued_at="2026-12-01", signed=True)
    ev_q1 = ingest("DOC-TX-Q1", "QUOTATION", "json", json.dumps({"supplier_id": "SUP-TXNEW-SYN", "price_usd": 420000, "delivery_weeks": 36, "rated_power_kva": 2500, "primary_voltage_kv": 11, "secondary_voltage_v": 415, "frequency_hz": 50, "vector_group": "Dyn11"}), issuer="SUP-TXNEW-SYN", issued_at="2026-11-30", signed=True)

    for pid, pname, phase in [
        ("PRJ-TX-RECV", "Receiving Substation Project (SYNTHETIC)", "CONSTRUCTION"),
        ("PRJ-TX-SRC", "Donor Campus Project (SYNTHETIC)", "OPERATIONAL"),
    ]:
        raw_store.save_entity("Project", {
            "project_id": pid,
            "name": pname,
            "project_type": "DATA_CENTRE",
            "location": {"country": "IN", "region": "Synthetic Region", "address": pname, "coordinates": None},
            "owner_entity": {"value": "Synthetic Owner Corp", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_req[0]]},
            "phase": phase,
            "source_document_ids": ["DOC-TX-REQ"],
            "record_version": 1,
            "data_origin": "SYNTHETIC",
            "created_at": ts,
            "updated_at": ts,
        })

    raw_store.save_entity("Equipment", {
        "equipment_id": "EQ-TX-2500-01",
        "equipment_class": "TRANSFORMER",
        "description": "2500 kVA 11/0.415 kV Dyn11 Transformer (SYNTHETIC)",
        "manufacturer": {"value": "TrafoSyn", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_ar[0]]},
        "model": {"value": "TX-2500-11", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_ar[0]]},
        "serial_number": {"value": "SN-TX-2500-001", "epistemic_status": "OBSERVED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_verif[0]]},
        "tag_number": {"value": "TX-B01", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_ar[0]]},
        "recorded_location": {"value": "Donor Yard 1", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_ar[0]]},
        "recorded_project_id": "PRJ-TX-SRC",
        "specification_id": "SPEC-TX-001",
        "asset_record_ids": ["AR-TX-001", "AR-TX-002"],
        "identification_status": "IDENTITY_CORROBORATED",
        "existence_status": "VERIFIED",
        "record_status": "ACTIVE",
        "merged_into": None,
        "record_version": 1,
        "data_origin": "SYNTHETIC",
        "created_at": ts,
        "updated_at": ts,
    })

    raw_store.record_verification(
        entity_type="Equipment",
        entity_id="EQ-TX-2500-01",
        field="serial_number",
        verified_value="SN-TX-2500-001",
        actor={"kind": "T1_RECORD", "name": "Priya Nair (SYNTHETIC)", "role": "SITE_ENGINEER"},
        basis_evidence_ids=[ev_verif[0]],
        note="Physical nameplate serial verified in Donor Yard 1 (SYNTHETIC)",
        occurred_at="2026-11-28T10:00:00Z",
        caller="workspace_seed",
    )

    for ar_id, rtype, doc_id in [("AR-TX-001", "ASSET_REGISTER", "DOC-TX-AR"), ("AR-TX-002", "PURCHASE_ORDER", "DOC-TX-PO")]:
        raw_store.save_entity("AssetRecord", {
            "asset_record_id": ar_id,
            "record_type": rtype,
            "source_system": "ERP-SYN",
            "source_document_id": doc_id,
            "source_row_ref": "row:1",
            "raw_fields": {"manufacturer": "TrafoSyn", "model": "TX-2500-11", "serial_number": "SN-TX-2500-001", "tag_number": "TX-B01"},
            "recorded_status": "SURPLUS",
            "recorded_location": "Donor Yard 1",
            "recorded_custodian": "Synthetic Donor Custodian",
            "recorded_project_id": "PRJ-TX-SRC",
            "last_updated_in_source": "2026-11-20T10:00:00Z",
            "equipment_id": "EQ-TX-2500-01",
            "mapping_basis": ["SERIAL_MATCH"],
            "quality_flags": ["DUPLICATE"],
            "ingested_at": ts,
            "evidence_tier": "T3",
            "record_version": 1,
            "data_origin": "SYNTHETIC",
            "created_at": ts,
            "updated_at": ts,
        })

    raw_store.save_entity("EquipmentSpecification", {
        "specification_id": "SPEC-TX-001",
        "subject_type": "EQUIPMENT",
        "subject_id": "EQ-TX-2500-01",
        "specificity": "UNIT_LEVEL",
        "attributes": [
            {"attribute_key": "rated_power_kva", "attr": {"value": 2500, "unit": "kVA", "epistemic_status": "OBSERVED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_verif[2] if len(ev_verif) > 2 else ev_verif[0]]}},
            {"attribute_key": "primary_voltage_kv", "attr": {"value": 11, "unit": "kV", "epistemic_status": "OBSERVED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_verif[3] if len(ev_verif) > 3 else ev_verif[0]]}},
            {"attribute_key": "secondary_voltage_v", "attr": {"value": 415, "unit": "V", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_fat[3] if len(ev_fat) > 3 else ev_fat[0]]}},
            {"attribute_key": "frequency_hz", "attr": {"value": 50, "unit": "Hz", "epistemic_status": "OBSERVED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_verif[4] if len(ev_verif) > 4 else ev_verif[0]]}},
            {"attribute_key": "vector_group", "attr": {"value": "Dyn11", "unit": None, "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_fat[5] if len(ev_fat) > 5 else ev_fat[0]]}},
        ],
        "source_document_ids": ["DOC-TX-VERIF", "DOC-TX-FAT"],
        "record_version": 1,
        "data_origin": "SYNTHETIC",
        "created_at": ts,
        "updated_at": ts,
    })

    raw_store.save_entity("EquipmentAvailability", {
        "availability_id": "AVAIL-TX-001",
        "equipment_id": "EQ-TX-2500-01",
        "as_of": "2026-12-06T00:00:00Z",
        "identification_status": "IDENTITY_CORROBORATED",
        "identification_basis": [{"record_ref": "AR-TX-001", "tier": "T3", "attributes_matched": ["manufacturer", "model", "serial_number"]}],
        "existence": {"status": "VERIFIED", "verified_by": "Priya Nair (SYNTHETIC)", "verified_at": "2026-11-28T10:00:00Z", "location_observed": "Donor Yard 1", "serial_observed": "SN-TX-2500-001", "age_days_at_as_of": 8, "freshness_window_days": 30, "evidence_ids": [ev_verif[0]]},
        "availability": {"status": "RELEASE_CONFIRMED", "reserved_elsewhere": "NO", "installed": "NO", "allocated_to_other_project": "NO", "custodian_release_confirmed": "YES", "custodian": "Synthetic Donor Custodian", "evidence_ids": [ev_rel[0]]},
        "record_version": 1,
        "data_origin": "SYNTHETIC",
        "created_at": ts,
        "updated_at": ts,
    })

    for insp_id, schema_type, doc_id, eid, tier in [
        ("INSP-TX-001", "PRE_REUSE", "DOC-TX-INSP", ev_insp[0], "T1"),
        ("INSP-TX-002", "MAINTENANCE", "DOC-TX-MAINT", ev_maint[0], "T2"),
        ("INSP-TX-003", "ROUTINE_TEST", "DOC-TX-TEST", ev_test[0], "T2"),
        ("INSP-TX-004", "STORAGE", "DOC-TX-STOR", ev_stor[0], "T2"),
    ]:
        raw_store.save_entity("InspectionRecord", {
            "inspection_record_id": insp_id,
            "equipment_id": "EQ-TX-2500-01",
            "inspection_type": schema_type,
            "performed_by": {"name": "Arjun Mehta (SYNTHETIC)", "role": "ELECTRICAL_ENGINEER"},
            "performed_at": "2026-11-29T10:00:00Z",
            "valid_until": "2027-06-01",
            "location": "Donor Yard 1",
            "serial_observed": "SN-TX-2500-001",
            "result": "PASS",
            "findings": [],
            "signed": True,
            "source_document_id": doc_id,
            "evidence_ids": [eid],
            "evidence_tier": tier,
            "record_version": 1,
            "data_origin": "SYNTHETIC",
            "created_at": ts,
            "updated_at": ts,
        })

    raw_store.save_entity("EquipmentCondition", {
        "condition_id": "COND-TX-001",
        "equipment_id": "EQ-TX-2500-01",
        "as_of": "2026-12-06T00:00:00Z",
        "lifecycle_state": "STORED_NEVER_INSTALLED",
        "readiness_classification": "READY_FOR_REUSE",
        "defects": [],
        "refurbishment_scope": [],
        "record_version": 1,
        "data_origin": "SYNTHETIC",
        "created_at": ts,
        "updated_at": ts,
    })

    raw_store.save_entity("OwnershipRecord", {
        "ownership_record_id": "OWN-TX-001",
        "equipment_id": "EQ-TX-2500-01",
        "ownership_class": "OWNER_FURNISHED",
        "title_holder": {"value": "Synthetic Owner Corp", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_own[0]]},
        "custodian": {"value": "Synthetic Donor Custodian", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_rel[0]]},
        "transfer_conditions": [{
            "condition_text": "Owner-furnished equipment requires prior written owner consent",
            "citation": {"source_document_id": "DOC-TX-CONTRACT", "clause": "12.1"},
            "evidence_ids": [ev_contract[0]],
        }],
        "flags": [],
        "verification_status": "UNVERIFIED",
        "record_version": 1,
        "data_origin": "SYNTHETIC",
        "created_at": ts,
        "updated_at": ts,
    })

    raw_store.save_entity("TransferAuthorization", {
        "authorization_id": "AUTH-TX-001",
        "equipment_id": "EQ-TX-2500-01",
        "from_project_id": "PRJ-TX-SRC",
        "to_project_id": "PRJ-TX-RECV",
        "required_approvers": [{
            "party": "Synthetic Owner Corp",
            "role": "OWNER",
            "basis": "DOCUMENTED_REQUIREMENT",
            "basis_document_id": "DOC-TX-CONTRACT",
            "clause": "12.1",
        }],
        "approvals": [{
            "party": "Synthetic Owner Corp",
            "status": "GRANTED",
            "document_id": "DOC-TX-CONSENT",
            "issued_at": "2026-12-02T10:00:00Z",
            "covers_equipment_id": "EQ-TX-2500-01",
            "covers_project_id": "PRJ-TX-RECV",
            "conditions": [],
        }],
        "authorization_state": "AUTHORIZATION_RECORDED",
        "record_version": 1,
        "data_origin": "SYNTHETIC",
        "created_at": ts,
        "updated_at": ts,
    })

    raw_store.save_entity("ProjectRequirement", {
        "requirement_id": "REQ-TX-RECV-01",
        "project_id": "PRJ-TX-RECV",
        "equipment_class": "TRANSFORMER",
        "quantity": 1,
        "items": [
            {"requirement_item_id": "REQI-TX-01", "attribute_key": "rated_power_kva", "operator": "GTE", "required_value": 2500, "unit": "kVA", "mandatory": True},
            {"requirement_item_id": "REQI-TX-02", "attribute_key": "primary_voltage_kv", "operator": "EQ", "required_value": 11, "unit": "kV", "mandatory": True},
            {"requirement_item_id": "REQI-TX-03", "attribute_key": "secondary_voltage_v", "operator": "EQ", "required_value": 415, "unit": "V", "mandatory": True},
            {"requirement_item_id": "REQI-TX-04", "attribute_key": "frequency_hz", "operator": "EQ", "required_value": 50, "unit": "Hz", "mandatory": True},
            {"requirement_item_id": "REQI-TX-05", "attribute_key": "vector_group", "operator": "TEXT_MATCH", "required_value": "Dyn11", "unit": None, "mandatory": True},
        ],
        "required_on_site_date": "2027-06-30",
        "decision_by_date": "2026-12-20",
        "budget_limit": {"value": 250000.0, "unit": "USD", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_req[0]]},
        "priority": "SCHEDULE",
        "engineering_signoff_required": True,
        "requirement_confirmed_by": "Synthetic Design Lead",
        "requirement_confirmed_at": "2026-11-15T09:00:00Z",
        "record_version": 1,
        "data_origin": "SYNTHETIC",
        "created_at": ts,
        "updated_at": ts,
    })

    raw_store.save_entity("EquipmentSpecification", {
        "specification_id": "SPEC-QUO-TX-001",
        "subject_type": "QUOTED_ITEM",
        "subject_id": "QUO-TX-001",
        "specificity": "MODEL_LEVEL",
        "attributes": [
            {"attribute_key": "rated_power_kva", "attr": {"value": 2500, "unit": "kVA", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_q1[0]]}},
            {"attribute_key": "primary_voltage_kv", "attr": {"value": 11, "unit": "kV", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_q1[0]]}},
            {"attribute_key": "secondary_voltage_v", "attr": {"value": 415, "unit": "V", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_q1[0]]}},
            {"attribute_key": "frequency_hz", "attr": {"value": 50, "unit": "Hz", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_q1[0]]}},
            {"attribute_key": "vector_group", "attr": {"value": "Dyn11", "unit": None, "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_q1[0]]}},
        ],
        "source_document_ids": ["DOC-TX-Q1"],
        "record_version": 1,
        "data_origin": "SYNTHETIC",
        "created_at": ts,
        "updated_at": ts,
    })

    raw_store.save_entity("Supplier", {
        "supplier_id": "SUP-TXNEW-SYN",
        "name": "TrafoNew Supply Co (SYNTHETIC)",
        "country": "IN",
        "certifications": [],
        "references_provided": [],
        "documented_delivery_history": [],
        "record_version": 1,
        "data_origin": "SYNTHETIC",
        "created_at": ts,
        "updated_at": ts,
    })

    raw_store.save_entity("SupplierQuotation", {
        "quotation_id": "QUO-TX-001",
        "supplier_id": "SUP-TXNEW-SYN",
        "project_id": "PRJ-TX-RECV",
        "requirement_id": "REQ-TX-RECV-01",
        "issued_date": "2026-11-30",
        "valid_until": "2027-03-31",
        "currency": "USD",
        "line_items": [{"description": "New 2500 kVA 11/0.415 kV Transformer (SYNTHETIC)", "quantity": 1, "line_total": {"value": 420000, "unit": "USD", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_q1[0]]}}],
        "offered_equipment": {"manufacturer": {"value": "GridBuild-SYN", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_q1[0]]}, "model": {"value": "GB-TX-2500", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_q1[0]]}, "specification_id": "SPEC-QUO-TX-001"},
        "exclusions": ["taxes"],
        "delivery_schedule_id": "DELIV-TX-001",
        "source_document_id": "DOC-TX-Q1",
        "record_version": 1,
        "data_origin": "SYNTHETIC",
        "created_at": ts,
        "updated_at": ts,
    })
    raw_store.save_entity("DeliverySchedule", {
        "delivery_schedule_id": "DELIV-TX-001",
        "quotation_id": "QUO-TX-001",
        "quoted_delivery": {"value": 36, "unit": "WEEKS", "starting_event": "purchase order", "evidence_ids": [ev_q1[0]]},
        "predicted_lead_time": None,
        "record_version": 1,
        "data_origin": "SYNTHETIC",
        "created_at": ts,
        "updated_at": ts,
    })


# ---------------------------------------------------------------------------
# Row Mappers & Helpers
# ---------------------------------------------------------------------------

def _log_activity(conn: sqlite3.Connection, icon: str, tone: str, title: str, detail: str) -> None:
    conn.execute(
        "INSERT INTO workspace_activities (id, icon, tone, title, detail, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (f"act-{uuid4().hex[:8]}", icon, tone, title, detail, _utc_now()),
    )


def _row_to_material(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "projectId": row["project_id"],
        "name": row["name"],
        "category": row["category"],
        "unit": row["unit"],
        "grade": row["grade"] or "—",
        "supplier": row["supplier"] or "—",
        "location": row["location"],
        "purchased": row["purchased_qty"],
        "available": row["available_qty"],
        "reserved": row["reserved_qty"],
        "incoming": row["incoming_qty"],
        "consumed": row["consumed_qty"],
        "leftover": row["leftover_qty"],
        "required": row["required_qty"],
        "rate": row["rate"],
        "reorderLevel": row["reorder_level"],
        "historicalRate": row["historical_rate"],
        "rateUnit": row["rate_unit"],
        "dataOrigin": row["data_origin"],
        "lastUpdated": row["last_updated"],
    }


def _row_to_project(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    mats = [
        _row_to_material(m)
        for m in conn.execute("SELECT * FROM workspace_materials WHERE project_id = ? ORDER BY rowid", (row["id"],)).fetchall()
    ]
    return {
        "id": row["id"],
        "code": row["code"],
        "name": row["name"],
        "location": row["location"],
        "area": row["area"],
        "floors": row["floors"],
        "constructionType": row["construction_type"],
        "status": row["status"],
        "progress": row["progress"],
        "manager": row["manager"],
        "budget": row["budget"],
        "spent": row["spent"],
        "startDate": row["start_date"],
        "expectedCompletion": row["expected_completion"],
        "completedDate": row["completed_date"],
        "foundationType": row["foundation_type"] or "Raft Foundation",
        "structuralSystem": row["structural_system"] or "RCC Frame",
        "activities": json.loads(row["activities_json"] or "[]"),
        "materialSpecifications": row["material_specifications"] or "",
        "description": row["description"] or "",
        "materials": mats,
        "lastUpdated": row["last_updated"],
        "dataOrigin": row["data_origin"],
    }


def _row_to_recovery_item(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "kind": row["kind"],
        "projectId": row["project_id"],
        "site": row["project_name"],
        "material": row["material_name"],
        "unit": row["unit"],
        "grade": row["grade"] or "Standard",
        "quantity": row["quantity"],
        "rate": row["rate"],
        "conditionStatus": row["condition_status"],
        "physicalVerified": bool(row["physical_verified"]),
        "authorizationGranted": bool(row["authorization_granted"]),
        "verificationEventId": row["verification_event_id"],
        "authorizationDocId": row["authorization_doc_id"],
        "evidenceIds": json.loads(row["evidence_ids_json"] or "[]"),
        "location": row["location"] or row["project_name"],
        "dataOrigin": row["data_origin"],
        "updatedAt": row["updated_at"],
    }


def _row_to_recommendation(row: sqlite3.Row) -> dict[str, Any]:
    raw_rec = json.loads(row["raw_recommendation_json"]) if row["raw_recommendation_json"] else None
    recovery = json.loads(row["recovery_json"]) if row["recovery_json"] else None
    return {
        "id": row["id"],
        "title": row["title"],
        "type": row["rec_type"],
        "agent": row["agent"],
        "confidence": row["confidence"],
        "risk": row["risk"],
        "status": row["status"],
        "explanation": row["explanation"],
        "impact": row["impact"],
        "assumptions": json.loads(row["assumptions_json"] or "[]"),
        "supportingData": json.loads(row["supporting_data_json"] or "[]"),
        "evidenceIds": json.loads(row["evidence_ids_json"] or "[]"),
        "gates": json.loads(row["gates_json"] or "{}"),
        "optionTier": row["option_tier"],
        "decisionCode": row["decision_code"],
        "rawRecommendation": raw_rec,
        "recovery": recovery,
        "decisionNote": row["decision_note"],
        "decidedBy": row["decided_by"],
        "decidedAt": row["decided_at"],
        "created": row["created_label"],
    }


def _recovery_gate_status(src: dict[str, Any]) -> tuple[dict[str, str], str, list[str]]:
    g1 = "PASS" if src["physicalVerified"] else "UNRESOLVED"
    if src["conditionStatus"] == "READY_FOR_REUSE":
        g3 = "PASS"
    elif src["conditionStatus"] == "NOT_RECOMMENDED":
        g3 = "FAIL"
    else:
        g3 = "UNRESOLVED"
    g4 = "PASS" if src["authorizationGranted"] else "UNRESOLVED"
    gates = {"G1_AVAILABILITY": g1, "G3_CONDITION": g3, "G4_AUTHORIZATION": g4}
    blockers: list[str] = []
    if g1 != "PASS":
        blockers.append("G1_AVAILABILITY UNRESOLVED: T1 physical verification required")
    if g3 == "FAIL":
        blockers.append("G3_CONDITION FAIL: Surplus condition not suitable for reuse")
    elif g3 != "PASS":
        blockers.append("G3_CONDITION UNRESOLVED: Pre-reuse inspection required")
    if g4 != "PASS":
        blockers.append("G4_AUTHORIZATION UNRESOLVED: Signed transfer authorization required")

    if any(v == "FAIL" for v in gates.values()):
        tier = "ELIMINATED"
    elif any(v == "UNRESOLVED" for v in gates.values()):
        tier = "CONDITIONAL"
    else:
        tier = "CLEARED"
    return gates, tier, blockers


def _compute_recovery_matches(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    avail_rows = conn.execute("SELECT * FROM workspace_recovery_items WHERE kind = 'AVAILABLE' AND quantity > 0").fetchall()
    req_rows = conn.execute("SELECT * FROM workspace_recovery_items WHERE kind = 'REQUIRED' AND quantity > 0").fetchall()
    avail = [_row_to_recovery_item(r) for r in avail_rows]
    reqs = [_row_to_recovery_item(r) for r in req_rows]

    matches: list[dict[str, Any]] = []
    for src in avail:
        for dst in reqs:
            if src["material"].lower() != dst["material"].lower() or src["projectId"] == dst["projectId"]:
                continue
            qty = round(min(src["quantity"], dst["quantity"]), 2)
            if qty <= 0:
                continue
            gates, tier, blockers = _recovery_gate_status(src)
            transport = round(max(1200.0, qty * max(src["rate"], 10.0) * 0.14), 2)
            savings = round(max(0.0, qty * src["rate"] - transport), 2)
            confidence = 92 if tier == "CLEARED" else (42 if tier == "CONDITIONAL" else 20)
            matches.append({
                "id": f"match-{src['id']}-{dst['id']}",
                "material": src["material"],
                "unit": src["unit"],
                "quantity": qty,
                "source": src,
                "destination": dst,
                "gates": gates,
                "tier": tier,
                "blockers": blockers,
                "confidence": confidence,
                "transportCost": transport,
                "netSavings": savings,
                "evidenceIds": src["evidenceIds"],
            })
    matches.sort(key=lambda m: (0 if m["tier"] == "CLEARED" else 1, -m["netSavings"]))
    return matches


_UNIT_ALIASES = {
    "bag": "bags",
    "bags": "bags",
    "kg": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "ton": "tons",
    "tons": "tons",
    "tonne": "tons",
    "tonnes": "tons",
    "mt": "tons",
    "no": "nos",
    "nos": "nos",
    "unit": "nos",
    "units": "nos",
    "pc": "nos",
    "pcs": "nos",
    "litre": "litres",
    "litres": "litres",
    "liter": "litres",
    "liters": "litres",
    "l": "litres",
    "sqft": "sq. ft.",
    "sq.ft": "sq. ft.",
    "sq. ft.": "sq. ft.",
}


def _normalize_unit(unit: str | None) -> str:
    cleaned = str(unit or "units").strip().lower()
    return _UNIT_ALIASES.get(cleaned, cleaned)


def _convert_compatible_qty(qty: float, from_unit: str | None, to_unit: str | None) -> float | None:
    u_from = _normalize_unit(from_unit)
    u_to = _normalize_unit(to_unit)
    if u_from == u_to:
        return float(qty)
    if u_from == "kg" and u_to == "tons":
        return float(qty) / 1000.0
    if u_from == "tons" and u_to == "kg":
        return float(qty) * 1000.0
    return None


def _calculate_material_needs(
    conn: sqlite3.Connection,
    items: list[dict[str, Any]],
    *,
    area: float | None = None,
    use_store_stock: bool = False,
) -> dict[str, Any]:
    """Calculate backend material needs subtracting only verified, usable SQLite stock."""
    avail_leftover_rows = conn.execute("SELECT * FROM workspace_recovery_items WHERE kind = 'AVAILABLE' AND quantity > 0").fetchall()
    mat_rows = conn.execute("SELECT * FROM workspace_materials").fetchall()

    results = []
    total_purchase_cost = 0.0
    total_savings = 0.0
    for item in items:
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        hist_rate, rate_unit, _, _ = _MATERIAL_HIST_RATES.get(name, (0.0, "per unit", "General", "Standard"))
        req_raw = item.get("required") if item.get("required") is not None else item.get("required_qty")
        if req_raw is not None and req_raw != "":
            req_val = float(req_raw)
            if req_val < 0:
                raise HTTPException(422, f"Required quantity for '{name}' cannot be negative")
            required_qty = req_val
        elif area:
            required_qty = round(hist_rate * float(area), 2)
        else:
            required_qty = 0.0

        matching_lots = [r for r in avail_leftover_rows if r["material_name"].lower() == name.lower()]
        matching_store = [m for m in mat_rows if m["name"].lower() == name.lower()]

        rate = float(item.get("rate") or (matching_store[0]["rate"] if matching_store else _DEFAULT_MATERIAL_RATES.get(name, 0.0)))
        unit = str(item.get("unit") or (matching_store[0]["unit"] if matching_store else (matching_lots[0]["unit"] if matching_lots else "units")))

        verified_leftover = 0.0
        unverified_leftover = 0.0
        unusable_leftover = 0.0
        unit_mismatches = 0
        for r in matching_lots:
            conv = _convert_compatible_qty(float(r["quantity"]), r["unit"], unit)
            if conv is None:
                unit_mismatches += 1
                continue
            if r["condition_status"] == "NOT_RECOMMENDED":
                unusable_leftover += conv
            elif r["condition_status"] == "READY_FOR_REUSE" and r["physical_verified"] and r["authorization_granted"]:
                verified_leftover += conv
            else:
                unverified_leftover += conv

        verified_leftover = round(verified_leftover, 2)
        unverified_leftover = round(unverified_leftover, 2)
        unusable_leftover = round(unusable_leftover, 2)
        # Only verified + authorized READY_FOR_REUSE surplus is usable to reduce purchases
        available_leftover = verified_leftover

        store_available_raw = 0.0
        reserved_excluded = 0.0
        for m in matching_store:
            conv_avail = _convert_compatible_qty(float(m["available_qty"]), m["unit"], unit)
            conv_res = _convert_compatible_qty(float(m["reserved_qty"]), m["unit"], unit)
            conv_left = _convert_compatible_qty(float(m["leftover_qty"]), m["unit"], unit)
            if conv_avail is None or conv_res is None or conv_left is None:
                continue
            reserved_excluded += conv_res
            store_available_raw += max(0.0, conv_avail - conv_res - conv_left)
        store_available = round(store_available_raw, 2)

        usable_stock = available_leftover + (store_available if use_store_stock else 0.0)
        usable_leftover = round(min(required_qty, usable_stock), 2)
        recommended_purchase = round(max(0.0, required_qty - usable_stock), 2)

        cost = round(recommended_purchase * rate, 2)
        savings = round(usable_leftover * rate, 2)
        total_purchase_cost += cost
        total_savings += savings

        gate_warnings = []
        if unverified_leftover > 0:
            gate_warnings.append(f"{unverified_leftover} {unit} leftover excluded until physical verification & transfer authorization pass")
        if unusable_leftover > 0:
            gate_warnings.append(f"{unusable_leftover} {unit} NOT_RECOMMENDED leftover excluded from usable stock")
        if reserved_excluded > 0:
            gate_warnings.append(f"{round(reserved_excluded, 2)} {unit} reserved stock excluded")
        if unit_mismatches > 0:
            gate_warnings.append(f"{unit_mismatches} lot(s) skipped due to incompatible unit vs '{unit}'")

        results.append({
            "name": name,
            "unit": unit,
            "required": required_qty,
            "availableLeftover": available_leftover,
            "verifiedLeftover": verified_leftover,
            "unverifiedLeftover": unverified_leftover,
            "unusableLeftover": unusable_leftover,
            "reservedExcluded": round(reserved_excluded, 2),
            "storeAvailable": store_available,
            "usableLeftover": usable_leftover,
            "recommendedNewPurchase": recommended_purchase,
            "rate": rate,
            "estimatedPurchaseCost": cost,
            "estimatedSavings": savings,
            "coveragePct": round((usable_leftover / required_qty) * 100, 1) if required_qty > 0 else 100.0,
            "historicalRate": hist_rate,
            "rateUnit": rate_unit,
            "gateWarnings": gate_warnings,
            "lotIds": [r["id"] for r in matching_lots],
        })

    return {
        "calculatedAt": _utc_now(),
        "items": results,
        "totalEstimatedPurchaseCost": round(total_purchase_cost, 2),
        "totalEstimatedSavings": round(total_savings, 2),
    }


_AGENT_CATALOG_META = {
    "discover_assets": (
        "Asset Discovery & Availability",
        "Cross-site asset identification, T1 existence verification, and release confirmation (G1).",
        "scan",
        "blue",
    ),
    "assess_interoperability": (
        "Technical Interoperability",
        "Unit-normalized specification comparison with T1/T2 precedence and engineering review flags (G2).",
        "calculator",
        "indigo",
    ),
    "assess_condition": (
        "Condition & Reuse Readiness",
        "Inspection, maintenance, test, and storage record evaluation with zero safety assumptions (G3).",
        "history",
        "green",
    ),
    "assess_transfer_authorization": (
        "Ownership & Authorization",
        "Title verification, contract transfer clause evaluation, and signed consent gating (G4).",
        "recycle",
        "amber",
    ),
    "analyse_procurement": (
        "Procurement & Bid Intelligence",
        "Supplier quotation normalization, landed cost/schedule estimation, and lead-time risks (Commercial).",
        "truck",
        "blue",
    ),
    "waste_intelligence": (
        "Waste Intelligence",
        "Planned-vs-actual variance analysis with evidence-linked root-cause classification and cost impact.",
        "recycle",
        "amber",
    ),
    "project_risk": (
        "Project Risk",
        "Probability x impact risk register across schedule, cost, safety, compliance and technical categories.",
        "shield",
        "red",
    ),
    "construction_memory": (
        "Construction Memory",
        "Cross-project reuse matching for verified surplus with consumption-feedback learning.",
        "history",
        "indigo",
    ),
}


def _extract_gate_entries(gates: dict[str, Any]) -> list[tuple[str, Any, list[str]]]:
    entries: list[tuple[str, Any, list[str]]] = []
    for key, value in (gates or {}).items():
        if isinstance(value, dict):
            status = value.get("status")
            raw_eids = value.get("evidence_ids")
            eids = (
                [eid.strip() for eid in raw_eids if isinstance(eid, str) and eid.strip()]
                if isinstance(raw_eids, list)
                else []
            )
        else:
            status = value
            eids = []
        entries.append((key, status, eids))
    return entries


def _unproven_pass_gates(gate_entries: list[tuple[str, Any, list[str]]], raw_store: Any) -> list[str]:
    unproven: list[str] = []
    for key, status, eids in gate_entries:
        if status != "PASS":
            continue
        if not eids:
            unproven.append(f"{key} (missing evidence_ids)")
            continue
        missing = [eid for eid in eids if not raw_store.evidence_exists(eid)]
        if missing:
            unproven.append(f"{key} (unknown evidence {missing})")
    return unproven


def _runs_for_workflow(conn: sqlite3.Connection, run_key: str, *, after_rowid: int = 0) -> list[dict[str, Any]]:
    """Return agent_runs belonging strictly to one workflow execution."""
    return [
        dict(r)
        for r in conn.execute(
            """
            SELECT run_id, agent_id, status, started_at, finished_at
            FROM agent_runs
            WHERE rowid > ? AND correlation_id LIKE ?
            ORDER BY rowid
            """,
            (after_rowid, f"%{run_key}%"),
        ).fetchall()
    ]


def _agent_run_details(conn: sqlite3.Connection, run_key: str, *, after_rowid: int = 0) -> list[dict[str, Any]]:
    """Return per-agent status and skip/failure reasons for a single workflow."""
    out = []
    for r in conn.execute(
        """
        SELECT run_id, agent_id, status, result_json, error_json
        FROM agent_runs
        WHERE rowid > ? AND correlation_id LIKE ?
        ORDER BY rowid
        """,
        (after_rowid, f"%{run_key}%"),
    ).fetchall():
        reason = None
        for raw in (r["result_json"], r["error_json"]):
            if not raw:
                continue
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict) and parsed.get("reason"):
                    reason = str(parsed["reason"])
                    break
            except (ValueError, TypeError):
                continue
        out.append({"runId": r["run_id"], "agentId": r["agent_id"], "status": r["status"], "reason": reason})
    return out


def _agent_catalog_with_runs(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Describe every agent registered with the MCP dispatcher.

    Registration and execution are separate facts: only run-derived fields are
    populated from ``agent_runs``. Agents without runs report null telemetry
    rather than a fabricated success rate or last-execution timestamp.
    """
    rows = conn.execute(
        """
        SELECT agent_id,
               COUNT(*) AS runs,
               SUM(CASE WHEN status IN ('COMPLETE', 'PARTIAL') THEN 1 ELSE 0 END) AS ok,
               MAX(finished_at) AS last_run
        FROM agent_runs
        GROUP BY agent_id
        """
    ).fetchall()
    by_id = {r["agent_id"]: dict(r) for r in rows}

    agents = []
    for aid in AGENT_RUNNERS:
        name, desc, icon, tone = _AGENT_CATALOG_META.get(
            aid,
            (
                aid.replace("_", " ").title(),
                AGENT_DESCRIPTIONS.get(aid, "Registered MCP specialist agent."),
                "activity",
                "blue",
            ),
        )
        info = by_id.get(aid, {"runs": 0, "ok": 0, "last_run": None})
        runs = int(info["runs"] or 0)
        ok = int(info["ok"] or 0)
        agents.append({
            "id": aid,
            "name": name,
            "description": desc,
            "icon": icon,
            "tone": tone,
            "status": "Registered",
            "runs": runs,
            "completedRuns": ok,
            "successRate": round((ok / runs) * 100) if runs > 0 else None,
            "lastExecution": info["last_run"] or None,
        })
    return agents


# ---------------------------------------------------------------------------
# Pydantic Payloads
# ---------------------------------------------------------------------------

class ProjectCreatePayload(BaseModel):
    name: str = Field(min_length=1)
    location: str = Field(min_length=1)
    area: float = Field(gt=0)
    floors: int = Field(default=1, ge=1)
    constructionType: str = "Residential"
    budget: float | None = Field(default=None, ge=0)
    startDate: str | None = None
    expectedCompletion: str | None = None
    foundationType: str = "Raft Foundation"
    structuralSystem: str = "RCC Frame"
    activities: list[str] = Field(default_factory=lambda: ["Foundation", "RCC Structure", "Brickwork"])
    materialSpecifications: str = ""
    description: str = ""
    materials: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("name", "location")
    @classmethod
    def _non_empty_text(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field cannot be empty or whitespace")
        return stripped


class ProjectUpdatePayload(BaseModel):
    name: str | None = None
    location: str | None = None
    area: float | None = Field(default=None, gt=0)
    floors: int | None = Field(default=None, ge=1)
    constructionType: str | None = None
    status: str | None = None
    progress: int | None = Field(default=None, ge=0, le=100)
    budget: float | None = Field(default=None, ge=0)
    spent: float | None = Field(default=None, ge=0)
    startDate: str | None = None
    expectedCompletion: str | None = None
    completedDate: str | None = None
    foundationType: str | None = None
    structuralSystem: str | None = None
    activities: list[str] | None = None
    materialSpecifications: str | None = None
    description: str | None = None
    materials: list[dict[str, Any]] | None = None


class MaterialCreatePayload(BaseModel):
    projectId: str | None = None
    name: str = Field(min_length=1)
    category: str = "General"
    unit: str = Field(min_length=1)
    grade: str = "Standard"
    supplier: str = "Local Supplier"
    location: str = "Central Store"
    purchased: float = Field(default=0, ge=0)
    available: float = Field(default=0, ge=0)
    reserved: float = Field(default=0, ge=0)
    incoming: float = Field(default=0, ge=0)
    consumed: float = Field(default=0, ge=0)
    leftover: float = Field(default=0, ge=0)
    required: float = Field(default=0, ge=0)
    rate: float = Field(default=0, ge=0)
    reorderLevel: float = Field(default=0, ge=0)

    @field_validator("name", "unit")
    @classmethod
    def _non_empty_material_fields(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Material field cannot be empty or whitespace")
        return stripped


class MaterialUpdatePayload(BaseModel):
    purchased: float | None = Field(default=None, ge=0)
    available: float | None = Field(default=None, ge=0)
    reserved: float | None = Field(default=None, ge=0)
    incoming: float | None = Field(default=None, ge=0)
    consumed: float | None = Field(default=None, ge=0)
    leftover: float | None = Field(default=None, ge=0)
    required: float | None = Field(default=None, ge=0)
    rate: float | None = Field(default=None, ge=0)
    location: str | None = None
    note: str | None = None


class LeftoverLine(BaseModel):
    name: str = Field(min_length=1)
    unit: str = "bags"
    leftoverQty: float = Field(ge=0)
    consumedQty: float | None = Field(default=None, ge=0)
    grade: str = "Standard"
    conditionStatus: str = "INSPECTION_REQUIRED"
    physicalVerified: bool = False
    authorizationGranted: bool = False
    verifierName: str | None = None
    issuerName: str | None = None


class LeftoverRecordPayload(BaseModel):
    markCompleted: bool = True
    items: list[LeftoverLine] = Field(min_length=1)


class MaterialCalcPayload(BaseModel):
    projectId: str | None = None
    area: float | None = Field(default=None, gt=0)
    useStoreStock: bool = False
    items: list[dict[str, Any]] = Field(default_factory=list)


class VerifyRecoveryPayload(BaseModel):
    verifierName: str = Field(min_length=2)
    conditionStatus: str = "READY_FOR_REUSE"
    physicalVerified: bool = True
    grantAuthorization: bool = False
    authorizationIssuer: str | None = None
    note: str = "Physical count & quality verified"

    @field_validator("verifierName")
    @classmethod
    def _valid_verifier(cls, v: str) -> str:
        stripped = v.strip()
        if len(stripped) < 2:
            raise ValueError("verifierName must contain at least 2 non-space characters")
        return stripped


class RecoveryDecisionPayload(BaseModel):
    decision: str
    note: str = ""


class SupplierComparePayload(BaseModel):
    material: str = "cement"
    quantity: float = Field(gt=0)
    projectId: str | None = None


class RecommendationCreatePayload(BaseModel):
    title: str = Field(min_length=1)
    type: str = "Procurement"
    agent: str = "Procurement Optimization Agent"
    confidence: float = 88
    risk: str = "Medium"
    explanation: str = ""
    impact: str = ""
    assumptions: list[str] = Field(default_factory=list)
    supportingData: list[str] = Field(default_factory=list)
    evidenceIds: list[str] = Field(default_factory=list)
    gates: dict[str, Any] = Field(default_factory=dict)
    recovery: dict[str, Any] | None = None


class RecommendationDecisionPayload(BaseModel):
    decision: str
    note: str = ""


class WorkflowRunPayload(BaseModel):
    requestText: str | None = None
    receivingProjectId: str = "PRJ-TX-RECV"
    requirementId: str = "REQ-TX-RECV-01"
    equipmentClass: str = "TRANSFORMER"
    scenario: str | None = None
    asOfDate: str | None = None
    decisionByDate: str | None = None
    requiredOnSiteDate: str | None = None
    priority: str = "SCHEDULE"


class HistoricalAnalysePayload(BaseModel):
    area: float = Field(default=2500, gt=0)
    constructionType: str = "Residential"
    sample: bool | str = "residential"

    @field_validator("sample", mode="before")
    @classmethod
    def _normalize_sample(cls, value: Any) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"false", "0", "no", "off", ""}:
                return False
            return True
        raise ValueError("sample must be a boolean or string")


class WasteIntelligencePayload(BaseModel):
    projectIds: list[str] = Field(min_length=1)


class RiskAssessPayload(BaseModel):
    projectIds: list[str] = Field(default_factory=list)
    equipmentIds: list[str] = Field(default_factory=list)


class ConstructionMemoryPayload(BaseModel):
    projectIds: list[str] = Field(min_length=1)


def _material_to_agent_dict(row: sqlite3.Row) -> dict[str, Any]:
    """Map a workspace_materials row to the snake_case fields agents expect."""
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "name": row["name"],
        "unit": row["unit"],
        "required_qty": float(row["required_qty"] or 0),
        "planned_qty": float(row["required_qty"] or 0),
        "consumed_qty": float(row["consumed_qty"] or 0),
        "actual_qty": float(row["consumed_qty"] or 0),
        "leftover_qty": float(row["leftover_qty"] or 0),
        "rate": float(row["rate"] or 0),
        "condition_status": "INSPECTION_REQUIRED",
        "physical_verified": False,
        "evidence_ids": [],
    }


def _recovery_to_agent_dict(row: sqlite3.Row) -> dict[str, Any]:
    """Map a workspace_recovery_items row to the snake_case fields agents expect."""
    return {
        "id": row["id"],
        "kind": row["kind"],
        "project_id": row["project_id"],
        "material_name": row["material_name"],
        "unit": row["unit"],
        "quantity": float(row["quantity"] or 0),
        "rate": float(row["rate"] or 0),
        "condition_status": row["condition_status"] or "INSPECTION_REQUIRED",
        "physical_verified": bool(row["physical_verified"]),
        "authorization_granted": bool(row["authorization_granted"]),
        "evidence_ids": json.loads(row["evidence_ids_json"] or "[]"),
    }


def _build_agent_request(agent_id: str, project_ids: list[str], equipment_ids: list[str] | None = None, conn=None) -> dict[str, Any]:
    from uuid import uuid4
    base = {
        "task_id": f"api-{agent_id}-{uuid4().hex[:8]}",
        "correlation_id": f"api-{agent_id}-{uuid4().hex[:8]}",
        "idempotency_key": f"api-{agent_id}-{uuid4().hex[:8]}",
        "agent_id": agent_id,
        "option_type": "NONE",
        "equipment_ids": equipment_ids or [],
        "project_ids": project_ids,
        "requirement_refs": [],
        "supplier_ids": [],
        "quotation_ids": [],
        "specific_questions": [],
        "evidence_scope": [],
        "constraints": {"as_of_date": _today_iso()},
        "data_origin": "SYNTHETIC",
        "deadline_ms": 30000,
    }

    if conn is None:
        return base

    extra: dict[str, Any] = {}

    if agent_id == "waste_intelligence":
        if project_ids:
            placeholders = ",".join("?" for _ in project_ids)
            mat_rows = conn.execute(
                f"SELECT * FROM workspace_materials WHERE project_id IN ({placeholders})",
                project_ids,
            ).fetchall()
            extra["materials"] = [_material_to_agent_dict(r) for r in mat_rows]

    elif agent_id == "project_risk":
        rec_rows = conn.execute("SELECT * FROM workspace_recovery_items").fetchall()
        extra["recovery_items"] = [_recovery_to_agent_dict(r) for r in rec_rows]
        rec_rows = conn.execute("SELECT * FROM workspace_recommendations").fetchall()
        extra["recommendations"] = [_row_to_recommendation(r) for r in rec_rows]

        gate_statuses: dict[str, str] = {}
        for item in extra["recovery_items"]:
            g1 = "PASS" if item.get("physical_verified") else "UNRESOLVED"
            cs = item.get("condition_status", "")
            g3 = "PASS" if cs == "READY_FOR_REUSE" else ("FAIL" if cs == "NOT_RECOMMENDED" else "UNRESOLVED")
            g4 = "PASS" if item.get("authorization_granted") else "UNRESOLVED"
            for gid, val in (("G1_AVAILABILITY", g1), ("G3_CONDITION", g3), ("G4_AUTHORIZATION", g4)):
                prev = gate_statuses.get(gid)
                if prev is None or val in ("FAIL", "UNRESOLVED"):
                    gate_statuses[gid] = val
        extra["gate_statuses"] = gate_statuses
        extra["equipment_conditions"] = []

    elif agent_id == "construction_memory":
        avail_rows = conn.execute(
            "SELECT * FROM workspace_recovery_items WHERE kind = 'AVAILABLE' AND quantity > 0"
        ).fetchall()
        extra["recovery_items"] = [_recovery_to_agent_dict(r) for r in avail_rows]

        if project_ids:
            placeholders = ",".join("?" for _ in project_ids)
            proj_rows = conn.execute(
                f"SELECT * FROM workspace_projects WHERE id IN ({placeholders})",
                project_ids,
            ).fetchall()
            extra["projects"] = [_row_to_project(conn, r) for r in proj_rows]

        fb_rows = conn.execute("SELECT * FROM consumption_feedback").fetchall()
        extra["consumption_feedback"] = [dict(r) for r in fb_rows]

    if extra:
        base["constraints"] = {"as_of_date": _today_iso(), **extra}

    return base


def create_workspace_router(get_orchestrator: Any) -> APIRouter:
    """Create workspace REST router bound to the initialized Orchestrator & SQLite store."""
    router = APIRouter(
        prefix="/api/v1",
        dependencies=[Depends(security.require_workspace_auth)],
    )

    def _ctx():
        orch = get_orchestrator()
        raw_store = orch.invoke.raw_store
        ensure_workspace_seeded(raw_store.conn, raw_store)
        return orch, raw_store, raw_store.conn

    def _audit(conn, request: Request, event_type: str, subject: str = "operator", detail: str = "") -> None:
        security.log_security_event(conn, event_type, request.url.path, subject, "SUCCESS", detail)

    @router.get("/workspace/bootstrap", dependencies=[Depends(security.rate_limit("read"))])
    async def bootstrap():
        _, raw_store, conn = _ctx()
        proj_rows = conn.execute("SELECT * FROM workspace_projects ORDER BY last_updated DESC, created_at DESC").fetchall()
        projects = [_row_to_project(conn, r) for r in proj_rows]
        mat_rows = conn.execute("SELECT * FROM workspace_materials ORDER BY last_updated DESC, rowid").fetchall()
        materials = [_row_to_material(m) for m in mat_rows]
        rec_rows = conn.execute("SELECT * FROM workspace_recommendations ORDER BY created_at DESC").fetchall()
        recommendations = [_row_to_recommendation(r) for r in rec_rows]
        avail_rec = [_row_to_recovery_item(r) for r in conn.execute("SELECT * FROM workspace_recovery_items WHERE kind = 'AVAILABLE'").fetchall()]
        req_rec = [_row_to_recovery_item(r) for r in conn.execute("SELECT * FROM workspace_recovery_items WHERE kind = 'REQUIRED'").fetchall()]
        transfers = [dict(r) for r in conn.execute("SELECT * FROM workspace_recovery_transfers ORDER BY decided_at DESC").fetchall()]
        acts = [dict(r) for r in conn.execute("SELECT * FROM workspace_activities ORDER BY created_at DESC LIMIT 25").fetchall()]
        agents = _agent_catalog_with_runs(conn)
        runs = [dict(r) for r in conn.execute("SELECT run_id, agent_id, status, started_at, finished_at FROM agent_runs ORDER BY rowid DESC LIMIT 30").fetchall()]
        from backend.app.database.connection import safe_database_metadata

        db_meta = safe_database_metadata(raw_store.db_path)
        return {
            "projects": projects,
            "materials": materials,
            "recommendations": recommendations,
            "availableRecovery": avail_rec,
            "requiredRecovery": req_rec,
            "recoveryMatches": _compute_recovery_matches(conn),
            "recoveryTransfers": transfers,
            "suppliers": _MATERIAL_SUPPLIERS,
            "activities": acts,
            "agents": agents,
            "agentRuns": runs,
            "dbBackend": db_meta["db_backend"],
            "dbName": db_meta["db_name"],
            "dbPath": db_meta["db_name"],
        }

    @router.post(
        "/workspace/reset-demo",
        dependencies=[Depends(security.require_demo_reset_guard), Depends(security.rate_limit("reset"))],
    )
    async def reset_demo(request: Request):
        _, raw_store, conn = _ctx()
        result = reset_workspace_demo(conn, raw_store)
        _audit(conn, request, "WORKSPACE_RESET", detail="reset-demo")
        return result

    @router.get("/projects", dependencies=[Depends(security.rate_limit("read"))])
    async def list_projects(status: str | None = None, search: str | None = None):
        _, _, conn = _ctx()
        rows = conn.execute("SELECT * FROM workspace_projects ORDER BY last_updated DESC, created_at DESC").fetchall()
        out = [_row_to_project(conn, r) for r in rows]
        if status and status != "all":
            out = [p for p in out if p["status"] == status]
        if search:
            q = search.strip().lower()
            out = [p for p in out if q in f"{p['name']} {p['location']} {p['code']} {p['manager']}".lower()]
        return {"projects": out}

    @router.post("/projects", dependencies=[Depends(security.rate_limit("mutation"))])
    async def create_project(payload: ProjectCreatePayload):
        _, _, conn = _ctx()
        now = _utc_now()
        today = _today_iso()
        pid = f"prj-{uuid4().hex[:8]}"
        total = conn.execute("SELECT COUNT(*) FROM workspace_projects").fetchone()[0]
        code = f"BC-{1001 + total}"
        budget = payload.budget if payload.budget is not None else round(payload.area * 1750.0, 2)
        conn.execute(
            """
            INSERT INTO workspace_projects (
              id, code, name, location, area, floors, construction_type, status, progress,
              manager, budget, spent, start_date, expected_completion, completed_date,
              foundation_type, structural_system, activities_json, material_specifications,
              description, data_origin, last_updated, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'active', 0, 'Aarav Mehta', ?, 0, ?, ?, NULL, ?, ?, ?, ?, ?, 'CLIENT', ?, ?)
            """,
            (
                pid, code, payload.name.strip(), payload.location.strip(), payload.area, payload.floors,
                payload.constructionType, budget, payload.startDate or today, payload.expectedCompletion,
                payload.foundationType, payload.structuralSystem, json.dumps(payload.activities),
                payload.materialSpecifications, payload.description, today, now,
            ),
        )
        for mat in payload.materials:
            m_name = str(mat.get("name") or "").strip()
            if not m_name:
                continue
            mid = f"mat-{uuid4().hex[:8]}"
            req_qty = max(0.0, float(mat.get("required") or 0))
            avail_qty = max(0.0, float(mat.get("available") or 0))
            purch_qty = max(0.0, float(mat.get("purchased") if mat.get("purchased") is not None else avail_qty))
            rate = max(0.0, float(mat.get("rate") or _DEFAULT_MATERIAL_RATES.get(m_name, 0)))
            unit = str(mat.get("unit") or "bags")
            hist_rate, rate_unit, cat, grade = _MATERIAL_HIST_RATES.get(m_name, (0.0, "per unit", "General", "Standard"))
            conn.execute(
                """
                INSERT INTO workspace_materials (
                  id, project_id, name, category, unit, grade, supplier, location,
                  purchased_qty, available_qty, reserved_qty, incoming_qty, consumed_qty,
                  leftover_qty, required_qty, rate, reorder_level, historical_rate,
                  rate_unit, data_origin, last_updated
                ) VALUES (?, ?, ?, ?, ?, ?, 'Site Procurement', ?, ?, ?, 0, 0, 0, 0, ?, ?, 0, ?, ?, 'CLIENT', ?)
                """,
                (mid, pid, m_name, cat, unit, grade, payload.location.strip(), purch_qty, avail_qty, req_qty, rate, hist_rate, rate_unit, today),
            )
            if req_qty > avail_qty:
                shortfall = round(req_qty - avail_qty, 2)
                conn.execute(
                    """
                    INSERT INTO workspace_recovery_items (
                      id, kind, project_id, project_name, material_name, unit, grade, quantity, rate,
                      condition_status, physical_verified, authorization_granted, evidence_ids_json,
                      location, data_origin, updated_at
                    ) VALUES (?, 'REQUIRED', ?, ?, ?, ?, ?, ?, ?, 'READY_FOR_REUSE', 1, 1, '[]', ?, 'CLIENT', ?)
                    """,
                    (f"rec-req-{pid}-{uuid4().hex[:6]}", pid, payload.name.strip(), m_name, unit, grade, shortfall, rate, payload.location.strip(), now),
                )
        _log_activity(conn, "folder", "blue", f"{payload.name} created", f"{payload.location} · {payload.area:,.0f} sq. ft.")
        conn.commit()
        row = conn.execute("SELECT * FROM workspace_projects WHERE id = ?", (pid,)).fetchone()
        return {"project": _row_to_project(conn, row)}

    @router.put("/projects/{project_id}", dependencies=[Depends(security.rate_limit("mutation"))])
    async def update_project(project_id: str, payload: ProjectUpdatePayload):
        _, _, conn = _ctx()
        existing = conn.execute("SELECT * FROM workspace_projects WHERE id = ?", (project_id,)).fetchone()
        if not existing:
            raise HTTPException(404, f"Project '{project_id}' not found")
        today = _today_iso()
        updates = payload.model_dump(exclude_none=True)
        col_map = {
            "name": "name", "location": "location", "area": "area", "floors": "floors",
            "constructionType": "construction_type", "status": "status", "progress": "progress",
            "budget": "budget", "spent": "spent", "startDate": "start_date",
            "expectedCompletion": "expected_completion", "completedDate": "completed_date",
            "foundationType": "foundation_type", "structuralSystem": "structural_system",
            "materialSpecifications": "material_specifications", "description": "description",
        }
        sets = ["last_updated = ?"]
        vals: list[Any] = [today]
        for k, col in col_map.items():
            if k in updates:
                sets.append(f"{col} = ?")
                vals.append(updates[k])
        if "activities" in updates:
            sets.append("activities_json = ?")
            vals.append(json.dumps(updates["activities"]))
        if updates.get("status") == "completed" and not existing["completed_date"] and "completedDate" not in updates:
            sets.append("completed_date = ?")
            vals.append(today)
            if "progress" not in updates:
                sets.append("progress = 100")
        vals.append(project_id)
        conn.execute(f"UPDATE workspace_projects SET {', '.join(sets)} WHERE id = ?", vals)
        _log_activity(conn, "edit", "blue", f"{updates.get('name', existing['name'])} updated", "Project record persisted to SQLite.")
        conn.commit()
        row = conn.execute("SELECT * FROM workspace_projects WHERE id = ?", (project_id,)).fetchone()
        return {"project": _row_to_project(conn, row)}

    @router.post("/projects/{project_id}/leftover", dependencies=[Depends(security.rate_limit("mutation"))])
    async def record_leftover(project_id: str, payload: LeftoverRecordPayload):
        _, raw_store, conn = _ctx()
        security.verify_project_scope(conn, project_id)
        proj = conn.execute("SELECT * FROM workspace_projects WHERE id = ?", (project_id,)).fetchone()
        if not proj:
            raise HTTPException(404, f"Project '{project_id}' not found")
        now = _utc_now()
        today = _today_iso()
        created_lots = []
        for item in payload.items:
            mat_row = conn.execute(
                "SELECT * FROM workspace_materials WHERE project_id = ? AND LOWER(name) = LOWER(?)",
                (project_id, item.name),
            ).fetchone()
            rate = mat_row["rate"] if mat_row else _DEFAULT_MATERIAL_RATES.get(item.name, 0.0)
            if mat_row:
                conn.execute(
                    """
                    UPDATE workspace_materials
                    SET leftover_qty = ?, available_qty = ?, consumed_qty = COALESCE(?, consumed_qty), last_updated = ?
                    WHERE id = ?
                    """,
                    (item.leftoverQty, item.leftoverQty, item.consumedQty, today, mat_row["id"]),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO workspace_materials (
                      id, project_id, name, category, unit, grade, supplier, location,
                      purchased_qty, available_qty, reserved_qty, incoming_qty, consumed_qty,
                      leftover_qty, required_qty, rate, reorder_level, historical_rate,
                      rate_unit, data_origin, last_updated
                    ) VALUES (?, ?, ?, 'General', ?, ?, 'Project Return', ?, ?, ?, 0, 0, ?, ?, ?, ?, 0, 0, 'per unit', 'CLIENT', ?)
                    """,
                    (
                        f"mat-{uuid4().hex[:8]}", project_id, item.name, item.unit, item.grade,
                        proj["location"], item.consumedQty or item.leftoverQty, item.leftoverQty,
                        item.consumedQty or 0, item.leftoverQty, (item.consumedQty or 0) + item.leftoverQty,
                        rate, today,
                    ),
                )

            if item.leftoverQty > 0:
                ev_ids: list[str] = []
                ve_id = None
                auth_doc_id = None
                if item.physicalVerified:
                    doc_id = f"DOC-LV-{uuid4().hex[:6].upper()}"
                    content = f"Physical verification of leftover {item.name}: {item.leftoverQty} {item.unit} at {proj['name']}"
                    raw_store.ingest_document(
                        document_id=doc_id,
                        doc_type="PHYSICAL_VERIFICATION_RECORD",
                        file_format="md",
                        content=content,
                        data_origin="SYNTHETIC",
                        issuer=proj["name"],
                        issued_at=today,
                        signed=True,
                        observed_in_person=True,
                        verifier={"name": item.verifierName or "Site Engineer", "role": "SITE_ENGINEER"},
                        location=proj["location"],
                        observed_serial=f"LOT-{project_id}-{re_slug(item.name)}",
                    )
                    ev = raw_store.register_evidence(document_id=doc_id, location={"clause": "body", "char_start": 0, "char_end": len(content)})
                    ev_ids.append(ev["evidence_id"])
                    ve_id = f"VE-{uuid4().hex[:6].upper()}"
                if item.authorizationGranted:
                    auth_doc_id = f"DOC-AU-{uuid4().hex[:6].upper()}"
                    acontent = f"Transfer authorization granted for {item.name} ({item.leftoverQty} {item.unit}) from {proj['name']}"
                    raw_store.ingest_document(
                        document_id=auth_doc_id,
                        doc_type="AUTHORIZATION_OR_CONSENT",
                        file_format="md",
                        content=acontent,
                        data_origin="SYNTHETIC",
                        issuer=item.issuerName or "Project Director",
                        issued_at=today,
                        signed=True,
                    )
                    aev = raw_store.register_evidence(document_id=auth_doc_id, location={"clause": "body", "char_start": 0, "char_end": len(acontent)})
                    ev_ids.append(aev["evidence_id"])

                lot_id = f"rec-avail-{project_id}-{re_slug(item.name)}"
                conn.execute(
                    """
                    INSERT INTO workspace_recovery_items (
                      id, kind, project_id, project_name, material_name, unit, grade, quantity, rate,
                      condition_status, physical_verified, authorization_granted, verification_event_id,
                      authorization_doc_id, evidence_ids_json, location, data_origin, updated_at
                    ) VALUES (?, 'AVAILABLE', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'CLIENT', ?)
                    ON CONFLICT(id) DO UPDATE SET
                      quantity = excluded.quantity,
                      condition_status = excluded.condition_status,
                      physical_verified = excluded.physical_verified,
                      authorization_granted = excluded.authorization_granted,
                      verification_event_id = COALESCE(excluded.verification_event_id, workspace_recovery_items.verification_event_id),
                      authorization_doc_id = COALESCE(excluded.authorization_doc_id, workspace_recovery_items.authorization_doc_id),
                      evidence_ids_json = CASE WHEN excluded.evidence_ids_json != '[]' THEN excluded.evidence_ids_json ELSE workspace_recovery_items.evidence_ids_json END,
                      updated_at = excluded.updated_at
                    """,
                    (
                        lot_id, project_id, proj["name"], item.name, item.unit, item.grade,
                        item.leftoverQty, rate, item.conditionStatus, int(item.physicalVerified),
                        int(item.authorizationGranted), ve_id, auth_doc_id, json.dumps(ev_ids),
                        proj["location"], now,
                    ),
                )
                created_lots.append(lot_id)

        if payload.markCompleted:
            conn.execute(
                "UPDATE workspace_projects SET status = 'completed', progress = 100, completed_date = COALESCE(completed_date, ?), last_updated = ? WHERE id = ?",
                (today, today, project_id),
            )
        _log_activity(conn, "recycle", "green", f"Leftover recorded for {proj['name']}", f"{len(payload.items)} material line(s) updated in SQLite.")
        conn.commit()
        updated_proj = _row_to_project(conn, conn.execute("SELECT * FROM workspace_projects WHERE id = ?", (project_id,)).fetchone())
        return {"project": updated_proj, "lotIds": created_lots}

    @router.get("/materials", dependencies=[Depends(security.rate_limit("read"))])
    async def list_materials(project_id: str | None = None):
        _, _, conn = _ctx()
        if project_id:
            rows = conn.execute("SELECT * FROM workspace_materials WHERE project_id = ? ORDER BY rowid", (project_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM workspace_materials ORDER BY last_updated DESC, rowid").fetchall()
        return {"materials": [_row_to_material(r) for r in rows]}

    @router.post("/materials", dependencies=[Depends(security.rate_limit("mutation"))])
    async def add_material(payload: MaterialCreatePayload):
        _, _, conn = _ctx()
        security.verify_project_scope(conn, payload.projectId)
        today = _today_iso()
        mid = f"mat-{uuid4().hex[:8]}"
        hist_rate, rate_unit, _, _ = _MATERIAL_HIST_RATES.get(payload.name, (0.0, "per unit", payload.category, payload.grade))
        conn.execute(
            """
            INSERT INTO workspace_materials (
              id, project_id, name, category, unit, grade, supplier, location,
              purchased_qty, available_qty, reserved_qty, incoming_qty, consumed_qty,
              leftover_qty, required_qty, rate, reorder_level, historical_rate,
              rate_unit, data_origin, last_updated
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'CLIENT', ?)
            """,
            (
                mid, payload.projectId, payload.name.strip(), payload.category, payload.unit,
                payload.grade, payload.supplier, payload.location, payload.purchased,
                payload.available, payload.reserved, payload.incoming, payload.consumed,
                payload.leftover, payload.required, payload.rate, payload.reorderLevel,
                hist_rate, rate_unit, today,
            ),
        )
        _log_activity(conn, "upload", "blue", f"{payload.name} added to inventory", f"{payload.available} {payload.unit} at {payload.location}")
        conn.commit()
        row = conn.execute("SELECT * FROM workspace_materials WHERE id = ?", (mid,)).fetchone()
        return {"material": _row_to_material(row)}

    @router.patch("/materials/{material_id}", dependencies=[Depends(security.rate_limit("mutation"))])
    async def update_material(material_id: str, payload: MaterialUpdatePayload):
        _, _, conn = _ctx()
        row = conn.execute("SELECT * FROM workspace_materials WHERE id = ?", (material_id,)).fetchone()
        if not row:
            raise HTTPException(404, f"Material '{material_id}' not found")
        today = _today_iso()
        updates = payload.model_dump(exclude_none=True)
        col_map = {
            "purchased": "purchased_qty", "available": "available_qty", "reserved": "reserved_qty",
            "incoming": "incoming_qty", "consumed": "consumed_qty", "leftover": "leftover_qty",
            "required": "required_qty", "rate": "rate", "location": "location",
        }
        sets = ["last_updated = ?"]
        vals: list[Any] = [today]
        for k, col in col_map.items():
            if k in updates:
                sets.append(f"{col} = ?")
                vals.append(updates[k])
        vals.append(material_id)
        conn.execute(f"UPDATE workspace_materials SET {', '.join(sets)} WHERE id = ?", vals)
        _log_activity(conn, "upload", "blue", f"{row['name']} stock adjusted", updates.get("note") or f"Updated available/leftover in SQLite.")
        conn.commit()
        updated = conn.execute("SELECT * FROM workspace_materials WHERE id = ?", (material_id,)).fetchone()
        return {"material": _row_to_material(updated)}

    @router.post("/materials/calculate", dependencies=[Depends(security.rate_limit("read"))])
    async def calculate_materials(payload: MaterialCalcPayload):
        _, _, conn = _ctx()
        items = list(payload.items)
        proj_area = payload.area
        if not items and payload.projectId:
            proj = conn.execute("SELECT * FROM workspace_projects WHERE id = ?", (payload.projectId,)).fetchone()
            if proj:
                proj_area = proj_area or proj["area"]
            mat_rows = conn.execute("SELECT * FROM workspace_materials WHERE project_id = ?", (payload.projectId,)).fetchall()
            items = [{"name": m["name"], "required": m["required_qty"], "unit": m["unit"], "rate": m["rate"]} for m in mat_rows]
        elif not items:
            mat_rows = conn.execute("SELECT * FROM workspace_materials").fetchall()
            by_name: dict[str, dict[str, Any]] = {}
            for m in mat_rows:
                if m["name"] not in by_name:
                    by_name[m["name"]] = {"name": m["name"], "required": m["required_qty"], "unit": m["unit"], "rate": m["rate"]}
            items = list(by_name.values())

        calc = _calculate_material_needs(conn, items, area=proj_area, use_store_stock=payload.useStoreStock)
        return calc

    @router.get("/recovery/matches", dependencies=[Depends(security.rate_limit("read"))])
    async def list_recovery_matches():
        _, _, conn = _ctx()
        avail = [_row_to_recovery_item(r) for r in conn.execute("SELECT * FROM workspace_recovery_items WHERE kind = 'AVAILABLE'").fetchall()]
        req = [_row_to_recovery_item(r) for r in conn.execute("SELECT * FROM workspace_recovery_items WHERE kind = 'REQUIRED'").fetchall()]
        return {"matches": _compute_recovery_matches(conn), "available": avail, "required": req}

    @router.post("/recovery/items/{item_id}/verify", dependencies=[Depends(security.rate_limit("mutation"))])
    async def verify_recovery_item(item_id: str, payload: VerifyRecoveryPayload):
        _, raw_store, conn = _ctx()
        row = conn.execute("SELECT * FROM workspace_recovery_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(404, f"Recovery lot '{item_id}' not found")
        now = _utc_now()
        today = _today_iso()
        ev_ids: list[str] = list(json.loads(row["evidence_ids_json"] or "[]"))
        ve_id = row["verification_event_id"]
        auth_doc_id = row["authorization_doc_id"]

        if payload.physicalVerified:
            doc_id = f"DOC-LV-{uuid4().hex[:6].upper()}"
            content = f"Physical verification of {row['material_name']} ({row['quantity']} {row['unit']}) at {row['project_name']}: {payload.note}"
            raw_store.ingest_document(
                document_id=doc_id,
                doc_type="PHYSICAL_VERIFICATION_RECORD",
                file_format="md",
                content=content,
                data_origin="SYNTHETIC",
                issuer=row["project_name"],
                issued_at=today,
                signed=True,
                observed_in_person=True,
                verifier={"name": payload.verifierName, "role": "SITE_ENGINEER"},
                location=row["location"] or row["project_name"],
                observed_serial=f"LOT-{item_id}",
            )
            ev = raw_store.register_evidence(document_id=doc_id, location={"clause": "body", "char_start": 0, "char_end": len(content)})
            ev_ids.append(ev["evidence_id"])
            ve_id = f"VE-{uuid4().hex[:6].upper()}"

        if payload.grantAuthorization:
            auth_doc_id = f"DOC-AU-{uuid4().hex[:6].upper()}"
            acontent = f"Transfer authorization granted for {row['material_name']} ({row['quantity']} {row['unit']}) from {row['project_name']}"
            raw_store.ingest_document(
                document_id=auth_doc_id,
                doc_type="AUTHORIZATION_OR_CONSENT",
                file_format="md",
                content=acontent,
                data_origin="SYNTHETIC",
                issuer=payload.authorizationIssuer or "Project Director",
                issued_at=today,
                signed=True,
            )
            aev = raw_store.register_evidence(document_id=auth_doc_id, location={"clause": "body", "char_start": 0, "char_end": len(acontent)})
            ev_ids.append(aev["evidence_id"])

        conn.execute(
            """
            UPDATE workspace_recovery_items
            SET condition_status = ?, physical_verified = ?, authorization_granted = ?,
                verification_event_id = ?, authorization_doc_id = ?, evidence_ids_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                payload.conditionStatus,
                int(payload.physicalVerified or bool(row["physical_verified"])),
                int(payload.grantAuthorization or bool(row["authorization_granted"])),
                ve_id, auth_doc_id, json.dumps(list(dict.fromkeys(ev_ids))), now, item_id,
            ),
        )
        _log_activity(conn, "shield", "green", f"Evidence recorded for {row['material_name']}", f"Verified by {payload.verifierName} at {row['project_name']}")
        conn.commit()
        updated = _row_to_recovery_item(conn.execute("SELECT * FROM workspace_recovery_items WHERE id = ?", (item_id,)).fetchone())
        return {"item": updated, "matches": _compute_recovery_matches(conn)}

    @router.post("/recovery/matches/{match_id}/decide", dependencies=[Depends(security.rate_limit("mutation"))])
    async def decide_recovery(match_id: str, payload: RecoveryDecisionPayload):
        _, _, conn = _ctx()
        decision = payload.decision.lower()
        if decision not in {"approved", "rejected"}:
            raise HTTPException(422, "decision must be 'approved' or 'rejected'")
        matches = _compute_recovery_matches(conn)
        match = next((m for m in matches if m["id"] == match_id), None)
        if not match:
            raise HTTPException(404, f"Recovery match '{match_id}' not found")

        if decision == "approved" and match["tier"] != "CLEARED":
            raise HTTPException(
                409,
                f"Cannot approve surplus transfer: mandatory safety gates unresolved ({'; '.join(match['blockers'])})",
            )

        now = _utc_now()
        qty = match["quantity"]
        if decision == "approved":
            cur_src = conn.execute(
                "UPDATE workspace_recovery_items SET quantity = ROUND(quantity - ?, 2), updated_at = ? WHERE id = ? AND quantity >= ?",
                (qty, now, match["source"]["id"], qty),
            )
            cur_dst = conn.execute(
                "UPDATE workspace_recovery_items SET quantity = ROUND(quantity - ?, 2), updated_at = ? WHERE id = ? AND quantity >= ?",
                (qty, now, match["destination"]["id"], qty),
            )
            if cur_src.rowcount == 0 or cur_dst.rowcount == 0:
                conn.rollback()
                raise HTTPException(409, "Recovery match quantity already allocated or insufficient remaining stock")
            if match["destination"].get("projectId"):
                conn.execute(
                    """
                    UPDATE workspace_materials SET available_qty = ROUND(available_qty + ?, 2), last_updated = ?
                    WHERE project_id = ? AND LOWER(name) = LOWER(?)
                    """,
                    (qty, _today_iso(), match["destination"]["projectId"], match["material"]),
                )

        tid = f"tr-{uuid4().hex[:8]}"
        conn.execute(
            """
            INSERT INTO workspace_recovery_transfers (
              id, match_id, source_id, destination_id, source_site, destination_site,
              material_name, quantity, unit, transport_cost, status, gate_status, decided_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                tid, match_id, match["source"]["id"], match["destination"]["id"],
                match["source"]["site"], match["destination"]["site"], match["material"],
                qty, match["unit"], match["transportCost"], decision, match["tier"], now,
            ),
        )
        _log_activity(
            conn,
            "recycle",
            "green" if decision == "approved" else "amber",
            f"Surplus transfer {decision}: {match['material']}",
            f"{qty} {match['unit']} {match['source']['site']} → {match['destination']['site']}",
        )
        conn.commit()
        return {"status": decision, "transferId": tid, "matches": _compute_recovery_matches(conn)}

    @router.get("/suppliers", dependencies=[Depends(security.rate_limit("read"))])
    async def list_suppliers():
        _, _, conn = _ctx()
        quo_rows = conn.execute("SELECT body_json FROM entities_current WHERE entity_type = 'SupplierQuotation'").fetchall()
        equipment_quotes = [json.loads(r[0]) for r in quo_rows]
        return {"suppliers": _MATERIAL_SUPPLIERS, "equipmentQuotations": equipment_quotes}

    @router.post("/suppliers/compare", dependencies=[Depends(security.rate_limit("read"))])
    async def compare_suppliers_api(payload: SupplierComparePayload):
        _, raw_store, conn = _ctx()
        quotes = [s for s in _MATERIAL_SUPPLIERS if s["material"] == payload.material.lower()]
        if not quotes:
            return {"ranked": [], "recommended": None, "cheapest": None, "fastest": None, "quantity": payload.quantity}
        qty = float(payload.quantity)
        priced = []
        for q in quotes:
            goods = round(q["price"] * qty, 2)
            total = round(goods + q["transportCost"], 2)
            priced.append({**q, "goodsTotal": goods, "total": total})
        min_total = min(p["total"] for p in priced)
        min_days = min(p["leadTimeDays"] for p in priced)
        max_rel = max(p["reliability"] for p in priced)
        for p in priced:
            score = round(
                45 * (min_total / max(1, p["total"]))
                + 30 * (min_days / max(1, p["leadTimeDays"]))
                + 25 * (p["reliability"] / max(1, max_rel)),
                1,
            )
            p["score"] = score
        ranked = sorted(priced, key=lambda x: (-x["score"], x["total"]))
        cheapest = min(ranked, key=lambda x: x["total"])
        fastest = min(ranked, key=lambda x: (x["leadTimeDays"], x["total"]))
        recommended = ranked[0]
        comp_id = f"CS-PRO-{uuid4().hex[:6].upper()}"
        raw_store.save_computation(
            {
                "computation_id": comp_id,
                "option_id": f"OPT-PRO-{payload.material.upper()}",
                "status": "COMPLETE",
                "inputs": [{"name": payload.material, "value": qty, "unit": recommended["unit"], "epistemic_status": "EXTRACTED", "evidence_ids": []}],
                "outputs": {"total_cost": recommended["total"], "currency": "INR", "recommended_supplier": recommended["name"]},
                "pending_items": [],
            },
            mode="PROCUREMENT_COMPARE",
        )
        return {
            "computationId": comp_id,
            "quantity": qty,
            "material": payload.material,
            "ranked": ranked,
            "recommended": recommended,
            "cheapest": cheapest,
            "fastest": fastest,
        }

    @router.get("/recommendations", dependencies=[Depends(security.rate_limit("read"))])
    async def list_recommendations():
        _, _, conn = _ctx()
        rows = conn.execute("SELECT * FROM workspace_recommendations ORDER BY created_at DESC").fetchall()
        return {"recommendations": [_row_to_recommendation(r) for r in rows]}

    @router.post("/recommendations", dependencies=[Depends(security.rate_limit("mutation"))])
    async def create_recommendation(payload: RecommendationCreatePayload):
        _, _, conn = _ctx()
        now = _utc_now()
        rid = f"REC-WS-{uuid4().hex[:6].upper()}"
        label = datetime.now().strftime("%d %b %Y, %I:%M %p")
        gate_entries = _extract_gate_entries(payload.gates or {})
        gate_statuses = [status for _, status, _ in gate_entries]
        if any(s == "FAIL" for s in gate_statuses):
            derived_tier = "ELIMINATED"
        elif any(s != "PASS" for s in gate_statuses):
            derived_tier = "CONDITIONAL"
        elif gate_statuses:
            # Direct/manual callers cannot self-certify CLEARED gates without
            # orchestrator gate evaluation and stored evidence provenance.
            derived_tier = "UNVERIFIED"
        else:
            derived_tier = None
        conn.execute(
            """
            INSERT INTO workspace_recommendations (
              id, title, rec_type, agent, confidence, risk, status, explanation, impact,
              assumptions_json, supporting_data_json, evidence_ids_json, gates_json,
              option_tier, recovery_json, created_label, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rid, payload.title, payload.type, payload.agent, payload.confidence, payload.risk,
                payload.explanation, payload.impact, json.dumps(payload.assumptions),
                json.dumps(payload.supportingData), json.dumps(payload.evidenceIds),
                json.dumps(payload.gates), derived_tier,
                json.dumps(payload.recovery) if payload.recovery else None,
                label, now,
            ),
        )
        _log_activity(conn, "shield", "amber", "Approval requested", payload.title)
        conn.commit()
        return {"recommendation": _row_to_recommendation(conn.execute("SELECT * FROM workspace_recommendations WHERE id = ?", (rid,)).fetchone())}

    @router.post("/recommendations/{rec_id}/decision", dependencies=[Depends(security.rate_limit("mutation"))])
    async def decide_recommendation(rec_id: str, payload: RecommendationDecisionPayload):
        _, raw_store, conn = _ctx()
        row = conn.execute("SELECT * FROM workspace_recommendations WHERE id = ?", (rec_id,)).fetchone()
        if not row:
            raise HTTPException(404, f"Recommendation '{rec_id}' not found")
        decision = payload.decision.lower()
        if decision not in {"approved", "rejected", "review"}:
            raise HTTPException(422, "decision must be 'approved', 'rejected', or 'review'")
        if decision == "review" and not payload.note.strip():
            raise HTTPException(422, "Review note is required when requesting further review")

        gates = json.loads(row["gates_json"] or "{}")
        tier = row["option_tier"]
        if decision == "approved":
            gate_entries = _extract_gate_entries(gates)
            if not gate_entries:
                raise HTTPException(
                    409,
                    "Safety gate block: recommendation has no recorded gate evidence; approval requires verified gate results",
                )
            non_passing_gates = [key for key, status, _ in gate_entries if status != "PASS"]
            if non_passing_gates:
                raise HTTPException(
                    409,
                    f"Safety gate block: cannot approve recommendation with tier={tier or 'UNVERIFIED'} and non-PASS gates {non_passing_gates}",
                )
            if tier != "CLEARED":
                raise HTTPException(
                    409,
                    f"Safety gate block: cannot approve recommendation with tier={tier or 'UNVERIFIED'}; option tier must be CLEARED",
                )
            if not row["raw_recommendation_json"]:
                raise HTTPException(
                    409,
                    "Safety gate block: recommendation has no orchestrator evaluation provenance; approval requires an orchestrator-verified recommendation",
                )
            unproven_gates = _unproven_pass_gates(gate_entries, raw_store)
            if unproven_gates:
                raise HTTPException(
                    409,
                    f"Safety gate block: PASS gates lack valid stored evidence provenance: {unproven_gates}",
                )

        now = _utc_now()
        conn.execute(
            "UPDATE workspace_recommendations SET status = ?, decision_note = ?, decided_by = ?, decided_at = ? WHERE id = ?",
            (decision, payload.note.strip(), "Aarav Mehta", now, rec_id),
        )
        _log_activity(
            conn,
            "check" if decision == "approved" else ("eye" if decision == "review" else "x"),
            "green" if decision == "approved" else ("amber" if decision == "review" else "red"),
            f"Recommendation {decision}",
            row["title"],
        )
        conn.commit()
        return {"recommendation": _row_to_recommendation(conn.execute("SELECT * FROM workspace_recommendations WHERE id = ?", (rec_id,)).fetchone())}

    @router.get("/agents/summary", dependencies=[Depends(security.rate_limit("read"))])
    async def agent_summary():
        _, _, conn = _ctx()
        runs = [dict(r) for r in conn.execute("SELECT run_id, agent_id, status, started_at, finished_at FROM agent_runs ORDER BY rowid DESC LIMIT 30").fetchall()]
        return {"agents": _agent_catalog_with_runs(conn), "agentRuns": runs}

    @router.post("/workflows/run", dependencies=[Depends(security.rate_limit("orchestration"))])
    async def run_orchestrator_workflow(payload: WorkflowRunPayload):
        orch, raw_store, conn = _ctx()
        today = date.today()
        as_of = payload.asOfDate or today.isoformat()
        dec_by = payload.decisionByDate or (today + timedelta(days=14)).isoformat()
        on_site = payload.requiredOnSiteDate or (today + timedelta(days=180)).isoformat()

        # Run genuine 8-agent orchestrator on the configured SQLite store
        # If testing non-CLEARED scenarios (B..G), run in an isolated copy DB seeded cleanly so portfolio DB is untouched
        if payload.scenario and payload.scenario.upper() in {"B", "C", "D", "E", "F_UNRESOLVED", "F_RECONCILED", "G"}:
            import tempfile
            from pathlib import Path
            from buildcycle.orchestrator.dispatcher_invoker import create_dispatcher_invoker
            from buildcycle.orchestrator.orchestrator import Orchestrator

            sc = payload.scenario.upper()
            kwargs = {
                "B": {"include_physical_verif": False},
                "C": {"voltage_mismatch": True},
                "D": {"condition_requires_inspection": True},
                "E": {"missing_authorization": True},
                "F_UNRESOLVED": {"conflicting_spec": True, "reconcile_conflict_with_t1": False},
                "F_RECONCILED": {"conflicting_spec": True, "reconcile_conflict_with_t1": True},
                "G": {"budget_limit_usd": 10000.0},
            }[sc]
            with tempfile.TemporaryDirectory() as td:
                sc_db = Path(td) / f"sc_{sc}.db"
                _seed_transformer_db(sc_db, **kwargs)
                sc_inv = create_dispatcher_invoker(str(sc_db))
                try:
                    sc_orch = Orchestrator(sc_inv)
                    run_key = f"ws-sc-{sc.lower()}-{uuid4().hex[:6]}"
                    after_rowid = int(
                        sc_inv.raw_store.conn.execute("SELECT COALESCE(MAX(rowid), 0) FROM agent_runs").fetchone()[0]
                    )
                    rec_model = sc_orch.run({
                        "request_text": payload.requestText or f"Scenario {sc} transformer reuse evaluation (SYNTHETIC).",
                        "receiving_project_id": "PRJ-TX-RECV",
                        "requirement_id": "REQ-TX-RECV-01",
                        "equipment_class": "TRANSFORMER",
                        "evidence_scope": ["DOC-TX-REQ", "DOC-TX-AR", "DOC-TX-PO", "DOC-TX-VERIF", "DOC-TX-REL", "DOC-TX-FAT", "DOC-TX-SLD", "DOC-TX-ENGSIGN", "DOC-TX-INSP", "DOC-TX-MAINT", "DOC-TX-TEST", "DOC-TX-STOR", "DOC-TX-OWN", "DOC-TX-CONTRACT", "DOC-TX-CONSENT", "DOC-TX-FREIGHT", "DOC-TX-SVC", "DOC-TX-Q1"],
                        "policy_overrides": {"human_approval_impact_threshold": {"cost": 250000, "currency": "USD", "schedule_weeks": 4}},
                        "idempotency_key": run_key,
                        "required_on_site_date": on_site,
                        "decision_by_date": dec_by,
                        "as_of_date": as_of,
                        "priority": payload.priority,
                    })
                    runs = _runs_for_workflow(sc_inv.raw_store.conn, run_key, after_rowid=after_rowid)
                    agent_run_details = _agent_run_details(sc_inv.raw_store.conn, run_key, after_rowid=after_rowid)
                    resolved_ev = [sc_inv.raw_store.get_evidence(eid) for eid in rec_model.evidence_ids if sc_inv.raw_store.evidence_exists(eid)]
                finally:
                    sc_inv.close()
        else:
            run_key = f"ws-run-{uuid4().hex[:8]}"
            after_rowid = int(conn.execute("SELECT COALESCE(MAX(rowid), 0) FROM agent_runs").fetchone()[0])
            rec_model = orch.run({
                "request_text": payload.requestText or "PRJ-TX-RECV needs a 2500 kVA 11/0.415 kV 50 Hz Dyn11 transformer (SYNTHETIC). Evaluate surplus transformer EQ-TX-2500-01 at PRJ-TX-SRC vs new procurement.",
                "receiving_project_id": payload.receivingProjectId,
                "requirement_id": payload.requirementId,
                "equipment_class": payload.equipmentClass,
                "evidence_scope": ["DOC-TX-REQ", "DOC-TX-AR", "DOC-TX-PO", "DOC-TX-VERIF", "DOC-TX-REL", "DOC-TX-FAT", "DOC-TX-ENGSIGN", "DOC-TX-INSP", "DOC-TX-MAINT", "DOC-TX-TEST", "DOC-TX-STOR", "DOC-TX-OWN", "DOC-TX-CONTRACT", "DOC-TX-CONSENT", "DOC-TX-FREIGHT", "DOC-TX-SVC", "DOC-TX-Q1"],
                "policy_overrides": {"human_approval_impact_threshold": {"cost": 250000, "currency": "USD", "schedule_weeks": 4}},
                "idempotency_key": run_key,
                "required_on_site_date": on_site,
                "decision_by_date": dec_by,
                "as_of_date": as_of,
                "priority": payload.priority,
            })
            runs = _runs_for_workflow(conn, run_key, after_rowid=after_rowid)
            agent_run_details = _agent_run_details(conn, run_key, after_rowid=after_rowid)
            resolved_ev = [raw_store.get_evidence(eid) for eid in rec_model.evidence_ids if raw_store.evidence_exists(eid)]

        rec_dict = rec_model.model_dump(mode="json")
        primary_opt = rec_dict["option_assessments"][0] if rec_dict.get("option_assessments") else None
        primary_tier = primary_opt.get("tier") if primary_opt else "CONDITIONAL"
        gates_summary = {
            gid: {
                "status": d.get("status"),
                "band": (d.get("confidence") or {}).get("band"),
                "score": (d.get("confidence") or {}).get("score"),
                "evidence_ids": d.get("evidence_ids") or [],
                "key_findings": d.get("key_findings") or [],
                "missing_items": d.get("missing_items") or [],
            }
            for gid, d in (primary_opt.get("dimensions") or {}).items()
        } if primary_opt else {}

        conf_pct = round(float((rec_dict.get("decision_confidence") or {}).get("score") or 0) * 100)
        now = _utc_now()
        rid = rec_dict["recommendation_id"]
        risk = "Low" if primary_tier == "CLEARED" else ("High" if primary_tier == "ELIMINATED" else "Medium")
        supporting = [f"{gid}: {g['status']}" for gid, g in gates_summary.items()] + [
            f"Decision: {rec_dict['decision']}",
            f"Option tier: {primary_tier}",
        ]
        if rec_dict.get("unresolved_contradictions"):
            supporting.append(f"Contradictions: {len(rec_dict['unresolved_contradictions'])}")

        conn.execute(
            """
            INSERT OR REPLACE INTO workspace_recommendations (
              id, title, rec_type, agent, confidence, risk, status, explanation, impact,
              assumptions_json, supporting_data_json, evidence_ids_json, gates_json,
              option_tier, decision_code, raw_recommendation_json, created_label, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rid,
                f"{rec_dict['decision']} — {primary_opt['option_id'] if primary_opt else payload.requirementId}",
                "Recovery" if "REUSE" in rec_dict["decision"] else "Review",
                "Multi-Agent Orchestrator (8 Agents)",
                conf_pct,
                risk,
                rec_dict["rationale"],
                (rec_dict.get("cost_implications") or {}).get("summary") or "Evaluated against safety gates",
                json.dumps([a.get("statement", str(a)) for a in rec_dict.get("assumptions") or []] or [rec_dict.get("synthetic_data_notice") or "No action authorised until human approval recorded"]),
                json.dumps(supporting),
                json.dumps(rec_dict.get("evidence_ids") or []),
                json.dumps(gates_summary),
                primary_tier,
                rec_dict["decision"],
                json.dumps(rec_dict),
                datetime.now().strftime("%d %b %Y, %I:%M %p"),
                now,
            ),
        )
        _log_activity(conn, "sparkles", "violet", f"AI workflow completed: {rec_dict['decision']}", f"{len(runs)} specialist agent runs recorded; tier={primary_tier}")
        conn.commit()
        ws_rec = _row_to_recommendation(conn.execute("SELECT * FROM workspace_recommendations WHERE id = ?", (rid,)).fetchone())
        return {
            "recommendation": rec_dict,
            "workspaceRecommendation": ws_rec,
            "agentRuns": runs,
            "agentRunDetails": agent_run_details,
            "agents": _agent_catalog_with_runs(conn),
            "resolvedEvidence": [e for e in resolved_ev if e],
        }

    @router.post("/historical/analyse", dependencies=[Depends(security.rate_limit("read"))])
    async def historical_analyse(payload: HistoricalAnalysePayload):
        """Compute consumption baselines from actual completed project records.

        Honours ``constructionType`` (filters comparable completed projects) and
        ``sample`` (restricts to completed projects matching the selected type
        when enabled). Confidence and per-project accuracy are derived from the
        observed consumption records rather than hardcoded constants.
        """
        _, _, conn = _ctx()
        area = float(payload.area)
        if area <= 0:
            raise HTTPException(422, detail={"code": "INVALID_AREA", "message": "area must be greater than zero"})
        requested_type = (payload.constructionType or "").strip().lower()
        all_completed = [
            _row_to_project(conn, r)
            for r in conn.execute("SELECT * FROM workspace_projects WHERE status = 'completed'").fetchall()
        ]
        type_matched = [
            p for p in all_completed
            if not requested_type or p["constructionType"].lower() == requested_type
        ]
        # sample=True limits the comparison set to type-matched projects;
        # sample=False uses every completed project but weights type matches first.
        completed = type_matched if bool(payload.sample) and requested_type else (type_matched or all_completed)
        mat_rows = conn.execute("SELECT * FROM workspace_materials").fetchall()

        def _project_accuracy(p: dict[str, Any]) -> int:
            ratios = [
                abs(float(m.get("consumed", 0)) - float(m.get("required", 0))) / max(1.0, float(m.get("required", 0)))
                for m in p.get("materials", [])
                if float(m.get("required", 0)) > 0
            ]
            if not ratios:
                return 0
            return max(0, min(100, round((1 - sum(ratios) / len(ratios)) * 100)))

        comparable = []
        for p in completed:
            acc = _project_accuracy(p)
            comparable.append({
                "name": p["name"],
                "area": p["area"],
                "type": p["constructionType"],
                "accuracy": acc,
                "materialLines": len(p.get("materials", [])),
                "typeMatched": not requested_type or p["constructionType"].lower() == requested_type,
            })
        weight_total = sum(max(1, c["accuracy"]) for c in comparable) or 1
        for c in comparable:
            c["weight"] = round(100 * max(1, c["accuracy"]) / weight_total, 1)

        materials_out = []
        for mat_name, (default_rate, rate_unit, _, _) in _MATERIAL_HIST_RATES.items():
            comp_rates = [
                round(float(m["consumed"]) / float(p["area"]), 4)
                for p in completed
                for m in p.get("materials", [])
                if m["name"].lower() == mat_name.lower() and float(p["area"]) > 0 and float(m.get("consumed", 0)) > 0
            ]
            observed = bool(comp_rates)
            rate = round(sum(comp_rates) / len(comp_rates), 4) if observed else default_rate
            est = round(rate * area, 1)
            market_rate = _DEFAULT_MATERIAL_RATES.get(mat_name, 0.0)
            unit = next((m["unit"] for m in mat_rows if m["name"].lower() == mat_name.lower()), "units")
            materials_out.append({
                "name": mat_name,
                "unit": unit,
                "rate": rate,
                "rateUnit": rate_unit,
                "baseline": round(est),
                "adjusted": round(est * 1.03),
                "marketRate": market_rate,
                "cost": round(est * market_rate),
                "rangeLow": round(est * 0.94),
                "rangeHigh": round(est * 1.08),
                "evidenceBacked": observed,
            })
        observed_lines = sum(1 for m in materials_out if m["evidenceBacked"])
        confidence = min(95, 50 + len(comparable) * 8 + observed_lines * 3) if comparable and observed_lines else 45
        return {
            "generatedAt": _utc_now(),
            "area": area,
            "constructionType": payload.constructionType,
            "sample": bool(payload.sample),
            "comparableProjects": comparable,
            "materials": materials_out,
            "confidence": confidence,
            "dataOrigin": "LIVE_WORKSPACE_RECORDS",
        }

    @router.get("/waste/analyse", dependencies=[Depends(security.rate_limit("read"))])
    async def waste_analyse():
        _, _, conn = _ctx()
        rows = conn.execute("SELECT * FROM workspace_materials").fetchall()
        records = []
        for r in rows:
            planned = float(r["required_qty"] or 0)
            actual = float(r["consumed_qty"] or 0)
            if planned <= 0 and actual <= 0:
                continue
            variance = round(((actual - planned) / planned) * 100, 1) if planned > 0 else 0.0
            unexplained = round(max(0.0, actual - planned * 0.95) * 0.25, 1)
            cost_impact = round(unexplained * float(r["rate"] or 0), 2)
            records.append({
                "id": r["id"],
                "project": r["project_id"] or "Portfolio",
                "material": r["name"],
                "unit": r["unit"],
                "planned": planned,
                "actual": actual,
                "leftover": r["leftover_qty"],
                "variance": variance,
                "unexplained": unexplained,
                "costImpact": cost_impact,
                "severity": "High" if abs(variance) >= 10 else ("Medium" if abs(variance) >= 5 else "Low"),
            })
        return {"records": records, "totalCostImpact": round(sum(r["costImpact"] for r in records), 2)}


    @router.post("/waste/intelligence", dependencies=[Depends(security.rate_limit("orchestration"))])
    async def waste_intelligence(payload: WasteIntelligencePayload):
        orch, _, conn = _ctx()
        req = _build_agent_request("waste_intelligence", payload.projectIds, conn=conn)
        result = orch.invoke("waste_intelligence", req)
        if isinstance(result, dict) and result.get("error_code"):
            raise HTTPException(500, result.get("message", "Waste intelligence failed"))
        return result


    @router.post("/risk/assess", dependencies=[Depends(security.rate_limit("orchestration"))])
    async def risk_assess(payload: RiskAssessPayload):
        if not payload.projectIds and not payload.equipmentIds:
            raise HTTPException(422, "At least one project_id or equipment_id is required")
        orch, _, conn = _ctx()
        req = _build_agent_request("project_risk", payload.projectIds, payload.equipmentIds, conn=conn)
        result = orch.invoke("project_risk", req)
        if isinstance(result, dict) and result.get("error_code"):
            raise HTTPException(500, result.get("message", "Project risk assessment failed"))
        return result


    @router.post("/construction/memory", dependencies=[Depends(security.rate_limit("orchestration"))])
    async def construction_memory(payload: ConstructionMemoryPayload):
        orch, _, conn = _ctx()
        req = _build_agent_request("construction_memory", payload.projectIds, conn=conn)
        result = orch.invoke("construction_memory", req)
        if isinstance(result, dict) and result.get("error_code"):
            raise HTTPException(500, result.get("message", "Construction memory failed"))
        return result


    @router.get("/documents/{document_id}", dependencies=[Depends(security.rate_limit("read"))])
    async def get_document_meta(document_id: str):
        _, raw_store, _ = _ctx()
        doc = raw_store.get_document(document_id)
        if not doc:
            raise HTTPException(404, f"Document '{document_id}' not found")
        return {"document": doc}

    @router.get("/reports", dependencies=[Depends(security.rate_limit("read"))])
    async def get_reports():
        """Derive report analytics strictly from live workspace records."""
        _, _, conn = _ctx()
        mat_rows = [dict(r) for r in conn.execute("SELECT * FROM workspace_materials").fetchall()]
        proj_rows = [_row_to_project(conn, r) for r in conn.execute("SELECT * FROM workspace_projects").fetchall()]
        transfers = [dict(r) for r in conn.execute("SELECT * FROM workspace_recovery_transfers").fetchall()]
        rec_rows = [_row_to_recommendation(r) for r in conn.execute("SELECT * FROM workspace_recommendations").fetchall()]

        month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

        def _month_key(value: str | None) -> str:
            text = str(value or "")
            if len(text) >= 7 and text[4] == "-":
                return text[:7]
            try:
                dt = datetime.strptime(text[:11], "%d %b %Y")
                return dt.strftime("%Y-%m")
            except (ValueError, TypeError):
                return ""

        buckets: dict[str, dict[str, float]] = {}

        def _bucket(key: str) -> dict[str, float]:
            return buckets.setdefault(key, {"savings": 0.0, "avoided": 0.0, "transfers": 0.0, "waste": 0.0})

        for t in transfers:
            period = _month_key(t.get("decided_at") or t.get("created_at"))
            if not period:
                continue
            b = _bucket(period)
            b["transfers"] += 1
            b["avoided"] += round(float(t.get("quantity") or 0) * float(t.get("rate") or 0), 2)
        for rec in rec_rows:
            if rec.get("status") != "approved":
                continue
            period = _month_key(rec.get("decidedAt") or rec.get("createdAt"))
            if not period:
                continue
            _bucket(period)["savings"] += round(float(rec.get("savings") or 0), 2)

        consumption: dict[str, float] = {}
        for r in mat_rows:
            name = r["name"]
            consumption[name] = consumption.get(name, 0.0) + float(r.get("consumed_qty") or 0)
            period = _month_key(r.get("last_updated"))
            if period:
                planned = float(r.get("required_qty") or 0)
                actual = float(r.get("consumed_qty") or 0)
                _bucket(period)["waste"] += round(max(0.0, actual - planned), 2)
        total_consumption = sum(consumption.values()) or 1.0
        palette = ["#2563EB", "#0EA5E9", "#F59E0B", "#16A34A", "#8B5CF6", "#EC4899"]
        sorted_months = sorted(buckets)[-6:]
        savings_by_month = [
            {
                "month": month_names[int(m[5:7]) - 1] if len(m) >= 7 else m,
                "period": m,
                "savings": round(buckets[m]["savings"], 2),
                "avoided": round(buckets[m]["avoided"], 2),
            }
            for m in sorted_months
        ]
        recovery_summary = [
            {"month": month_names[int(m[5:7]) - 1] if len(m) >= 7 else m, "transfers": int(buckets[m]["transfers"]), "value": round(buckets[m]["avoided"], 2)}
            for m in sorted_months
        ]
        waste_trend = [
            {"month": month_names[int(m[5:7]) - 1] if len(m) >= 7 else m, "waste": round(buckets[m]["waste"], 2), "target": 0}
            for m in sorted_months
        ]
        purchase_history = [
            {
                "id": r["id"],
                "date": r.get("last_updated"),
                "supplier": r.get("supplier") or "Unspecified",
                "material": r["name"],
                "quantity": f"{r.get('purchased_qty') or 0:g} {r.get('unit') or ''}".strip(),
                "amount": round(float(r.get("purchased_qty") or 0) * float(r.get("rate") or 0), 2),
                "status": "Recorded",
            }
            for r in mat_rows
            if float(r.get("purchased_qty") or 0) > 0
        ][:50]
        project_performance = []
        for p in proj_rows:
            ratios = [
                abs(float(m.get("consumed", 0)) - float(m.get("required", 0))) / max(1.0, float(m.get("required", 0)))
                for m in p.get("materials", [])
                if float(m.get("required", 0)) > 0
            ]
            accuracy = round((1 - sum(ratios) / len(ratios)) * 100) if ratios else 0
            project_performance.append({"name": p["name"], "planned": 100, "actual": max(0, min(100, accuracy))})
        status_counts: dict[str, int] = {}
        for rec in rec_rows:
            key = str(rec.get("status") or "unknown").title()
            status_counts[key] = status_counts.get(key, 0) + 1
        return {
            "generatedAt": _utc_now(),
            "dataOrigin": "LIVE_WORKSPACE_RECORDS",
            "synthetic": False,
            "savingsByMonth": savings_by_month,
            "purchaseHistory": purchase_history,
            "consumptionByMaterial": [
                {"name": k, "value": round(v / total_consumption * 100, 1), "quantity": round(v, 2), "color": palette[i % len(palette)]}
                for i, (k, v) in enumerate(sorted(consumption.items(), key=lambda kv: -kv[1]))
            ],
            "recoverySummary": recovery_summary,
            "projectPerformance": project_performance,
            "wasteTrend": waste_trend,
            "purchaseStatus": [{"name": k, "value": v, "color": "#94A3B8"} for k, v in sorted(status_counts.items())],
            "totals": {
                "projects": len(proj_rows),
                "materialLines": len(mat_rows),
                "transfers": len(transfers),
                "recommendations": len(rec_rows),
                "approvedRecommendations": sum(1 for r in rec_rows if r.get("status") == "approved"),
            },
        }

    @router.get("/settings", dependencies=[Depends(security.rate_limit("read"))])
    async def get_workspace_settings():
        _, _, conn = _ctx()
        conn.execute(
            "CREATE TABLE IF NOT EXISTS workspace_settings (key TEXT PRIMARY KEY, value_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        row = conn.execute("SELECT value_json FROM workspace_settings WHERE key = 'workspace'").fetchone()
        stored = json.loads(row[0]) if row else {}
        return {
            "settings": stored,
            "persisted": row is not None,
            "authenticationEnforced": security.auth_enforced(),
            "demoResetAllowed": security.demo_reset_allowed(),
        }

    @router.put("/settings", dependencies=[Depends(security.rate_limit("mutation"))])
    async def save_workspace_settings(payload: dict[str, Any], request: Request):
        _, _, conn = _ctx()
        conn.execute(
            "CREATE TABLE IF NOT EXISTS workspace_settings (key TEXT PRIMARY KEY, value_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        existing_row = conn.execute("SELECT value_json FROM workspace_settings WHERE key = 'workspace'").fetchone()
        merged = (json.loads(existing_row[0]) if existing_row else {})
        safe_payload = {
            k: v for k, v in payload.items()
            if isinstance(k, str) and not any(tok in k.lower() for tok in ("secret", "password", "token", "key"))
        }
        merged.update(safe_payload)
        conn.execute(
            "INSERT OR REPLACE INTO workspace_settings (key, value_json, updated_at) VALUES ('workspace', ?, ?)",
            (json.dumps(merged), _utc_now()),
        )
        _audit(conn, request, "SETTINGS_UPDATE", detail="workspace settings updated")
        conn.commit()
        return {"settings": merged, "persisted": True}

    return router


def re_slug(text: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "-" for ch in text).strip("-")[:24] or "item"


def classify_tier_preview(doc_type: str, **kwargs: Any) -> str:
    tier, _ = classify_document_tier(doc_type, **kwargs)
    return tier
