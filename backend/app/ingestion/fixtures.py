"""Idempotent synthetic fixture loader for Scenarios 1, 2, and 3 (data_origin=SYNTHETIC)."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
from typing import Any

from app.evidence.service import register_evidence
from app.ingestion.ingestor import ingest_manifest
from app.store.repositories.entity_repo import get_entity_row, save_entity
from app.verification.verification import record_verification

DEFAULT_FIXTURES_DIR = Path(__file__).resolve().parents[2] / "fixtures"


def _first_passage_location(conn: sqlite3.Connection, document_id: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT location_json FROM passages WHERE document_id = ? ORDER BY passage_id ASC LIMIT 1",
        (document_id,),
    ).fetchone()
    if row is None:
        raise RuntimeError(f"No passages found for fixture document {document_id}")
    return json.loads(row["location_json"])


def _all_passage_locations(conn: sqlite3.Connection, document_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT location_json FROM passages WHERE document_id = ? ORDER BY passage_id ASC",
        (document_id,),
    ).fetchall()
    return [json.loads(r["location_json"]) for r in rows]


def _seed_entity_if_absent(
    conn: sqlite3.Connection,
    entity_type: str,
    entity_id: str,
    body: dict[str, Any],
) -> bool:
    if get_entity_row(conn, entity_type, entity_id) is not None:
        return False
    save_entity(conn, entity_type, body, caller="fixture_loader", validate=True)
    return True


def load_synthetic_fixtures(
    conn: sqlite3.Connection,
    fixtures_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Load synthetic documents, passages, evidence, and canonical entities idempotently."""
    fdir = Path(fixtures_dir) if fixtures_dir else DEFAULT_FIXTURES_DIR
    manifest_path = fdir / "manifest.json"
    doc_results = ingest_manifest(conn, manifest_path, caller="fixture_loader")

    # Register baseline Evidence records from stored passages for all documents
    ev_by_doc: dict[str, list[dict[str, Any]]] = {}
    for d in doc_results:
        doc_id = d["document_id"]
        locs = _all_passage_locations(conn, doc_id)
        ev_by_doc[doc_id] = [
            register_evidence(conn, document_id=doc_id, location=loc) for loc in locs
        ]

    def ev_id(doc_id: str, idx: int = 0) -> str:
        return ev_by_doc[doc_id][idx]["evidence_id"]

    ts = "2026-11-28T09:00:00Z"
    counts: dict[str, int] = {
        "documents": len(doc_results),
        "evidence": sum(len(v) for v in ev_by_doc.values()),
    }

    def _count(kind: str, added: bool) -> None:
        counts.setdefault(kind, 0)
        if added:
            counts[kind] += 1

    # ---------------- PROJECTS ----------------
    projects = [
        ("PRJ-SITE-A", "Site A Data Centre (SYNTHETIC)", "DATA_CENTRE", "CONSTRUCTION", ["DOC-S1-REQ"]),
        ("PRJ-SITE-B", "Site B Campus (SYNTHETIC)", "DATA_CENTRE", "OPERATIONAL", ["DOC-S1-AR"]),
        ("PRJ-SITE-C", "Site C Facility (SYNTHETIC)", "DATA_CENTRE", "OPERATIONAL", ["DOC-S2-AR"]),
        ("PRJ-SITE-D", "Site D Data Centre (SYNTHETIC)", "DATA_CENTRE", "CONSTRUCTION", ["DOC-S3-Q1"]),
        ("PRJ-SITE-E", "Site E Power Plant (SYNTHETIC)", "OTHER_MISSION_CRITICAL", "OPERATIONAL", ["DOC-S3-AR"]),
    ]
    for pid, name, ptype, phase, docs in projects:
        _count("Project", _seed_entity_if_absent(conn, "Project", pid, {
            "project_id": pid,
            "name": name,
            "project_type": ptype,
            "location": {"country": "IN", "region": "Synthetic Region", "address": f"{name} Site", "coordinates": None},
            "owner_entity": {
                "value": "Synthetic Owner Ltd",
                "epistemic_status": "EXTRACTED",
                "verification_status": "UNVERIFIED",
                "evidence_ids": [ev_id(docs[0])],
            },
            "phase": phase,
            "source_document_ids": docs,
            "record_version": 1,
            "data_origin": "SYNTHETIC",
            "created_at": ts,
            "updated_at": ts,
        }))

    # ---------------- SUPPLIERS ----------------
    suppliers = [
        ("SUP-ALPHA-SYN", "Alpha Switchgear Co -SYN", "DE"),
        ("SUP-BETA-SYN", "Beta Power Systems -SYN", "IN"),
        ("SUP-GAMMA-SYN", "Gamma Switchgear Corp -SYN", "SG"),
        ("SUP-MFRSVC-SYN", "SwitchGear-SYN Factory Services", "IN"),
        ("SUP-GENSET-SYN", "GenPower-SYN Supply Ltd", "GB"),
    ]
    for sid, sname, country in suppliers:
        _count("Supplier", _seed_entity_if_absent(conn, "Supplier", sid, {
            "supplier_id": sid,
            "name": sname,
            "country": country,
            "certifications": [],
            "references_provided": [],
            "documented_delivery_history": [],
            "record_version": 1,
            "data_origin": "SYNTHETIC",
            "created_at": ts,
            "updated_at": ts,
        }))

    # ---------------- EQUIPMENT ----------------
    _count("Equipment", _seed_entity_if_absent(conn, "Equipment", "EQ-SB-MVSG-0001", {
        "equipment_id": "EQ-SB-MVSG-0001",
        "equipment_class": "MV_SWITCHGEAR",
        "equipment_subtype": "11 kV Metal-Clad Lineup",
        "description": "11 kV 3150 A 40 kA MV Switchgear Lineup (SYNTHETIC)",
        "manufacturer": {"value": "SwitchGear-SYN", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-AR", 0)]},
        "model": {"value": "SG11-3150", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-AR", 0)]},
        "serial_number": {"value": "SN-SB-MVSG-0001", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-AR", 0)]},
        "tag_number": {"value": "MV-SWG-B01", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-AR", 0)]},
        "recorded_location": {"value": "Site B electrical warehouse", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-AR", 0)]},
        "recorded_project_id": "PRJ-SITE-B",
        "specification_id": "SPEC-SB-0001",
        "asset_record_ids": ["AR-S1-014", "AR-S1-WH03", "AR-S1-PO07"],
        "identification_status": "IDENTITY_CORROBORATED",
        "existence_status": "VERIFIED",
        "record_status": "ACTIVE",
        "merged_into": None,
        "record_version": 1,
        "data_origin": "SYNTHETIC",
        "created_at": ts,
        "updated_at": ts,
    }))

    # Verify serial_number via T1 physical verification event if still unverified
    eq1 = get_entity_row(conn, "Equipment", "EQ-SB-MVSG-0001")
    if eq1 and eq1["serial_number"]["verification_status"] != "VERIFIED":
        record_verification(
            conn,
            entity_type="Equipment",
            entity_id="EQ-SB-MVSG-0001",
            field="serial_number",
            verified_value="SN-SB-MVSG-0001",
            actor={"kind": "T1_RECORD", "name": "Synthetic Site Engineer B", "role": "SITE_ENGINEER"},
            basis_evidence_ids=[ev_id("DOC-S1-VERIF")],
            note="Physical nameplate serial verified in Site B yard store 2",
            occurred_at="2026-11-24T11:30:00Z",
            caller="fixture_loader",
        )
        counts["VerificationEvent"] = 1

    _count("Equipment", _seed_entity_if_absent(conn, "Equipment", "EQ-SB-MVSG-0002", {
        "equipment_id": "EQ-SB-MVSG-0002",
        "equipment_class": "MV_SWITCHGEAR",
        "description": "11 kV MV Switchgear Lineup - Hall 2 (SYNTHETIC)",
        "manufacturer": {"value": "SwitchGear-SYN", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-AR", 1)]},
        "model": {"value": "SG11-3150", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-AR", 1)]},
        "serial_number": {"value": "SN-SB-MVSG-0002", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-AR", 1)]},
        "recorded_location": {"value": "Hall 2 (Energised)", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-HO2")]},
        "recorded_project_id": "PRJ-SITE-B",
        "asset_record_ids": ["AR-S1-015"],
        "identification_status": "DOCUMENT_IDENTIFIED",
        "existence_status": "REFUTED",
        "record_status": "ACTIVE",
        "record_version": 1,
        "data_origin": "SYNTHETIC",
        "created_at": ts,
        "updated_at": ts,
    }))

    _count("Equipment", _seed_entity_if_absent(conn, "Equipment", "EQ-SC-MVSG-0007", {
        "equipment_id": "EQ-SC-MVSG-0007",
        "equipment_class": "MV_SWITCHGEAR",
        "description": "11 kV MV Switchgear Lineup with Incomer Conflict (SYNTHETIC)",
        "manufacturer": {"value": "SwitchGear-SYN", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S2-AR")]},
        "model": {"value": "SG11-3150", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S2-AR")]},
        "serial_number": {"value": "SN-SC-MVSG-0007", "epistemic_status": "OBSERVED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S2-VERIF")]},
        "recorded_location": {"value": "Site C Store 1", "epistemic_status": "OBSERVED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S2-VERIF")]},
        "recorded_project_id": "PRJ-SITE-C",
        "specification_id": "SPEC-SC-0007",
        "asset_record_ids": ["AR-S2-001"],
        "identification_status": "IDENTITY_CORROBORATED",
        "existence_status": "VERIFIED",
        "record_status": "ACTIVE",
        "record_version": 1,
        "data_origin": "SYNTHETIC",
        "created_at": ts,
        "updated_at": ts,
    }))

    _count("Equipment", _seed_entity_if_absent(conn, "Equipment", "EQ-SE-GEN-0003", {
        "equipment_id": "EQ-SE-GEN-0003",
        "equipment_class": "DIESEL_GENERATOR",
        "description": "2500 kVA Standby Diesel Generator (SYNTHETIC)",
        "manufacturer": {"value": "GenPower-SYN", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S3-AR")]},
        "model": {"value": "GP-2500", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S3-AR")]},
        "serial_number": {"value": "SN-SE-GEN-0003", "epistemic_status": "OBSERVED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S3-VERIF")]},
        "recorded_location": {"value": "Site E Equipment Yard", "epistemic_status": "OBSERVED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S3-VERIF")]},
        "recorded_project_id": "PRJ-SITE-E",
        "specification_id": "SPEC-SE-0003",
        "asset_record_ids": ["AR-S3-001"],
        "identification_status": "IDENTITY_CORROBORATED",
        "existence_status": "VERIFIED",
        "record_status": "ACTIVE",
        "record_version": 1,
        "data_origin": "SYNTHETIC",
        "created_at": ts,
        "updated_at": ts,
    }))

    # ---------------- ASSET RECORDS ----------------
    asset_records = [
        {
            "asset_record_id": "AR-S1-014", "record_type": "ASSET_REGISTER", "source_system": "ERP-SYN",
            "source_document_id": "DOC-S1-AR", "source_row_ref": "row:1",
            "raw_fields": {"manufacturer": "SwitchGear-SYN", "model": "SG11-3150", "serial_number": "SN-SB-MVSG-0001", "tag_number": "MV-SWG-B01"},
            "recorded_status": "SURPLUS", "recorded_location": "Site B electrical warehouse", "recorded_custodian": "Synthetic EPC B",
            "recorded_project_id": "PRJ-SITE-B", "last_updated_in_source": "2026-10-15T10:00:00Z",
            "equipment_id": "EQ-SB-MVSG-0001", "mapping_basis": ["SERIAL_MATCH"], "quality_flags": ["DUPLICATE"],
            "ingested_at": ts, "evidence_tier": "T3",
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "asset_record_id": "AR-S1-WH03", "record_type": "WAREHOUSE", "source_system": "WMS-SYN",
            "source_document_id": "DOC-S1-WH", "source_row_ref": "row:1",
            "raw_fields": {"model": "SG11-3150", "serial_number": "SN-SB-MVSG-0001", "tag_number": "MV-SWG-B01"},
            "recorded_status": "SURPLUS", "recorded_location": "Site B yard store 2", "recorded_custodian": "Synthetic EPC B",
            "recorded_project_id": "PRJ-SITE-B", "last_updated_in_source": "2026-11-20T09:00:00Z",
            "equipment_id": "EQ-SB-MVSG-0001", "mapping_basis": ["SERIAL_MATCH"], "quality_flags": ["DUPLICATE", "CONTRADICTORY"],
            "ingested_at": ts, "evidence_tier": "T3",
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "asset_record_id": "AR-S1-PO07", "record_type": "PURCHASE_ORDER", "source_system": "PROC-SYN",
            "source_document_id": "DOC-S1-PO", "source_row_ref": "doc:1",
            "raw_fields": {"manufacturer": "SwitchGear-SYN", "model": "SG11-3150", "serial_number": "SN-SB-MVSG-0001"},
            "recorded_status": "SURPLUS", "recorded_location": "Site B electrical warehouse", "recorded_custodian": "Synthetic EPC B",
            "recorded_project_id": "PRJ-SITE-B", "last_updated_in_source": "2025-05-10T00:00:00Z",
            "equipment_id": "EQ-SB-MVSG-0001", "mapping_basis": ["SERIAL_MATCH"], "quality_flags": ["DUPLICATE"],
            "ingested_at": ts, "evidence_tier": "T3",
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "asset_record_id": "AR-S1-015", "record_type": "ASSET_REGISTER", "source_system": "ERP-SYN",
            "source_document_id": "DOC-S1-AR", "source_row_ref": "row:2",
            "raw_fields": {"manufacturer": "SwitchGear-SYN", "model": "SG11-3150", "serial_number": "SN-SB-MVSG-0002", "tag_number": "MV-SWG-B02"},
            "recorded_status": "SURPLUS", "recorded_location": "Site B electrical warehouse", "recorded_custodian": "Synthetic EPC B",
            "recorded_project_id": "PRJ-SITE-B", "last_updated_in_source": "2026-06-01T10:00:00Z",
            "equipment_id": "EQ-SB-MVSG-0002", "mapping_basis": ["SERIAL_MATCH"], "quality_flags": ["CONTRADICTORY"],
            "ingested_at": ts, "evidence_tier": "T3",
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "asset_record_id": "AR-S2-001", "record_type": "ASSET_REGISTER", "source_system": "ERP-SYN",
            "source_document_id": "DOC-S2-AR", "source_row_ref": "row:1",
            "raw_fields": {"manufacturer": "SwitchGear-SYN", "model": "SG11-3150", "serial_number": "SN-SC-MVSG-0007", "incomer_rating_a": 3150},
            "recorded_status": "SURPLUS", "recorded_location": "Site C Store 1", "recorded_custodian": "Synthetic EPC C",
            "recorded_project_id": "PRJ-SITE-C", "last_updated_in_source": "2026-11-01T00:00:00Z",
            "equipment_id": "EQ-SC-MVSG-0007", "mapping_basis": ["SERIAL_MATCH"], "quality_flags": [],
            "ingested_at": ts, "evidence_tier": "T3",
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "asset_record_id": "AR-S3-001", "record_type": "ASSET_REGISTER", "source_system": "ERP-SYN",
            "source_document_id": "DOC-S3-AR", "source_row_ref": "row:1",
            "raw_fields": {"manufacturer": "GenPower-SYN", "model": "GP-2500", "serial_number": "SN-SE-GEN-0003"},
            "recorded_status": "SURPLUS", "recorded_location": "Site E Equipment Yard", "recorded_custodian": "Synthetic EPC E",
            "recorded_project_id": "PRJ-SITE-E", "last_updated_in_source": "2026-11-05T00:00:00Z",
            "equipment_id": "EQ-SE-GEN-0003", "mapping_basis": ["SERIAL_MATCH"], "quality_flags": [],
            "ingested_at": ts, "evidence_tier": "T3",
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
    ]
    for ar in asset_records:
        _count("AssetRecord", _seed_entity_if_absent(conn, "AssetRecord", ar["asset_record_id"], ar))

    # ---------------- SPECIFICATIONS ----------------
    specs = [
        {
            "specification_id": "SPEC-SB-0001", "subject_type": "EQUIPMENT", "subject_id": "EQ-SB-MVSG-0001",
            "specificity": "UNIT_LEVEL",
            "attributes": [
                {"attribute_key": "rated_voltage_kv", "attr": {"value": 11, "unit": "kV", "epistemic_status": "OBSERVED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-VERIF")]}},
                {"attribute_key": "rated_busbar_current_a", "attr": {"value": 3150, "unit": "A", "epistemic_status": "OBSERVED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-VERIF")]}},
                {"attribute_key": "rated_short_circuit_ka", "attr": {"value": 40, "unit": "kA", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-FAT")]}},
                {"attribute_key": "short_circuit_duration_s", "attr": {"value": 3, "unit": "s", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-FAT")]}},
                {"attribute_key": "frequency_hz", "attr": {"value": 50, "unit": "Hz", "epistemic_status": "OBSERVED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-VERIF")]}},
                {"attribute_key": "communications_protocol", "attr": {"value": "IEC 61850", "unit": None, "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-FAT", -1)]}},
                {"attribute_key": "enclosure_ip_rating", "attr": {"value": "IP4X", "unit": None, "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-FAT")]}},
            ],
            "source_document_ids": ["DOC-S1-VERIF", "DOC-S1-FAT"],
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "specification_id": "SPEC-SC-0007", "subject_type": "EQUIPMENT", "subject_id": "EQ-SC-MVSG-0007",
            "specificity": "UNIT_LEVEL",
            "attributes": [
                {"attribute_key": "rated_voltage_kv", "attr": {"value": 11, "unit": "kV", "epistemic_status": "OBSERVED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S2-VERIF")]}},
                {"attribute_key": "rated_busbar_current_a", "attr": {"value": 3150, "unit": "A", "epistemic_status": "OBSERVED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S2-VERIF")]}},
                {"attribute_key": "incomer_breaker_rating_a", "attr": {"value": 2500, "unit": "A", "epistemic_status": "EXTRACTED", "verification_status": "CONFLICTING", "evidence_ids": [ev_id("DOC-S2-FAT")], "alternates": [
                    {"value": 3150, "unit": "A", "epistemic_status": "EXTRACTED", "verification_status": "CONFLICTING", "evidence_ids": [ev_id("DOC-S2-SLD")]},
                    {"value": 3150, "unit": "A", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S2-AR")]},
                ]}},
            ],
            "source_document_ids": ["DOC-S2-VERIF", "DOC-S2-FAT", "DOC-S2-SLD", "DOC-S2-AR"],
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "specification_id": "SPEC-SE-0003", "subject_type": "EQUIPMENT", "subject_id": "EQ-SE-GEN-0003",
            "specificity": "UNIT_LEVEL",
            "attributes": [
                {"attribute_key": "standby_rating_kva", "attr": {"value": 2500, "unit": "kVA", "epistemic_status": "OBSERVED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S3-VERIF")]}},
                {"attribute_key": "voltage_v", "attr": {"value": 415, "unit": "V", "epistemic_status": "OBSERVED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S3-VERIF")]}},
                {"attribute_key": "frequency_hz", "attr": {"value": 50, "unit": "Hz", "epistemic_status": "OBSERVED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S3-VERIF")]}},
            ],
            "source_document_ids": ["DOC-S3-VERIF", "DOC-S3-LOAD"],
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
    ]
    for sp in specs:
        _count("EquipmentSpecification", _seed_entity_if_absent(conn, "EquipmentSpecification", sp["specification_id"], sp))

    # ---------------- AVAILABILITY ----------------
    avails = [
        {
            "availability_id": "AVAIL-S1-0001", "equipment_id": "EQ-SB-MVSG-0001", "as_of": "2026-12-03T00:00:00Z",
            "identification_status": "IDENTITY_CORROBORATED",
            "identification_basis": [{"record_ref": "AR-S1-014", "tier": "T3", "attributes_matched": ["manufacturer", "model", "serial_number"]}],
            "existence": {"status": "VERIFIED", "verification_inspection_id": "INSP-S1-VERIF", "verified_by": "Synthetic Site Engineer B", "verified_at": "2026-11-24T11:30:00Z", "location_observed": "Site B yard store 2", "serial_observed": "SN-SB-MVSG-0001", "age_days_at_as_of": 9, "freshness_window_days": 30, "evidence_ids": [ev_id("DOC-S1-VERIF")]},
            "availability": {"status": "RELEASE_CONFIRMED", "reserved_elsewhere": "NO", "installed": "NO", "allocated_to_other_project": "NO", "custodian_release_confirmed": "YES", "custodian": "Synthetic EPC B", "evidence_ids": [ev_id("DOC-S1-REL")]},
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "availability_id": "AVAIL-S1-0002", "equipment_id": "EQ-SB-MVSG-0002", "as_of": "2026-12-03T00:00:00Z",
            "identification_status": "DOCUMENT_IDENTIFIED",
            "existence": {"status": "REFUTED", "evidence_ids": [ev_id("DOC-S1-HO2")]},
            "availability": {"status": "COMMITTED_ELSEWHERE", "installed": "YES", "evidence_ids": [ev_id("DOC-S1-HO2")]},
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "availability_id": "AVAIL-S2-0007", "equipment_id": "EQ-SC-MVSG-0007", "as_of": "2026-12-03T00:00:00Z",
            "identification_status": "IDENTITY_CORROBORATED",
            "existence": {"status": "VERIFIED", "verified_by": "Synthetic Site Engineer C", "verified_at": "2026-11-20T10:00:00Z", "location_observed": "Site C Store 1", "serial_observed": "SN-SC-MVSG-0007", "age_days_at_as_of": 13, "freshness_window_days": 30, "evidence_ids": [ev_id("DOC-S2-VERIF")]},
            "availability": {"status": "RELEASE_CONFIRMED", "reserved_elsewhere": "NO", "installed": "NO", "custodian_release_confirmed": "YES", "custodian": "Synthetic EPC C", "evidence_ids": [ev_id("DOC-S2-REL")]},
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "availability_id": "AVAIL-S3-0003", "equipment_id": "EQ-SE-GEN-0003", "as_of": "2026-12-03T00:00:00Z",
            "identification_status": "IDENTITY_CORROBORATED",
            "existence": {"status": "VERIFIED", "verified_by": "Synthetic Site Engineer E", "verified_at": "2026-11-18T10:30:00Z", "location_observed": "Site E Equipment Yard", "serial_observed": "SN-SE-GEN-0003", "age_days_at_as_of": 15, "freshness_window_days": 30, "evidence_ids": [ev_id("DOC-S3-VERIF")]},
            "availability": {"status": "RELEASE_CONFIRMED", "reserved_elsewhere": "NO", "installed": "NO", "custodian_release_confirmed": "YES", "custodian": "Synthetic EPC E", "evidence_ids": [ev_id("DOC-S3-REL")]},
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
    ]
    for av in avails:
        _count("EquipmentAvailability", _seed_entity_if_absent(conn, "EquipmentAvailability", av["availability_id"], av))

    # ---------------- INSPECTIONS & CONDITIONS ----------------
    inspections = [
        {
            "inspection_record_id": "INSP-S1-VERIF", "equipment_id": "EQ-SB-MVSG-0001", "inspection_type": "PHYSICAL_VERIFICATION",
            "performed_by": {"name": "Synthetic Site Engineer B", "role": "SITE_ENGINEER"}, "performed_at": "2026-11-24T11:30:00Z",
            "location": "Site B yard store 2", "serial_observed": "SN-SB-MVSG-0001", "result": "PASS", "signed": True,
            "source_document_id": "DOC-S1-VERIF", "evidence_ids": [ev_id("DOC-S1-VERIF")], "evidence_tier": "T1",
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "inspection_record_id": "INSP-S1-PRE", "equipment_id": "EQ-SB-MVSG-0001", "inspection_type": "PRE_REUSE",
            "performed_by": {"name": "Synthetic Electrical Inspector", "role": "ELECTRICAL_ENGINEER"}, "performed_at": "2026-11-25T14:00:00Z",
            "location": "Site B yard store 2", "serial_observed": "SN-SB-MVSG-0001", "result": "CONDITIONAL",
            "findings": [
                {"description": "Surface corrosion, panels 4 and 5", "severity": "MINOR", "status": "OPEN"},
                {"description": "Operating mechanism lubrication overdue, three breakers", "severity": "MAJOR", "status": "OPEN"},
                {"description": "Low insulation resistance, bus section 2", "severity": "MAJOR", "status": "OPEN"},
            ],
            "signed": True, "source_document_id": "DOC-S1-INSP", "evidence_ids": [ev_id("DOC-S1-INSP")], "evidence_tier": "T1",
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
    ]
    for insp in inspections:
        _count("InspectionRecord", _seed_entity_if_absent(conn, "InspectionRecord", insp["inspection_record_id"], insp))

    conditions = [
        {
            "condition_id": "COND-S1-0001", "equipment_id": "EQ-SB-MVSG-0001", "as_of": "2026-12-03T00:00:00Z",
            "lifecycle_state": "STORED_NEVER_INSTALLED", "readiness_classification": "REQUIRES_REFURBISHMENT",
            "defects": [
                {"description": "Surface corrosion, panels 4 and 5", "basis": "EVIDENCED", "evidence_ids": [ev_id("DOC-S1-INSP")]},
                {"description": "Operating mechanism lubrication overdue, three breakers", "basis": "EVIDENCED", "evidence_ids": [ev_id("DOC-S1-INSP")]},
                {"description": "Low insulation resistance, bus section 2", "basis": "EVIDENCED", "evidence_ids": [ev_id("DOC-S1-INSP")]},
            ],
            "refurbishment_scope": [{
                "defect_ref": "all three defects",
                "scope_description": "Clean and repaint, service mechanisms, clean bus section 2",
                "required_retest": ["insulation resistance", "partial discharge", "mechanical operation"],
                "documented_cost": {"value": 38000, "unit": "USD", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-SVC")]},
                "documented_duration": {"value": 3, "unit": "weeks", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-SVC")]},
            }],
            "warranty_report": {"warranty_documented": "YES", "expiry": "2027-05-31", "relocation_conditions_as_written": ["Relocation work must be performed or witnessed by a manufacturer-authorised engineer"], "evidence_ids": [ev_id("DOC-S1-WARR")]},
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "condition_id": "COND-S2-0007", "equipment_id": "EQ-SC-MVSG-0007", "as_of": "2026-12-03T00:00:00Z",
            "lifecycle_state": "STORED_NEVER_INSTALLED", "readiness_classification": "READY_FOR_REUSE",
            "defects": [], "refurbishment_scope": [],
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "condition_id": "COND-S3-0003", "equipment_id": "EQ-SE-GEN-0003", "as_of": "2026-12-03T00:00:00Z",
            "lifecycle_state": "STORED_NEVER_INSTALLED", "readiness_classification": "READY_FOR_REUSE",
            "defects": [], "refurbishment_scope": [],
            "warranty_report": {"warranty_documented": "YES", "relocation_conditions_as_written": ["Manufacturer must be notified of relocation"], "evidence_ids": [ev_id("DOC-S3-WARR")]},
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
    ]
    for cond in conditions:
        _count("EquipmentCondition", _seed_entity_if_absent(conn, "EquipmentCondition", cond["condition_id"], cond))

    # ---------------- OWNERSHIP & AUTHORIZATIONS ----------------
    ownerships = [
        {
            "ownership_record_id": "OWN-S1-0001", "equipment_id": "EQ-SB-MVSG-0001", "ownership_class": "OWNER_FURNISHED",
            "title_holder": {"value": "Synthetic Owner Ltd", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-OWNREC")]},
            "custodian": {"value": "Synthetic EPC B", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S1-OWNREC")]},
            "transfer_conditions": [{"condition_text": "Owner-furnished equipment may move between owner projects only with prior written consent", "citation": {"source_document_id": "DOC-S1-CONTRACT", "clause": "14.3"}, "evidence_ids": [ev_id("DOC-S1-CONTRACT")]}],
            "flags": ["WARRANTY"], "verification_status": "UNVERIFIED",
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "ownership_record_id": "OWN-S2-0007", "equipment_id": "EQ-SC-MVSG-0007", "ownership_class": "OWNER_FURNISHED",
            "title_holder": {"value": "Synthetic Owner Ltd", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S2-OWNREC")]},
            "verification_status": "UNVERIFIED",
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "ownership_record_id": "OWN-S3-0003", "equipment_id": "EQ-SE-GEN-0003", "ownership_class": "OWNER_FURNISHED",
            "title_holder": {"value": "Synthetic Owner Ltd", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id("DOC-S3-OWNREC")]},
            "transfer_conditions": [{"condition_text": "Owner-furnished equipment may not be removed or reassigned without owner's prior written consent", "citation": {"source_document_id": "DOC-S3-CONTRACT", "clause": "9.2"}, "evidence_ids": [ev_id("DOC-S3-CONTRACT")]}],
            "flags": ["WARRANTY"], "verification_status": "UNVERIFIED",
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
    ]
    for own in ownerships:
        _count("OwnershipRecord", _seed_entity_if_absent(conn, "OwnershipRecord", own["ownership_record_id"], own))

    auths = [
        {
            "authorization_id": "AUTH-S1-0001", "equipment_id": "EQ-SB-MVSG-0001", "from_project_id": "PRJ-SITE-B", "to_project_id": "PRJ-SITE-A",
            "required_approvers": [{"party": "Synthetic Owner Ltd", "role": "OWNER", "basis": "DOCUMENTED_REQUIREMENT", "basis_document_id": "DOC-S1-CONTRACT", "clause": "14.3"}],
            "approvals": [{"party": "Synthetic Owner Ltd", "status": "GRANTED", "document_id": "DOC-S1-CONSENT", "issued_at": "2026-11-30T10:00:00Z", "covers_equipment_id": "EQ-SB-MVSG-0001", "covers_project_id": "PRJ-SITE-A", "conditions": ["Relocation commissioning witnessed by a manufacturer-authorised service engineer"]}],
            "authorization_state": "AUTHORIZATION_RECORDED",
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "authorization_id": "AUTH-S2-0007", "equipment_id": "EQ-SC-MVSG-0007", "from_project_id": "PRJ-SITE-C", "to_project_id": "PRJ-SITE-A",
            "approvals": [{"party": "Synthetic Owner Ltd", "status": "GRANTED", "document_id": "DOC-S2-CONSENT", "issued_at": "2026-11-23T12:00:00Z", "covers_equipment_id": "EQ-SC-MVSG-0007", "covers_project_id": "PRJ-SITE-A"}],
            "authorization_state": "AUTHORIZATION_RECORDED",
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "authorization_id": "AUTH-S3-0003", "equipment_id": "EQ-SE-GEN-0003", "from_project_id": "PRJ-SITE-E", "to_project_id": "PRJ-SITE-D",
            "required_approvers": [
                {"party": "Synthetic Owner Ltd", "role": "OWNER", "basis": "DOCUMENTED_REQUIREMENT", "basis_document_id": "DOC-S3-CONTRACT", "clause": "9.2"},
                {"party": "Generator manufacturer", "role": "MANUFACTURER_WARRANTY", "basis": "QUESTION_FOR_REVIEW"},
            ],
            "approvals": [],
            "authorization_state": "APPROVAL_REQUIRED_NOT_OBTAINED",
            "next_approval_step": {"human_role": "OWNER_REPRESENTATIVE", "document_needed": "Signed owner consent naming EQ-SE-GEN-0003, PRJ-SITE-D and scope", "note": "DOC-S3-CONSENT-DRAFT is unsigned and DOC-S3-EMAIL is affiliation only."},
            "missing_documents": ["Owner's signed written consent to reassign EQ-SE-GEN-0003 from PRJ-SITE-E to PRJ-SITE-D"],
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
    ]
    for auth in auths:
        _count("TransferAuthorization", _seed_entity_if_absent(conn, "TransferAuthorization", auth["authorization_id"], auth))

    # ---------------- REQUIREMENTS ----------------
    reqs = [
        {
            "requirement_id": "REQ-S1-SITEA-MV", "project_id": "PRJ-SITE-A", "equipment_class": "MV_SWITCHGEAR", "quantity": 1,
            "items": [
                {"requirement_item_id": "REQI-S1-01", "attribute_key": "rated_voltage_kv", "operator": "EQ", "required_value": 11, "unit": "kV", "mandatory": True},
                {"requirement_item_id": "REQI-S1-02", "attribute_key": "rated_busbar_current_a", "operator": "GTE", "required_value": 3150, "unit": "A", "mandatory": True},
                {"requirement_item_id": "REQI-S1-03", "attribute_key": "rated_short_circuit_ka", "operator": "GTE", "required_value": 40, "unit": "kA", "mandatory": True},
                {"requirement_item_id": "REQI-S1-04", "attribute_key": "short_circuit_duration_s", "operator": "GTE", "required_value": 3, "unit": "s", "mandatory": True},
                {"requirement_item_id": "REQI-S1-05", "attribute_key": "frequency_hz", "operator": "EQ", "required_value": 50, "unit": "Hz", "mandatory": True},
                {"requirement_item_id": "REQI-S1-06", "attribute_key": "communications_protocol", "operator": "TEXT_MATCH", "required_value": "IEC 61850", "unit": None, "mandatory": True},
                {"requirement_item_id": "REQI-S1-07", "attribute_key": "enclosure_ip_rating", "operator": "TEXT_MATCH", "required_value": "IP4X", "unit": None, "mandatory": False},
            ],
            "required_on_site_date": "2027-06-30", "decision_by_date": "2026-12-17", "priority": "SCHEDULE",
            "engineering_signoff_required": True, "requirement_confirmed_by": "Synthetic Design Lead", "requirement_confirmed_at": "2026-11-02T09:00:00Z",
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": "2026-11-02T09:00:00Z", "updated_at": "2026-11-02T09:00:00Z",
        },
        {
            "requirement_id": "REQ-S2-SITEA-MV", "project_id": "PRJ-SITE-A", "equipment_class": "MV_SWITCHGEAR", "quantity": 1,
            "items": [
                {"requirement_item_id": "REQI-S2-01", "attribute_key": "rated_voltage_kv", "operator": "EQ", "required_value": 11, "unit": "kV", "mandatory": True},
                {"requirement_item_id": "REQI-S2-02", "attribute_key": "rated_busbar_current_a", "operator": "GTE", "required_value": 3150, "unit": "A", "mandatory": True},
                {"requirement_item_id": "REQI-S2-07", "attribute_key": "incomer_breaker_rating_a", "operator": "GTE", "required_value": 3150, "unit": "A", "mandatory": True},
            ],
            "required_on_site_date": "2027-06-30", "decision_by_date": "2026-12-17", "priority": "SCHEDULE",
            "engineering_signoff_required": True,
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
        {
            "requirement_id": "REQ-S3-SITED-GEN", "project_id": "PRJ-SITE-D", "equipment_class": "DIESEL_GENERATOR", "quantity": 1,
            "items": [
                {"requirement_item_id": "REQI-S3-01", "attribute_key": "standby_rating_kva", "operator": "GTE", "required_value": 2500, "unit": "kVA", "mandatory": True},
                {"requirement_item_id": "REQI-S3-02", "attribute_key": "voltage_v", "operator": "EQ", "required_value": 415, "unit": "V", "mandatory": True},
                {"requirement_item_id": "REQI-S3-03", "attribute_key": "frequency_hz", "operator": "EQ", "required_value": 50, "unit": "Hz", "mandatory": True},
            ],
            "required_on_site_date": "2027-05-31", "decision_by_date": "2026-12-17", "priority": "SCHEDULE",
            "engineering_signoff_required": True,
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        },
    ]
    for req in reqs:
        _count("ProjectRequirement", _seed_entity_if_absent(conn, "ProjectRequirement", req["requirement_id"], req))

    # ---------------- QUOTATIONS & DELIVERY SCHEDULES ----------------
    quotes = [
        ("QUO-S1-1", "SUP-ALPHA-SYN", "PRJ-SITE-A", "REQ-S1-SITEA-MV", 1240000, ["taxes", "freight", "installation"], "DELIV-S1-1", "DOC-S1-Q1", 40),
        ("QUO-S1-2", "SUP-BETA-SYN", "PRJ-SITE-A", "REQ-S1-SITEA-MV", 1185000, ["taxes", "installation", "commissioning"], "DELIV-S1-2", "DOC-S1-Q2", 44),
        ("QUO-S1-3", "SUP-GAMMA-SYN", "PRJ-SITE-A", "REQ-S1-SITEA-MV", 1310000, ["taxes"], "DELIV-S1-3", "DOC-S1-Q3", 38),
        ("QUO-S3-1", "SUP-GENSET-SYN", "PRJ-SITE-D", "REQ-S3-SITED-GEN", 485000, [], "DELIV-S3-1", "DOC-S3-Q1", 30),
    ]
    for qid, sup_id, pid, req_id, price, excl, deliv_id, doc_id, weeks in quotes:
        _count("SupplierQuotation", _seed_entity_if_absent(conn, "SupplierQuotation", qid, {
            "quotation_id": qid, "supplier_id": sup_id, "project_id": pid, "requirement_id": req_id,
            "issued_date": "2026-11-25", "valid_until": "2027-01-31", "currency": "USD",
            "line_items": [{"description": "Equipment supply (SYNTHETIC)", "quantity": 1, "line_total": {"value": price, "unit": "USD", "epistemic_status": "EXTRACTED", "verification_status": "UNVERIFIED", "evidence_ids": [ev_id(doc_id)]}}],
            "exclusions": excl, "delivery_schedule_id": deliv_id, "source_document_id": doc_id,
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        }))
        _count("DeliverySchedule", _seed_entity_if_absent(conn, "DeliverySchedule", deliv_id, {
            "delivery_schedule_id": deliv_id, "quotation_id": qid,
            "quoted_delivery": {"value": weeks, "unit": "WEEKS", "starting_event": "order and advance payment", "evidence_ids": [ev_id(doc_id)]},
            "predicted_lead_time": None,
            "record_version": 1, "data_origin": "SYNTHETIC", "created_at": ts, "updated_at": ts,
        }))

    return {"status": "ok", "counts": counts}
