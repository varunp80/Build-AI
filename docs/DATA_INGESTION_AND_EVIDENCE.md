# BuildCycle Data Ingestion & Evidence Specification

**Owner:** Developer 1  
**Supported MVP Formats:** CSV (`.csv`), JSON (`.json`), Markdown (`.md`)

---

## 1. Document Ingestion (`app/ingestion/ingestor.py`)

Documents are ingested either individually (`ingest_document`) or via a JSON manifest (`ingest_manifest`).
Each document records:
- `document_id` (canonical `DOC-...` ID)
- `doc_type` (Part 7 H2 classification)
- `document_version` (immutable once stored; re-ingesting same version + same hash is an idempotent no-op, while different hash raises `CONFLICT`)
- `content_hash` (SHA-256 hex digest of UTF-8 bytes)
- `issuer`, `issued_at`, `signed`, `observed_in_person`, `verifier`, `data_origin`

### Passage Extraction Rules
- **CSV:** One passage per data row with `location = {"sheet": "csv", "row": <1-based>}` and formatted `col: val | ...` text.
- **JSON:** Passages per top-level field or array item (`{"field": "..."}` or `{"row": <1-based>, "field": "$"}`).
- **Markdown:** Split on headings (`#`–`######`) with `{"clause": "<heading>", "char_start": ..., "char_end": ...}` chunks capped at 1400 chars (well within `Evidence.extracted_passage` maxLength 1500).

All passages are indexed automatically in SQLite FTS5 (`passages_fts`).

---

## 2. Document-Type-to-Evidence-Tier Mapping (Part 7 H2 + Patch P7)

Implemented in `app/evidence/tiers.py` (`classify_document_tier`). The **store alone** assigns `tier` and `reliability`; callers and agents cannot override or upgrade them.

| Registered `doc_type` | Tier | Reliability | Downgrade / Special Rule |
|---|---|---|---|
| `PHYSICAL_VERIFICATION_RECORD` | `T1` | `HIGH` | Requires named `verifier`, `issued_at`, `location`, `observed_serial`; otherwise downgraded to `T3` / `LOW` |
| `INSPECTION_REPORT` | `T1` | `HIGH` | Requires `observed_in_person=True`, named `verifier`, `issued_at`; else `T2` (`T3` if `signed=False`) |
| `FAT`, `SAT`, `ROUTINE_TEST`, `COMMISSIONING` | `T2` | `HIGH` | `signed=False` downgrades to `T3` / `LOW` |
| `MAINTENANCE_RECORD` | `T2` | `MEDIUM` | `signed=False` downgrades to `T3` / `LOW` |
| `STORAGE_LOG` | `T2` | `MEDIUM` | — |
| `DESIGN_SPECIFICATION`, `AS_BUILT_SLD` | `T2` | `HIGH` | — |
| `UNIT_DATASHEET`, `NAMEPLATE_RECORD` | `T2` | `HIGH` | Specificity `UNIT_LEVEL` |
| `MANUFACTURER_DATASHEET` | `T2` | `HIGH` | Specificity `MODEL_LEVEL` (never unit-level) |
| `CONTRACT`, `OWNERSHIP_RECORD`, `WARRANTY_TERMS`, `HANDOVER_CERTIFICATE`, `CUSTODIAN_LETTER` | `T2` | `HIGH` | — |
| `AUTHORIZATION_OR_CONSENT` | `T2` | `HIGH` | Must have `signed=True` and `issued_at`; otherwise stored as `DRAFT_DOCUMENT` (`T3` / `LOW`) |
| `QUOTATION`, `CARRIER_QUOTATION`, `SERVICE_ESTIMATE` | `T2` | `MEDIUM` | Validity date recorded |
| `ASSET_REGISTER_EXPORT`, `INVENTORY`, `WAREHOUSE_LIST`, `SURPLUS_LIST`, `PURCHASE_ORDER`, `DELIVERY_NOTE` | `T3` | `MEDIUM` | — |
| `DRAFT_DOCUMENT`, `EMAIL`, `MEETING_NOTE` | `T3` | `LOW` | Cannot support gate `PASS` |
| `USER_STATEMENT`, `DERIVED_OR_ESTIMATED` | `T4` | `LOW` | Cannot support gate `PASS` |
| *Unknown / unlisted `doc_type`* | `T4` | `LOW` | Conservative fallback with `assumption_note` flagged for confirmation |

---

## 3. Evidence Registration & Provenance (`app/evidence/service.py`)

`register_evidence(conn, document_id=..., location=...)`:
1. Validates `document_id` and `document_version` exist.
2. Computes canonical `location_hash` and checks `evidence` table for an existing record (idempotent return if found).
3. Retrieves the actual passage text from `passages` (rejects any caller-supplied `supplied_passage_text` or `supplied_tier` with `VALIDATION_ERROR`).
4. Mints a canonical `EV-...` ID via `store/ids.py`.
5. Assigns `evidence_tier`, `source_reliability`, `content_hash`, `data_origin`, `issuer`, `verifier` from the stored document version.
6. Sets `verification_status = "UNVERIFIED"` and validates against `#/$defs/Evidence`.

`search_passages` and `read_document_region` both invoke `register_evidence` internally so every returned passage is a schema-valid, store-registered `Evidence` object.

---

## 4. Deterministic Evidence Validation (`validate_evidence`)

For each `{evidence_id, attribute?, claimed_value?, unit?}` claim:
- `resolves`: `True` iff `evidence_id` exists in `evidence`.
- `hash_ok`: `True` iff stored `content_hash` matches `document_versions.content_hash`.
- `superseded`: `True` iff another `Evidence` record points to it via `supersedes_evidence_id` or its `verification_status == 'SUPERSEDED'`.
- `value_check`:
  - `NOT_CHECKED` if `claimed_value` is omitted/null.
  - `FOUND_IN_PASSAGE` if the numeric value (including vetted unit conversions such as `11000 V` ↔ `11 kV`, `3150 A` ↔ `3.15 kA`, `2500 kVA` ↔ `2.5 MVA`) or exact normalized text appears in `extracted_passage`.
  - `NOT_FOUND` if a numeric claim does not appear in the passage.
  - `NEEDS_REVIEW` when semantic interpretation of non-literal text is required.
