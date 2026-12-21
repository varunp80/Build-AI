"""End-to-end integration tests for BuildCycle using the real FastAPI app,
actual Orchestrator, DispatcherToolInvoker, MCP Dispatcher, all five specialist
agents, BuildCycleStoreAdapter, and Dev 1 SQLite persistence.

All persisted fixtures and records are explicitly labelled SYNTHETIC.
"""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.app.ingestion.fixtures import _all_passage_locations
from backend.app.store.services.store_service import BuildCycleStore
from buildcycle.api.main import app


TS = "2026-12-01T09:00:00Z"


def _seed_transformer_db(
    db_path: Path,
    *,
    include_physical_verif: bool = True,
    voltage_mismatch: bool = False,
    condition_requires_inspection: bool = False,
    missing_authorization: bool = False,
    conflicting_spec: bool = False,
    reconcile_conflict_with_t1: bool = False,
    include_quote_spec: bool = True,
    quote_spec_conflict: bool = False,
    budget_limit_usd: float = 250000.0,
    required_on_site_date: str = "2027-06-30",
    decision_by_date: str = "2026-12-20",
) -> dict[str, str]:
    """Seed a genuine Dev 1 SQLite database with SYNTHETIC transformer scenario records.

    Returns a dictionary of key registered Evidence IDs for assertion.
    """
    store = BuildCycleStore(db_path)
    try:
        def ingest(doc_id: str, doc_type: str, fmt: str, content: str, **kwargs) -> list[str]:
            store.ingest_document(
                document_id=doc_id,
                doc_type=doc_type,
                file_format=fmt,
                content=content,
                data_origin="SYNTHETIC",
                **kwargs,
            )
            row = store.conn.execute(
                "SELECT location_json FROM passages WHERE document_id = ? ORDER BY passage_id ASC",
                (doc_id,),
            ).fetchall()
            eids = []
            for r in row:
                ev = store.register_evidence(document_id=doc_id, location=json.loads(r["location_json"]))
                eids.append(ev["evidence_id"])
            return eids

        ev_req = ingest(
            "DOC-TX-REQ",
            "DESIGN_SPECIFICATION",
            "md",
            "# Requirement REQ-TX-RECV-01 (SYNTHETIC)\n\n"
            "## Technical Basis\n"
            "2500 kVA 11 kV / 415 V 50 Hz Dyn11 Oil-Immersed Transformer for PRJ-TX-RECV.\n",
            issuer="Synthetic Design Lead",
            issued_at="2026-11-15",
            signed=True,
        )
        ev_ar = ingest(
            "DOC-TX-AR",
            "ASSET_REGISTER_EXPORT",
            "csv",
            "equipment_id,manufacturer,model,serial_number,tag_number,status,location\n"
            "EQ-TX-2500-01,TrafoSyn,TX-2500-11,SN-TX-2500-001,TX-B01,SURPLUS,Donor Yard 1\n",
            issuer="Synthetic Asset Control",
            issued_at="2026-11-10",
        )
        ev_po = ingest(
            "DOC-TX-PO",
            "PURCHASE_ORDER",
            "json",
            json.dumps({
                "po_number": "PO-TX-001",
                "manufacturer": "TrafoSyn",
                "model": "TX-2500-11",
                "serial_number": "SN-TX-2500-001",
                "data_origin": "SYNTHETIC",
            }),
            issuer="Synthetic Procurement",
            issued_at="2025-05-01",
            signed=True,
        )
        ev_verif: list[str] = []
        if include_physical_verif:
            ev_verif = ingest(
                "DOC-TX-VERIF",
                "PHYSICAL_VERIFICATION_RECORD",
                "json",
                json.dumps({
                    "equipment_id": "EQ-TX-2500-01",
                    "serial_observed": "SN-TX-2500-001",
                    "location_observed": "Donor Yard 1",
                    "rated_power_kva": 2500,
                    "primary_voltage_kv": 33 if voltage_mismatch else 11,
                    "frequency_hz": 50,
                    "data_origin": "SYNTHETIC",
                }),
                issuer="Synthetic Site Operations",
                issued_at="2026-11-28",
                signed=True,
                observed_in_person=True,
                verifier={"name": "Priya Nair (SYNTHETIC)", "role": "SITE_ENGINEER"},
                location="Donor Yard 1",
                observed_serial="SN-TX-2500-001",
            )
        ev_rel = ingest(
            "DOC-TX-REL",
            "CUSTODIAN_LETTER",
            "md",
            "# Custodian Release (SYNTHETIC)\n\n## Release\n"
            "Custodian confirms EQ-TX-2500-01 (SN-TX-2500-001) is surplus and released to PRJ-TX-RECV.\n",
            issuer="Synthetic Donor Custodian",
            issued_at="2026-11-29",
            signed=True,
        )
        ev_fat = ingest(
            "DOC-TX-FAT",
            "FAT",
            "md",
            "# Factory Acceptance Test (SYNTHETIC)\n\n## Ratings\n"
            f"SN-TX-2500-001: rated_power_kva 2500 kVA, primary_voltage_kv {'33' if voltage_mismatch else '11'} kV, "
            "secondary_voltage_v 415 V, frequency_hz 50 Hz, vector_group Dyn11.\n",
            issuer="TrafoSyn QA (SYNTHETIC)",
            issued_at="2025-11-15",
            signed=True,
        )
        ev_sld = ingest(
            "DOC-TX-SLD",
            "AS_BUILT_SLD",
            "json",
            json.dumps({
                "equipment_id": "EQ-TX-2500-01",
                "rated_power_kva": 1600,
                "vector_group": "Dyn11",
                "data_origin": "SYNTHETIC",
            }),
            issuer="Synthetic Engineering Archive",
            issued_at="2026-03-10",
            signed=True,
        )
        ev_engsign = ingest(
            "DOC-TX-ENGSIGN",
            "DESIGN_SPECIFICATION",
            "md",
            "# Engineering Sign-off (SYNTHETIC)\n\n## Acceptance\n"
            "Synthetic Lead Electrical Engineer accepts EQ-TX-2500-01 against REQ-TX-RECV-01.\n",
            issuer="Synthetic Electrical Engineer",
            issued_at="2026-12-01",
            signed=True,
        )
        ev_insp = ingest(
            "DOC-TX-INSP",
            "INSPECTION_REPORT",
            "json",
            json.dumps({
                "equipment_id": "EQ-TX-2500-01",
                "serial_observed": "SN-TX-2500-001",
                "result": "PASS",
                "summary": "Pre-reuse visual and bushing inspection passed (SYNTHETIC)",
                "data_origin": "SYNTHETIC",
            }),
            issuer="Synthetic Inspection Services",
            issued_at="2026-11-29",
            signed=True,
            observed_in_person=True,
            verifier={"name": "Arjun Mehta (SYNTHETIC)", "role": "ELECTRICAL_ENGINEER"},
        )
        ev_maint = ingest(
            "DOC-TX-MAINT",
            "MAINTENANCE_RECORD",
            "md",
            "# Maintenance Record (SYNTHETIC)\n\n## Service\nSN-TX-2500-001 oil and breather service completed.\n",
            issuer="Synthetic Maintenance Team",
            issued_at="2026-11-15",
            signed=True,
        )
        ev_test = ingest(
            "DOC-TX-TEST",
            "ROUTINE_TEST",
            "md",
            "# Routine Test Record (SYNTHETIC)\n\n## Insulation\nSN-TX-2500-001 DGA and IR test passed.\n",
            issuer="Synthetic Testing Lab",
            issued_at="2026-11-20",
            signed=True,
        )
        ev_stor = ingest(
            "DOC-TX-STOR",
            "STORAGE_LOG",
            "csv",
            "serial_number,location,condition\nSN-TX-2500-001,Donor Yard 1 Bay 2,Dry nitrogen blanketed\n",
            issuer="Synthetic Storekeeper",
            issued_at="2026-11-25",
            signed=True,
        )
        ev_own = ingest(
            "DOC-TX-OWN",
            "OWNERSHIP_RECORD",
            "json",
            json.dumps({
                "equipment_id": "EQ-TX-2500-01",
                "ownership_class": "OWNER_FURNISHED",
                "title_holder": "Synthetic Owner Corp",
                "data_origin": "SYNTHETIC",
            }),
            issuer="Synthetic Owner Corp",
            issued_at="2026-11-26",
            signed=True,
        )
        ev_contract = ingest(
            "DOC-TX-CONTRACT",
            "CONTRACT",
            "md",
            "# Master Equipment Contract (SYNTHETIC)\n\n## Clause 12.1\n"
            "Owner-furnished equipment may transfer between owner projects with prior written owner consent.\n",
            issuer="Synthetic Owner Corp",
            issued_at="2025-02-01",
            signed=True,
        )
        ev_consent = ingest(
            "DOC-TX-CONSENT",
            "AUTHORIZATION_OR_CONSENT",
            "md",
            "# Owner Transfer Consent (SYNTHETIC)\n\n## Authorization\n"
            "Synthetic Owner Corp grants written consent to transfer EQ-TX-2500-01 from PRJ-TX-SRC to PRJ-TX-RECV.\n",
            issuer="Synthetic Owner Corp",
            issued_at="2026-12-02T10:00:00Z",
            signed=True,
        )
        ev_freight = ingest(
            "DOC-TX-FREIGHT",
            "CARRIER_QUOTATION",
            "json",
            json.dumps({
                "carrier": "HeavyMove-SYN",
                "cost_usd": 18500,
                "duration_weeks": 3,
                "data_origin": "SYNTHETIC",
            }),
            issuer="HeavyMove-SYN",
            issued_at="2026-12-01",
            signed=True,
        )
        ev_svc = ingest(
            "DOC-TX-SVC",
            "SERVICE_ESTIMATE",
            "json",
            json.dumps({
                "supplier_id": "SUP-TXSVC-SYN",
                "equipment_id": "EQ-TX-2500-01",
                "cost_usd": 9500,
                "duration_weeks": 2,
                "data_origin": "SYNTHETIC",
            }),
            issuer="TrafoSyn Field Services",
            issued_at="2026-12-01",
            signed=True,
        )
        ev_q1 = ingest(
            "DOC-TX-Q1",
            "QUOTATION",
            "json",
            json.dumps({
                "supplier_id": "SUP-TXNEW-SYN",
                "price_usd": 420000,
                "delivery_weeks": 36,
                "rated_power_kva": 2500,
                "primary_voltage_kv": 11,
                "secondary_voltage_v": 415,
                "frequency_hz": 50,
                "vector_group": "Dyn11",
                "data_origin": "SYNTHETIC",
            }),
            issuer="SUP-TXNEW-SYN",
            issued_at="2026-11-30",
            signed=True,
        )

        # Projects
        for pid, pname, phase in [
            ("PRJ-TX-RECV", "Receiving Substation Project (SYNTHETIC)", "CONSTRUCTION"),
            ("PRJ-TX-SRC", "Donor Campus Project (SYNTHETIC)", "OPERATIONAL"),
        ]:
            store.save_entity("Project", {
                "project_id": pid,
                "name": pname,
                "project_type": "DATA_CENTRE",
                "location": {"country": "IN", "region": "Synthetic Region", "address": pname, "coordinates": None},
                "owner_entity": {
                    "value": "Synthetic Owner Corp",
                    "epistemic_status": "EXTRACTED",
                    "verification_status": "UNVERIFIED",
                    "evidence_ids": [ev_req[0]],
                },
                "phase": phase,
                "source_document_ids": ["DOC-TX-REQ"],
                "record_version": 1,
                "data_origin": "SYNTHETIC",
                "created_at": TS,
                "updated_at": TS,
            })

        # Supplier
        store.save_entity("Supplier", {
            "supplier_id": "SUP-TXNEW-SYN",
            "name": "TrafoNew Supply Co (SYNTHETIC)",
            "country": "IN",
            "certifications": [],
            "references_provided": [],
            "documented_delivery_history": [],
            "record_version": 1,
            "data_origin": "SYNTHETIC",
            "created_at": TS,
            "updated_at": TS,
        })

        # Equipment
        store.save_entity("Equipment", {
            "equipment_id": "EQ-TX-2500-01",
            "equipment_class": "TRANSFORMER",
            "equipment_subtype": "Oil-Immersed 11/0.415 kV 2500 kVA (SYNTHETIC)",
            "description": "2500 kVA 11/0.415 kV Oil-Immersed Transformer (SYNTHETIC)",
            "manufacturer": {"value": "TrafoSyn", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_ar[0]]},
            "model": {"value": "TX-2500-11", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_ar[0]]},
            "serial_number": {"value": "SN-TX-2500-001", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_ar[0]]},
            "tag_number": {"value": "TX-B01", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_ar[0]]},
            "recorded_location": {"value": "Donor Yard 1", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_ar[0]]},
            "recorded_project_id": "PRJ-TX-SRC",
            "specification_id": "SPEC-TX-001",
            "asset_record_ids": ["AR-TX-001", "AR-TX-002"],
            "identification_status": "IDENTITY_CORROBORATED",
            "existence_status": "VERIFIED" if include_physical_verif else "NOT_VERIFIED",
            "record_status": "ACTIVE",
            "merged_into": None,
            "record_version": 1,
            "data_origin": "SYNTHETIC",
            "created_at": TS,
            "updated_at": TS,
        })

        if include_physical_verif:
            store.record_verification(
                entity_type="Equipment",
                entity_id="EQ-TX-2500-01",
                field="serial_number",
                verified_value="SN-TX-2500-001",
                actor={"kind": "T1_RECORD", "name": "Priya Nair (SYNTHETIC)", "role": "SITE_ENGINEER"},
                basis_evidence_ids=[ev_verif[0]],
                note="Physical nameplate serial verified in Donor Yard 1 (SYNTHETIC)",
                occurred_at="2026-11-28T10:00:00Z",
                caller="fixture_loader",
            )

        # AssetRecords
        for ar_id, rtype, doc_id in [
            ("AR-TX-001", "ASSET_REGISTER", "DOC-TX-AR"),
            ("AR-TX-002", "PURCHASE_ORDER", "DOC-TX-PO"),
        ]:
            store.save_entity("AssetRecord", {
                "asset_record_id": ar_id,
                "record_type": rtype,
                "source_system": "ERP-SYN",
                "source_document_id": doc_id,
                "source_row_ref": "row:1",
                "raw_fields": {
                    "manufacturer": "TrafoSyn",
                    "model": "TX-2500-11",
                    "serial_number": "SN-TX-2500-001",
                    "tag_number": "TX-B01",
                },
                "recorded_status": "SURPLUS",
                "recorded_location": "Donor Yard 1",
                "recorded_custodian": "Synthetic Donor Custodian",
                "recorded_project_id": "PRJ-TX-SRC",
                "last_updated_in_source": "2026-11-20T10:00:00Z",
                "equipment_id": "EQ-TX-2500-01",
                "mapping_basis": ["SERIAL_MATCH"],
                "quality_flags": ["DUPLICATE"],
                "ingested_at": TS,
                "evidence_tier": "T3",
                "record_version": 1,
                "data_origin": "SYNTHETIC",
                "created_at": TS,
                "updated_at": TS,
            })

        # EquipmentSpecification
        primary_v_eid = ev_verif[4] if (include_physical_verif and len(ev_verif) > 4) else ev_fat[0]
        power_eid = ev_verif[3] if (include_physical_verif and len(ev_verif) > 3) else ev_fat[0]
        freq_eid = ev_verif[5] if (include_physical_verif and len(ev_verif) > 5) else ev_fat[0]

        if conflicting_spec:
            # Scenario F: FAT (T2) claims 2500 kVA, AS_BUILT_SLD (T2) claims 1600 kVA
            if reconcile_conflict_with_t1 and include_physical_verif:
                # Reconciled with T1 physical nameplate verification (2500 kVA) -> P5 picks T1 over T2
                power_attr = {
                    "value": 2500,
                    "unit": "kVA",
                    "epistemic_status": "OBSERVED",
                    "verification_status": "UNVERIFIED",
                    "evidence_ids": [ev_verif[3]],
                    "alternates": [
                        {"value": 1600, "unit": "kVA", "epistemic_status": "EXTRACTED", "verification_status": "SUPERSEDED", "evidence_ids": [ev_sld[1]]},
                    ],
                }
            else:
                power_attr = {
                    "value": 2500,
                    "unit": "kVA",
                    "epistemic_status": "EXTRACTED",
                    "verification_status": "CONFLICTING",
                    "evidence_ids": [ev_fat[0]],
                    "alternates": [
                        {"value": 1600, "unit": "kVA", "epistemic_status": "EXTRACTED", "verification_status": "CONFLICTING", "evidence_ids": [ev_sld[1]]},
                    ],
                }
        else:
            power_attr = {
                "value": 2500,
                "unit": "kVA",
                "epistemic_status": "OBSERVED" if include_physical_verif else "EXTRACTED",
                "verification_status": "UNVERIFIED",
                "evidence_ids": [power_eid],
            }

        store.save_entity("EquipmentSpecification", {
            "specification_id": "SPEC-TX-001",
            "subject_type": "EQUIPMENT",
            "subject_id": "EQ-TX-2500-01",
            "specificity": "UNIT_LEVEL",
            "attributes": [
                {"attribute_key": "rated_power_kva", "attr": power_attr},
                {
                    "attribute_key": "primary_voltage_kv",
                    "attr": {
                        "value": 33 if voltage_mismatch else 11,
                        "unit": "kV",
                        "epistemic_status": "OBSERVED" if include_physical_verif else "EXTRACTED",
                        "verification_status": "UNVERIFIED",
                        "evidence_ids": [primary_v_eid],
                    },
                },
                {
                    "attribute_key": "secondary_voltage_v",
                    "attr": {"value": 415, "unit": "V", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_fat[0]]},
                },
                {
                    "attribute_key": "frequency_hz",
                    "attr": {
                        "value": 50,
                        "unit": "Hz",
                        "epistemic_status": "OBSERVED" if include_physical_verif else "EXTRACTED",
                        "verification_status": "UNVERIFIED",
                        "evidence_ids": [freq_eid],
                    },
                },
                {
                    "attribute_key": "vector_group",
                    "attr": {"value": "Dyn11", "unit": None, "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_fat[0]]},
                },
            ],
            "source_document_ids": ["DOC-TX-FAT", "DOC-TX-SLD"] + (["DOC-TX-VERIF"] if include_physical_verif else []),
            "record_version": 1,
            "data_origin": "SYNTHETIC",
            "created_at": TS,
            "updated_at": TS,
        })

        # EquipmentAvailability
        if include_physical_verif:
            existence_obj = {
                "status": "VERIFIED",
                "verification_inspection_id": "INSP-TX-VERIF",
                "verified_by": "Priya Nair (SYNTHETIC)",
                "verified_at": "2026-11-28T10:00:00Z",
                "location_observed": "Donor Yard 1",
                "serial_observed": "SN-TX-2500-001",
                "age_days_at_as_of": 8,
                "freshness_window_days": 30,
                "evidence_ids": [ev_verif[0]],
            }
        else:
            existence_obj = {
                "status": "NOT_VERIFIED",
                "evidence_ids": [],
            }
        store.save_entity("EquipmentAvailability", {
            "availability_id": "AVAIL-TX-001",
            "equipment_id": "EQ-TX-2500-01",
            "as_of": "2026-12-06T00:00:00Z",
            "identification_status": "IDENTITY_CORROBORATED",
            "identification_basis": [{"record_ref": "AR-TX-001", "tier": "T3", "attributes_matched": ["manufacturer", "model", "serial_number"]}],
            "existence": existence_obj,
            "availability": {
                "status": "RELEASE_CONFIRMED",
                "reserved_elsewhere": "NO",
                "installed": "NO",
                "allocated_to_other_project": "NO",
                "custodian_release_confirmed": "YES",
                "custodian": "Synthetic Donor Custodian",
                "evidence_ids": [ev_rel[0]],
            },
            "record_version": 1,
            "data_origin": "SYNTHETIC",
            "created_at": TS,
            "updated_at": TS,
        })

        # InspectionRecords & EquipmentCondition
        if not condition_requires_inspection:
            for insp_id, schema_type, doc_id, eid, tier in [
                ("INSP-TX-001", "PRE_REUSE", "DOC-TX-INSP", ev_insp[0], "T1"),
                ("INSP-TX-002", "MAINTENANCE", "DOC-TX-MAINT", ev_maint[0], "T2"),
                ("INSP-TX-003", "ROUTINE_TEST", "DOC-TX-TEST", ev_test[0], "T2"),
                ("INSP-TX-004", "STORAGE", "DOC-TX-STOR", ev_stor[0], "T2"),
            ]:
                store.save_entity("InspectionRecord", {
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
                    "created_at": TS,
                    "updated_at": TS,
                })

            store.save_entity("EquipmentCondition", {
                "condition_id": "COND-TX-001",
                "equipment_id": "EQ-TX-2500-01",
                "as_of": "2026-12-06T00:00:00Z",
                "lifecycle_state": "STORED_NEVER_INSTALLED",
                "readiness_classification": "READY_FOR_REUSE",
                "defects": [],
                "refurbishment_scope": [],
                "record_version": 1,
                "data_origin": "SYNTHETIC",
                "created_at": TS,
                "updated_at": TS,
            })
        else:
            # Scenario D: Requires inspection before reuse
            store.save_entity("EquipmentCondition", {
                "condition_id": "COND-TX-001",
                "equipment_id": "EQ-TX-2500-01",
                "as_of": "2026-12-06T00:00:00Z",
                "lifecycle_state": "STORED_NEVER_INSTALLED",
                "readiness_classification": "REQUIRES_INSPECTION",
                "defects": [],
                "refurbishment_scope": [],
                "records_missing": ["INSPECTION_REPORT", "ROUTINE_TEST"],
                "record_version": 1,
                "data_origin": "SYNTHETIC",
                "created_at": TS,
                "updated_at": TS,
            })

        # OwnershipRecord & TransferAuthorization
        store.save_entity("OwnershipRecord", {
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
            "created_at": TS,
            "updated_at": TS,
        })

        if missing_authorization:
            store.save_entity("TransferAuthorization", {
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
                "approvals": [],
                "authorization_state": "APPROVAL_REQUIRED_NOT_OBTAINED",
                "missing_documents": ["Signed owner transfer consent"],
                "record_version": 1,
                "data_origin": "SYNTHETIC",
                "created_at": TS,
                "updated_at": TS,
            })
        else:
            store.save_entity("TransferAuthorization", {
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
                "created_at": TS,
                "updated_at": TS,
            })

        # ProjectRequirement
        store.save_entity("ProjectRequirement", {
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
            "required_on_site_date": required_on_site_date,
            "decision_by_date": decision_by_date,
            "budget_limit": {
                "value": budget_limit_usd,
                "unit": "USD",
                "epistemic_status": "EXTRACTED",
                "verification_status": "UNVERIFIED",
                "evidence_ids": [ev_req[0]],
            },
            "priority": "SCHEDULE",
            "engineering_signoff_required": True,
            "requirement_confirmed_by": "Synthetic Design Lead",
            "requirement_confirmed_at": "2026-11-15T09:00:00Z",
            "record_version": 1,
            "data_origin": "SYNTHETIC",
            "created_at": TS,
            "updated_at": TS,
        })

        # SupplierQuotation & DeliverySchedule (new procurement baseline)
        quo_entity: dict = {
            "quotation_id": "QUO-TX-001",
            "supplier_id": "SUP-TXNEW-SYN",
            "project_id": "PRJ-TX-RECV",
            "requirement_id": "REQ-TX-RECV-01",
            "issued_date": "2026-11-30",
            "valid_until": "2027-03-31",
            "currency": "USD",
            "line_items": [{
                "description": "New 2500 kVA 11/0.415 kV Transformer (SYNTHETIC)",
                "quantity": 1,
                "line_total": {
                    "value": 420000,
                    "unit": "USD",
                    "epistemic_status": "EXTRACTED",
                    "verification_status": "UNVERIFIED",
                    "evidence_ids": [ev_q1[0]],
                },
            }],
            "exclusions": ["taxes"],
            "delivery_schedule_id": "DELIV-TX-001",
            "source_document_id": "DOC-TX-Q1",
            "record_version": 1,
            "data_origin": "SYNTHETIC",
            "created_at": TS,
            "updated_at": TS,
        }
        if include_quote_spec:
            quo_entity["offered_equipment"] = {
                "manufacturer": {
                    "value": "GridBuild-SYN",
                    "epistemic_status": "EXTRACTED",
                    "verification_status": "UNVERIFIED",
                    "evidence_ids": [ev_q1[0]],
                },
                "model": {
                    "value": "GB-TX-2500",
                    "epistemic_status": "EXTRACTED",
                    "verification_status": "UNVERIFIED",
                    "evidence_ids": [ev_q1[0]],
                },
                "specification_id": "SPEC-QUO-TX-001",
            }
            quo_power_attr: dict = {
                "value": 2500,
                "unit": "kVA",
                "epistemic_status": "EXTRACTED",
                "verification_status": "CONFLICTING" if quote_spec_conflict else "UNVERIFIED",
                "evidence_ids": [ev_q1[3]],
            }
            if quote_spec_conflict:
                quo_power_attr["alternates"] = [{
                    "value": 1600,
                    "unit": "kVA",
                    "epistemic_status": "EXTRACTED",
                    "verification_status": "CONFLICTING",
                    "evidence_ids": [ev_q1[1]],
                }]
            store.save_entity("EquipmentSpecification", {
                "specification_id": "SPEC-QUO-TX-001",
                "subject_type": "QUOTED_ITEM",
                "subject_id": "QUO-TX-001",
                "specificity": "MODEL_LEVEL",
                "attributes": [
                    {"attribute_key": "rated_power_kva", "attr": quo_power_attr},
                    {"attribute_key": "primary_voltage_kv", "attr": {"value": 11, "unit": "kV", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_q1[4]]}},
                    {"attribute_key": "secondary_voltage_v", "attr": {"value": 415, "unit": "V", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_q1[5]]}},
                    {"attribute_key": "frequency_hz", "attr": {"value": 50, "unit": "Hz", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_q1[6]]}},
                    {"attribute_key": "vector_group", "attr": {"value": "Dyn11", "unit": None, "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_q1[7]]}},
                ],
                "source_document_ids": ["DOC-TX-Q1"],
                "record_version": 1,
                "data_origin": "SYNTHETIC",
                "created_at": TS,
                "updated_at": TS,
            })
        store.save_entity("SupplierQuotation", quo_entity)
        store.save_entity("DeliverySchedule", {
            "delivery_schedule_id": "DELIV-TX-001",
            "quotation_id": "QUO-TX-001",
            "quoted_delivery": {
                "value": 36,
                "unit": "WEEKS",
                "starting_event": "purchase order",
                "evidence_ids": [ev_q1[0]],
            },
            "predicted_lead_time": None,
            "record_version": 1,
            "data_origin": "SYNTHETIC",
            "created_at": TS,
            "updated_at": TS,
        })

        return {
            "req": ev_req[0],
            "verif": ev_verif[0] if ev_verif else "",
            "rel": ev_rel[0],
            "fat": ev_fat[0],
            "engsign": ev_engsign[0],
            "insp": ev_insp[0],
            "own": ev_own[0],
            "consent": ev_consent[0],
            "freight": ev_freight[0],
            "svc": ev_svc[0],
        }
    finally:
        store.close()


def test_api_date_validation_and_read_endpoints(monkeypatch, tmp_path):
    db_path = tmp_path / "api_endpoints.db"
    ev_map = _seed_transformer_db(db_path)
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))

    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/api/v1/projects/PRJ-TX-RECV").status_code == 200
        assert client.get("/api/v1/projects/PRJ-TX-RECV/requirements").json()["records"][0]["requirement_id"] == "REQ-TX-RECV-01"
        assert client.get("/api/v1/equipment/EQ-TX-2500-01").status_code == 200
        assert client.get("/api/v1/equipment/EQ-TX-2500-01/availability").json()["records"]
        assert client.get("/api/v1/equipment/EQ-TX-2500-01/condition").json()["records"]

        own_resp = client.get("/api/v1/equipment/EQ-TX-2500-01/ownership")
        assert own_resp.status_code == 200
        assert own_resp.json()["record"]["ownership_record_id"] == "OWN-TX-001"

        auth_resp = client.get("/api/v1/equipment/EQ-TX-2500-01/authorization?to_project=PRJ-TX-RECV")
        assert auth_resp.status_code == 200
        assert auth_resp.json()["records"][0]["authorization_id"] == "AUTH-TX-001"

        assert client.get("/api/v1/quotations?project_id=PRJ-TX-RECV").json()["records"][0]["quotation_id"] == "QUO-TX-001"
        assert client.get("/api/v1/evidence?query=2500").json()["passages"]
        assert client.get(f"/api/v1/evidence/{ev_map['verif']}").status_code == 200
        assert "schema" in client.get("/api/v1/schema/FinalRecommendation").json()
        assert client.get("/api/v1/schema/DoesNotExist").status_code == 404

        # Past decision_by_date relative to 2026-12-06 must be rejected with 422
        past_payload = _decide_payload("e2e-tx-past-date", decision_by_date="2026-11-01")
        past_resp = client.post("/api/v1/equipment/decide", json=past_payload)
        assert past_resp.status_code == 422


def test_procurement_predicted_lead_time_schema_parity(tmp_path):
    from buildcycle.orchestrator.dispatcher_invoker import create_dispatcher_invoker
    from copy import deepcopy

    db_path = tmp_path / "proc_schema.db"
    ev_map = _seed_transformer_db(db_path)
    inv = create_dispatcher_invoker(str(db_path))
    try:
        agent_res = inv.invoke(
            "analyse_procurement",
            {
                "task_id": "task-proc-schema-01",
                "correlation_id": "corr-proc-schema-01",
                "idempotency_key": "idem-proc-schema-01",
                "agent_id": "analyse_procurement",
                "option_type": "PROCURE_NEW",
                "project_ids": ["PRJ-TX-RECV"],
                "quotation_ids": ["QUO-TX-001"],
                "requirement_refs": [{"requirement_id": "REQ-TX-RECV-01", "mandatory_item_ids": ["REQI-TX-01"]}],
                "constraints": {"as_of_date": "2026-12-06", "target_currency": "USD"},
                "data_origin": "SYNTHETIC",
                "deadline_ms": 60000,
            },
        )
        assert agent_res["payload"]["predicted_lead_time"]["value"] is None
        assert agent_res["payload"]["predicted_lead_time"]["null_reason"]

        val_null = inv.invoke("validate_schema", {
            "schema_ref": "AgentResult",
            "instance": agent_res,
            "run_invariants": True,
        })
        assert val_null["valid"] is True, val_null

        # Numeric predicted_lead_time with valid evidence passes
        ev_id = ev_map["freight"]
        numeric_res = deepcopy(agent_res)
        numeric_res["payload"]["predicted_lead_time"] = {
            "value": 12.5,
            "unit": "WEEKS",
            "basis_evidence_ids": [ev_id],
            "null_reason": None,
        }
        assert inv.invoke("validate_schema", {"schema_ref": "AgentResult", "instance": numeric_res, "run_invariants": True})["valid"] is True

        # Numeric value without basis_evidence_ids must fail
        bad_numeric = deepcopy(agent_res)
        bad_numeric["payload"]["predicted_lead_time"] = {
            "value": 12.5,
            "unit": "WEEKS",
            "basis_evidence_ids": [],
            "null_reason": None,
        }
        assert inv.invoke("validate_schema", {"schema_ref": "AgentResult", "instance": bad_numeric, "run_invariants": False})["valid"] is False

        # Null value without null_reason must fail
        bad_null = deepcopy(agent_res)
        bad_null["payload"]["predicted_lead_time"] = {
            "value": None,
            "unit": "WEEKS",
            "basis_evidence_ids": [],
        }
        assert inv.invoke("validate_schema", {"schema_ref": "AgentResult", "instance": bad_null, "run_invariants": False})["valid"] is False
    finally:
        inv.close()


def test_quotation_interoperability_missing_and_conflicting_stay_unresolved(monkeypatch, tmp_path):
    # Missing quotation specification: G2_TECHNICAL stays UNRESOLVED, assess_interoperability is PARTIAL
    db_missing = tmp_path / "quo_missing_spec.db"
    _seed_transformer_db(db_missing, include_quote_spec=False)
    data_m, store_m = _run_api_decide(monkeypatch, db_missing, _decide_payload("e2e-tx-quo-missing"))
    try:
        opt_m = next(o for o in data_m["recommendation"]["option_assessments"] if o["option_id"] == "OPT-QUO-TX-001-NEW")
        assert opt_m["dimensions"]["G2_TECHNICAL"]["status"] == "UNRESOLVED"
        quo_runs = store_m.conn.execute(
            "SELECT status FROM agent_runs WHERE agent_id = 'assess_interoperability' ORDER BY rowid"
        ).fetchall()
        assert quo_runs[-1]["status"] == "PARTIAL"
    finally:
        store_m.close()

    # Conflicting quotation specification: G2_TECHNICAL stays UNRESOLVED and conflict is surfaced
    db_conflict = tmp_path / "quo_conflict_spec.db"
    _seed_transformer_db(db_conflict, quote_spec_conflict=True)
    data_c, store_c = _run_api_decide(monkeypatch, db_conflict, _decide_payload("e2e-tx-quo-conflict"))
    try:
        rec_c = data_c["recommendation"]
        opt_c = next(o for o in rec_c["option_assessments"] if o["option_id"] == "OPT-QUO-TX-001-NEW")
        assert opt_c["dimensions"]["G2_TECHNICAL"]["status"] == "UNRESOLVED"
        assert any("QUO-TX-001" in c["description"] for c in rec_c["unresolved_contradictions"])
    finally:
        store_c.close()


def _decide_payload(idem_key: str, *, required_on_site_date: str = "2027-06-30", decision_by_date: str = "2026-12-20") -> dict:
    return {
        "request_text": (
            "PRJ-TX-RECV needs a 2500 kVA 11/0.415 kV 50 Hz Dyn11 transformer (SYNTHETIC). "
            "Evaluate surplus transformer EQ-TX-2500-01 at PRJ-TX-SRC vs new procurement."
        ),
        "receiving_project_id": "PRJ-TX-RECV",
        "requirement_id": "REQ-TX-RECV-01",
        "equipment_class": "TRANSFORMER",
        "evidence_scope": [
            "DOC-TX-REQ", "DOC-TX-AR", "DOC-TX-PO", "DOC-TX-VERIF", "DOC-TX-REL",
            "DOC-TX-FAT", "DOC-TX-SLD", "DOC-TX-ENGSIGN", "DOC-TX-INSP", "DOC-TX-MAINT",
            "DOC-TX-TEST", "DOC-TX-STOR", "DOC-TX-OWN", "DOC-TX-CONTRACT", "DOC-TX-CONSENT",
            "DOC-TX-FREIGHT", "DOC-TX-SVC", "DOC-TX-Q1",
        ],
        "policy_overrides": {
            "human_approval_impact_threshold": {"cost": 250000, "currency": "USD", "schedule_weeks": 4},
        },
        "idempotency_key": idem_key,
        "required_on_site_date": required_on_site_date,
        "decision_by_date": decision_by_date,
        "as_of_date": "2026-12-06",
        "priority": "SCHEDULE",
    }


def _run_api_decide(monkeypatch, db_path: Path, payload: dict) -> tuple[dict, BuildCycleStore]:
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))
    with TestClient(app) as client:
        resp = client.post("/api/v1/equipment/decide", json=payload)
        assert resp.status_code == 200, resp.text
        data = resp.json()
    store = BuildCycleStore(db_path)
    return data, store


def test_get_record_returns_persisted_project_requirement_from_sqlite(monkeypatch, tmp_path):
    db_path = tmp_path / "req_lookup.db"
    _seed_transformer_db(db_path)
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))

    with TestClient(app) as client:
        from buildcycle.api import main as api_main
        res = api_main.orchestrator.invoke("get_record", {
            "entity_type": "ProjectRequirement",
            "entity_id": "REQ-TX-RECV-01",
        })
        assert "error_code" not in res
        assert res["record"]["requirement_id"] == "REQ-TX-RECV-01"
        assert res["record"]["equipment_class"] == "TRANSFORMER"
        assert len(res["record"]["items"]) == 5

        proj_res = client.get("/api/v1/projects/PRJ-TX-RECV")
        assert proj_res.status_code == 200
        assert proj_res.json()["record"]["project_id"] == "PRJ-TX-RECV"


def test_scenario_a_fully_evidenced_transformer_reuse_cleared(monkeypatch, tmp_path):
    db_path = tmp_path / "scenario_a.db"
    ev_map = _seed_transformer_db(db_path)
    payload = _decide_payload("e2e-tx-scenario-a")
    data, store = _run_api_decide(monkeypatch, db_path, payload)
    try:
        rec = data["recommendation"]
        assert rec["decision"] == "TRANSFER_AND_REUSE"
        assert rec["recommended_option_id"] == "OPT-EQ-TX-2500-01-TRANSFER"
        assert "SYNTHETIC" in (rec.get("synthetic_data_notice") or "").upper()
        assert "SYNTHETIC" in rec["data_origins_present"]

        opt = next(o for o in rec["option_assessments"] if o["option_id"] == "OPT-EQ-TX-2500-01-TRANSFER")
        assert opt["tier"] == "CLEARED"
        for gate in ("G1_AVAILABILITY", "G2_TECHNICAL", "G3_CONDITION", "G4_AUTHORIZATION", "C_COMMERCIAL"):
            dim = opt["dimensions"][gate]
            assert dim["status"] == "PASS", f"{gate} failed: {dim}"
            assert dim["evidence_ids"], f"{gate} missing evidence_ids"
            assert dim["confidence"]["band"] in {"HIGH", "MEDIUM"}

        # Every evidence ID resolves in SQLite and matches source document hash
        val = store.validate_evidence([{"evidence_id": eid} for eid in rec["evidence_ids"]])
        assert all(r["resolves"] and r["hash_ok"] for r in val["results"])

        # Quotation baseline also runs real G2 interoperability against SPEC-QUO-TX-001
        opt_quo = next(o for o in rec["option_assessments"] if o["option_id"] == "OPT-QUO-TX-001-NEW")
        assert opt_quo["dimensions"]["G2_TECHNICAL"]["status"] == "PASS"
        assert opt_quo["dimensions"]["G2_TECHNICAL"]["evidence_ids"]

        # All eight specialist agents executed through the main orchestrator workflow
        runs = store.conn.execute("SELECT agent_id, status FROM agent_runs ORDER BY rowid").fetchall()
        executed_agents = {r["agent_id"] for r in runs}
        assert executed_agents == {
            "discover_assets",
            "assess_interoperability",
            "assess_condition",
            "assess_transfer_authorization",
            "analyse_procurement",
            "waste_intelligence",
            "project_risk",
            "construction_memory",
        }
        # Core agents 1-5 must complete; agents 6-8 may be PARTIAL with empty workspace data
        core_agents = {"discover_assets", "assess_interoperability", "assess_condition", "assess_transfer_authorization", "analyse_procurement"}
        for r in runs:
            if r["agent_id"] in core_agents:
                assert r["status"] == "COMPLETE", f"{r['agent_id']} should be COMPLETE, got {r['status']}"
            else:
                assert r["status"] in {"COMPLETE", "PARTIAL"}, f"{r['agent_id']} should not FAIL, got {r['status']}"
    finally:
        store.close()


def test_scenario_b_physical_availability_not_verified(monkeypatch, tmp_path):
    db_path = tmp_path / "scenario_b.db"
    _seed_transformer_db(db_path, include_physical_verif=False)
    data, store = _run_api_decide(monkeypatch, db_path, _decide_payload("e2e-tx-scenario-b"))
    try:
        rec = data["recommendation"]
        assert all(o["tier"] != "CLEARED" for o in rec["option_assessments"])
        assert rec["decision"] not in {"REUSE", "TRANSFER_AND_REUSE", "REFURBISH_AND_REUSE"}
        opt = next(o for o in rec["option_assessments"] if o["option_id"] == "OPT-EQ-TX-2500-01-TRANSFER")
        assert opt["dimensions"]["G1_AVAILABILITY"]["status"] == "UNRESOLVED"
    finally:
        store.close()


def test_scenario_c_technical_incompatibility_eliminated(monkeypatch, tmp_path):
    db_path = tmp_path / "scenario_c.db"
    _seed_transformer_db(db_path, voltage_mismatch=True)
    data, store = _run_api_decide(monkeypatch, db_path, _decide_payload("e2e-tx-scenario-c"))
    try:
        rec = data["recommendation"]
        opt = next(o for o in rec["option_assessments"] if o["option_id"] == "OPT-EQ-TX-2500-01-TRANSFER")
        assert opt["dimensions"]["G2_TECHNICAL"]["status"] == "FAIL"
        assert opt["tier"] == "ELIMINATED"
        assert "G2_TECHNICAL" in opt["elimination_reasons"]
    finally:
        store.close()


def test_scenario_d_condition_inspection_required(monkeypatch, tmp_path):
    db_path = tmp_path / "scenario_d.db"
    _seed_transformer_db(db_path, condition_requires_inspection=True)
    data, store = _run_api_decide(monkeypatch, db_path, _decide_payload("e2e-tx-scenario-d"))
    try:
        rec = data["recommendation"]
        assert all(o["tier"] != "CLEARED" for o in rec["option_assessments"])
        assert rec["decision"] not in {"REUSE", "TRANSFER_AND_REUSE", "REFURBISH_AND_REUSE"}
        opt = next(o for o in rec["option_assessments"] if o["option_id"] == "OPT-EQ-TX-2500-01-TRANSFER")
        assert opt["dimensions"]["G3_CONDITION"]["status"] == "UNRESOLVED"
    finally:
        store.close()


def test_scenario_e_transfer_authorization_missing(monkeypatch, tmp_path):
    db_path = tmp_path / "scenario_e.db"
    _seed_transformer_db(db_path, missing_authorization=True)
    data, store = _run_api_decide(monkeypatch, db_path, _decide_payload("e2e-tx-scenario-e"))
    try:
        rec = data["recommendation"]
        assert all(o["tier"] != "CLEARED" for o in rec["option_assessments"])
        assert rec["decision"] not in {"REUSE", "TRANSFER_AND_REUSE", "REFURBISH_AND_REUSE"}
        opt = next(o for o in rec["option_assessments"] if o["option_id"] == "OPT-EQ-TX-2500-01-TRANSFER")
        assert opt["dimensions"]["G4_AUTHORIZATION"]["status"] == "UNRESOLVED"
    finally:
        store.close()


def test_scenario_f_conflicting_evidence_and_t1_reconciliation(monkeypatch, tmp_path):
    # Unresolved T2 vs T2 conflict: conflict surfaced and G2 stays UNRESOLVED
    db_conflict = tmp_path / "scenario_f_unresolved.db"
    _seed_transformer_db(db_conflict, conflicting_spec=True, reconcile_conflict_with_t1=False)
    data_c, store_c = _run_api_decide(monkeypatch, db_conflict, _decide_payload("e2e-tx-scenario-f1"))
    try:
        rec_c = data_c["recommendation"]
        assert rec_c["unresolved_contradictions"], "Conflict must be surfaced in unresolved_contradictions"
        opt_c = next(o for o in rec_c["option_assessments"] if o["option_id"] == "OPT-EQ-TX-2500-01-TRANSFER")
        assert opt_c["dimensions"]["G2_TECHNICAL"]["status"] == "UNRESOLVED"
        assert opt_c["tier"] != "CLEARED"
    finally:
        store_c.close()

    # Valid T1 physical nameplate reconciliation resolves the T2 conflict per P5 precedence
    db_reconciled = tmp_path / "scenario_f_reconciled.db"
    _seed_transformer_db(db_reconciled, conflicting_spec=True, reconcile_conflict_with_t1=True)
    data_r, store_r = _run_api_decide(monkeypatch, db_reconciled, _decide_payload("e2e-tx-scenario-f2"))
    try:
        rec_r = data_r["recommendation"]
        opt_r = next(o for o in rec_r["option_assessments"] if o["option_id"] == "OPT-EQ-TX-2500-01-TRANSFER")
        assert opt_r["dimensions"]["G2_TECHNICAL"]["status"] == "PASS"
        assert opt_r["tier"] == "CLEARED"
        assert rec_r["decision"] == "TRANSFER_AND_REUSE"
    finally:
        store_r.close()


def test_scenario_g_commercial_failure_eliminated(monkeypatch, tmp_path):
    # Budget exceeded (total transfer cost = $28,000 > $10,000 budget limit)
    db_path = tmp_path / "scenario_g.db"
    _seed_transformer_db(db_path, budget_limit_usd=10000.0)
    data, store = _run_api_decide(monkeypatch, db_path, _decide_payload("e2e-tx-scenario-g"))
    try:
        rec = data["recommendation"]
        opt = next(o for o in rec["option_assessments"] if o["option_id"] == "OPT-EQ-TX-2500-01-TRANSFER")
        assert opt["dimensions"]["C_COMMERCIAL"]["status"] == "FAIL"
        assert opt["tier"] == "ELIMINATED"
        assert "C_COMMERCIAL" in opt["elimination_reasons"]
    finally:
        store.close()


def test_api_date_validation_and_read_endpoints(monkeypatch, tmp_path):
    db_path = tmp_path / "api_endpoints.db"
    ev_map = _seed_transformer_db(db_path)
    monkeypatch.setenv("BUILDCYCLE_DB_PATH", str(db_path))

    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/api/v1/projects/PRJ-TX-RECV").status_code == 200
        assert client.get("/api/v1/projects/PRJ-TX-RECV/requirements").json()["records"][0]["requirement_id"] == "REQ-TX-RECV-01"
        assert client.get("/api/v1/equipment/EQ-TX-2500-01").status_code == 200
        assert client.get("/api/v1/equipment/EQ-TX-2500-01/availability").json()["records"]
        assert client.get("/api/v1/equipment/EQ-TX-2500-01/condition").json()["records"]

        own_resp = client.get("/api/v1/equipment/EQ-TX-2500-01/ownership")
        assert own_resp.status_code == 200
        assert own_resp.json()["record"]["ownership_record_id"] == "OWN-TX-001"

        auth_resp = client.get("/api/v1/equipment/EQ-TX-2500-01/authorization?to_project=PRJ-TX-RECV")
        assert auth_resp.status_code == 200
        assert auth_resp.json()["records"][0]["authorization_id"] == "AUTH-TX-001"

        assert client.get("/api/v1/quotations?project_id=PRJ-TX-RECV").json()["records"][0]["quotation_id"] == "QUO-TX-001"
        assert client.get("/api/v1/evidence?query=2500").json()["passages"]
        assert client.get(f"/api/v1/evidence/{ev_map['verif']}").status_code == 200
        assert "schema" in client.get("/api/v1/schema/FinalRecommendation").json()
        assert client.get("/api/v1/schema/DoesNotExist").status_code == 404

        # Past decision_by_date relative to 2026-12-06 must be rejected with 422
        past_payload = _decide_payload("e2e-tx-past-date", decision_by_date="2026-11-01")
        past_resp = client.post("/api/v1/equipment/decide", json=past_payload)
        assert past_resp.status_code == 422


def test_procurement_predicted_lead_time_schema_parity(tmp_path):
    from buildcycle.orchestrator.dispatcher_invoker import create_dispatcher_invoker
    from copy import deepcopy

    db_path = tmp_path / "proc_schema.db"
    ev_map = _seed_transformer_db(db_path)
    inv = create_dispatcher_invoker(str(db_path))
    try:
        agent_res = inv.invoke(
            "analyse_procurement",
            {
                "task_id": "task-proc-schema-01",
                "correlation_id": "corr-proc-schema-01",
                "idempotency_key": "idem-proc-schema-01",
                "agent_id": "analyse_procurement",
                "option_type": "PROCURE_NEW",
                "project_ids": ["PRJ-TX-RECV"],
                "quotation_ids": ["QUO-TX-001"],
                "requirement_refs": [{"requirement_id": "REQ-TX-RECV-01", "mandatory_item_ids": ["REQI-TX-01"]}],
                "constraints": {"as_of_date": "2026-12-06", "target_currency": "USD"},
                "data_origin": "SYNTHETIC",
                "deadline_ms": 60000,
            },
        )
        assert agent_res["payload"]["predicted_lead_time"]["value"] is None
        assert agent_res["payload"]["predicted_lead_time"]["null_reason"]

        val_null = inv.invoke("validate_schema", {
            "schema_ref": "AgentResult",
            "instance": agent_res,
            "run_invariants": True,
        })
        assert val_null["valid"] is True, val_null

        # Numeric predicted_lead_time with valid evidence passes
        ev_id = ev_map["freight"]
        numeric_res = deepcopy(agent_res)
        numeric_res["payload"]["predicted_lead_time"] = {
            "value": 12.5,
            "unit": "WEEKS",
            "basis_evidence_ids": [ev_id],
            "null_reason": None,
        }
        assert inv.invoke("validate_schema", {"schema_ref": "AgentResult", "instance": numeric_res, "run_invariants": True})["valid"] is True

        # Numeric value without basis_evidence_ids must fail
        bad_numeric = deepcopy(agent_res)
        bad_numeric["payload"]["predicted_lead_time"] = {
            "value": 12.5,
            "unit": "WEEKS",
            "basis_evidence_ids": [],
            "null_reason": None,
        }
        assert inv.invoke("validate_schema", {"schema_ref": "AgentResult", "instance": bad_numeric, "run_invariants": False})["valid"] is False

        # Null value without null_reason must fail
        bad_null = deepcopy(agent_res)
        bad_null["payload"]["predicted_lead_time"] = {
            "value": None,
            "unit": "WEEKS",
            "basis_evidence_ids": [],
        }
        assert inv.invoke("validate_schema", {"schema_ref": "AgentResult", "instance": bad_null, "run_invariants": False})["valid"] is False
    finally:
        inv.close()


def test_quotation_interoperability_missing_and_conflicting_stay_unresolved(monkeypatch, tmp_path):
    # Missing quotation specification: G2_TECHNICAL stays UNRESOLVED, assess_interoperability is PARTIAL
    db_missing = tmp_path / "quo_missing_spec.db"
    _seed_transformer_db(db_missing, include_quote_spec=False)
    data_m, store_m = _run_api_decide(monkeypatch, db_missing, _decide_payload("e2e-tx-quo-missing"))
    try:
        opt_m = next(o for o in data_m["recommendation"]["option_assessments"] if o["option_id"] == "OPT-QUO-TX-001-NEW")
        assert opt_m["dimensions"]["G2_TECHNICAL"]["status"] == "UNRESOLVED"
        quo_runs = store_m.conn.execute(
            "SELECT status FROM agent_runs WHERE agent_id = 'assess_interoperability' ORDER BY rowid"
        ).fetchall()
        assert quo_runs[-1]["status"] == "PARTIAL"
    finally:
        store_m.close()

    # Conflicting quotation specification: G2_TECHNICAL stays UNRESOLVED and conflict is surfaced
    db_conflict = tmp_path / "quo_conflict_spec.db"
    _seed_transformer_db(db_conflict, quote_spec_conflict=True)
    data_c, store_c = _run_api_decide(monkeypatch, db_conflict, _decide_payload("e2e-tx-quo-conflict"))
    try:
        rec_c = data_c["recommendation"]
        opt_c = next(o for o in rec_c["option_assessments"] if o["option_id"] == "OPT-QUO-TX-001-NEW")
        assert opt_c["dimensions"]["G2_TECHNICAL"]["status"] == "UNRESOLVED"
        assert any("QUO-TX-001" in c["description"] for c in rec_c["unresolved_contradictions"])
    finally:
        store_c.close()
