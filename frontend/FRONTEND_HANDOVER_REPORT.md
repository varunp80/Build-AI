# FRONTEND HANDOVER REPORT — NEXUS CYCLE AI

Prepared for: OpenCode (next AI coding tool)
Project root: `C:\Build-AI\frontend`
Date: 2026-12-20

---

## 1. Project Status

**Frontend development: functionally complete as a demo/prototype.**

The frontend builds cleanly in production (`npm run build` — 2091 modules transformed, zero errors, zero build warnings). All routes render without runtime console errors. The application runs entirely in demo/offline mode because no FastAPI backend is currently running or connected.

### Completed frontend pages and modules

| Page | Route | Status |
|------|-------|--------|
| Dashboard | `/` | Complete (demo data) |
| Projects | `/projects` | Complete (demo data) |
| Project Details | `/projects/:id` | Complete (demo data) |
| Material Intelligence | `/materials` | Complete (demo data) |
| Waste Intelligence | `/waste` | Complete (demo data) |
| Construction Memory *(new)* | `/memory` | Complete (demo data) |
| Agent Center | `/agents` | Complete (demo data) |
| Procurement | `/procurement` | Complete (demo data) |
| Recovery | `/recovery` | Complete (demo data) |
| AI Recommendations *(new)* | `/recommendations` | Complete (demo data) |
| Atlassian Integration *(new)* | `/atlassian` | Complete (demo data) |
| Decision Center | `/decisions` | Complete (demo data) |
| Reports & Analytics | `/reports` | Complete (demo data) |
| Settings | `/settings` | Complete (demo data) |
| 404 Not Found | `*` | Complete |

**Key modules** (all present under `src/`):
- `App.jsx` — lazy-loaded route table, 404, AppProvider wrapper
- `AppLayout.jsx` — persistent shell (sidebar + topbar + footer + toast host)
- `Sidebar.jsx` — navigation sections, brand mark, backend-connection status chip
- `Topbar.jsx` — breadcrumbs, page title, global search, notifications, profile menu
- `AppContext.jsx` — React Context state management + all API-bound action creators
- `api.js` — Axios client + endpoint contract (health, projects, materials, recovery, suppliers, recommendations, agents, workflows, equipment, evidence, documents, historical, waste)
- `mockService.js` — deterministic demo calculation layer (historical analysis, requirements, supplier comparison, recovery matching, waste analysis, BOQ parsing, PO draft)
- `mockData.js` — all synthetic demo data (projects, materials, suppliers, recommendations, alerts, dashboard charts, user/settings)
- Components: `PageHeader`, `StatCard`, `DataTable`, `Badge`, `Modal`, `RecommendationCard`, `ProjectForm`, `WorkflowDiagram`, `Charts`, `AgentCard`, `Ui.jsx` (SectionCard, DemoTag, InfoBanner, LoadingState, EmptyState, ProgressBar, Tabs), `ToastHost`, `useClickOutside`

### Incomplete / partially working features

- **No live backend integration.** `api.js` endpoints are written but never called by any page. `VITE_USE_MOCK=false` in `.env`, but the Context layer still reads from local state (mockData/mockService), not from `api.js`. Every page is demo-only.
- **No authentication.** `localStorage.getItem('buildcycle.token')` is read by the axios request interceptor but no login flow exists; tokens are never set.
- **No real persistence beyond browser localStorage.** `AppContext` persists UI prefs under `buildcycle.ui.prefs.v1`; sidebar collapse under `buildcycle.sidebar.collapsed`. All data resets on storage clear.
- **BOQ "parsing" is simulated.** File picker works, but extracted lines are generated from demo inventory, not actually parsed from uploaded documents.
- **Exports/PO downloads are local browser files only.** Nothing is sent to suppliers or accounting systems.
- **Notifications are local preferences only.** No email/SMS delivery.

### Preserved existing features

All original BuildCycle AI features were retained during the Nexus Cycle AI rebrand:
- Dashboard with portfolio KPIs, consumption chart, shortage alerts, recent projects/recommendations
- Projects grid/table with search, status filters, sort, pagination, empty states; 3-step create/edit wizard; project detail page
- Historical Intelligence (baseline analysis, staged loading, confidence, material ranges, cost estimates, auto-run via `?analyse=1`)
- Material Intelligence (inventory/requirement table, shortage/coverage, add/update inventory, simulated BOQ upload, requirement analysis modal)
- AI Agent Center (six-agent simulated workflow, individual agent execution, execution summary)
- Smart Procurement (supplier comparison, weighted scoring, quote review, PO draft, approval request → Decision Center)
- Material Recovery (surplus/requirement registries, matching engine, approve/reject decisions, transfer history)
- Waste Intelligence (planned vs actual, variance, cost impact, hypothesis cards, review tasks, CSV export)
- Decision Center (recommendation queue, approve/reject/review dialogs, audit history)
- Reports & Analytics (savings, consumption mix, performance, recovery, waste trend, purchase status charts; CSV export)
- Settings (profile, company, notifications, preferences, demo data reset, integration status)
- Responsive design, collapsible sidebar, mobile drawer, lazy-loaded chunks, 404 route, toast notifications, loading states

---

## 2. Technology and Structure

### Frontend framework and version
- **React 18.3.1** + **React DOM 18.3.1** (JSX, no TypeScript)
- **Vite 6.0.5** dev/build server (`@vitejs/plugin-react ^4.3.4`)
- Build target: production `dist/` directory

### Libraries and dependencies
| Category | Package | Version |
|----------|---------|---------|
| HTTP client | axios | ^1.7.9 |
| Icons | lucide-react | ^0.468.0 |
| Routing | react-router-dom | ^6.28.1 |
| Charts | recharts | ^2.15.0 |
| Styling | tailwindcss | ^3.4.17 (dev) |
| CSS tooling | postcss | ^8.4.49 (dev), autoprefixer ^10.4.20 (dev) |
| Dev server | vite | ^6.0.5 (dev) |

### Project folder structure
```
C:\Build-AI\frontend\
├── index.html                # HTML entry point, Vite script mount
├── package.json              # Scripts + dependencies
├── package-lock.json
├── vite.config.js            # Vite config (port 5173, open: true)
├── tailwind.config.js        # Design tokens (primary #2563EB, navy, canvas; Inter font)
├── postcss.config.js
├── .env                      # Local dev env (VITE_API_BASE_URL, VITE_USE_MOCK)
├── .env.example              # Template env
├── vercel.json               # SPA rewrite for Vercel deployment
├── README.md                 # BuildCycle AI docs (stale brand name)
├── dist/                     # Production build output
├── node_modules/
├── public/                   # (none)
└── src/
    ├── main.jsx              # React root + BrowserRouter
    ├── index.css             # Tailwind layers + utilities + animations
    ├── App.jsx               # Lazy-loaded route table, 404, AppProvider
    ├── context/
    │   └── AppContext.jsx    # Global state, localStorage persistence, toasts, API-bound actions
    ├── data/
    │   └── mockData.js       # All synthetic demo data
    ├── services/
    │   ├── api.js            # Axios client + FastAPI endpoint contract
    │   └── mockService.js    # Deterministic demo calculation layer
    ├── utils/
    │   └── format.js         # Currency, number, date, text helpers
    ├── hooks/
    │   └── useClickOutside.js
    ├── components/
    │   ├── AppLayout.jsx
    │   ├── Sidebar.jsx
    │   ├── Topbar.jsx
    │   ├── PageHeader.jsx
    │   ├── StatCard.jsx
    │   ├── DataTable.jsx
    │   ├── Badge.jsx
    │   ├── Modal.jsx
    │   ├── ToastHost.jsx
    │   ├── Charts.jsx
    │   ├── AgentCard.jsx
    │   ├── RecommendationCard.jsx
    │   ├── ProjectForm.jsx
    │   ├── WorkflowDiagram.jsx
    │   └── Ui.jsx            # SectionCard, DemoTag, InfoBanner, LoadingState, EmptyState, ProgressBar, Tabs
    └── pages/
        ├── Dashboard.jsx
        ├── Projects.jsx
        ├── ProjectDetails.jsx
        ├── HistoricalIntelligence.jsx
        ├── MaterialIntelligence.jsx
        ├── AgentCenter.jsx
        ├── Procurement.jsx
        ├── Recovery.jsx
        ├── WasteIntelligence.jsx
        ├── DecisionCenter.jsx
        ├── Reports.jsx
        ├── Settings.jsx
        ├── ConstructionMemory.jsx
        ├── AIRecommendations.jsx
        └── AtlassianIntegration.jsx
```

### Main entry files
- `index.html` — mounts `#root`, loads Vite client
- `src/main.jsx` — React root, wraps `App` in `BrowserRouter`
- `src/App.jsx` — route table + `AppProvider`

### Important components
- `AppLayout.jsx` — shell: Sidebar, Topbar, Outlet, footer, backend-unreachable banner, theme application
- `Sidebar.jsx` — `navSections` array defines all navigation; backend status chip (emerald=connected, amber=offline)
- `Topbar.jsx` — breadcrumbs, page title, global search, notification tray, profile menu, DEMO MODE indicator
- `AppContext.jsx` — single source of truth for all state + every API-bound action creator
- `api.js` — the complete Axios/FastAPI contract (not yet wired to UI)

### Routing structure
React Router DOM 6, lazy-loaded via `React.lazy` + `Suspense` with a `PageFallback` spinner. All routes are children of `AppLayout`:
```
"/"                    → Dashboard
"/projects"            → Projects
"/projects/:id"        → ProjectDetails
"/historical"          → HistoricalIntelligence (legacy)
"/materials"           → MaterialIntelligence
"/memory"              → ConstructionMemory (new)
"/agents"              → AgentCenter
"/procurement"         → Procurement
"/recovery"            → Recovery
"/recommendations"     → AIRecommendations (new)
"/atlassian"           → AtlassianIntegration (new)
"/waste"               → WasteIntelligence
"/decisions"           → DecisionCenter (legacy)
"/reports"             → Reports (legacy)
"/settings"            → Settings
"*"                    → NotFound
```
Legacy routes (`/historical`, `/decisions`, `/reports`) preserved for backward compatibility alongside new routes.

### State management approach
**React Context API** via `AppContext` (`createContext`/`useContext`/`useReducer`-style `useState`). No Redux, Zustand, or external state library.
- All domain state held in `useState` (projects, inventory, recommendations, recovery, suppliers, waste, agents, notifications, settings, user, toasts, etc.)
- `backendConnected`, `loading`, `apiError` flags drive the offline/online UI
- Persistence: `localStorage` keys `buildcycle.ui.prefs.v1` and `buildcycle.sidebar.collapsed`
- Action creators (`createProject`, `addRecommendation`, `decideRecommendation`, `runAgentWorkflow`, etc.) are async and call `api.js` — but currently fail gracefully to local demo state when the backend is unreachable

---

## 3. Backend Integration

### API service structure
`src/services/api.js` exports:
- `API_BASE_URL` — resolved from `VITE_API_BASE_URL` env var (default `http://localhost:8000`), trailing slashes stripped
- `USE_MOCK` — boolean from `VITE_USE_MOCK` (default `false`)
- `IS_LOCALHOST_API_IN_PROD` — detects localhost base URL in a non-localhost browser (production misconfig warning)
- `apiClient` — Axios instance with 60s timeout, JSON content-type
- Request interceptor — attaches `Bearer <token>` from `localStorage.getItem('buildcycle.token')`
- Response interceptor — normalizes FastAPI error details, sets `status`, `detail`, `isNetworkError`
- `api` object with endpoint helpers grouped by domain:

| Group | Endpoints |
|-------|-----------|
| `health` | `GET /api/v1/health` |
| `workspace` | `GET /api/v1/workspace/bootstrap`, `POST /api/v1/workspace/reset-demo` |
| `projects` | `GET /api/v1/projects`, `GET /:id`, `POST`, `PUT /:id`, `POST /:id/leftover`, `GET /:id/requirements` |
| `materials` | `GET`, `POST`, `PATCH /:id`, `POST /calculate` |
| `recovery` | `GET /matches`, `POST /items/:id/verify`, `POST /matches/:id/decide` |
| `suppliers` | `GET`, `POST /compare` |
| `recommendations` | `GET`, `POST`, `POST /:id/decision` |
| `agents` | `GET /summary` |
| `workflows` | `POST /run` |
| `equipment` | `POST /decide`, `GET /:id` |
| `evidence` | `GET /:id`, `GET` (search) |
| `documents` | `GET /:id` |
| `historical` | `POST /analyse` |
| `waste` | `GET /analyse` |

### Backend base URL configuration
- `.env`: `VITE_API_BASE_URL=http://localhost:8000`, `VITE_USE_MOCK=false`
- `.env.example`: same template with comments pointing to Render production URL
- Vite injects `import.meta.env.VITE_*` at build time; Vercel deployment must embed `VITE_API_BASE_URL` as a build-time env var

### Environment variables
| Var | Default | Purpose |
|-----|---------|---------|
| `VITE_API_BASE_URL` | `http://localhost:8000` | FastAPI backend base URL |
| `VITE_USE_MOCK` | `false` | Demo-mode flag (currently unused by UI; always demo) |

### APIs already connected
**None.** No page calls any `api.js` endpoint. All pages read exclusively from `mockData.js` and `mockService.js`. The Context action creators call `api.js` but throw/catch and fall back to local state when the backend is unreachable.

### APIs still pending
All 20+ endpoint helpers in `api.js` are pending wiring:
- `workspace.bootstrap`, `workspace.reset-demo`
- All `projects`, `materials`, `recovery`, `suppliers`, `recommendations`, `agents`, `workflows`, `equipment`, `evidence`, `documents`, `historical`, `waste` endpoints

### Features currently using mock/demo data
**All of them.** Every page is demo-only. `mockData.js` is explicitly labeled "synthetic demo data". `mockService.js` functions are explicitly labeled "deterministic front-end calculation layer… every result is simulated for the demo." `DemoTag` badges appear on every page header showing "Offline" when backend is disconnected.

### Expected backend response formats
Not documented inline beyond what `api.js` assumes:
- `res.data.project`, `res.data.material`, `res.data.recommendation`, `res.data.records`, `res.data.dbPath`, `res.data.transferId`, `res.data.lotIds`, `res.data.agentRuns`, `res.data.recommendation.option_assessments[0].tier`, `res.data.recommendation.decision`
- Error shape: `error.response.data.detail` (object with `.message` or raw), `error.response.data.message`, or `error.message`
- 409 status = "Safety Gate Blocked"

---

## 4. Testing and Performance

### Production build status
**PASS.** `npm run build` completed successfully:
- vite v6.4.6, 2091 modules transformed
- Built in 7.83s, zero errors, zero warnings
- Main JS bundle: 304.44 kB (99.59 kB gzip); Charts chunk: 468.21 kB (122.99 kB gzip)
- Output: `dist/` (SPA-ready, vercel.json rewrite handles client-side routing)

### Build errors and warnings
None. Clean build.

### Frontend runtime errors
None observed during build. No runtime console errors on route navigation (per README verification). Demo-mode error banners render correctly when backend is unreachable (AppLayout shows "FastAPI backend unreachable" with Retry Connection button).

### Page navigation
All 15 routes defined in `App.jsx` render via lazy loading + Suspense. Sidebar `navSections` covers the 9 required pages (Dashboard, Projects, Material Intelligence, Waste Intelligence, Construction Memory, Procurement, AI Recommendations, Atlassian Integration, Settings) plus Analytics (Reports) section. Legacy routes preserved. 404 handler present for unknown paths.

### Responsive design
Tailwind-based responsive layout: collapsible desktop sidebar (`lg:w-[264px]` collapsed to `lg:w-[78px]`), mobile slide-over drawer (`lg:hidden`), main content margin adjusts (`lg:pl-[264px]` / `lg:pl-[78px]`). Grid layouts use `lg:grid-cols-*` / `xl:grid-cols-*` breakpoints. No dedicated mobile testing performed, but standard Tailwind responsive classes used throughout.

### API error handling
Axios response interceptor normalizes errors: extracts `detail.message`, falls back to `data.message`, handles `ECONNABORTED` (timeout) and missing-response (network/CORS) cases. Sets `status`, `detail`, `isNetworkError` on the thrown Error. Context action creators catch errors and show toast notifications. 409 handled as "Safety Gate Blocked" in `decideRecoveryMatch` and `decideRecommendation`.

### Loading states
- `PageFallback` spinner for lazy page chunks
- `LoadingState` component in `Ui.jsx`
- Per-page loading flags (`analysisLoading`, `syncing`, `submitting`, `runLoading`)
- Global `loading` flag in AppContext drives initial bootstrap state
- Backend-unreachable banner in `AppLayout` with Retry Connection button

### Known performance issues
None identified. Build is fast (7.83s), bundles are reasonably sized. Charts chunk (Recharts) is the largest at 468 kB — expected for a charting library. No code-splitting beyond route-level lazy loading.

### Actual test results
```
npm run build → 2091 modules transformed, built in 7.83s, ZERO errors/warnings
```
No unit/integration test suite exists in the project (no `vitest`, `jest`, or `testing-library` dependencies). Verification described in README was manual browser testing, not automated.

---

## 5. Important Files

OpenCode should inspect these before making changes:

| File | Purpose |
|------|---------|
| `src/App.jsx` | Route table — add/modify routes here; lazy imports + Suspense + 404 |
| `src/components/Sidebar.jsx` | `navSections` array — controls navigation; add new pages here |
| `src/components/Topbar.jsx` | `pageMeta` — breadcrumb titles per route |
| `src/components/AppLayout.jsx` | Shell: sidebar, topbar, footer, backend-unreachable banner, theme |
| `src/context/AppContext.jsx` | Global state + all API-bound action creators; where to wire `api.js` calls to UI |
| `src/services/api.js` | Complete Axios/FastAPI endpoint contract — the integration layer to connect |
| `src/services/mockService.js` | Deterministic demo calculations — reference for expected data shapes when replacing mocks |
| `src/data/mockData.js` | All synthetic demo data — projects, materials, suppliers, recommendations, charts |
| `src/components/Ui.jsx` | Shared primitives: `SectionCard`, `DemoTag`, `InfoBanner`, `LoadingState`, `EmptyState`, `ProgressBar`, `Tabs` |
| `.env` / `.env.example` | Env vars for backend URL and mock flag |
| `vercel.json` | SPA rewrite config for Vercel deployment |
| `vite.config.js` | Vite dev server config (port 5173) |
| `tailwind.config.js` | Design tokens (colors, fonts, shadows, border radius) |
| `FRONTEND_HANDOVER_REPORT.md` | This report |

---

## 6. Pending Work

### Critical issues
1. **No backend connection.** Zero `api.js` endpoints are wired to any page. Frontend is 100% demo-mode. Must connect `VITE_API_BASE_URL` to the deployed FastAPI/Render backend and replace Context/mock-service reads with API calls.
2. **No authentication.** Axios interceptor reads `buildcycle.token` from localStorage but no login flow exists to set it.
3. **Stale README branding.** `README.md` still says "BuildCycle AI" — should be updated to "Nexus Cycle AI".

### Backend integration requirements
1. Deploy FastAPI backend (separately developed) and obtain its URL (e.g., Render).
2. Set `VITE_API_BASE_URL` to the backend URL (Vercel build-time env var for production; `.env` for local dev).
3. Keep `VITE_USE_MOCK=false` for live mode.
4. In `AppContext.jsx`, replace local-state reads with `api.js` calls for: bootstrap, projects, materials, recovery, suppliers, recommendations, agents, workflows, historical, waste.
5. Implement login/token storage to populate `buildcycle.token` for the bearer interceptor.
6. Preserve human approval gates for procurement, recovery, and waste recommendations (already present in UI modals).
7. Test end-to-end with the live backend before modifying working demo features.

### Minor UI improvements
1. Update `README.md` title/brand from BuildCycle AI → Nexus Cycle AI.
2. Add automated tests (vitest + testing-library) — none exist currently.
3. Consider adding route-level error boundaries for lazy-loaded pages.
4. The `AppContext` `resetDemoData` calls `api.workspace.resetDemo()` which will fail offline — add demo fallback.

---

## 7. OpenCode Handover Instructions

1. **Preserve all completed frontend work.** Do not delete or rewrite any existing pages, components, or the `api.js` contract.
2. **Do not rebuild the frontend from scratch.** The architecture (Vite + React 18 + Tailwind + React Router + Context API) is complete and build-verified.
3. **Do not unnecessarily change the existing architecture.** Keep lazy route loading, `AppContext` state pattern, `DemoTag` badges, and the `api.js` endpoint structure.
4. **Do not modify backend functionality.** Backend is developed separately; frontend only.
5. **First inspect the current code and this report.** Read `src/App.jsx`, `src/services/api.js`, `src/context/AppContext.jsx`, and `src/components/Sidebar.jsx` before making changes.
6. **Coordinate frontend API integration with the separately developed backend.** Confirm expected request/response shapes match `api.js` assumptions before wiring.
7. **Test before modifying working features.** Run `npm run build` after any change to confirm no regressions. Verify in dev mode (`npm run dev`) that pages still render.

---

## 8. Final Output

### Short summary

1. **Frontend completion percentage: ~75%.** All 15 pages (including the 9 required) are implemented and build-verified, but 0% of backend API endpoints are wired — the app runs 100% in demo mode. Build is green (2091 modules, 7.83s, zero errors).

2. **Completed modules:** Dashboard, Projects, Project Details, Material Intelligence, Waste Intelligence, Construction Memory (new), Agent Center, Procurement, Recovery, AI Recommendations (new), Atlassian Integration (new), Decision Center, Reports, Settings, 404. Plus shared components (Sidebar, Topbar, AppLayout, DataTable, Modal, Charts, Ui, RecommendationCard, ProjectForm), AppContext state layer, api.js contract, mockService demo calculations, mockData synthetic data.

3. **Remaining work:** Wire `api.js` endpoints to UI (replace mock reads), implement authentication/token flow, connect `VITE_API_BASE_URL` to deployed FastAPI backend, preserve human approval gates, update README branding, add automated tests.

4. **Build and test results:** `npm run build` — PASS, 2091 modules, 7.83s, zero errors/warnings. Output in `dist/`. No automated test suite exists.

5. **Important files:** `src/App.jsx` (routes), `src/components/Sidebar.jsx` (nav), `src/context/AppContext.jsx` (state + API actions), `src/services/api.js` (endpoint contract), `src/services/mockService.js` (demo calculations), `src/data/mockData.js` (synthetic data), `.env`/`.env.example` (env vars), `vercel.json` (Vercel deploy).

6. **Exact next steps for OpenCode:**
   - Read `src/App.jsx`, `src/services/api.js`, `src/context/AppContext.jsx`, `src/components/Sidebar.jsx`
   - Obtain deployed FastAPI backend URL; set `VITE_API_BASE_URL` in `.env` (local) and Vercel env (production)
   - Wire `api.js` calls into `AppContext` action creators, replacing mock-data reads
   - Implement login to populate `buildcycle.token` for bearer auth
   - Run `npm run build` and `npm run dev` to verify no regressions
   - Test end-to-end with live backend before touching working demo features
