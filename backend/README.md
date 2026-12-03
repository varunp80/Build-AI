# BuildCycle Backend — Developer 1 Foundation

Python backend foundation for **BuildCycle** (Data, Evidence & Foundational Services).

## Environment & Versions

- **Python:** 3.14.7 (compatible with Python `>=3.11`)
- **Dependencies (`backend/requirements.txt`):**
  - `pydantic>=2.10,<3.0` (verified with `2.14.4`)
  - `jsonschema>=4.23,<5.0` (verified with `4.26.0`)
  - `pytest>=8.3,<9.0` (verified with `8.4.2`)

## Setup

```powershell
cd c:\BuildCycle-Ai\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Initialize Database & Load Synthetic Fixtures

```powershell
.\.venv\Scripts\python.exe scripts\load_fixtures.py --db data\buildcycle.db
```

Running `load_fixtures.py` is idempotent: re-running skips already-seeded entity records and reuses identical document versions.

## Run Automated Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
```

## Quick Integration Example

```python
from app.services import BuildCycleStore
from app.ingestion.fixtures import load_synthetic_fixtures

store = BuildCycleStore(":memory:")
load_synthetic_fixtures(store.conn)

eq = store.get_record("Equipment", "EQ-SB-MVSG-0001")
recon = store.reconcile_inventory(asset_record_ids=["AR-S1-014", "AR-S1-WH03", "AR-S1-PO07"])
passages = store.search_passages(["DOC-S1-FAT"], "40 kA")
```

See `../docs/DEVELOPER_1.md`, `../docs/DATABASE.md`, `../docs/DATA_INGESTION_AND_EVIDENCE.md`, `../docs/DATA_ORIGINS.md`, and `../docs/SPEC_CHANGELOG.md` for full specifications.
