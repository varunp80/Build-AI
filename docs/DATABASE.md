# BuildCycle Database Architecture

**Owner:** Developer 1 (Data, Evidence & Foundational Services)  
**Engine:** SQLite 3 (MVP modular-monolith persistence; future PostgreSQL-compatible via repository boundary)  
**Schema Version:** `1.1` (`001_initial.sql`)

---

## 1. Connection & Concurrency Configuration

Connections are created via `app.database.connect_sqlite(db_path)` with:
- `PRAGMA foreign_keys = ON;`
- `PRAGMA busy_timeout = 5000;`
- `PRAGMA journal_mode = WAL;` and `PRAGMA synchronous = NORMAL;` (for file-backed databases)
- `isolation_level = None` with explicit `BEGIN` / `BEGIN IMMEDIATE` / `SAVEPOINT` transactions managed by `app.database.transaction`.

---

## 2. Schema & Tables (`backend/migrations/001_initial.sql`)

| Table / View | Purpose | Immutability / Constraints |
|---|---|---|
| `schema_migrations` | Tracks applied SQL migrations | `version PRIMARY KEY` |
| `id_sequences` | Transactional sequence counters for `store/ids.py` | `prefix PRIMARY KEY` |
| `documents` | Latest registered document metadata & H2 tier | `tier IN ('T1','T2','T3','T4')`, `data_origin IN ('SYNTHETIC','PUBLIC','CLIENT')` |
| `document_versions` | Append-only archive of every ingested document version | PK `(document_id, document_version)`, `NO UPDATE` / `NO DELETE` triggers |
| `passages` | Extracted text passages indexed by `(document_id, document_version, location_hash)` | `UNIQUE (document_id, document_version, location_hash)` |
| `passages_fts` | SQLite FTS5 virtual table synced to `passages` | Synced via `AFTER INSERT/UPDATE/DELETE` triggers |
| `evidence` | Registered `Evidence` records (`body_json`) | `UNIQUE (document_id, document_version, location_hash)`, `NO UPDATE` / `NO DELETE` triggers |
| `entities` | Append-only versioned entity store (`Project`, `Equipment`, `AssetRecord`, `EquipmentSpecification`, `EquipmentAvailability`, `InspectionRecord`, `EquipmentCondition`, `OwnershipRecord`, `TransferAuthorization`, `ProjectRequirement`, `Supplier`, `SupplierQuotation`, `DeliverySchedule`, etc.) | PK `(entity_type, entity_id, record_version)`, `NO UPDATE` / `NO DELETE` triggers |
| `entities_current` | SQL view returning the highest `record_version` per `(entity_type, entity_id)` | Read-only view |
| `verification_events` | Append-only log of human and T1 verification events | `NO UPDATE` / `NO DELETE` triggers |
| `proposed_updates` | Audit log of all `ProposedUpdate` submissions & store dispositions | `disposition` CHECK constraint |
| `handoffs` | Persistent human-review `HandoffRequest` queue | Partial index `handoffs_open_dedupe` on `(dedupe_key) WHERE status IN ('OPEN','IN_PROGRESS')` |
| `agent_runs` | Append-only log of specialist agent calls | `UNIQUE (agent_id, idempotency_key)` |
| `computations` | Persisted `CostScheduleResult` outputs | `computation_id PRIMARY KEY` |
| `tool_calls` | Audit log of every tool call (`caller`, `tool`, `args_hash`, `status`, `duration_ms`) | Indexed on `(caller, tool)` and `orchestration_run_id` |
| `orchestration_runs` | Top-level orchestrator execution log | `orchestration_run_id PRIMARY KEY` |

---

## 3. Initialization & Migrations

```python
from app.database import init_db, get_applied_migrations

conn = init_db("backend/data/buildcycle.db")
print(get_applied_migrations(conn))
```

Or via the `BuildCycleStore` facade:

```python
from app.services import BuildCycleStore

store = BuildCycleStore("backend/data/buildcycle.db")
```

---

## 4. Key Integrity Rules

1. **Append-only protections:** SQLite `BEFORE UPDATE` and `BEFORE DELETE` triggers raise `ABORT ('append-only')` on `entities`, `evidence`, `document_versions`, and `verification_events`.
2. **ID generation:** Only `app/store/ids.py` (`mint_id`) mints canonical IDs using `id_sequences` inside an immediate transaction. Agent callers (`caller.startswith("agent:")`) are rejected.
3. **No agent-to-agent calls invariant:** `app/audit/service.py` blocks agent callers from invoking agent or orchestrator-only tools before logging, ensuring:
   ```sql
   SELECT 1 FROM tool_calls
   WHERE caller LIKE 'agent:%'
     AND tool IN (
       'discover_assets', 'assess_interoperability', 'assess_condition',
       'assess_transfer_authorization', 'analyse_procurement', 'orchestrate_equipment_decision'
     );
   ```
   always returns zero rows.
