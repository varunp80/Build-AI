# BuildCycle - Equipment Reuse Decision System

BuildCycle is a multi-agent equipment reuse and procurement intelligence system for mission-critical OFCI (Owner-Furnished, Contractor-Installed) equipment. It evaluates reuse options against four independent critical gates and a commercial dimension, producing evidence-backed recommendations with explicit escalation paths.

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                      BuildCycle Backend                          │
├─────────────────────────────────────────────────────────────────┤
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐           │
│  │   Dev 1:     │  │   Dev 2:     │  │   Dev 3:     │           │
│  │  Data Layer  │  │ Agent Layer  │  │ Decision     │           │
│  │              │  │              │  │ Engine       │           │
│  │ • SQLite     │  │ • 5 Agents   │  │              │           │
│  │   Store      │  │ • LLM        │  │ • Kernel     │           │
│  │ • Evidence   │  │   Adapter    │  │ • Orchestrator│          │
│  │ • Verification│  │ • MCP Server │  │ • Deterministic│        │
│  │ • Reconciliation       │  │ • API        │           │
│  │ • Ingestion           │  │              │           │
│  │ • Audit               │  │              │           │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘           │
│         │                 │                 │                    │
│         └─────────────────┼─────────────────┘                    │
│                           ▼                                      │
│              ┌────────────────────────┐                          │
│              │   Unified Tool Layer   │                          │
│              │  (Deterministic Tools) │                          │
│              └────────────────────────┘                          │
└─────────────────────────────────────────────────────────────────┘
```

### Core Components

| Layer | Location | Responsibility |
|-------|----------|----------------|
| **Data Layer** | `backend/app/` | Canonical SQLite store, evidence tiering, verification, reconciliation, ingestion, audit |
| **Agent Layer** | `src/buildcycle/agents/`, `src/buildcycle/llm/`, `src/buildcycle/mcp_server/` | 5 specialist agents, LLM adapter, MCP JSON-RPC server |
| **Decision Engine** | `src/buildcycle/kernel/`, `src/buildcycle/deterministic/`, `src/buildcycle/orchestrator/` | Gate assignment, ranking, decision selection, recommendation building |
| **API** | `src/buildcycle/api/` | FastAPI read-only endpoints for frontend |
| **Contracts** | `src/buildcycle/models/`, `src/buildcycle/contracts/` | Shared Pydantic models for all layers |

### Four Reuse Gates (Cannot Be Compensated by Commercial Viability)

1. **G1 - Availability & Physical Existence**: Equipment must be physically verified to exist and be available for release
2. **G2 - Technical Interoperability**: Equipment must meet mandatory technical requirements on unit-level evidence
3. **G3 - Equipment Condition & Reuse Readiness**: Condition assessed from inspection/maintenance/test records
4. **G4 - Ownership & Transfer Authorization**: Transfer conditions and approvals must be documented

### Commercial Dimension (Separate)
- Cost and schedule computed by deterministic calculator
- Cannot override a FAIL on any critical gate
- Triggers human approval when exceeded

### Five Specialist Agents

1. **Discover Assets** (`discover_assets`) - Cross-site asset discovery and reconciliation
2. **Assess Interoperability** (`assess_interoperability`) - Technical requirement comparison
3. **Assess Condition** (`assess_condition`) - Equipment condition and reuse readiness
4. **Assess Transfer Authorization** (`assess_transfer_authorization`) - Ownership and transfer approvals
5. **Analyse Procurement** (`analyse_procurement`) - Quotation normalisation and commercial risk

## Quick Start

### Prerequisites
- Python 3.11+
- Git

### Installation

```powershell
# Clone and navigate
cd D:\KayaHackathon\BuildCycle-Integration

# Install in development mode with all dependencies
python -m pip install -e .[dev]

# Or install backend separately
cd backend && python -m pip install -e .[dev] && cd ..
```

### Running Tests

```powershell
# Run all tests
python -m pytest -q

# Run specific test suites
python -m pytest tests/ -q                    # Dev 2 agent/tool tests
python -m pytest backend/tests/ -q            # Dev 1 database/store tests
python -m pytest tests/test_deterministic.py -q  # Dev 3 deterministic tests
```

### Running the MCP Server (Dev 2)

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m buildcycle.mcp_server.server
```

### Running the API Server (Dev 3)

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m uvicorn buildcycle.api.main:app --host 0.0.0.0 --port 8000
```

### Using a Live LLM (Dev 2)

Set environment variables and pass a configured model to `register_dev2_tools`:

```powershell
$env:BUILDCYCLE_LLM_PROVIDER = "openai"
$env:BUILDCYCLE_LLM_MODEL = "gpt-4"
$env:BUILDCYCLE_LLM_API_KEY = "your-key"
```

Then in code:
```python
from buildcycle.llm.adapter import build_adapter, LLMConfig
from buildcycle.mcp_server.registry import register_dev2_tools

model_call = build_adapter(LLMConfig.from_env())
register_dev2_tools(dispatcher, store=store, model_call=model_call)
```

## Project Layout

```
BuildCycle-Integration/
├── backend/                    # Dev 1: Data Layer
│   ├── app/
│   │   ├── database/           # SQLite connection & migrations
│   │   ├── evidence/           # Evidence registration & validation
│   │   ├── handoffs/           # Handoff creation & tracking
│   │   ├── ingestion/          # Document & manifest ingestion
│   │   ├── models/             # Canonical Pydantic models (entities, evidence, decisions)
│   │   ├── reconciliation/     # Inventory reconciliation
│   │   ├── retrieval/          # Record search & passage search
│   │   ├── schemas/            # Schema validation
│   │   ├── store/              # Unified BuildCycleStore facade
│   │   ├── updates/            # Proposed updates with VERIFIED protection
│   │   ├── verification/       # Verification events
│   │   └── audit/              # Tool call audit & agent run persistence
│   ├── migrations/             # SQL migrations
│   └── tests/                  # Dev 1 tests
├── src/buildcycle/             # Dev 2 + Dev 3: Agent & Decision Layers
│   ├── agents/                 # 5 specialist agents + wrapper
│   ├── api/                    # FastAPI application
│   ├── contracts/              # Dev 2 working contract models
│   ├── deterministic/          # Dev 3 deterministic tools
│   ├── kernel/                 # Dev 3 decision engine (gates, ranking, selection)
│   ├── llm/                    # Dev 2 provider-neutral LLM adapter
│   ├── mcp_server/             # Dev 2 MCP dispatcher & registry
│   ├── models/                 # Dev 3 canonical models (core, evidence, agent, commercial)
│   ├── orchestrator/           # Dev 3 orchestration flow
│   ├── store/                  # Dev 2 in-memory reference store
│   └── tools/                  # Dev 2 deterministic tool implementations
├── prompts/                    # Agent prompts (master, SCB, per-agent)
├── docs/                       # Documentation
├── fixtures/                   # Test fixtures
└── tests/                      # Shared tests
```

## Documentation

| Document | Description |
|----------|-------------|
| `docs/AGENTS.md` | Agent wrapper pipeline, invariants, per-agent contracts |
| `docs/MCP_AND_TOOL_ACCESS.md` | Tool catalogue, schemas, allow-list matrix, MCP protocol |
| `docs/DEVELOPER_1.md` | Dev 1 completion report and handoff |
| `docs/DEVELOPER_2.md` | Dev 2 completion report and handoff |
| `docs/DEVELOPER_3.md` | Dev 3 completion report and handoff |
| `docs/VERIFICATION.md` | Test commands, results, and coverage |

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `BUILDCYCLE_DB_PATH` | SQLite database file path. On platforms with ephemeral disks, point this at a persistent volume. | `backend/data/buildcycle_app.db` |
| `BUILDCYCLE_SEED_WORKSPACE` | Seed the canonical synthetic workspace (PRJ-TX-RECV / PRJ-TX-SRC) on startup. | `true` |
| `PORT` | HTTP port for uvicorn. | `8000` |
| `BUILDCYCLE_CORS_ORIGINS` | Comma-separated allowed browser origins (include your production frontend URL). | See `main.py` defaults |
| `BUILDCYCLE_CORS_ORIGIN_REGEX` | Regex for dynamic preview domains. | `^https://.*\.vercel\.app$` |
| `BUILDCYCLE_LLM_PROVIDER` | LLM provider (`openai`, `mock`, `replay`). | `mock` |
| `BUILDCYCLE_LLM_MODEL` | Model name. | - |
| `BUILDCYCLE_LLM_API_KEY` | API key for live providers. | - |
| `BUILDCYCLE_LOG_LEVEL` | Logging level. | `INFO` |
| `BACKEND_SHARED_SECRET` | **Required for the Jira integration.** Server-to-server shared secret the Forge resolver sends as `Authorization: Bearer <secret>`. Must match the Forge-side variable. Never commit a real value. | *(unset → Jira routes return 503)* |

### Forge / Jira integration environment (set on Forge, not the backend)

These are Atlassian Forge variables, configured with `forge variables set <name> <value>` and read only by the server-side Forge resolver — never by the browser/Custom UI:

| Forge variable | Description |
|----------------|-------------|
| `BACKEND_EGRESS_URL` | Verified production/staging Nexus backend hostname, e.g. `https://<service>.onrender.com`. Added to `permissions.external.fetch.backend` in `manifest.yml`. |
| `BACKEND_SHARED_SECRET` | Must equal the backend's `BACKEND_SHARED_SECRET`. |
| `JIRA_SITE` | Jira Cloud site, e.g. `https://<org>.atlassian.net`. |

## Database Setup

The backend uses SQLite with WAL mode. The schema is auto-created on first connection:

```python
from backend.app.database.migrations import init_db
conn = init_db("buildcycle.db")  # Creates tables and applies migrations
```

For in-memory testing:
```python
conn = init_db(":memory:")
```

## API Endpoints

### Main Decision Endpoint
```
POST /api/v1/equipment/decide
```
Runs full orchestration and returns a `FinalRecommendation`.

### Read-Only Query Endpoints
```
GET /api/v1/projects/{project_id}
GET /api/v1/projects/{project_id}/requirements
GET /api/v1/equipment/{equipment_id}
GET /api/v1/equipment/{equipment_id}/availability
GET /api/v1/equipment/{equipment_id}/condition
GET /api/v1/equipment/{equipment_id}/ownership
GET /api/v1/equipment/{equipment_id}/authorization?to_project=PRJ-XXX
GET /api/v1/quotations?project_id=...&requirement_id=...
GET /api/v1/evidence?document_ids=...&query=...
GET /api/v1/evidence/{evidence_id}
GET /api/v1/schema/{schema_name}
GET /api/v1/policy/gates
GET /api/v1/policy/confidence
GET /api/v1/health
```

## Test Execution

```powershell
# Install test dependencies
python -m pip install -e .[dev]

# Run all tests
python -m pytest -q

# Run with coverage
python -m pytest --cov=src/buildcycle --cov=backend/app -q

# Run specific modules
python -m pytest tests/agents/ -q           # Agent tests
python -m pytest tests/mcp/ -q              # MCP tests
python -m pytest tests/tools/ -q            # Deterministic tool tests
python -m pytest tests/wrapper/ -q          # Wrapper tests
python -m pytest backend/tests/ -q          # Database/store tests
```

## Known Limitations & Assumptions

1. **Synthetic Data**: All current test fixtures use `DataOrigin.SYNTHETIC` data. Production use requires `CLIENT` or `PUBLIC` origin data with proper evidence chains.

2. **No Live LLM in CI**: The default configuration uses a mock LLM adapter. Live provider integration requires API keys and is not tested in CI.

3. **Single-Project Scope**: Current implementation focuses on single receiving project decisions. Multi-project portfolio optimization is not implemented.

4. **Deterministic Tools Only**: The orchestrator uses deterministic implementations. LLM-based agent execution requires explicit `_use_wrapper: true` and a configured model.

5. **SQLite Only**: The canonical store uses SQLite. Production deployments may require PostgreSQL or other RDBMS.

6. **No Authentication**: The API has no authentication/authorization layer. This must be added for production use.

7. **In-Memory Store for Dev 2 Tests**: Dev 2 tests use `InMemoryStore` which does not persist across processes. The MCP stdio server uses its own store instance.

## Decision Rules Summary

| Tier | Criteria |
|------|----------|
| **CLEARED** | All applicable gates PASS, C_COMMERCIAL PASS |
| **CONDITIONAL** | No gate FAIL, C_COMMERCIAL not FAIL, at least one UNRESOLVED |
| **ELIMINATED** | Any gate FAIL, or C_COMMERCIAL FAIL on evidenced inputs |

**Fallback Logic (G0 A2):**
- No CLEARED/CONDITIONAL → Check for commercial-only eliminations
- All gates PASS but commercial FAIL → `REQUEST_HUMAN_APPROVAL` with breach explained
- Unresolved gate remains → Gate-specific escalation (`INSUFFICIENT_INFORMATION` or `REQUEST_ENGINEERING_REVIEW`)
- All options have critical gate FAIL → `REQUEST_ENGINEERING_REVIEW`

**Mandatory Invariants:**
- Commercial viability never compensates for failed critical gate
- Asset register/purchase order alone cannot establish physical availability
- Equipment condition never certified by AI model
- Ownership/transfer restrictions never silently bypassed
- Conflicting evidence explicitly surfaced
- Unresolved critical gates trigger escalation
- All important calculations deterministic
- Synthetic data clearly labelled
- AI never autonomously purchases, transfers, or certifies equipment

## Deployment

### Render Backend (Free Tier)
- **Root directory:** `.`
- **Build command:** `pip install -r requirements.txt`
- **Start command:** `uvicorn src.buildcycle.api.main:app --host 0.0.0.0 --port $PORT` (equivalent to `Procfile`)
- **Health check path:** `/api/v1/health`
- **Required environment variables:**
  - `BACKEND_SHARED_SECRET`: set to the same value as the Forge-side variable (required for Jira routes). Never commit a real value.
  - `BUILDCYCLE_DB_PATH`: SQLite file path on the ephemeral filesystem (default `/tmp/buildcycle_app.db`). Data is wiped on spin-down or redeploy.
  - `BUILDCYCLE_SEED_WORKSPACE`: `true` to seed the canonical workspace on startup.
- **CORS environment variables:**
  - `BUILDCYCLE_CORS_ORIGINS`: Comma-separated list of allowed browser origins. Include your production Vercel URL (for example, `https://<your-vercel-app>.vercel.app`, with no trailing slash) alongside any local origins.
  - `BUILDCYCLE_CORS_ORIGIN_REGEX`: Regular expression for dynamic preview domains (defaults to `^https://.*\.vercel\.app$`).
- **Free-tier limitations:**
  - No persistent disk is available on Render's free web-service tier.
  - The instance spins down after ~15 minutes of inactivity; the first request after spin-down has cold-start latency.
  - The filesystem is ephemeral: SQLite data (including `jira_project_mappings` and seeded workspace records) is wiped on spin-down or redeploy.
  - Intended for testing and hackathon demonstrations only.

### Database persistence
The backend uses SQLite with WAL mode. The schema (including `jira_project_mappings`) is auto-created on first connection via `backend/app/database/migrations.py`. SQLite is file-based, so on Render's free tier the database file lives on the ephemeral filesystem and is wiped on spin-down or redeploy.

Data is NOT guaranteed to persist across restarts. Jira-to-Nexus mappings and seeded workspace data must be re-created after each redeploy if they are needed. For production use with persistent data, attach a persistent disk or use a managed database.

### Vercel Frontend
- **Root directory:** `frontend`
- **Build command:** `npm run build`
- **Output directory:** `dist`
- **Environment variables:**
  - `VITE_API_BASE_URL=https://<actual-render-service>.onrender.com`
  - `VITE_USE_MOCK=false`
- **Important:** Vite embeds `VITE_*` environment variables at build time, so you must trigger a new Vercel deployment after adding or changing them.
- **SPA routing:** `frontend/vercel.json` configures rewrites to `/index.html` so direct client-side routes do not return 404.

### Forge integration (no deploy performed here)
The Forge app (`atlassian-forge`) is built and lint-clean but **not deployed or installed**. Before live Forge integration:
1. Deploy the backend (Render/Docker/etc.) and record its public hostname.
2. Add that hostname to `permissions.external.fetch.backend` in `atlassian-forge/manifest.yml`.
3. Set Forge variables `BACKEND_EGRESS_URL`, `BACKEND_SHARED_SECRET`, and `JIRA_SITE` via `forge variables set`.
4. Create an active `jira_project_mappings` row linking the Jira site+project to a Nexus project.
5. Run `forge deploy` and `forge install` only with explicit approval.


---

*Integrated from three independent implementations: Dev 1 (Data Layer), Dev 2 (Agent/MCP Layer), Dev 3 (Decision Engine/API Layer).*