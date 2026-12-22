"""Runtime-safe SYNTHETIC transformer scenario seeding for isolated workflow runs.

Extracted from the integration test fixtures so production API code never
imports from ``tests``. Every record is explicitly labelled SYNTHETIC and is
only written into a temporary isolated database.
"""
from __future__ import annotations

import json
from pathlib import Path

from backend.app.ingestion.fixtures import _all_passage_locations
from backend.app.store.services.store_service import BuildCycleStore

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

