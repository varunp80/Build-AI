"""Shared test configuration and fixtures for BuildCycle.

Combines Dev 2 offline fixtures (in-memory store, synthetic documents) with
Dev 3 path configuration for deterministic tool tests.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Add src and backend to path for all tests
src_path = Path(__file__).parent.parent / "src"
backend_path = Path(__file__).parent.parent / "backend"
sys.path.insert(0, str(src_path))
sys.path.insert(0, str(backend_path))

# Dev 2 fixtures
from buildcycle.mcp_server.dispatcher import Dispatcher
from buildcycle.mcp_server.registry import register_dev2_tools
from buildcycle.store.documents import Document
from buildcycle.store.memory import InMemoryStore


class Env:
    """Test environment with store and dispatcher for Dev 2 agent tests."""
    def __init__(self, store: InMemoryStore, dispatcher: Dispatcher):
        self.store = store
        self.dispatcher = dispatcher
        self.ev: dict[str, str] = {}

    async def invoke(self, tool: str, args: dict, caller: str = "test_harness"):
        return await self.dispatcher.invoke(tool, args, caller=caller)


def _doc(store: InMemoryStore, document_id: str, doc_type: str, content: str, **kwargs) -> None:
    store.register_document(Document(document_id=document_id, doc_type=doc_type, content=content, **kwargs))


def _ev(store: InMemoryStore, document_id: str, key: str) -> str:
    return store.register_evidence(document_id, {"field": key})["evidence_id"]


def _attr(value, evidence_ids, *, unit=None, tier_status="UNVERIFIED", epistemic="EXTRACTED"):
    return {
        "value": value,
        "unit": unit,
        "epistemic_status": epistemic,
        "verification_status": tier_status,
        "evidence_ids": list(evidence_ids),
    }


def build_env(*, with_condition: bool = True) -> Env:
    """Build a complete test environment with synthetic equipment data."""
    store = InMemoryStore()

    # --- documents -----------------------------------------------------------
    _doc(
        store,
        "DOC-DS-001",
        "UNIT_DATASHEET",
        "ACME Transformer TX-100 rated 11 kV 1000 kVA serial SN-12345 tag T-001 location Warehouse A.",
        issuer="ACME",
        issued_at="2026-10-01T00:00:00Z",
        signed=True,
    )
    _doc(
        store,
        "DOC-PV-001",
        "PHYSICAL_VERIFICATION_RECORD",
        "Physical verification observed serial SN-12345 at Warehouse A on 2026-11-20.",
        verifier="J. Doe",
        issued_at="2026-11-20T00:00:00Z",
        observed_in_person=True,
        location_observed="Warehouse A",
        serial_observed="SN-12345",
        signed=True,
    )
    _doc(
        store,
        "DOC-CUST-001",
        "CUSTODIAN_LETTER",
        "The custodian confirms release of serial SN-12345 to the receiving project.",
        issuer="Warehouse Custodian",
        issued_at="2026-11-22T00:00:00Z",
        signed=True,
    )
    _doc(
        store,
        "DOC-OWN-001",
        "OWNERSHIP_RECORD",
        "Owner-furnished equipment. Title holder: Example Client. Transfer requires owner representative approval.",
        issuer="Example Client",
        issued_at="2026-09-01T00:00:00Z",
        signed=True,
    )
    _doc(
        store,
        "DOC-AUTH-001",
        "AUTHORIZATION_OR_CONSENT",
        "Transfer authorization granted by the owner representative to project PRJ-001 for serial SN-12345.",
        issuer="Example Client",
        issued_at="2026-11-25T00:00:00Z",
        issued=True,
        signed=True,
    )
    _doc(
        store,
        "DOC-INSP-001",
        "INSPECTION_REPORT",
        "Inspection report serial SN-12345: visual inspection passed, no defects found.",
        verifier="Site Inspector",
        issued_at="2026-11-18T00:00:00Z",
        observed_in_person=True,
        signed=True,
    )
    _doc(
        store,
        "DOC-MAINT-001",
        "MAINTENANCE_RECORD",
        "Maintenance record serial SN-12345: routine service completed.",
        issued_at="2026-11-10T00:00:00Z",
        signed=True,
    )
    _doc(
        store,
        "DOC-TEST-001",
        "ROUTINE_TEST",
        "Routine test record serial SN-12345: insulation resistance test passed.",
        issued_at="2026-11-12T00:00:00Z",
        signed=True,
    )
    _doc(
        store,
        "DOC-STOR-001",
        "STORAGE_LOG",
        "Storage log serial SN-12345: stored indoors at Warehouse A, dry conditions.",
        issued_at="2026-11-15T00:00:00Z",
        signed=True,
    )
    _doc(
        store,
        "DOC-QUO-001",
        "QUOTATION",
        "Quotation QUO-001: transformer unit price 100000 USD, freight 5000 USD, taxes 8000 USD, delivery 6 weeks.",
        issuer="Supplier One",
        issued_at="2026-11-01T00:00:00Z",
    )
    _doc(
        store,
        "DOC-SUP-001",
        "CONTRACT",
        "Supplier One certifications and prior performance records are on file.",
        issuer="Supplier One",
        issued_at="2026-10-01T00:00:00Z",
    )

    ev = {}
    for key, (doc_id, field) in {
        "manufacturer": ("DOC-DS-001", "manufacturer"),
        "model": ("DOC-DS-001", "model"),
        "serial": ("DOC-DS-001", "serial"),
        "tag": ("DOC-DS-001", "tag"),
        "location": ("DOC-DS-001", "location"),
        "physical": ("DOC-PV-001", "verification"),
        "custodian": ("DOC-CUST-001", "release"),
        "ownership": ("DOC-OWN-001", "title"),
        "authorization": ("DOC-AUTH-001", "approval"),
        "condition": ("DOC-INSP-001", "result"),
        "maintenance": ("DOC-MAINT-001", "service"),
        "test": ("DOC-TEST-001", "result"),
        "storage": ("DOC-STOR-001", "log"),
        "quote": ("DOC-QUO-001", "pricing"),
        "supplier": ("DOC-SUP-001", "certifications"),
    }.items():
        ev[key] = _ev(store, doc_id, field)

    # --- equipment + inventory records --------------------------------------
    equipment = {
        "equipment_id": "EQ-001",
        "equipment_class": "TRANSFORMER",
        "manufacturer": _attr("ACME", [ev["manufacturer"]]),
        "model": _attr("TX-100", [ev["model"]]),
        "serial_number": _attr("SN-12345", [ev["serial"]]),
        "tag_number": _attr("T-001", [ev["tag"]]),
        "recorded_location": _attr("Warehouse A", [ev["location"]]),
        "recorded_status": "IN_STORAGE",
        "ownership_record_ids": ["OWN-001"],
        "authorization_record_ids": ["AUTH-001"],
    }
    store.put_record("Equipment", "EQ-001", equipment)

    store.put_record(
        "AssetRecord",
        "AR-001",
        {
            "asset_record_id": "AR-001",
            "equipment_id": "EQ-001",
            "raw_fields": {
                "manufacturer": "ACME",
                "model": "TX-100",
                "serial_number": "SN-12345",
                "tag_number": "T-001",
            },
            "recorded_location": "Warehouse A",
            "recorded_status": "IN_STORAGE",
            "recorded_custodian": "Warehouse Custodian",
            "last_updated_in_source": "2026-11-01T00:00:00Z",
            "quality_flags": [],
        },
    )

    store.put_record(
        "EquipmentAvailability",
        "AVAIL-001",
        {
            "availability_id": "AVAIL-001",
            "equipment_id": "EQ-001",
            "existence": {
                "status": "VERIFIED",
                "evidence_ids": [ev["physical"]],
                "observed_at": "2026-11-20T00:00:00Z",
            },
            "availability": {
                "status": "RELEASE_CONFIRMED",
                "evidence_ids": [ev["custodian"]],
            },
        },
    )

    # --- condition records ---------------------------------------------------
    if with_condition:
        store.put_record(
            "EquipmentCondition",
            "COND-001",
            {
                "condition_id": "COND-001",
                "equipment_id": "EQ-001",
                "as_of": "2026-12-01T00:00:00Z",
                "lifecycle_state": "STORED_NEVER_INSTALLED",
                "readiness_classification": "READY_FOR_REUSE",
                "evidence_inventory": [],
                "defects": [],
                "refurbishment_scope": [],
                "warranty_report": {
                    "warranty_documented": "YES",
                    "start": "2025-01-01",
                    "expiry": "2027-01-01",
                    "relocation_conditions_as_written": [],
                    "evidence_ids": [ev["condition"]],
                },
                "records_missing": [],
            },
        )
    for idx, (inspection_type, eid) in enumerate(
        [
            ("INSPECTION_REPORT", ev["condition"]),
            ("MAINTENANCE_RECORD", ev["maintenance"]),
            ("TEST_RECORD", ev["test"]),
            ("STORAGE_RECORD", ev["storage"]),
        ],
        start=1,
    ):
        store.put_record(
            "InspectionRecord",
            f"INSP-{idx:03d}",
            {
                "inspection_record_id": f"INSP-{idx:03d}",
                "equipment_id": "EQ-001",
                "inspection_type": inspection_type,
                "performed_by": {"name": "Site Inspector", "role": "INSPECTOR"},
                "performed_at": "2026-11-18T00:00:00Z",
                "valid_until": "2027-05-18T00:00:00Z",
                "location": "Warehouse A",
                "serial_observed": "SN-12345",
                "result": "PASS",
                "findings": [],
                "signed": True,
                "source_document_id": "DOC-INSP-001",
                "evidence_ids": [eid],
                "evidence_tier": "T1",
            },
        )

    # --- ownership / authorization ------------------------------------------
    store.put_record(
        "OwnershipRecord",
        "OWN-001",
        {
            "ownership_record_id": "OWN-001",
            "equipment_id": "EQ-001",
            "ownership_class": "OWNER_FURNISHED",
            "title_holder": _attr("Example Client", [ev["ownership"]]),
            "custodian": _attr("Warehouse Custodian", [ev["custodian"]]),
            "third_party_interests": [],
            "transfer_conditions": [
                {
                    "condition_text": "Owner representative approval required before transfer.",
                    "evidence_ids": [ev["ownership"]],
                }
            ],
            "flags": [],
            "verification_status": "UNVERIFIED",
            "required_approvers": [{"role": "OWNER_REPRESENTATIVE", "required": True}],
            "evidence_ids": [ev["ownership"]],
        },
    )
    store.put_record(
        "TransferAuthorization",
        "AUTH-001",
        {
            "authorization_id": "AUTH-001",
            "equipment_id": "EQ-001",
            "from_project_id": "PRJ-000",
            "to_project_id": "PRJ-001",
            "scope": "TRANSFER",
            "required_approvers": [{"role": "OWNER_REPRESENTATIVE", "required": True}],
            "approvals": [
                {
                    "role": "OWNER_REPRESENTATIVE",
                    "status": "GRANTED",
                    "evidence_ids": [ev["authorization"]],
                }
            ],
            "authorization_state": "AUTHORIZATION_RECORDED",
            "missing_documents": [],
            "evidence_ids": [ev["authorization"]],
        },
    )

    # --- supplier / quotation ------------------------------------------------
    store.put_record(
        "Supplier",
        "SUP-001",
        {
            "supplier_id": "SUP-001",
            "name": "Supplier One",
            "certifications": ["ISO-9001"],
            "references": ["Project Alpha"],
            "prior_records": [{"project": "Project Beta"}],
            "financial_statements": True,
            "capacity_statements": True,
            "evidence_ids": [ev["supplier"]],
        },
    )
    store.put_record(
        "SupplierQuotation",
        "QUO-001",
        {
            "quotation_id": "QUO-001",
            "supplier_id": "SUP-001",
            "requirement_id": "REQ-001",
            "currency": "USD",
            "line_items": [
                {
                    "description": "Transformer",
                    "quantity": 1,
                    "unit_price": 100000.0,
                    "currency": "USD",
                    "category": "EQUIPMENT",
                    "epistemic_status": "EXTRACTED",
                    "evidence_ids": [ev["quote"]],
                }
            ],
            "commercial_terms": {
                "freight": {"amount": 5000.0, "currency": "USD", "evidence_ids": [ev["quote"]]},
                "taxes": {"amount": 8000.0, "currency": "USD", "evidence_ids": [ev["quote"]]},
                "warranty": "24 months",
                "payment_terms": "Net 30",
            },
            "delivery": {
                "value": 6,
                "unit": "WEEKS",
                "starting_event": "PURCHASE_ORDER",
                "as_written": "6 weeks from PO",
                "evidence_ids": [ev["quote"]],
            },
            "validity_until": "2027-06-01",
            "source_document_ids": ["DOC-QUO-001"],
            "evidence_ids": [ev["quote"]],
        },
    )

    dispatcher = Dispatcher()
    register_dev2_tools(dispatcher, store=store, model_call=lambda *a, **k: {})
    env = Env(store, dispatcher)
    env.ev = ev
    return env


@pytest.fixture
def env() -> Env:
    """Dev 2 test environment with populated in-memory store."""
    return build_env()


@pytest.fixture
def env_no_condition() -> Env:
    """Test environment without condition records."""
    return build_env(with_condition=False)


def request(agent_id: str, **overrides):
    """Build a valid AgentRequest for the given agent."""
    base = {
        "task_id": "11111111-1111-1111-1111-111111111111",
        "correlation_id": "22222222-2222-2222-2222-222222222222",
        "idempotency_key": f"idem-{agent_id}-0001",
        "agent_id": agent_id,
        "option_type": "REUSE",
        "equipment_ids": ["EQ-001"],
        "project_ids": ["PRJ-001"],
        "requirement_refs": [{"requirement_id": "REQ-001", "mandatory_item_ids": ["REQ-IT-001"]}],
        "quotation_ids": [],
        "specific_questions": [],
        "evidence_scope": ["DOC-DS-001", "DOC-PV-001"],
        "constraints": {"as_of_date": "2026-12-01"},
        "data_origin": "SYNTHETIC",
        "deadline_ms": 10000,
    }
    base.update(overrides)
    return base


# Dev 3 deterministic tool fixtures
@pytest.fixture
def deterministic_store():
    """In-memory store for deterministic tool tests."""
    from buildcycle.store.memory import InMemoryStore
    return InMemoryStore()


# Pytest configuration
pytest_plugins = []


def pytest_configure(config):
    """Register custom markers."""
    config.addinivalue_line("markers", "dev1: Dev 1 database/store tests")
    config.addinivalue_line("markers", "dev2: Dev 2 agent/MCP tests")
    config.addinivalue_line("markers", "dev3: Dev 3 deterministic/kernel tests")
    config.addinivalue_line("markers", "integration: Full integration tests")
    config.addinivalue_line("markers", "slow: Slow tests")