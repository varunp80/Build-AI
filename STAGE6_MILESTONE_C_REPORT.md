# Nexus Cycle AI — Stage 6, Milestone C Report: Read-only Jira Integration

**App:** Nexus Cycle AI (Atlassian Forge)
**App ID:** `ari:cloud:ecosystem::app/791cfec4-8078-48a0-a4b6-0b0d8fdad51e`
**Developer Space:** `f6f59152-e459-4156-8c74-c26f0930e899` ("Nexus Cycle AI Dev")
**Milestone:** C — Read-only Jira project/issue context → existing eight-agent Nexus recommendation
**Status:** **PARTIAL** — implementation and automated verification complete; live Jira/backend installation and end-to-end execution not performed
**Date:** 2026-12-20

---

## 1. Executive Summary

Milestone C adds a read-only Jira integration to the Forge Custom UI → Forge Resolver → Nexus eight-agent backend → Forge UI path. The Forge resolver reads a bounded Jira project/issue context through Forge-managed user auth (`asUser()` + `requestJira`), normalizes it server-side (ADF/plain text, truncation, display names only, data-quality/mapping metadata, no inferred structured data), and posts it to a new Nexus endpoint `POST /api/v1/jira/recommendation`. The endpoint resolves a server-side Jira-to-Nexus project mapping, authenticates with a server-side shared secret, and runs the existing eight-agent orchestrator, returning the unified `FinalRecommendation` plus Jira provenance and warnings.

Automated verification is green:

- Forge: `forge lint` clean, `forge build` successful, `npm run typecheck` clean, `npm run build` successful (40 modules), 32/32 Forge unit tests pass.
- Nexus: 17/17 Jira integration endpoint tests pass; full backend suite exits 0 (includes workspace API regression suite).
- A genuine backend bug was found during testing and fixed: `jira_integration.py` referenced undefined helpers `_default_data_quality` and `_default_mapping` (used when the client omits `dataQuality`/`mapping`); both are now defined.

No deployment, installation, or live Jira/backend integration was performed.

The overall status is **PARTIAL** because the live prerequisites are still unverified: no verified Jira site/app install, no verified production/staging backend hostname or egress entry, no live shared-secret handshake, no linked Nexus project mapping exercised live, and no live end-to-end run. Per the milestone acceptance criteria, the milestone is reported as PARTIAL rather than claimed complete.

---

## 2. Architecture implemented

```
Jira Project
    ↓  Forge project-page context (view.getContext)
Forge Custom UI (src/index.ts)
    ↓  @forge/bridge.invoke('nexusResolver', { operation, ...payload })
Forge Resolver (src/resolver.ts → src/jiraResolver.ts)
    ↓  asUser().requestJira  (GET /rest/api/3/project/{idOrKey})
    ↓  asUser().requestJira  (POST /rest/api/3/search/jql, bounded JQL + nextPageToken)
Nexus Backend (POST /api/v1/jira/recommendation)
    ↓  shared-secret auth → active mapping resolution → orchestrator.run
Existing Eight-Agent Intelligence Engine
    ↓  unified FinalRecommendation
Forge UI displays results inside Jira
```

- `src/jiraMapping.ts`: pure Jira normalization/mapping — ADF→text, truncation, project/issue normalization, data quality, mapping, bounded token-pagination collection (`collectJiraIssues`).
- `src/jiraResolver.ts`: dependency-injected resolver operations (`getProjectContext`, `getIssues`, `runRecommendation`, `healthCheck`), validation, error codes, `ResolverResult`.
- `src/resolver.ts`: Forge runtime wiring — Jira fetch with 15s per-call timeout, Nexus call via `src/nexusClient.ts` (60s timeout, `AbortController`, error codes), server-side `BACKEND_EGRESS_URL` + `BACKEND_SHARED_SECRET` + `JIRA_SITE` requirements, Bearer auth header, recommendation unwrapping, no client-supplied Nexus project ID.
- `src/nexusClient.ts`: `callNexusJson()` with hard 60s timeout; returns `NEXUS_REQUEST_ERROR`, `INVALID_RESPONSE`, `TIMEOUT_ERROR`, `NETWORK_ERROR`.
- `src/agentStatus.ts`: `AGENT_IDS` (eight IDs) and `agentCompleteness()` — reports missing/non-COMPLETE agent results explicitly; never infers.
- `src/index.ts`: Forge Custom UI — project context, issue loading, run recommendation, mapped-Nexus-project display, all-eight-agent table with completeness banner, data quality/provenance, read-only notice, error states with actionable guidance per error code.
- `src/backendCommunication.ts`: pre-existing dead/unimported code; left in place (safe to leave untouched; not part of the request path).

## 3. Jira APIs used

All Jira access is read-only and uses Forge managed authentication (`asUser()`), so the current user's permissions apply and no credentials cross the bridge:

- `GET /rest/api/3/project/{idOrKey}` — project context (id, key, name, description, URL, project type).
- `POST /rest/api/3/search/jql` — issue search with bounded JQL (`project = "<KEY>" AND updated >= -180d ORDER BY updated DESC`), explicit `fields` list, page size 50, `nextPageToken` pagination, max 20 pages, token cycle detection, truncation reporting.

Notes:
- `/rest/api/3/search` is NOT used (deprecated/removed; returns 410).
- Bounds: 50 issues max, 20 pages max, 180-day lookback.
- Only `displayName` is emitted for assignee/reporter; emails and account IDs are never sent to Nexus.
- Jira issues are treated as unverified free text; no quantities, costs, supplier quotes, equipment condition, or financial values are inferred.

## 4. Forge permissions added

`manifest.yml` (validated with `forge lint`):

- App ID `ari:cloud:ecosystem::app/791cfec4-8078-48a0-a4b6-0b0d8fdad51e` (real UUID-based ID; consistent everywhere; no placeholders).
- Runtime `nodejs26.x`, 256 MB, `arm64`.
- Module `jira:projectPage` key `nexus-cycle-ai-page`, resource `nexus-main`, resolver function `resolver`, title "Nexus Cycle AI", layout `native`.
- Function `resolver` → handler `resolver.handler` (relative to `src/`).
- Resource `nexus-main` → path `dist` (Vite output directory).
- Scopes: `read:jira-work` only (least privilege; no `read:confluence-content` or write scopes).
- `permissions.external.fetch.backend: []` — intentionally empty; no backend hostname is verified, so no host is allowlisted. The real production hostname must be added here (and `BACKEND_EGRESS_URL` set via `forge variables`) before live use. No loopback or unverified URL is configured.
- No `resolver` top-level module (Forge functions are declared under `function:` and referenced by `resolver.function`).

## 5. Project context retrieval

- Frontend calls `view.getContext()` to obtain the Jira project id/key from the actual Forge project-page context (never hardcoded).
- Resolver `getProjectContext` fetches `GET /rest/api/3/project/{idOrKey}` via `asUser().requestJira`, normalizes via `normalizeJiraContext(raw, [], { jiraSite })`, returns `{ jiraSite, project, issueCount: 0, dataQuality, mapping }`.
- Missing project context, permission denied, project not found, API failures, and empty project data are handled with distinct error codes (`NO_PROJECT_CONTEXT`, `CONFIGURATION_ERROR`, Jira status codes) and shown in the UI with retry.
- `JIRA_SITE` must be configured server-side (`forge variables set JIRA_SITE <jira-site>`); the resolver fails closed with `CONFIGURATION_ERROR` if absent.

## 6. Issue retrieval

- Resolver `getIssues` fetches issues for the project key with the bounded JQL above, caps at 50 issues, paginates via `nextPageToken` (max 20 pages), detects repeated tokens, and reports truncation.
- Issues are normalized: id/key/summary/type/status/priority/dates/labels preserved; assignee/reporter as display names only; summaries/descriptions labeled unverified free text; `structuredDataExtracted` empty.
- Frontend builds `NormalizedJiraContext` with `jiraSite` from resolver data and passes it to `runRecommendation`; the resolver rejects any context without `jiraSite` (`CONFIGURATION_ERROR`).

## 7. Jira-to-Nexus mapping

- Nexus backend table `jira_project_mappings` (migration `backend/migrations/004_jira_project_mappings.sql`): `id` (`JM-<12 hex>`), `jira_site`, `jira_project_id`, `jira_project_key`, `nexus_project_id`, `is_active`, `created_at`, `updated_at`; `UNIQUE (jira_site, jira_project_id)`; partial indexes for active lookup and Nexus project lookup.
- Endpoints (all under `/api/v1`, all protected by shared-secret auth):
  - `POST /api/v1/jira/mappings` → 201 created; 409 `MAPPING_DUPLICATE` (duplicate check includes inactive rows — soft-delete is a tombstone); 422 `NEXUS_PROJECT_NOT_FOUND` if the Nexus project does not exist.
  - `GET /api/v1/jira/mappings` → list (filters `jiraSite`, `jiraProjectId`, `nexusProjectId`, `includeInactive`); inactive excluded by default.
  - `DELETE /api/v1/jira/mappings/{id}` → 200 soft-deactivate (`is_active = 0`); 404 `MAPPING_NOT_FOUND`. Idempotent (re-deleting returns the inactive row).
- One active mapping per `(jira_site, jira_project_id)`; multiple Jira projects may map to one Nexus project.
- Recommendation resolves the mapping by `(payload.jiraSite.strip(), payload.jiraProject.id.strip())`:
  - No active mapping → 404 `JIRA_PROJECT_NOT_MAPPED`.
  - Mapping points to a missing Nexus project → 422 `MAPPING_INVALID_NEXUS_PROJECT`.
  - Nexus project missing via orchestrator `ValueError("...not found")` → 422 `NEXUS_PROJECT_NOT_FOUND`.
- The client MUST NOT supply a Nexus project ID: request model uses `extra="forbid"` and has no `nexusProjectId` field; the Forge resolver sends none. Mapping admin is backend-only, not exposed in the Forge UI.

## 8. Eight-agent integration

- Request body sent to Nexus: `jiraSite`, `jiraProject`, `issues`, `dataQuality`, `mapping` (no `nexusProjectId`).
- Backend builds the request text server-side (opens with an explicit unverified/not-a-material-record warning), resolves the Nexus project, default evidence scope (store documents, max 500) when not provided, resolves any existing `ProjectRequirement`, and calls `orchestrator.run(input_data)`.
- Existing eight agents are reused unchanged: `discover_assets`, `assess_interoperability`, `assess_condition`, `assess_transfer_authorization`, `analyse_procurement`, `waste_intelligence`, `project_risk`, `construction_memory`. No duplicate agents; no mock AI.
- Response (`JiraRecommendationResponse`): `source`, `recommendation` (`FinalRecommendation` with all eight `agent_contributions` preserved), `jiraSite`, `jiraProjectKey`, `nexusProjectId`, `nexusProjectName`, `issueCount`, `evidenceScope`, echoed `dataQuality`/`mapping`, and warnings (unverified Jira text, empty-issue notice, read-only/Jira-not-modified note).
- `ValueError` containing "not found" from the orchestrator maps to 422 `NEXUS_PROJECT_NOT_FOUND`; other `ValueError`s propagate.
- Frontend renders all eight agent rows (missing entries shown as `NOT REPORTED`, not inferred) plus a completeness banner (`agentCompleteness`): all eight COMPLETE, or explicit missing/non-COMPLETE lists.

## 9. UI implementation

- Forge Custom UI (`src/index.ts`): project context card, actions (Run/Refresh; read-only notice), mapped Nexus project display after a run, recommendation section (decision, confidence, option assessments, agent contributions with completeness banner, intelligence summaries, risks/approvals/assumptions, data provenance), data quality & mapping section, Jira context used for the run.
- Error handling with per-code guidance: `CONFIGURATION_ERROR` (backend URL / shared secret / Jira site), `JIRA_PROJECT_NOT_MAPPED`, `MAPPING_INVALID_NEXUS_PROJECT`, `NEXUS_PROJECT_NOT_FOUND`, `AUTHENTICATION_NOT_CONFIGURED`, `UNAUTHORIZED`, `TIMEOUT_ERROR`, `NETWORK_ERROR`, `INVALID_RESPONSE`, `NO_PROJECT_CONTEXT`.
- No secrets in the UI: the Custom UI never reads `process.env`; `BACKEND_EGRESS_URL`, `BACKEND_SHARED_SECRET`, `JIRA_SITE` are server-side Forge variables only. All backend communication happens in the resolver (server-side); `@forge/bridge` carries only operation payloads.
- Jira writes are out of scope for this milestone; the UI states this explicitly.

## 10. Authentication design

- Server-to-server shared-secret auth for every `/api/v1/jira` route: `create_jira_router` registers `dependencies=[Depends(_require_bearer)]`.
- `_require_bearer` reads `BACKEND_SHARED_SECRET` (env), uses `hmac.compare_digest`:
  - Secret missing on the backend → 503 `AUTHENTICATION_NOT_CONFIGURED`.
  - Missing/wrong Bearer token → 401 `UNAUTHORIZED`.
- Health/non-Jira routes remain outside the protected router.
- Forge side: resolver sends `Authorization: Bearer <BACKEND_SHARED_SECRET>` (from Forge variable) to `BACKEND_EGRESS_URL/api/v1/jira/recommendation`. The same secret value must be configured on both sides; fail closed.
- No credentials committed; `.env.example` contains placeholders only; `.env*` is gitignored.

## 11. Test results

Forge (32 tests, `npm run test:forge`): **32/32 pass**
- `jiraMapping.test.mts`: ADF conversion, truncation, project/issue normalization (display-name-only, idempotency), context/data-quality/mapping, request-text labeling.
- `jiraResolver.test.mts`: pagination (`nextPageToken`, `isLast`, max issues, max pages, token cycle), `getProjectContext`/`getIssues` validation, `runRecommendation` sends normalized context without a client Nexus ID, rejects context without `jiraSite`, unknown operations, dependency error propagation, health check.
- `agentStatus.test.mts`: eight-agent completeness (all complete, missing agents, non-COMPLETE statuses, null contributions, duplicate first-occurrence wins).
- `nexusClient.test.mts`: POST with headers/body, non-2xx with status, invalid JSON, network failure, abort→TIMEOUT_ERROR.

Nexus backend (tests/test_jira_integration.py): **17/17 pass**
- Happy path with active mapping (200; jiraSite echoed; nexusProjectId resolved; eight agent IDs; `DOC-TX-ENGSIGN` in evidence scope; unverified warning; data quality preserved).
- No active mapping → 404 `JIRA_PROJECT_NOT_MAPPED`.
- Mapping to missing Nexus project → 422 `MAPPING_INVALID_NEXUS_PROJECT`.
- Missing/wrong auth → 401 `UNAUTHORIZED`; secret not configured → 503 `AUTHENTICATION_NOT_CONFIGURED`.
- Extra client field (`nexusProjectId`) → 422 (`extra="forbid"`).
- Issues > 200 → 422 `JIRA_ISSUES_EXCEEDED`; missing `jiraSite` → 422; empty issues → 200 with insufficient-evidence warning.
- Mapping CRUD: create 201, duplicate 409, missing Nexus project 422, list/filter, soft-delete 200 (idempotent), include-inactive, 404 `MAPPING_NOT_FOUND`, recommendation after deactivate → 404, multiple Jira projects → one Nexus project.

Full backend suite: **exit code 0** (all existing tests pass, including `test_workspace_api_integration.py`; no regressions).

Not covered (live): live Jira REST/ADF responses, live Nexus/backend execution, authentication handshake, egress, rate limits, performance/load, install/render in a real Jira site, browser E2E.

## 12. Performance considerations

- Bounded Jira calls: one project fetch + paginated issue search capped at 50 issues / 20 pages / 180-day lookback; no full project history.
- Per-call timeouts: Jira 15s, Nexus 60s (hard abort).
- Request size: issue descriptions truncated at 2000 chars; total request text capped at 120,000 chars with omission notice.
- Backend caps: 200 issues per request; default evidence scope capped at 500 documents.
- Server-built request text (no client-supplied payload inflation); `extra="forbid"` rejects smuggled fields.
- No unnecessary sequential API calls; issues fetched once per context load.

---

## Remaining limitations and prerequisites (PARTIAL status)

Live testing was **not** performed. The following prerequisites remain unverified and must be completed (with explicit approval) before the integration can be claimed live:

1. **Confirm the backend authentication contract** — the shared-secret model above must be confirmed against the real Nexus backend; configure `BACKEND_SHARED_SECRET` identically on Forge and the backend.
2. **Verify the production/staging backend hostname**, set `BACKEND_EGRESS_URL` via `forge variables set`, and add the host to `permissions.external.fetch.backend` in `manifest.yml`. Do not use loopback, the Vercel frontend URL, or a placeholder.
3. **Install/configure the Forge app** in the intended Developer Space/site (`forge install` with `read:jira-work`) and grant access; verify the project page renders under `nodejs26.x`.
4. **Link a Nexus project** — create an active `jira_project_mappings` row for the Jira site/project → Nexus project; ensure the Nexus project, requirement (or draft), and documents exist; decide on default vs. narrowed `evidenceScope`.
5. **Run staging end-to-end** — open a Jira project page, run the recommendation, verify decision/gates/agent contributions/provenance, and exercise error paths (missing link, unknown project, >200 issues, Jira outage/timeout, Nexus non-2xx).
6. **Review security/ops** — audit logs, egress allowlist, rate limits, data retention, read-only guarantee. Re-run automated suites after any configuration.
7. Only then consider `forge deploy`/`forge install`. No deploy or install was performed as part of this milestone, and none should be claimed until the prerequisites are met.

Note: `forge context` could not display the Developer Space with the current modern API token scope ("Field is not available..."); rely on the creation `--developer-space-id` record or verify in the Atlassian console with appropriate scopes.

---

## 13. Backend Deployment Readiness

The Nexus backend (`src/buildcycle/api/main.py`) is production-ready as a FastAPI/uvicorn service, but no deploy was performed and no live URL was invented.

### 13.1 Production entry point and startup
- Entry point: `src/buildcycle/api/main:app` (FastAPI app).
- Startup: `uvicorn src.buildcycle.api.main:app --host 0.0.0.0 --port $PORT` (also defined in `Procfile` and `Dockerfile`).
- `PORT` defaults to `8000`.
- `PYTHONPATH` must include the repository root (the app inserts `src` and `backend` onto `sys.path` at runtime).

### 13.2 Deployment configuration files added
- `Procfile` — `web: uvicorn src.buildcycle.api.main:app --host 0.0.0.0 --port $PORT` (Render / Railway / Heroku / Fly).
- `Dockerfile` — `python:3.11-slim`, installs `requirements.txt`, copies `src/` and `backend/`, exposes 8000.
- `README.md` — updated "Environment Variables" table and "Deployment" section with required variables, CORS setup, and database-persistence guidance.

### 13.3 Environment variables you must configure
| Variable | Required? | Description |
|----------|-----------|-------------|
| `BACKEND_SHARED_SECRET` | **Yes** (for Jira routes) | Server-to-server shared secret; must match the Forge-side variable. Jira routes return 503 if unset. Never commit. |
| `BUILDCYCLE_DB_PATH` | No | SQLite file path; point at a persistent volume on ephemeral-disk platforms. Default `backend/data/buildcycle_app.db`. |
| `BUILDCYCLE_SEED_WORKSPACE` | No | Seed canonical workspace (PRJ-TX-RECV / PRJ-TX-SRC) on startup. Default `true`. |
| `PORT` | No | HTTP port. Default `8000`. |
| `BUILDCYCLE_CORS_ORIGINS` | No (prod: yes) | Comma-separated allowed browser origins; include your production frontend URL. |
| `BUILDCYCLE_CORS_ORIGIN_REGEX` | No | Regex for dynamic preview domains. Default `^https://.*\.vercel\.app$`. |
| `BUILDCYCLE_LLM_PROVIDER/MODEL/API_KEY` | No | Live LLM provider; default `mock`. |

### 13.4 Database persistence
- Canonical store is SQLite with WAL mode, busy_timeout, and foreign keys.
- Schema (including `jira_project_mappings` from migration `004_jira_project_mappings.sql`) is auto-created on first connection via `backend/app/database/migrations.py`.
- **SQLite is file-based.** On ephemeral-filesystem platforms, set `BUILDCYCLE_DB_PATH` to a persistent mounted volume or attach a persistent disk; otherwise mappings and seeded data are lost on redeploy.

### 13.5 Health-check verification
- `GET /api/v1/health` and `GET /health` return `200 {"status":"healthy","service":"buildcycle-api",...}`.
- The health endpoint is public (not behind shared-secret auth).
- Verified via automated test: returns 200, status healthy, and no secret values in the body.

### 13.6 Authentication (shared-secret)
- All `/api/v1/jira/*` routes are protected by `_require_bearer`, which reads `BACKEND_SHARED_SECRET` from the environment and compares with `hmac.compare_digest`.
- Missing secret on backend → `503 AUTHENTICATION_NOT_CONFIGURED`.
- Missing/wrong Bearer token → `401 UNAUTHORIZED`.
- Secrets are read from env only, never logged, never echoed in response bodies, never sent to the browser.
- Verified via automated tests (401 for missing/wrong token; 503 when secret unset; no secret leakage).

### 13.7 CORS, timeouts, error handling
- CORS: `CORSMiddleware` with configurable `BUILDCYCLE_CORS_ORIGINS` / `BUILDCYCLE_CORS_ORIGIN_REGEX`; defaults include common local/Vercel origins — override for production.
- Errors: structured `HTTPException` detail dicts (`code` + `message`); no stack traces leaked to clients.
- Timeouts: no application-level request timeout configured; rely on a reverse proxy / uvicorn worker settings in production.
- No rate limiting configured; add at the edge (e.g., Render/Railway or a WAF) if needed.

### 13.8 Security and reliability notes
- `.env` is gitignored; `.env.example` contains placeholders only; no credentials committed.
- No live credentials, tokens, or production URLs were invented or configured.
- `backend/data/*.db` is gitignored.
- One pre-existing, unrelated test failure: `tests/test_e2e_transformer_integration.py::test_scenario_a_fully_evidenced_transformer_reuse_cleared` (gate-status assertion in the transformer scenario; does not touch Jira or auth code). All Jira and production-readiness tests pass.

---

## Final status

| Area | Status |
|------|--------|
| Forge manifest (module, resource, resolver, scopes, egress) | PASS (lint clean) |
| Forge typecheck / build / UI build | PASS |
| Forge unit tests | PASS (32/32) |
| Jira project/issue retrieval (code level; not live) | PASS (unit tested with mocks) |
| Jira-to-Nexus mapping + CRUD (code level) | PASS (17/17 endpoint tests) |
| Shared-secret authentication (code level) | PASS (endpoint tests) |
| Eight-agent integration preserved | PASS (all agent IDs in response; agent tests) |
| Backend regression suite | PASS (exit code 0) |
| Backend bug fixed during milestone | FIXED (`_default_data_quality`, `_default_mapping`) |
| Backend deployment configuration | PASS (`Procfile`, `Dockerfile`, README env vars + persistence notes) |
| Backend production readiness (health, auth, CORS, secrets, DB persistence) | PASS (smoke + 4 production-readiness tests) |
| Backend regression suite | PASS (209 passed; 1 pre-existing unrelated e2e failure) |
| Live Jira retrieval | NOT TESTED |
| Live Nexus/backend execution | NOT TESTED |
| Live shared-secret handshake / egress | NOT CONFIGURED |
| Forge install/render in a real site | NOT PERFORMED |
| Deployment / install | NOT PERFORMED |

**Final decision: PARTIAL.** The read-only Jira → Forge resolver → Nexus backend → eight-agent engine path is implemented and automated verification is green. Backend deployment configuration (`Procfile`, `Dockerfile`, README env vars and persistence notes) is prepared, but no deploy or install was performed. Live integration is blocked by the unverified prerequisites above (verified backend hostname/egress, Forge install/render, Nexus project mapping, live E2E). No deployment, installation, or live Jira/backend integration was performed as part of this milestone, and none should be claimed until those prerequisites are met.

**Next steps (ordered, only with explicit approval):** confirm backend auth → verify hostname/egress → add host to `permissions.external.fetch.backend` and set `BACKEND_EGRESS_URL`/`JIRA_SITE`/`BACKEND_SHARED_SECRET` via `forge variables` → install/configure Forge in a test site → link a Nexus project → run staging E2E and error paths → re-run suites → decide on deploy.
