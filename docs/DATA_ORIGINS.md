# BuildCycle Data Origins & Synthetic Data Policy

## 1. Allowed `data_origin` Values

Every document, evidence record, entity record, agent result, and final recommendation carries an explicit `data_origin` tag from Part 4 E1:

- `SYNTHETIC`: Created for demonstration, testing, or scenario simulation. Never represents verified real-world equipment, suppliers, contracts, or inspections.
- `PUBLIC`: Publicly available manufacturer or standards reference data (not unit-level).
- `CLIENT`: Real client-supplied project, asset, or engineering data.

---

## 2. Synthetic Fixture Inventory (`backend/fixtures/`)

All files in `backend/fixtures/` carry `data_origin = "SYNTHETIC"`. Supplier names end in `-SYN` and all verifiers/inspectors are role-based synthetic personas.

| Artifact Category | Count | Scenarios Covered |
|---|---|---|
| Synthetic documents (`manifest.json` + `documents/*`) | 42 | S1 (19 docs), S2 (9 docs), S3 (14 docs) |
| Formats | CSV (5), JSON (18), Markdown (19) | Multi-format ingestion |
| Registered `Evidence` records (after fixture load) | 160 | All extracted passages |
| `Project` | 5 | `PRJ-SITE-A`, `PRJ-SITE-B`, `PRJ-SITE-C`, `PRJ-SITE-D`, `PRJ-SITE-E` |
| `Equipment` | 4 | `EQ-SB-MVSG-0001`, `EQ-SB-MVSG-0002`, `EQ-SC-MVSG-0007`, `EQ-SE-GEN-0003` |
| `AssetRecord` | 6 | `AR-S1-014`, `AR-S1-WH03`, `AR-S1-PO07`, `AR-S1-015`, `AR-S2-001`, `AR-S3-001` |
| `EquipmentSpecification` | 3 | `SPEC-SB-0001`, `SPEC-SC-0007`, `SPEC-SE-0003` |
| `EquipmentAvailability` | 4 | `AVAIL-S1-0001`, `AVAIL-S1-0002`, `AVAIL-S2-0007`, `AVAIL-S3-0003` |
| `InspectionRecord` | 2 | `INSP-S1-VERIF`, `INSP-S1-PRE` |
| `EquipmentCondition` | 3 | `COND-S1-0001`, `COND-S2-0007`, `COND-S3-0003` |
| `OwnershipRecord` | 3 | `OWN-S1-0001`, `OWN-S2-0007`, `OWN-S3-0003` |
| `TransferAuthorization` | 3 | `AUTH-S1-0001`, `AUTH-S2-0007`, `AUTH-S3-0003` |
| `ProjectRequirement` | 3 | `REQ-S1-SITEA-MV`, `REQ-S2-SITEA-MV`, `REQ-S3-SITED-GEN` |
| `Supplier` | 5 | `SUP-ALPHA-SYN`, `SUP-BETA-SYN`, `SUP-GAMMA-SYN`, `SUP-MFRSVC-SYN`, `SUP-GENSET-SYN` |
| `SupplierQuotation` | 4 | `QUO-S1-1`, `QUO-S1-2`, `QUO-S1-3`, `QUO-S3-1` |
| `DeliverySchedule` | 4 | `DELIV-S1-1`, `DELIV-S1-2`, `DELIV-S1-3`, `DELIV-S3-1` |
| `VerificationEvent` | 1 | T1 physical verification on `EQ-SB-MVSG-0001.serial_number` |

---

## 3. Enforcement Rules

1. `FinalRecommendation` must include `"SYNTHETIC"` in `data_origins_present` whenever any synthetic record contributed, and `synthetic_data_notice` must be non-null (enforced by JSON Schema `allOf` and `validate_schema` invariant `P9_SYNTHETIC_LABELLING`).
2. `no_action_authorised` is constrained to `const: true`.
3. Existing frontend mock data in `src/data/mockData.js` is likewise synthetic demo data (`demoMode: true`).
