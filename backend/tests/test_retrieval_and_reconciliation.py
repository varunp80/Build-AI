"""Tests for retrieval (get_record, search_records, search_passages, read_document_region) and reconcile_inventory."""

from __future__ import annotations

import pytest

from app.ingestion.fixtures import load_synthetic_fixtures
from app.models.enums import ErrorCode
from app.store.errors import BuildCycleError
from app.store.services import BuildCycleStore


def test_retrieval_services_and_pagination():
    store = BuildCycleStore(":memory:")
    try:
        load_synthetic_fixtures(store.conn)

        # get_record valid & verification_summary
        eq1 = store.get_record("Equipment", "EQ-SB-MVSG-0001")
        assert eq1["record"]["equipment_id"] == "EQ-SB-MVSG-0001"
        assert "serial_number" in eq1["verification_summary"]["verified_fields"]

        # get_record missing -> UNKNOWN_ENTITY
        with pytest.raises(BuildCycleError) as exc:
            store.get_record("Equipment", "EQ-DOES-NOT-EXIST")
        assert exc.value.error_code == ErrorCode.UNKNOWN_ENTITY

        # search_records with excluded_project_ids and pagination
        page1 = store.search_records(
            "Equipment",
            filters={"equipment_class": "MV_SWITCHGEAR", "excluded_project_ids": ["PRJ-SITE-A"]},
            limit=2,
        )
        assert len(page1["records"]) == 2
        assert page1["total_estimate"] == 3
        assert page1["next_cursor"] is not None

        page2 = store.search_records(
            "Equipment",
            filters={"equipment_class": "MV_SWITCHGEAR", "excluded_project_ids": ["PRJ-SITE-A"]},
            limit=2,
            cursor=page1["next_cursor"],
        )
        assert len(page2["records"]) == 1
        assert page2["next_cursor"] is None

        # Invalid filter rejected
        with pytest.raises(BuildCycleError) as exc_filt:
            store.search_records("Equipment", filters={"bogus_filter": "x"})
        assert exc_filt.value.error_code == ErrorCode.VALIDATION_ERROR

        # search_passages across Scenario 1 documents
        sp = store.search_passages(["DOC-S1-FAT", "DOC-S1-CONSENT"], "IEC 61850")
        assert len(sp["passages"]) >= 1
        assert sp["passages"][0]["source_document_id"] == "DOC-S1-FAT"
    finally:
        store.close()


def test_reconcile_inventory_duplicates_conflicts_and_gaps():
    store = BuildCycleStore(":memory:")
    try:
        load_synthetic_fixtures(store.conn)

        # Reconcile Scenario 1 AssetRecords
        res = store.reconcile_inventory(
            asset_record_ids=["AR-S1-014", "AR-S1-WH03", "AR-S1-PO07", "AR-S1-015"],
            stale_after_days=180,
            as_of="2026-12-03T00:00:00Z",
        )
        # AR-S1-014, AR-S1-WH03, AR-S1-PO07 share serial SN-SB-MVSG-0001 and conflict on recorded_location
        serial_clusters = [c for c in res["clusters"] if "serial_normalised" in c["matching_keys"]]
        assert len(serial_clusters) == 1
        c = serial_clusters[0]
        assert set(c["record_ids"]) == {"AR-S1-014", "AR-S1-WH03", "AR-S1-PO07"}
        assert c["relation"] == "CONTRADICTORY"
        assert any(cf["field"] == "recorded_location" for cf in c["conflicts"])

        # AR-S1-PO07 is from 2025-05-10 -> >180 days old -> stale
        assert "AR-S1-PO07" in res["stale_records"]

        # Add an unmapped & incomplete duplicate/near-duplicate pair
        store.save_entity("AssetRecord", {
            "asset_record_id": "AR-TEST-1",
            "record_type": "INVENTORY",
            "source_document_id": "DOC-S1-AR",
            "raw_fields": {"model": "X-900", "tag_number": "TAG-99", "serial_number": "SN-DUP-1"},
            "recorded_location": "Store 1",
            "recorded_status": "SURPLUS",
            "recorded_custodian": "EPC X",
            "equipment_id": None,
            "mapping_basis": ["UNMAPPED"],
            "ingested_at": "2026-12-03T00:00:00Z",
            "record_version": 1,
            "data_origin": "SYNTHETIC",
            "created_at": "2026-12-03T00:00:00Z",
            "updated_at": "2026-12-03T00:00:00Z",
        })
        store.save_entity("AssetRecord", {
            "asset_record_id": "AR-TEST-2",
            "record_type": "WAREHOUSE",
            "source_document_id": "DOC-S1-WH",
            "raw_fields": {"model": "X-900", "tag_number": "TAG-99", "serial_number": "sn dup 1"},
            "recorded_location": "Store 1",
            "recorded_status": "SURPLUS",
            "recorded_custodian": "EPC X",
            "equipment_id": None,
            "mapping_basis": ["UNMAPPED"],
            "ingested_at": "2026-12-03T00:00:00Z",
            "record_version": 1,
            "data_origin": "SYNTHETIC",
            "created_at": "2026-12-03T00:00:00Z",
            "updated_at": "2026-12-03T00:00:00Z",
        })
        res2 = store.reconcile_inventory(asset_record_ids=["AR-TEST-1", "AR-TEST-2"])
        assert any(cl["relation"] == "DUPLICATE" for cl in res2["clusters"])
        assert set(res2["unmapped_record_ids"]) == {"AR-TEST-1", "AR-TEST-2"}
    finally:
        store.close()
