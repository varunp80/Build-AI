# BuildCycle Specification Changelog & Conflict Resolution Log

**Canonical Schema Version:** `1.1` (`https://buildcycle.example/schema/v1.1/bundle.json`)

---

## 1. Missing Source Documents Note

Upon repository inspection, the four specification files referenced in the assignment (`START_HERE.md`, `DEV_1_DATA_EVIDENCE_PROMPT.md`, `SHARED_CONTRACTS_AND_MANDATORY_PATCHES.md`, `INTEGRATION_PROTOCOL.md`) were not present as standalone files inside `c:\BuildCycle-Ai`, as they were provided directly in the assignment prompt pack. All specifications, verbatim Part 4–7 contracts, and mandatory patches P1–P9 from that authoritative pack were implemented verbatim.

---

## 2. Mandatory Shared-Contract Patches Applied (P1–P9)

| Patch | Change Applied | Implementation Location |
|---|---|---|
| **P1** | Added `quotation_ids` (`array` of `RecordId`) to `AgentRequest.properties` while keeping `additionalProperties: false` | `backend/app/schemas/buildcycle.schema.json`, `backend/app/models/agents.py` |
| **P2** | Added `elimination_reasons` (`array` of `GateId`) to `OptionAssessment.properties`; canonicalized as `[]` for non-eliminated tiers | `backend/app/schemas/buildcycle.schema.json`, `backend/app/models/decisions.py`, `backend/app/schemas/validator.py` |
| **P3** | Enforced option tiers (`CLEARED` requires all applicable gates + `C_COMMERCIAL == PASS`; `ELIMINATED` on any `FAIL`; `CONDITIONAL` otherwise with `>=1 UNRESOLVED`) | `backend/app/models/decisions.py`, `backend/app/schemas/validator.py` |
| **P4** | Preserved decision fallback constraints (`recommended_option_id` non-null only when tier is `CLEARED`; `REQUEST_HUMAN_APPROVAL` requires `proposed_action`) | `backend/app/models/decisions.py`, `backend/app/schemas/validator.py` |
| **P5** | Added `CompareSpecificationsOutput` with `alternates` array, `tier_used`, `specificity_used`, and `supersedes_evidence_id` on `Evidence` | `backend/app/schemas/buildcycle.schema.json`, `backend/app/models/decisions.py` |
| **P6** | Made `ConfidenceItem.checked` required boolean; enforced `checked=True` ↔ `best_evidence != None` and `checked=False` ↔ `best_evidence == None` | `backend/app/schemas/buildcycle.schema.json`, `backend/app/models/evidence.py`, `backend/app/schemas/validator.py` |
| **P7** | Implemented full Part 7 H2 document-type-to-tier mapping (`DRAFT_DOCUMENT` → `T3/LOW`, `EMAIL` → `T3/LOW`, conservative `T4/LOW` for unknown types) | `backend/app/evidence/tiers.py` |
| **P8** | Followed modular-monolith architecture, Part 5 F2/F5 tool contracts, and `1.1` bundle without inventing an extra Part 8 | `backend/app/` |
| **P9** | Implemented and tested cross-layer invariants (`P9_*` rules) in `validate_schema` (stateless and store-backed) | `backend/app/schemas/validator.py`, `backend/tests/` |

---

## 3. Documented Ambiguities & Conservative Design Choices

1. **Downgraded `PHYSICAL_VERIFICATION_RECORD` / unsigned test reports reliability:** H2 specifies downgrading incomplete `PHYSICAL_VERIFICATION_RECORD` and unsigned `FAT`/`SAT`/`ROUTINE_TEST`/`COMMISSIONING`/`MAINTENANCE_RECORD` to `T3`. Because H2 does not specify the downgraded reliability column explicitly, we conservatively assign `LOW` reliability alongside `T3`.
2. **Unknown `doc_type` fallback:** Any `doc_type` outside the H2 table is conservatively assigned `T4` / `LOW` with an `assumption_note` so it can never support a gate `PASS`.
3. **`passages` uniqueness across document versions:** Part 7 H4 DDL defined `UNIQUE (document_id, location_hash)` on `passages`. To support immutable multi-version document ingestion (`document_versions`) without losing v1 passages when v2 is ingested, `passages` uses `UNIQUE (document_id, document_version, location_hash)`.
4. **Frontend vs. Backend Contract Gap:** The existing frontend (`src/`) targets bulk construction materials (`Cement`, `Steel`, `Sand`, `Aggregate`, `Bricks`) and percentage scores, whereas the canonical backend contracts target serialized mission-critical equipment (`MV_SWITCHGEAR`, `DIESEL_GENERATOR`, etc.) and 4-gate + `C_COMMERCIAL` vector assessments. Per instructions, the frontend was preserved unchanged and the canonical contracts were not altered; Developer 3's API adapter layer should bridge or extend endpoints explicitly.

---

## 4. Compliance Audit Hardening (Post-Audit Targeted Fixes)

1. **`save_entity` `VERIFIED` write restriction (`backend/app/store/repositories/entity_repo.py`):** Only `caller="verification_service"` (invoked by `verification.py`) may introduce or modify a `VERIFIED` `Attr` or `OwnershipRecord.verification_status="VERIFIED"`. Every `VERIFIED` field is also verified against `verification_events` and `evidence` in SQLite (valid `HUMAN`/`T1_RECORD` actor, matching entity and value, and stored `T1` evidence for `T1_RECORD`).
2. **Strict G1 `EquipmentAvailability` invariant (`backend/app/schemas/validator.py`):** Store-backed `validate_schema` now rejects `G1_AVAILABILITY == PASS` if no `EquipmentAvailability` record exists in the store, or if the latest record lacks `existence.status == VERIFIED` and `availability.status == RELEASE_CONFIRMED`.
3. **Direct DB evidence-tier enforcement (`backend/app/schemas/validator.py`):** Store-backed `validate_schema` resolves every `evidence_id` on `PASS` dimensions in `OptionAssessment` directly against `evidence` / `documents` and rejects `PASS` when only `T3`/`T4` evidence is present or any `evidence_id` is unresolved, regardless of `confidence.caps_applied`.
