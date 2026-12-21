import { invoke, view } from "@forge/bridge";
import { AGENT_IDS, agentCompleteness } from "./agentStatus";
import type { NormalizedJiraContext } from "./jiraMapping";

interface ResolverError {
  code: string;
  message: string;
  raw?: unknown;
}

interface ResolverResult {
  success: boolean;
  status: number;
  data?: any;
  error?: ResolverError;
}

interface AppState {
  context: NormalizedJiraContext | null;
  recommendation: any | null;
  pagination: { pages: number; truncated: boolean; maxIssues: number } | null;
  loading: boolean;
  running: boolean;
  error: ResolverError | null;
  nexusProject: { id: string | null; name: string | null } | null;
  lastSync: string;
}

const state: AppState = {
  context: null,
  recommendation: null,
  pagination: null,
  loading: false,
  running: false,
  error: null,
  nexusProject: null,
  lastSync: "",
};

function h(tag: string, className?: string, text?: string | HTMLElement): HTMLElement {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text instanceof HTMLElement) el.append(text);
  else if (text !== undefined) el.textContent = text;
  return el;
}

function badge(text: string, tone: string): HTMLElement {
  const el = h("span", `badge badge-${tone}`, text);
  return el;
}

function section(title: string, body: HTMLElement, actions?: HTMLElement): HTMLElement {
  const wrapper = h("section", "card");
  const header = h("div", "card-header");
  header.append(h("h2", "card-title", title));
  if (actions) header.append(actions);
  wrapper.append(header, body);
  return wrapper;
}

function kvList(items: Array<[string, unknown]>): HTMLElement {
  const list = h("dl", "kv");
  for (const [key, value] of items) {
    const row = h("div", "kv-row");
    row.append(h("dt", "kv-key", key));
    row.append(h("dd", "kv-value", value === null || value === undefined ? "—" : String(value)));
    list.append(row);
  }
  return list;
}

function summaryList(title: string, values: unknown[] | undefined | null, emptyLabel = "None reported"): HTMLElement {
  const wrapper = h("div", "sub-block");
  wrapper.append(h("h4", "sub-title", title));
  if (!values || values.length === 0) {
    wrapper.append(h("p", "muted", emptyLabel));
    return wrapper;
  }
  const list = h("ul", "plain-list");
  for (const value of values) {
    list.append(h("li", "", typeof value === "string" ? value : JSON.stringify(value)));
  }
  wrapper.append(list);
  return wrapper;
}

function renderDict(title: string, value: unknown): HTMLElement {
  const wrapper = h("div", "sub-block");
  wrapper.append(h("h4", "sub-title", title));
  if (value === null || value === undefined || value === "") {
    wrapper.append(h("p", "muted", "Not reported."));
    return wrapper;
  }
  if (typeof value === "string") {
    wrapper.append(h("p", "", value));
    return wrapper;
  }
  if (Array.isArray(value)) {
    wrapper.append(summaryList(title, value));
    return wrapper;
  }
  if (typeof value === "object") {
    const record = value as Record<string, unknown>;
    const entries = Object.entries(record).slice(0, 25);
    wrapper.append(
      kvList(entries.map(([key, val]) => [key, typeof val === "object" ? JSON.stringify(val) : val])),
    );
    if (Object.keys(record).length > 25) {
      wrapper.append(h("p", "muted", "… additional keys are shown in the full JSON."));
    }
    const details = h("details", "json-details");
    details.append(h("summary", "", "Full JSON"));
    const pre = h("pre", "json");
    pre.textContent = JSON.stringify(value, null, 2);
    details.append(pre);
    wrapper.append(details);
    return wrapper;
  }
  wrapper.append(h("p", "", String(value)));
  return wrapper;
}

function renderJsonDetails(title: string, value: unknown): HTMLElement {
  const details = h("details", "json-details");
  details.append(h("summary", "", title));
  const pre = h("pre", "json");
  pre.textContent = JSON.stringify(value, null, 2);
  details.append(pre);
  return details;
}

function renderAgentContributions(recommendation: any): HTMLElement {
  const body = h("div", "agent-table-wrap");
  const table = h("table", "data-table");
  const thead = h("thead");
  const headRow = h("tr");
  for (const label of ["Agent", "Status", "Evidence", "Gates", "Missing", "Errors"]) {
    headRow.append(h("th", "", label));
  }
  thead.append(headRow);
  table.append(thead);

  const tbody = h("tbody");
  const contributions = Array.isArray(recommendation?.agent_contributions)
    ? recommendation.agent_contributions
    : [];
  const byId = new Map<string, any>();
  for (const contribution of contributions) {
    if (contribution?.agent_id) byId.set(String(contribution.agent_id), contribution);
  }

  for (const agentId of AGENT_IDS) {
    const contribution = byId.get(agentId);
    const row = h("tr");
    row.append(h("td", "", agentId));
    if (contribution) {
      row.append(
        h("td", "", String(contribution.status ?? "UNKNOWN")),
        h("td", "", contribution.evidence_count != null ? String(contribution.evidence_count) : "—"),
        h("td", "", contribution.gate_findings_count != null ? String(contribution.gate_findings_count) : "—"),
        h("td", "", contribution.missing_information_count != null ? String(contribution.missing_information_count) : "—"),
        h("td", "", contribution.errors_count != null ? String(contribution.errors_count) : "—"),
      );
      if (contribution.run_notes) {
        row.append(h("td", "", String(contribution.run_notes)));
      } else {
        row.append(h("td", "", "—"));
      }
    } else {
      for (let i = 0; i < 5; i += 1) row.append(h("td", "muted", "NOT REPORTED"));
      row.append(h("td", "muted", "—"));
    }
    tbody.append(row);
  }
  table.append(tbody);
  body.append(table);

  if (contributions.length === 0) {
    body.append(
      h(
        "p",
        "muted",
        "This response did not include per-agent contributions. The eight expected agents are listed above; missing entries are shown as NOT REPORTED rather than inferred.",
      ),
    );
  }
  return body;
}

function renderRecommendation(recommendation: any, context: NormalizedJiraContext): HTMLElement {
  const wrap = h("div");
  const confidence = recommendation?.decision_confidence ?? {};
  const confidenceScore =
    typeof confidence.score === "number" ? `${Math.round(confidence.score * 100)}%` : "—";
  const confidenceBand = confidence.band ?? "—";

  const completeness = agentCompleteness(recommendation);
  if (completeness.isComplete) {
    wrap.append(h("p", "muted", "All eight specialist agents reported COMPLETE results."));
  } else {
    const details = [
      completeness.missing.length > 0 ? `Missing: ${completeness.missing.join(", ")}` : "",
      completeness.nonComplete.length > 0
        ? `Not COMPLETE: ${completeness.nonComplete.join(", ")}`
        : "",
    ]
      .filter(Boolean)
      .join(" ");
    wrap.append(
      h(
        "p",
        "warn-text",
        `Agent completeness: ${completeness.reported} of 8 reported. ${details}`,
      ),
    );
  }

  const header = h("div", "rec-header");
  header.append(h("h3", "rec-title", String(recommendation?.decision ?? "Unknown decision")));
  header.append(
    badge(`Confidence ${confidenceScore}`, "ok"),
    badge(`Band: ${confidenceBand}`, "muted"),
  );
  if (recommendation?.synthetic_data_notice) {
    header.append(badge("Synthetic data", "warn"));
  }
  wrap.append(header);

  const facts = h("div", "fact-grid");
  facts.append(
    kvList([
      ["Recommended option", recommendation?.recommended_option_id ?? "—"],
      ["Proposed action", recommendation?.proposed_action ?? "—"],
      ["Weakest dimension", recommendation?.weakest_dimension ?? "—"],
      ["Evidence items", recommendation?.evidence_ids?.length ?? 0],
      ["Data origins", (recommendation?.data_origins_present ?? []).join(", ") || "—"],
      ["Run log", recommendation?.run_log_id ?? "—"],
    ]),
  );
  wrap.append(section("Recommendation", facts));

  if (recommendation?.rationale) {
    wrap.append(
      section("Rationale", h("p", "", String(recommendation.rationale))),
    );
  }

  const optionsBody = h("div");
  if (Array.isArray(recommendation?.option_assessments) && recommendation.option_assessments.length > 0) {
    const table = h("table", "data-table");
    const thead = h("thead");
    const headRow = h("tr");
    for (const label of ["Option", "Tier", "Decision", "Equipment/ID"]) headRow.append(h("th", "", label));
    thead.append(headRow);
    table.append(thead);
    const tbody = h("tbody");
    for (const option of recommendation.option_assessments.slice(0, 10)) {
      const row = h("tr");
      row.append(
        h("td", "", String(option?.option_id ?? "—")),
        h("td", "", String(option?.tier ?? "—")),
        h("td", "", String(option?.decision ?? "—")),
        h("td", "", String(option?.equipment_id ?? option?.quotation_id ?? "—")),
      );
      tbody.append(row);
    }
    table.append(tbody);
    optionsBody.append(table);
    optionsBody.append(
      renderJsonDetails("Full option assessments JSON", recommendation.option_assessments),
    );
  } else {
    optionsBody.append(h("p", "muted", "No option assessments were returned."));
  }
  wrap.append(section("Option assessments", optionsBody));

  const agentsBody = h("div");
  agentsBody.append(
    h("p", "muted", "All eight specialist agents are listed. Missing entries are NOT REPORTED, not inferred."),
  );
  agentsBody.append(renderAgentContributions(recommendation));
  wrap.append(section("Agent contributions", agentsBody));

  const intelligence = h("div", "grid-two");
  intelligence.append(
    renderDict("Technical validation", recommendation?.technical_validation_summary),
    renderDict("Project risk", recommendation?.project_risk_summary),
    renderDict("Waste reduction", recommendation?.waste_intelligence_summary),
    renderDict("Procurement / financial intelligence", recommendation?.financial_intelligence),
    renderDict("Construction memory", recommendation?.construction_memory_summary),
    renderDict("Cost implications", recommendation?.cost_implications),
  );
  wrap.append(section("Intelligence summaries", intelligence));

  const listsBody = h("div");
  listsBody.append(
    summaryList("Outstanding risks", recommendation?.outstanding_risks),
    summaryList("Unresolved contradictions", recommendation?.unresolved_contradictions),
    summaryList("Required approvals", recommendation?.required_approvals),
    summaryList("Assumptions", recommendation?.assumptions),
    summaryList("Parallel resolution plan", recommendation?.parallel_resolution_plan),
  );
  wrap.append(section("Risks, approvals and assumptions", listsBody));

  const dataBody = h("div");
  dataBody.append(
    kvList([
      ["Data origins present", (recommendation?.data_origins_present ?? []).join(", ") || "—"],
      [
        "Synthetic data notice",
        recommendation?.synthetic_data_notice ?? "No synthetic-data notice was returned",
      ],
      ["No action authorised", recommendation?.no_action_authorised == null ? "—" : String(recommendation.no_action_authorised)],
      [
        "Handoffs",
        (recommendation?.handoff_ids ?? []).length > 0 ? `${recommendation.handoff_ids.length} handoff(s)` : "—",
      ],
    ]),
  );
  dataBody.append(summaryList("Evidence IDs", recommendation?.evidence_ids));
  dataBody.append(
    renderJsonDetails("Full FinalRecommendation JSON", recommendation),
  );
  wrap.append(section("Data provenance and evidence", dataBody));

  // Jira-side mapping/data quality is shown separately, but include the request provenance here.
  wrap.append(
    section(
      "Jira context used for this run",
      kvList([
        ["Jira project", `${context.project.key} — ${context.project.name}`],
        ["Issues retrieved", context.issueCount],
        ["Retrieved at", context.retrievedAt],
        ["Mapping source", context.mapping.source],
      ]),
    ),
  );

  return wrap;
}

function renderProjectContext(context: NormalizedJiraContext): HTMLElement {
  const body = h("div");
  const headerRow = h("div", "rec-header");
  headerRow.append(h("h3", "rec-title", `${context.project.key} — ${context.project.name}`));
  headerRow.append(badge("Jira connected", "ok"));
  body.append(headerRow);

  body.append(
    kvList([
      ["Project ID", context.project.id],
      ["Project key", context.project.key],
      ["Issues retrieved", context.issueCount],
      ["Retrieved at", context.retrievedAt],
      ["Project type", context.project.projectType ?? "—"],
      ["Project URL", context.project.url ?? "—"],
    ]),
  );

  if (context.project.description) {
    body.append(h("p", "", `Description: ${context.project.description}`));
  }
  if (context.issueCount === 0) {
    body.append(h("p", "warn-text", "No issues were retrieved. The engine should report insufficient evidence."));
  }
  return section("Project context", body);
}

function renderDataQuality(context: NormalizedJiraContext, pagination: AppState["pagination"]): HTMLElement {
  const body = h("div");
  const grid = h("div", "grid-two");
  grid.append(
    summaryList("Verified Jira metadata", context.dataQuality.verified),
    summaryList("Extracted but unverified", context.dataQuality.extractedUnverified),
    summaryList("Missing information", context.dataQuality.missing),
    summaryList("Insufficient evidence", context.dataQuality.insufficientEvidence),
  );
  body.append(grid);

  const mappingBody = h("div");
  mappingBody.append(h("h4", "sub-title", "Mapping notes"));
  for (const note of context.mapping.extractionNotes) mappingBody.append(h("p", "", `• ${note}`));
  mappingBody.append(h("h4", "sub-title", "Limitations"));
  for (const limit of context.mapping.limitations) mappingBody.append(h("p", "", `• ${limit}`));
  mappingBody.append(
    kvList([
      ["Structured data extracted", context.mapping.structuredDataExtracted.length === 0 ? "None" : String(context.mapping.structuredDataExtracted.length)],
      ["Unverified text fields", context.mapping.unverifiedTextFields.join(", ")],
    ]),
  );
  if (pagination) {
    mappingBody.append(
      kvList([
        ["Pages fetched", String(pagination.pages)],
        ["Issue cap", String(pagination.maxIssues)],
        ["Truncated by cap", pagination.truncated ? "Yes" : "No"],
      ]),
    );
  }
  body.append(mappingBody);
  body.append(
    h(
      "p",
      "warn-text",
      "Jira issues are not automatically construction material records. No quantities, costs, supplier quotes, or equipment condition data were inferred.",
    ),
  );
  return section("Data quality and mapping", body);
}

function renderLoading(message: string): HTMLElement {
  const wrapper = h("div", "card center");
  wrapper.append(h("div", "spinner", ""));
  wrapper.append(h("p", "", message));
  return wrapper;
}

function renderError(error: ResolverError | null): HTMLElement {
  const body = h("div");
  body.append(h("h3", "rec-title", "Integration error"));
  body.append(kvList([
    ["Code", error?.code ?? "UNKNOWN"],
    ["Message", error?.message ?? "Unknown error"],
  ]));
  if (error?.code === "NO_NEXUS_PROJECT_LINK") {
    body.append(
      h(
        "p",
        "warn-text",
        "This Jira project has no active Nexus mapping. An administrator must create a Jira-to-Nexus project mapping before the recommendation can run.",
      ),
    );
  }
  if (error?.code === "JIRA_PROJECT_NOT_MAPPED") {
    body.append(
      h(
        "p",
        "warn-text",
        "The Jira site and project are not mapped to a Nexus project. Create or activate a mapping on the Nexus backend.",
      ),
    );
  }
  if (error?.code === "MAPPING_INVALID_NEXUS_PROJECT") {
    body.append(
      h(
        "p",
        "warn-text",
        "The mapping exists but points to a Nexus project that is no longer available. Update the mapping.",
      ),
    );
  }
  if (error?.code === "NEXUS_PROJECT_NOT_FOUND") {
    body.append(
      h(
        "p",
        "warn-text",
        "The mapped Nexus project was not found in Nexus. Check the mapping and Nexus connectivity.",
      ),
    );
  }
  if (error?.code === "AUTHENTICATION_NOT_CONFIGURED") {
    body.append(
      h(
        "p",
        "warn-text",
        "The Nexus backend has no shared secret configured. Set BACKEND_SHARED_SECRET on both Forge and the backend.",
      ),
    );
  }
  if (error?.code === "UNAUTHORIZED") {
    body.append(
      h(
        "p",
        "warn-text",
        "The Nexus backend rejected the request credentials. Verify BACKEND_SHARED_SECRET on both sides.",
      ),
    );
  }
  if (error?.code === "TIMEOUT_ERROR") {
    body.append(
      h(
        "p",
        "warn-text",
        "The Jira or Nexus request exceeded its timeout. Check connectivity and retry.",
      ),
    );
  }
  if (error?.code === "NETWORK_ERROR") {
    body.append(
      h(
        "p",
        "warn-text",
        "The Nexus backend could not be reached. Verify BACKEND_EGRESS_URL and network egress.",
      ),
    );
  }
  if (error?.code === "INVALID_RESPONSE") {
    body.append(
      h(
        "p",
        "warn-text",
        "The Nexus backend returned an unexpected response without a recommendation object.",
      ),
    );
  }
  if (error?.code === "CONFIGURATION_ERROR") {
    body.append(
      h(
        "p",
        "warn-text",
        /Jira site/i.test(error.message)
          ? "Configure the Jira site server-side with: forge variables set JIRA_SITE <jira-site>."
          : /shared secret/i.test(error.message)
            ? "Configure the shared secret server-side with: forge variables set BACKEND_SHARED_SECRET <secret>."
            : "Configure the Nexus backend URL server-side with: forge variables set BACKEND_EGRESS_URL <verified-backend-url>. Do not use a placeholder or loopback address in production.",
      ),
    );
  }
  const retry = h("button", "button", "Retry");
  retry.addEventListener("click", () => {
    state.error = null;
    void init();
  });
  body.append(retry);
  return section("Error", body);
}

function render(): void {
  const content = document.getElementById("content");
  if (!content) return;
  content.replaceChildren();

  if (state.loading) {
    content.append(renderLoading("Loading Jira project context…"));
    return;
  }
  if (state.error) {
    content.append(renderError(state.error));
    return;
  }
  if (!state.context) {
    content.append(
      section("Project context", h("p", "", "Open this page inside a Jira project to load its context.")),
    );
    return;
  }

  content.append(renderProjectContext(state.context));

  const actions = h("div", "actions");
  const runButton = h("button", "button primary", state.running ? "Running…" : "Run Nexus recommendation") as HTMLButtonElement;
  runButton.disabled = state.running;
  runButton.addEventListener("click", () => void runRecommendation());
  const refreshButton = h("button", "button", "Refresh Jira context") as HTMLButtonElement;
  refreshButton.disabled = state.running;
  refreshButton.addEventListener("click", () => void init());
  actions.append(runButton, refreshButton);
  const mappingLine = state.nexusProject
    ? `Resolved Nexus project: ${state.nexusProject.name ?? "—"} (${state.nexusProject.id ?? "unknown"})`
    : "Run the recommendation to resolve the Jira-to-Nexus mapping.";
  content.append(
    section(
      "Actions",
      h(
        "p",
        "muted",
        `${mappingLine} Jira integration is read-only in this milestone. Jira write actions will be introduced in a later milestone.`,
      ),
      actions,
    ),
  );

  if (state.running) {
    content.append(renderLoading("Running the eight-agent Nexus engine…"));
    return;
  }

  if (state.recommendation) {
    content.append(
      section("Construction intelligence", renderRecommendation(state.recommendation, state.context)),
    );
  } else {
    content.append(
      section(
        "Construction intelligence",
        h("p", "", "Run the Nexus recommendation to process this Jira context with the existing eight-agent engine."),
      ),
    );
  }

  content.append(renderDataQuality(state.context, state.pagination));
}

function resolveErrorMessage(error: unknown): ResolverError {
  if (typeof error === "object" && error !== null && "code" in error) {
    const anyError = error as ResolverError;
    return { code: anyError.code ?? "RESOLVER_ERROR", message: anyError.message ?? "Unknown error", raw: anyError.raw };
  }
  return { code: "RESOLVER_ERROR", message: error instanceof Error ? error.message : "Unknown error" };
}

async function invokeResolver(operation: string, payload: unknown): Promise<ResolverResult> {
  const result = (await invoke("nexusResolver", { operation, ...(payload as object) })) as ResolverResult;
  if (!result || typeof result.success !== "boolean") {
    return { success: false, status: 0, error: { code: "RESOLVER_ERROR", message: "Malformed resolver response" } };
  }
  return result;
}

interface ViewContextLike {
    project?: { id?: string; key?: string; name?: string } | null;
  }

  async function loadContext(): Promise<void> {
    state.loading = true;
    state.error = null;
    state.recommendation = null;
    state.pagination = null;
    render();

    try {
      const extension = (await view.getContext()) as ViewContextLike | null;
      const project = extension?.project;
    if (!project?.id && !project?.key) {
      throw Object.assign(new Error("No Jira project context is available. Open this page inside a Jira project."), {
        code: "NO_PROJECT_CONTEXT",
      });
    }

    const projectResult = await invokeResolver("getProjectContext", {
      projectIdOrKey: project.id ?? project.key,
    });
    if (!projectResult.success) throw projectResult.error ?? { code: "RESOLVER_ERROR", message: "Project context failed" };

    const projectData = projectResult.data;
    const issuesResult = await invokeResolver("getIssues", {
      projectKey: projectData.project.key,
      project: projectData.project,
      maxIssues: 50,
    });
    if (!issuesResult.success) throw issuesResult.error ?? { code: "RESOLVER_ERROR", message: "Issue retrieval failed" };

    const data = issuesResult.data;
    if (!data.jiraSite) {
      throw Object.assign(
        new Error("Jira site is not configured. Set JIRA_SITE via: forge variables set JIRA_SITE <jira-site>"),
        { code: "CONFIGURATION_ERROR" },
      );
    }
    state.context = {
      source: "jira",
      retrievedAt: new Date().toISOString(),
      jiraSite: data.jiraSite,
      project: data.project,
      issueCount: data.issueCount,
      issues: data.issues,
      dataQuality: data.dataQuality,
      mapping: data.mapping,
    };
    state.pagination = data.pagination ?? null;
    state.lastSync = new Date().toISOString();
  } catch (error) {
    state.error = resolveErrorMessage(error);
  } finally {
    state.loading = false;
    render();
  }
}

async function runRecommendation(): Promise<void> {
  if (!state.context) {
    await loadContext();
    return;
  }
  state.running = true;
  state.error = null;
  render();

  try {
    const result = await invokeResolver("runRecommendation", {
      jiraContext: state.context,
    });
    if (!result.success) throw result.error ?? { code: "RESOLVER_ERROR", message: "Recommendation failed" };
    const payload = result.data ?? {};
    const recommendation = payload.recommendation ?? payload;
    const nexusPayload = payload.nexus ?? payload;
    state.recommendation = recommendation;
    state.nexusProject = {
      id: nexusPayload.nexusProjectId ?? recommendation.nexusProjectId ?? null,
      name: nexusPayload.nexusProjectName ?? recommendation.nexusProjectName ?? null,
    };
    state.lastSync = new Date().toISOString();
  } catch (error) {
    state.error = resolveErrorMessage(error);
  } finally {
    state.running = false;
    render();
  }
}

function injectStyles(): void {
  if (document.getElementById("ncai-styles")) return;
  const style = document.createElement("style");
  style.id = "ncai-styles";
  style.textContent = `
    :root { color-scheme: light; }
    * { box-sizing: border-box; }
    body { margin: 0; background: #f4f5f7; color: #172b4d; font: 14px/1.45 -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif; }
    #root { min-height: 100vh; }
    .ncai { max-width: 1040px; margin: 0 auto; padding: 20px 16px 40px; }
    .ncai-header { margin-bottom: 16px; }
    .ncai-header h1 { font-size: 20px; margin: 0 0 4px; }
    .ncai-header p { margin: 0; color: #5e6b76; }
    .card { background: #fff; border: 1px solid #dfe1e6; border-radius: 8px; padding: 16px; margin: 0 0 16px; box-shadow: 0 1px 2px rgba(9,30,66,0.04); }
    .card-header { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 12px; flex-wrap: wrap; }
    .card-title { font-size: 16px; margin: 0; }
    .rec-title { font-size: 18px; margin: 0; }
    .muted { color: #5e6b76; }
    .warn-text { color: #974f0c; background: #fffae6; border: 1px solid #ffe399; border-radius: 6px; padding: 10px 12px; }
    .center { text-align: center; }
    .spinner { width: 28px; height: 28px; border: 3px solid #dfe1e6; border-top-color: #0052cc; border-radius: 50%; margin: 0 auto 10px; animation: ncai-spin 0.8s linear infinite; }
    @keyframes ncai-spin { to { transform: rotate(360deg); } }
    .badge { display: inline-block; padding: 3px 9px; border-radius: 10px; font-size: 12px; font-weight: 600; background: #ebecf0; color: #172b4d; }
    .badge-ok { background: #defbce; color: #006644; }
    .badge-warn { background: #ffeac2; color: #974f0c; }
    .badge-bad { background: #ffdce5; color: #bf2600; }
    .badge-muted { background: #ebecf0; color: #5e6b76; }
    .rec-header { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
    .fact-grid { margin-top: 4px; }
    .kv { margin: 0; display: grid; gap: 6px; }
    .kv-row { display: grid; grid-template-columns: 220px 1fr; gap: 12px; }
    .kv-key { color: #5e6b76; }
    .kv-value { font-weight: 500; word-break: break-word; }
    .actions { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
    .actions input { flex: 1 1 240px; min-width: 0; padding: 8px 10px; border: 1px solid #dfe1e6; border-radius: 4px; font: inherit; }
    .button { padding: 9px 14px; border: 1px solid #dfe1e6; background: #fff; color: #172b4d; border-radius: 4px; font: inherit; cursor: pointer; }
    .button:hover:not(:disabled) { background: #f4f5f7; }
    .button.primary { background: #0052cc; border-color: #0052cc; color: #fff; }
    .button.primary:hover:not(:disabled) { background: #0747a6; }
    .button:disabled { opacity: 0.6; cursor: not-allowed; }
    .data-table { width: 100%; border-collapse: collapse; font-size: 13px; }
    .data-table th, .data-table td { text-align: left; padding: 8px 10px; border-bottom: 1px solid #ebecf0; vertical-align: top; }
    .data-table th { background: #f4f5f7; font-weight: 600; }
    .agent-table-wrap { overflow-x: auto; }
    .grid-two { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; }
    .sub-block { margin-bottom: 14px; }
    .sub-block:last-child { margin-bottom: 0; }
    .sub-title { font-size: 14px; margin: 0 0 6px; }
    .plain-list { margin: 0; padding-left: 18px; }
    .json-details { margin-top: 10px; }
    .json-details summary { cursor: pointer; color: #0052cc; }
    pre.json { white-space: pre-wrap; word-break: break-word; background: #f4f5f7; border: 1px solid #dfe1e6; border-radius: 4px; padding: 12px; max-height: 420px; overflow: auto; font-size: 12px; }
    @media (max-width: 600px) { .kv-row { grid-template-columns: 1fr; gap: 2px; } .ncai { padding: 12px 10px 32px; } }
  `;
  document.head.append(style);
}

async function init(): Promise<void> {
  await loadContext();
}

void (async function main(): Promise<void> {
  injectStyles();
  const root = document.getElementById("root");
  if (!root) return;
  root.className = "ncai";
  root.append(
    h("header", "ncai-header", h("h1", "", "Nexus Cycle AI")),
  );
  const content = h("div", "ncai-content");
  root.append(content);
  // `content` is used by render() through the #content id; keep a stable mount point.
  const mount = h("div", "ncai-content");
  mount.id = "content";
  root.append(mount);
  await init();
})();