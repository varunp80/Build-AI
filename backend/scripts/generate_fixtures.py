"""Generate deterministic synthetic documents, manifest, and entities for Scenarios 1, 2, and 3.

All records are explicitly labelled SYNTHETIC per Part 6 and Data Origins policy.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"
DOCS_DIR = FIXTURES_DIR / "documents"


def _write_csv(path: Path, headers: list[str], rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        writer.writerows(rows)


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _write_md(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.strip() + "\n", encoding="utf-8")


def build_documents() -> list[dict]:
    manifest: list[dict] = []

    # ---------------- SCENARIO 1 ----------------
    _write_md(
        DOCS_DIR / "s1_req.md",
        """# Site A 11 kV MV Switchgear Design Specification (SYNTHETIC)

## Electrical Requirements
Project PRJ-SITE-A requires one (1) 11 kV MV switchgear lineup (50 Hz, 3150 A rated busbar current, 40 kA short-circuit rating for 3 s, IEC 61850 communications, IP4X enclosure) on site by 2027-06-30.

## Sign-off Policy
Engineering sign-off is mandatory for MV_SWITCHGEAR prior to energisation. Confirmed by Design Lead (Synthetic).""",
    )
    manifest.append({
        "document_id": "DOC-S1-REQ",
        "doc_type": "DESIGN_SPECIFICATION",
        "file": "documents/s1_req.md",
        "issuer": "Synthetic Design Lead",
        "issued_at": "2026-11-02",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_csv(
        DOCS_DIR / "s1_ar.csv",
        ["asset_record_id", "equipment_id", "manufacturer", "model", "serial_number", "tag_number", "recorded_status", "recorded_location", "recorded_custodian", "recorded_project_id", "last_updated"],
        [
            ["AR-S1-014", "EQ-SB-MVSG-0001", "SwitchGear-SYN", "SG11-3150", "SN-SB-MVSG-0001", "MV-SWG-B01", "SURPLUS", "Site B electrical warehouse", "Synthetic EPC B", "PRJ-SITE-B", "2026-10-15T10:00:00Z"],
            ["AR-S1-015", "EQ-SB-MVSG-0002", "SwitchGear-SYN", "SG11-3150", "SN-SB-MVSG-0002", "MV-SWG-B02", "SURPLUS", "Site B electrical warehouse", "Synthetic EPC B", "PRJ-SITE-B", "2026-06-01T10:00:00Z"],
        ],
    )
    manifest.append({
        "document_id": "DOC-S1-AR",
        "doc_type": "ASSET_REGISTER_EXPORT",
        "file": "documents/s1_ar.csv",
        "issuer": "Synthetic Site B Asset Control",
        "issued_at": "2026-10-15",
        "signed": None,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_csv(
        DOCS_DIR / "s1_wh.csv",
        ["asset_record_id", "serial_number", "tag_number", "recorded_status", "recorded_location", "recorded_custodian", "recorded_project_id", "last_updated"],
        [
            ["AR-S1-WH03", "SN-SB-MVSG-0001", "MV-SWG-B01", "STORED_SURPLUS", "Site B yard store 2", "Synthetic EPC B", "PRJ-SITE-B", "2026-11-20T09:00:00Z"],
        ],
    )
    manifest.append({
        "document_id": "DOC-S1-WH",
        "doc_type": "WAREHOUSE_LIST",
        "file": "documents/s1_wh.csv",
        "issuer": "Synthetic Warehouse Storekeeper",
        "issued_at": "2026-11-20",
        "signed": None,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_json(
        DOCS_DIR / "s1_po.json",
        {
            "asset_record_id": "AR-S1-PO07",
            "po_number": "PO-SYN-2025-007",
            "manufacturer": "SwitchGear-SYN",
            "model": "SG11-3150",
            "serial_number": "SN-SB-MVSG-0001",
            "project_id": "PRJ-SITE-B",
            "data_origin": "SYNTHETIC",
        },
    )
    manifest.append({
        "document_id": "DOC-S1-PO",
        "doc_type": "PURCHASE_ORDER",
        "file": "documents/s1_po.json",
        "issuer": "Synthetic Procurement B",
        "issued_at": "2025-05-10",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_json(
        DOCS_DIR / "s1_verif.json",
        {
            "equipment_id": "EQ-SB-MVSG-0001",
            "verified_by": "Synthetic Site Engineer B",
            "verified_at": "2026-11-24T11:30:00Z",
            "location": "Site B yard store 2",
            "serial_observed": "SN-SB-MVSG-0001",
            "nameplate": {"rated_voltage_kv": 11, "rated_busbar_current_a": 3150, "frequency_hz": 50},
            "data_origin": "SYNTHETIC",
        },
    )
    manifest.append({
        "document_id": "DOC-S1-VERIF",
        "doc_type": "PHYSICAL_VERIFICATION_RECORD",
        "file": "documents/s1_verif.json",
        "issuer": "Synthetic Site Operations B",
        "issued_at": "2026-11-24",
        "signed": True,
        "observed_in_person": True,
        "verifier": {"name": "Synthetic Site Engineer B", "role": "SITE_ENGINEER"},
        "location": "Site B yard store 2",
        "observed_serial": "SN-SB-MVSG-0001",
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s1_rel.md",
        """# Custodian Release Confirmation (SYNTHETIC)

## Release Statement
Synthetic EPC B confirms EQ-SB-MVSG-0001 (serial SN-SB-MVSG-0001) at Site B yard store 2 is not reserved for any Site B package and may be released in principle subject to owner consent.""",
    )
    manifest.append({
        "document_id": "DOC-S1-REL",
        "doc_type": "CUSTODIAN_LETTER",
        "file": "documents/s1_rel.md",
        "issuer": "Synthetic EPC B Custodian",
        "issued_at": "2026-11-26",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s1_fat.md",
        """# Factory Acceptance Test (FAT) Report — EQ-SB-MVSG-0001 (SYNTHETIC)

## Test Ratings
Unit serial SN-SB-MVSG-0001 passed FAT: rated short-circuit current 40 kA for 3 s, enclosure IP4X, shipping weight 16.8 t.

## Protection Relays
Relays fitted and factory tested with IEC 61850 communications module.""",
    )
    manifest.append({
        "document_id": "DOC-S1-FAT",
        "doc_type": "FAT",
        "file": "documents/s1_fat.md",
        "issuer": "SwitchGear-SYN Factory QA",
        "issued_at": "2025-11-12",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_json(
        DOCS_DIR / "s1_insp.json",
        {
            "equipment_id": "EQ-SB-MVSG-0001",
            "inspection_type": "PRE_REUSE",
            "inspector": "Synthetic Electrical Inspector",
            "inspected_at": "2026-11-25T14:00:00Z",
            "defects": [
                "Surface corrosion, panels 4 and 5",
                "Operating mechanism lubrication overdue, three breakers",
                "Low insulation resistance, bus section 2",
            ],
            "result": "CONDITIONAL",
            "data_origin": "SYNTHETIC",
        },
    )
    manifest.append({
        "document_id": "DOC-S1-INSP",
        "doc_type": "INSPECTION_REPORT",
        "file": "documents/s1_insp.json",
        "issuer": "Synthetic Inspection Services",
        "issued_at": "2026-11-25",
        "signed": True,
        "observed_in_person": True,
        "verifier": {"name": "Synthetic Electrical Inspector", "role": "ELECTRICAL_ENGINEER"},
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_csv(
        DOCS_DIR / "s1_store.csv",
        ["log_date", "equipment_id", "relative_humidity_pct", "note"],
        [
            ["2026-08-10", "EQ-SB-MVSG-0001", "84", "Humidity excursion recorded in yard store 2"],
            ["2026-09-14", "EQ-SB-MVSG-0001", "81", "Space heaters checked; enclosure condensation noted"],
        ],
    )
    manifest.append({
        "document_id": "DOC-S1-STORE",
        "doc_type": "STORAGE_LOG",
        "file": "documents/s1_store.csv",
        "issuer": "Synthetic Storekeeper B",
        "issued_at": "2026-09-15",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_json(
        DOCS_DIR / "s1_svc.json",
        {
            "supplier_id": "SUP-MFRSVC-SYN",
            "equipment_id": "EQ-SB-MVSG-0001",
            "scope": "Clean and repaint panels 4 and 5, service breaker mechanisms, clean bus section 2",
            "required_retest": ["insulation resistance", "partial discharge", "mechanical operation"],
            "cost_usd": 38000,
            "duration_weeks": 3,
            "valid_until": "2027-01-31",
            "data_origin": "SYNTHETIC",
        },
    )
    manifest.append({
        "document_id": "DOC-S1-SVC",
        "doc_type": "SERVICE_ESTIMATE",
        "file": "documents/s1_svc.json",
        "issuer": "SUP-MFRSVC-SYN",
        "issued_at": "2026-11-27",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s1_warr.md",
        """# Manufacturer Warranty Terms (SYNTHETIC)

## Coverage and Relocation
Warranty valid until 2027-05-31. Relocation work must be performed or witnessed by a manufacturer-authorised engineer.""",
    )
    manifest.append({
        "document_id": "DOC-S1-WARR",
        "doc_type": "WARRANTY_TERMS",
        "file": "documents/s1_warr.md",
        "issuer": "SwitchGear-SYN",
        "issued_at": "2025-11-15",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s1_engsign.md",
        """# Engineering Sign-off — EQ-SB-MVSG-0001 (SYNTHETIC)

## Acceptance
Synthetic Lead Electrical Engineer accepts EQ-SB-MVSG-0001 against PRJ-SITE-A requirement REQ-S1-SITEA-MV subject to post-refurbishment re-tests.""",
    )
    manifest.append({
        "document_id": "DOC-S1-ENGSIGN",
        "doc_type": "DESIGN_SPECIFICATION",
        "file": "documents/s1_engsign.md",
        "issuer": "Synthetic Electrical Engineer",
        "issued_at": "2026-11-29",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s1_contract.md",
        """# Owner-Furnished Equipment Contract Clauses (SYNTHETIC)

## Clause 14.3
Owner-furnished equipment may move between owner projects only with prior written consent from Synthetic Owner Ltd.""",
    )
    manifest.append({
        "document_id": "DOC-S1-CONTRACT",
        "doc_type": "CONTRACT",
        "file": "documents/s1_contract.md",
        "issuer": "Synthetic Owner Ltd",
        "issued_at": "2025-01-10",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_json(
        DOCS_DIR / "s1_ownrec.json",
        {
            "equipment_id": "EQ-SB-MVSG-0001",
            "ownership_class": "OWNER_FURNISHED",
            "title_holder": "Synthetic Owner Ltd",
            "custodian": "Synthetic EPC B",
            "data_origin": "SYNTHETIC",
        },
    )
    manifest.append({
        "document_id": "DOC-S1-OWNREC",
        "doc_type": "OWNERSHIP_RECORD",
        "file": "documents/s1_ownrec.json",
        "issuer": "Synthetic Owner Ltd",
        "issued_at": "2026-11-28",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s1_consent.md",
        """# Signed Owner Transfer Consent (SYNTHETIC)

## Consent Grant
Synthetic Owner Ltd grants consent on 2026-11-30 to transfer EQ-SB-MVSG-0001 from PRJ-SITE-B to PRJ-SITE-A including manufacturer-authorised refurbishment, conditioned on witnessing by a manufacturer-authorised service engineer.""",
    )
    manifest.append({
        "document_id": "DOC-S1-CONSENT",
        "doc_type": "AUTHORIZATION_OR_CONSENT",
        "file": "documents/s1_consent.md",
        "issuer": "Synthetic Owner Ltd",
        "issued_at": "2026-11-30T10:00:00Z",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s1_ho2.md",
        """# Handover Certificate — Hall 2 Switchgear (SYNTHETIC)

## Energisation Record
EQ-SB-MVSG-0002 (serial SN-SB-MVSG-0002) was installed and energised in Hall 2 at PRJ-SITE-B on 2026-06-10 and is in active service.""",
    )
    manifest.append({
        "document_id": "DOC-S1-HO2",
        "doc_type": "HANDOVER_CERTIFICATE",
        "file": "documents/s1_ho2.md",
        "issuer": "Synthetic Commissioning Team B",
        "issued_at": "2026-06-10",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    for idx, (doc_id, sup_id, price, weeks, excl) in enumerate([
        ("DOC-S1-Q1", "SUP-ALPHA-SYN", 1240000, 40, ["taxes", "freight", "installation"]),
        ("DOC-S1-Q2", "SUP-BETA-SYN", 1185000, 44, ["taxes", "installation", "commissioning"]),
        ("DOC-S1-Q3", "SUP-GAMMA-SYN", 1310000, 38, ["taxes"]),
    ], start=1):
        fname = f"s1_q{idx}.json"
        _write_json(
            DOCS_DIR / fname,
            {
                "quotation_id": f"QUO-S1-{idx}",
                "supplier_id": sup_id,
                "currency": "USD",
                "equipment_price": price,
                "quoted_delivery_weeks": weeks,
                "exclusions": excl,
                "data_origin": "SYNTHETIC",
            },
        )
        manifest.append({
            "document_id": doc_id,
            "doc_type": "QUOTATION",
            "file": f"documents/{fname}",
            "issuer": sup_id,
            "issued_at": "2026-11-25",
            "signed": True,
            "observed_in_person": False,
            "verifier": None,
            "data_origin": "SYNTHETIC",
            "document_version": "1",
        })

    # ---------------- SCENARIO 2 ----------------
    _write_csv(
        DOCS_DIR / "s2_ar.csv",
        ["asset_record_id", "equipment_id", "manufacturer", "model", "serial_number", "incomer_rating_a", "recorded_status", "recorded_location", "recorded_project_id"],
        [
            ["AR-S2-001", "EQ-SC-MVSG-0007", "SwitchGear-SYN", "SG11-3150", "SN-SC-MVSG-0007", "3150", "SURPLUS", "Site C Store 1", "PRJ-SITE-C"],
        ],
    )
    manifest.append({
        "document_id": "DOC-S2-AR",
        "doc_type": "ASSET_REGISTER_EXPORT",
        "file": "documents/s2_ar.csv",
        "issuer": "Synthetic Site C Asset Control",
        "issued_at": "2026-11-01",
        "signed": None,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_json(
        DOCS_DIR / "s2_verif.json",
        {
            "equipment_id": "EQ-SC-MVSG-0007",
            "verified_by": "Synthetic Site Engineer C",
            "verified_at": "2026-11-20T10:00:00Z",
            "location": "Site C Store 1",
            "serial_observed": "SN-SC-MVSG-0007",
            "nameplate": {"rated_voltage_kv": 11, "rated_busbar_current_a": 3150, "frequency_hz": 50},
            "data_origin": "SYNTHETIC",
        },
    )
    manifest.append({
        "document_id": "DOC-S2-VERIF",
        "doc_type": "PHYSICAL_VERIFICATION_RECORD",
        "file": "documents/s2_verif.json",
        "issuer": "Synthetic Site C Operations",
        "issued_at": "2026-11-20",
        "signed": True,
        "observed_in_person": True,
        "verifier": {"name": "Synthetic Site Engineer C", "role": "SITE_ENGINEER"},
        "location": "Site C Store 1",
        "observed_serial": "SN-SC-MVSG-0007",
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s2_rel.md",
        """# Site C Custodian Release Letter (SYNTHETIC)

## Release
EQ-SC-MVSG-0007 is unallocated and available for transfer to PRJ-SITE-A.""",
    )
    manifest.append({
        "document_id": "DOC-S2-REL",
        "doc_type": "CUSTODIAN_LETTER",
        "file": "documents/s2_rel.md",
        "issuer": "Synthetic EPC C Custodian",
        "issued_at": "2026-11-22",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s2_fat.md",
        """# FAT Report — EQ-SC-MVSG-0007 (SYNTHETIC)

## Incomer Breaker Rating (Page 6)
Incomer circuit breaker rated current measured at 2500 A. Short-circuit 40 kA for 3 s. IEC 61850 module fitted.""",
    )
    manifest.append({
        "document_id": "DOC-S2-FAT",
        "doc_type": "FAT",
        "file": "documents/s2_fat.md",
        "issuer": "SwitchGear-SYN Factory QA",
        "issued_at": "2025-12-01",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_json(
        DOCS_DIR / "s2_sld.json",
        {
            "equipment_id": "EQ-SC-MVSG-0007",
            "revision": "B",
            "dated": "2026-03-18",
            "incomer_breaker_rated_current_a": 3150,
            "supersedes_evidence_id": None,
            "data_origin": "SYNTHETIC",
        },
    )
    manifest.append({
        "document_id": "DOC-S2-SLD",
        "doc_type": "AS_BUILT_SLD",
        "file": "documents/s2_sld.json",
        "issuer": "Synthetic Design C",
        "issued_at": "2026-03-18",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_json(
        DOCS_DIR / "s2_insp.json",
        {
            "equipment_id": "EQ-SC-MVSG-0007",
            "inspection_type": "PRE_REUSE",
            "inspector": "Synthetic Inspector C",
            "inspected_at": "2026-11-21T09:00:00Z",
            "defects": [],
            "result": "PASS",
            "data_origin": "SYNTHETIC",
        },
    )
    manifest.append({
        "document_id": "DOC-S2-INSP",
        "doc_type": "INSPECTION_REPORT",
        "file": "documents/s2_insp.json",
        "issuer": "Synthetic Inspection Services",
        "issued_at": "2026-11-21",
        "signed": True,
        "observed_in_person": True,
        "verifier": {"name": "Synthetic Inspector C", "role": "ELECTRICAL_ENGINEER"},
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_json(
        DOCS_DIR / "s2_ownrec.json",
        {
            "equipment_id": "EQ-SC-MVSG-0007",
            "ownership_class": "OWNER_FURNISHED",
            "title_holder": "Synthetic Owner Ltd",
            "data_origin": "SYNTHETIC",
        },
    )
    manifest.append({
        "document_id": "DOC-S2-OWNREC",
        "doc_type": "OWNERSHIP_RECORD",
        "file": "documents/s2_ownrec.json",
        "issuer": "Synthetic Owner Ltd",
        "issued_at": "2026-11-22",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s2_consent.md",
        """# Signed Transfer Consent — EQ-SC-MVSG-0007 (SYNTHETIC)

## Consent
Synthetic Owner Ltd consents to transferring EQ-SC-MVSG-0007 from PRJ-SITE-C to PRJ-SITE-A.""",
    )
    manifest.append({
        "document_id": "DOC-S2-CONSENT",
        "doc_type": "AUTHORIZATION_OR_CONSENT",
        "file": "documents/s2_consent.md",
        "issuer": "Synthetic Owner Ltd",
        "issued_at": "2026-11-23T12:00:00Z",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_json(
        DOCS_DIR / "s2_freight.json",
        {
            "carrier": "Carrier-SYN",
            "cost_usd": 13000,
            "includes": ["rigging", "transit_insurance"],
            "transit_working_days": 10,
            "data_origin": "SYNTHETIC",
        },
    )
    manifest.append({
        "document_id": "DOC-S2-FREIGHT",
        "doc_type": "CARRIER_QUOTATION",
        "file": "documents/s2_freight.json",
        "issuer": "Carrier-SYN",
        "issued_at": "2026-11-24",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    # ---------------- SCENARIO 3 ----------------
    _write_csv(
        DOCS_DIR / "s3_ar.csv",
        ["asset_record_id", "equipment_id", "manufacturer", "model", "serial_number", "recorded_status", "recorded_location", "recorded_project_id"],
        [
            ["AR-S3-001", "EQ-SE-GEN-0003", "GenPower-SYN", "GP-2500", "SN-SE-GEN-0003", "SURPLUS", "Site E Equipment Yard", "PRJ-SITE-E"],
        ],
    )
    manifest.append({
        "document_id": "DOC-S3-AR",
        "doc_type": "ASSET_REGISTER_EXPORT",
        "file": "documents/s3_ar.csv",
        "issuer": "Synthetic Site E Asset Control",
        "issued_at": "2026-11-05",
        "signed": None,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_json(
        DOCS_DIR / "s3_verif.json",
        {
            "equipment_id": "EQ-SE-GEN-0003",
            "verified_by": "Synthetic Site Engineer E",
            "verified_at": "2026-11-18T10:30:00Z",
            "location": "Site E Equipment Yard",
            "serial_observed": "SN-SE-GEN-0003",
            "nameplate": {"standby_rating_kva": 2500, "voltage_v": 415, "frequency_hz": 50, "phases": 3, "cooling": "RADIATOR"},
            "data_origin": "SYNTHETIC",
        },
    )
    manifest.append({
        "document_id": "DOC-S3-VERIF",
        "doc_type": "PHYSICAL_VERIFICATION_RECORD",
        "file": "documents/s3_verif.json",
        "issuer": "Synthetic Site E Operations",
        "issued_at": "2026-11-18",
        "signed": True,
        "observed_in_person": True,
        "verifier": {"name": "Synthetic Site Engineer E", "role": "SITE_ENGINEER"},
        "location": "Site E Equipment Yard",
        "observed_serial": "SN-SE-GEN-0003",
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s3_rel.md",
        """# Site E Custodian Release Letter (SYNTHETIC)

## Release
Custodian confirms EQ-SE-GEN-0003 is unused and available in principle.""",
    )
    manifest.append({
        "document_id": "DOC-S3-REL",
        "doc_type": "CUSTODIAN_LETTER",
        "file": "documents/s3_rel.md",
        "issuer": "Synthetic EPC E Custodian",
        "issued_at": "2026-11-19",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s3_load.md",
        """# Load-Bank Test Report — EQ-SE-GEN-0003 (SYNTHETIC)

## Test Summary
Load-bank test completed 2026-09-30 at 2500 kVA, 415 V, 50 Hz; 112 cumulative run hours; PASS.""",
    )
    manifest.append({
        "document_id": "DOC-S3-LOAD",
        "doc_type": "ROUTINE_TEST",
        "file": "documents/s3_load.md",
        "issuer": "Synthetic Testing Services",
        "issued_at": "2026-09-30",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_json(
        DOCS_DIR / "s3_insp.json",
        {
            "equipment_id": "EQ-SE-GEN-0003",
            "inspection_type": "PRE_REUSE",
            "inspector": "Synthetic Mechanical Inspector E",
            "inspected_at": "2026-11-19T09:00:00Z",
            "defects": [],
            "result": "PASS",
            "data_origin": "SYNTHETIC",
        },
    )
    manifest.append({
        "document_id": "DOC-S3-INSP",
        "doc_type": "INSPECTION_REPORT",
        "file": "documents/s3_insp.json",
        "issuer": "Synthetic Inspection Services",
        "issued_at": "2026-11-19",
        "signed": True,
        "observed_in_person": True,
        "verifier": {"name": "Synthetic Mechanical Inspector E", "role": "SITE_ENGINEER"},
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s3_maint.md",
        """# Maintenance Record — EQ-SE-GEN-0003 (SYNTHETIC)

## Service Log
Serviced 2026-08-14; coolant, oil and filters checked; preservation maintained.""",
    )
    manifest.append({
        "document_id": "DOC-S3-MAINT",
        "doc_type": "MAINTENANCE_RECORD",
        "file": "documents/s3_maint.md",
        "issuer": "Synthetic Maintenance Team",
        "issued_at": "2026-08-14",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s3_engsign.md",
        """# Engineering Sign-off — EQ-SE-GEN-0003 (SYNTHETIC)

## Acceptance
Synthetic Lead Electrical Engineer accepts EQ-SE-GEN-0003 against REQ-S3-SITED-GEN.""",
    )
    manifest.append({
        "document_id": "DOC-S3-ENGSIGN",
        "doc_type": "DESIGN_SPECIFICATION",
        "file": "documents/s3_engsign.md",
        "issuer": "Synthetic Electrical Engineer",
        "issued_at": "2026-11-21",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s3_warr.md",
        """# Generator Warranty Terms (SYNTHETIC)

## Relocation Notice
Manufacturer must be notified of relocation prior to commissioning.""",
    )
    manifest.append({
        "document_id": "DOC-S3-WARR",
        "doc_type": "WARRANTY_TERMS",
        "file": "documents/s3_warr.md",
        "issuer": "GenPower-SYN",
        "issued_at": "2025-10-01",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s3_contract.md",
        """# Owner Contract — Site E Generator (SYNTHETIC)

## Clause 9.2
Owner-furnished equipment may not be removed from the project or reassigned without the owner's prior written consent.""",
    )
    manifest.append({
        "document_id": "DOC-S3-CONTRACT",
        "doc_type": "CONTRACT",
        "file": "documents/s3_contract.md",
        "issuer": "Synthetic Owner Ltd",
        "issued_at": "2025-04-01",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_json(
        DOCS_DIR / "s3_ownrec.json",
        {
            "equipment_id": "EQ-SE-GEN-0003",
            "ownership_class": "OWNER_FURNISHED",
            "title_holder": "Synthetic Owner Ltd",
            "data_origin": "SYNTHETIC",
        },
    )
    manifest.append({
        "document_id": "DOC-S3-OWNREC",
        "doc_type": "OWNERSHIP_RECORD",
        "file": "documents/s3_ownrec.json",
        "issuer": "Synthetic Owner Ltd",
        "issued_at": "2026-11-20",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s3_email.md",
        """# Email — Corporate Affiliation Note (SYNTHETIC)

## Body
Both projects Site D and Site E sit within Group X, so someone mentioned moving the generator shouldn't be an issue.""",
    )
    manifest.append({
        "document_id": "DOC-S3-EMAIL",
        "doc_type": "EMAIL",
        "file": "documents/s3_email.md",
        "issuer": "Synthetic Project Coordinator",
        "issued_at": "2026-11-26",
        "signed": False,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_md(
        DOCS_DIR / "s3_consent_draft.md",
        """# DRAFT Transfer Consent Form — Unsigned (SYNTHETIC)

## Draft Text
DRAFT ONLY — Unsigned consent form for reassigning EQ-SE-GEN-0003 to PRJ-SITE-D.""",
    )
    manifest.append({
        "document_id": "DOC-S3-CONSENT-DRAFT",
        "doc_type": "DRAFT_DOCUMENT",
        "file": "documents/s3_consent_draft.md",
        "issuer": "Synthetic Owner Ltd (unsigned)",
        "issued_at": "2026-11-27",
        "signed": False,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_json(
        DOCS_DIR / "s3_freight.json",
        {
            "carrier": "HeavyHaul-SYN",
            "cost_usd": 21500,
            "includes": ["rigging"],
            "pickup_weeks": 1,
            "data_origin": "SYNTHETIC",
        },
    )
    manifest.append({
        "document_id": "DOC-S3-FREIGHT",
        "doc_type": "CARRIER_QUOTATION",
        "file": "documents/s3_freight.json",
        "issuer": "HeavyHaul-SYN",
        "issued_at": "2026-11-25",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_json(
        DOCS_DIR / "s3_q1.json",
        {
            "quotation_id": "QUO-S3-1",
            "supplier_id": "SUP-GENSET-SYN",
            "currency": "USD",
            "equipment_price": 485000,
            "quoted_delivery_weeks": 30,
            "data_origin": "SYNTHETIC",
        },
    )
    manifest.append({
        "document_id": "DOC-S3-Q1",
        "doc_type": "QUOTATION",
        "file": "documents/s3_q1.json",
        "issuer": "SUP-GENSET-SYN",
        "issued_at": "2026-11-25",
        "signed": True,
        "observed_in_person": False,
        "verifier": None,
        "data_origin": "SYNTHETIC",
        "document_version": "1",
    })

    _write_json(FIXTURES_DIR / "manifest.json", manifest)
    return manifest


if __name__ == "__main__":
    items = build_documents()
    print(f"Generated {len(items)} synthetic fixture documents and manifest.json")
