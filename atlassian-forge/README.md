# atlassian-forge

Nexus Cycle AI Atlassian Forge Application Foundation

## Overview

This repository contains the Forge application foundation for integrating Nexus Cycle AI
with the Atlassian ecosystem (Jira, Confluence, Rovo, MCP).

**Current Milestone: B - Foundation**

The Forge app provides:
- Integration status display within Jira/Confluence navigation
- Backend connectivity checking against the Nexus Cycle AI FastAPI backend
- Least-privilege permission configuration
- Foundation for future Jira, Confluence, and Rovo integrations

**Critical Architecture Pattern:**

The Forge app uses a **Forge Resolver Function** pattern for backend communication:

```
Custom UI (browser)  →  @forge/bridge.invoke('nexusResolver')  →  Forge Resolver
                                                       ↓
                                              (backend runtime, process.env access)
                                                       ↓
                                                  HTTP →  Nexus FastAPI
```

This pattern ensures that:
- ✅ Custom UI never directly accesses Forge environment variables
- ✅ Custom UI never contains backend credentials
- ✅ Backend URL is read from process.env ONLY in the Forge backend runtime
- ✅ Minimal attack surface - secrets are not exposed to the frontend

## Directory Structure

```
atlassian-forge/
├── manifest.yml     # Forge app manifest (required)
├── src/
│   ├── index.ts      # Custom UI module entry point (browser runtime)
│   ├── resolver.ts   # Resolver function (Forge backend runtime)
│   └── index.ts      # UI rendering and status display
└── README.md         # This file
```

## Forge Manifest (manifest.yml)

The `manifest.yml` is the primary configuration file for the Forge app. It declares:

- **App identity**: ID, name, description, licensing
- **Modules**: What the app extends (custom UI + resolver)
- **Permissions**: Least-privilege OAuth 2.1 scopes + external egress
- **Resolvers**: Configuration for the backend resolver function

Key sections:

```yaml
# Illustrative excerpt. The working manifest is manifest.yml; the app ID is
# assigned by Atlassian and must match the installed app.
app:
  id: "ari:cloud:ecosystem::app/791cfec4-8078-48a0-a4b6-0b0d8fdad51e"
  description: "Construction intelligence platform - 8 specialist agent orchestration"
  licensing:
    enabled: true
  runtime:
    name: nodejs26.x
    memoryMB: 256
    architecture: arm64

modules:
  jira:projectPage:
    - key: nexus-cycle-ai-page
      resource: nexus-main
      resolver:
        function: resolver
      title: "Nexus Cycle AI"
      layout: native

  function:
    - key: resolver
      handler: resolver.handler

resources:
  - key: nexus-main
    path: dist

permissions:
  scopes:
    - read:jira-work
  external:
    fetch:
      # Populate with the verified backend hostname(s) per deployment.
      backend: []

# Forge variables (set via CLI, not hardcoded):
#   forge variables set BACKEND_EGRESS_URL <verified-backend-url>
#   or: forge kvs set backend_url <verified-backend-url>
```

## Custom UI (src/index.ts)

Displays Nexus Cycle AI integration status within Jira/Confluence navigation.

**How it works:**

1. Custom UI loads in the Jira/Confluence iframe
2. On `DOMContentLoaded`, it invokes the resolver via `@forge/bridge.invoke('nexusResolver')`
3. The resolver runs in the Forge backend runtime, reads `process.env.BACKEND_EGRESS_URL`,
   makes HTTP calls to the Nexus FastAPI backend, and returns results
4. The Custom UI displays the resolver results - **never** directly accesses `process.env`
5. If the backend URL is not configured, the UI shows a configuration required state

**Key constraints (enforced by architecture):**

- ❌ Custom UI MUST NOT directly access `process.env`
- ❌ Custom UI MUST NOT contain backend credentials
- ✅ All backend communication is handled by the resolver in the Forge backend runtime
- ✅ The Custom UI only sees structured results from the resolver

**Bridge invocation pattern:**

```javascript
// In Custom UI (src/index.ts):
const resolverResult = await window.ForgeBridge.invoke("nexusResolver", {
  operation: "healthCheck",
  timeoutMs: 10000,
});
```

**UI States:**

- **Configuration required**: Backend URL not set - show setup instructions
- **Loading**: Show spinner while resolver invocation is in progress
- **Operational**: Backend reachable - show success status with agent info
- **Error**: Backend unreachable or invocation failed - show error with retry option

## Resolver Function (src/resolver.ts)

Runs in the Forge backend runtime. Has access to `process.env.BACKEND_EGRESS_URL` and can make
HTTP calls to the Nexus Cycle AI FastAPI backend.

**Key exports:**

- `resolverCallBackendApi<T>()`: Generic secured API call function
- `resolverCheckBackendHealth()`: Convenience function for `/api/v1/health` endpoint
- `resolverGetBackendStatus()`: Configuration status display
- `ResolverNexusApiEndpoint` enum: All API endpoint constants
- `resolverHealthCheck()`: Shortcut function
- `invokeResolver()`: Primary entry point for Custom UI invocation via `@forge/bridge.invoke()`

**Backend URL configuration:**

The backend URL is read from `process.env.BACKEND_EGRESS_URL`, which is set during Forge app
deployment via:

```bash
# Method 1: Forge variables (recommended for most use cases)
forge variables set BACKEND_EGRESS_URL <verified-backend-url>

# Method 2: Forge KVS (alternative method)
forge kvs set backend_url <verified-backend-url>
```

Use a verified staging/production hostname (and optional base path) here. Local
development may use `http://localhost:8000`, but that value must never be used
for a deployed/production app.

**Error handling:**

The resolver classified error codes:
- `CONFIGURATION_ERROR`: Backend URL not set
- `HTTP_X`: Non-2xx response with status code
- `JSON_PARSE_ERROR`: Response not valid JSON
- `TIMEOUT_ERROR`: Request exceeded timeout
- `NETWORK_ERROR`: fetch() failure

## Milestone C — Read-only Jira Integration (implemented, live verification pending)

**Flow:** Custom UI (`src/index.ts`) → Forge resolver (`src/resolver.ts`,
`src/jiraResolver.ts`, `src/jiraMapping.ts`) → Nexus
`POST /api/v1/jira/recommendation` → the existing eight-agent engine.

**Resolver operations:** `getProjectContext`, `getIssues`,
`runRecommendation`, `healthCheck`.

**Bounds and data rules:**

- Up to 50 Jira issues, a 180-day lookback, and 20 pages max; the Nexus
  endpoint accepts at most 200 issues.
- Jira summaries/descriptions are preserved as unverified free text. No
  quantities, costs, supplier quotes, equipment condition, or financial values
  are inferred.
- Only display names are used for assignee/reporter (no emails/account IDs).
- The integration is read-only: no Jira write operations.
- The Nexus endpoint requires a linked Nexus project ID, resolves an existing
  `ProjectRequirement` (or drafts one), and defaults the engine evidence scope
  to the store's documents (bounded to 500) when the client does not provide one.

**Status:** Source, Forge build/lint, 22 Forge unit tests, and 6 backend
endpoint integration tests pass. Live Jira/backend installation and
end-to-end testing remain unverified; the Milestone C report records
`PARTIAL` and the exact prerequisites.

## Installation & Configuration

### Prerequisites

1. Atlassian developer account
2. Forge CLI installed: `npm install -g @atlassian/cli`
3. Nexus Cycle AI backend running (FastAPI)
4. This Forge app directory at the expected path

### Step 1: Set Up Backend URL

The backend URL must be configured for the Forge app to communicate with the Nexus Cycle AI backend.

**Forge variables (recommended):**

```bash
# From the atlassian-forge directory
forge variables set BACKEND_EGRESS_URL <verified-backend-url>
```

**Forge KVS (alternative):**

```bash
forge kvs set backend_url <verified-backend-url>
```

**Required backend URL format:**
- Deployed/staging: `https://<verified-hostname>[/optional-base-path]`
- Local development only: `http://localhost:8000` (never use for production)

**Endpoints expected:**
- `GET /api/v1/health` - Backend health check
- `POST /api/v1/jira/recommendation` - Run the eight-agent engine on a normalized Jira context (Milestone C)
- `POST /api/v1/workflows/run` - Workspace workflow runner (existing endpoint)

### Step 2: Install the Forge App

```bash
# From the atlassian-forge directory
forge start   # starts local tunnel (ngrok) at http://localhost:3000
forge install # installs app to your Atlassian site
```

During installation, you'll be prompted to authorize the requested scopes:
- `read:jira-work` - Read Jira work items/projects (the only scope in the active manifest)

### Step 3: Verify Integration

After installation, navigate to the Nexus Cycle AI section in Jira or Confluence.
The custom UI should display the integration status by invoking the resolver
via the Forge bridge. The UI will show "Configuration required" until the
backend URL is set, then "Operational" if the health check passes.

### Step 4: Check Logs

```bash
forge logs   # view function logs
```

### Step 5: Verify Bridge Invocation

In the browser console, you can test the bridge invocation:

```javascript
// Example: manually invoke the resolver
window.ForgeBridge.invoke("nexusResolver", {
  operation: "healthCheck",
  timeoutMs: 10000
}).then(result => {
  console.log("Resolver result:", result);
}).catch(err => {
  console.error("Bridge invoke error:", err);
});
```

### Local Development

```bash
# From the atlassian-forge directory
forge start

# This starts a ngrok tunnel and makes the app available at:
# http://localhost:3000 (or similar)

# The app will attempt to invoke the resolver, which reads
# BACKEND_EGRESS_URL from environment. If not configured,
# it will show "Configuration required".
```

### Build & Deployment

```bash
# From the atlassian-forge directory
forge deploy   # deploys to Forge cloud

# Or for production:
forge build    # build the app package
```

### Testing Without an Atlassian Site

If you do not have an Atlassian developer site available:

1. The `forge start` command will still work with a ngrok tunnel
2. The resolver will show "Configuration required" until `BACKEND_EGRESS_URL` is set
3. All code validation (TypeScript, imports, etc.) can be verified locally
4. The bridge invocation pattern is validated through code review

**Cannot verify without:** Actual Atlassian site with Jira/Confluence,
real backend FastAPI instance, Forge variables configuration.

### Production Deployment

1. Ensure all required scopes are declared in `manifest.yml`
2. Set up `BACKEND_EGRESS_URL` via `forge variables set` or `forge kvs set`
3. Test all API endpoints with real data
4. Review egress permissions for security compliance
5. Monitor Forge usage within free tier allowances
6. Verify bridge invocation works from the Custom UI

### Known Limitations and Current Status

1. **No live Atlassian site/backend verification**: The Forge foundation and
   Milestone C code are built and unit/integration tested, but live Jira,
   backend installation, egress, and end-to-end runs are not verified.
2. **Backend URL must be configured**: The app shows "Configuration required"
   until `BACKEND_EGRESS_URL` is set with a verified hostname; the production
   hostname is unknown.
3. **Backend authentication is unverified**: The resolver currently sends no
   credential; the backend auth contract must be confirmed/implemented before
   live integration (never in the browser).
4. **Jira integration is read-only**: No Jira write operations.
5. **No Rovo agent integration**: Added in Milestone E
6. **No custom MCP skills**: Added in Milestone F
7. **Free tier limitations**: Forge usage within monthly allowances

### Roadmap (Future Milestones)

- **Milestone C**: Read-only Jira context + Nexus endpoint implemented; live
  verification pending (see the Milestone C report).
- **Milestone D**: Confluence documentation retrieval + Construction Memory connection
- **Milestone E**: Rovo agent integration + construction intelligence access
- **Milestone F**: Atlassian MCP integration + custom skills
- **Milestone G**: Frontend integration + end-to-end testing

## License

Proprietary - Nexus Cycle AI Platform
