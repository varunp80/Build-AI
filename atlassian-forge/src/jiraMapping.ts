/**
 * Pure Jira normalization and Jira-to-Nexus mapping helpers.
 *
 * Security/data-quality rules:
 * - Jira issues are NOT automatically construction material records.
 * - Free-text summaries/descriptions are preserved as unverified text.
 * - No quantities, costs, supplier quotes, equipment condition, or financial
 *   values are inferred or invented.
 * - Only display names are used for assignee/reporter (no emails/account IDs).
 * - Issue retrieval is bounded by the caller (max issues/pages).
 */

export interface JiraProject {
  id: string;
  key: string;
  name: string;
  projectType?: string | null;
  url?: string | null;
  description?: string | null;
}

export interface JiraIssue {
  id: string;
  key: string;
  summary: string;
  description?: string | null;
  issueType?: string | null;
  status?: string | null;
  priority?: string | null;
  /** Display name only. Do not include email addresses or account IDs. */
  assignee?: string | null;
  /** Display name only. Do not include email addresses or account IDs. */
  reporter?: string | null;
  created?: string | null;
  updated?: string | null;
  labels: string[];
}

export interface DataQuality {
  verified: string[];
  extractedUnverified: string[];
  missing: string[];
  insufficientEvidence: string[];
}

export interface JiraMapping {
  source: "jira";
  extractionNotes: string[];
  limitations: string[];
  unverifiedTextFields: string[];
  structuredDataExtracted: string[];
}

export interface NormalizedJiraContext {
  source: "jira";
  retrievedAt: string;
  jiraSite: string | null;
  project: JiraProject;
  issueCount: number;
  issues: JiraIssue[];
  dataQuality: DataQuality;
  mapping: JiraMapping;
}

export interface JiraSearchPage<T> {
  issues: T[];
  isLast?: boolean;
  nextPageToken?: string | null;
}

export interface CollectedIssues<T> {
  issues: T[];
  pages: number;
  truncated: boolean;
}

export const MAX_DESCRIPTION_LENGTH = 2000;
export const MAX_REQUEST_TEXT_LENGTH = 120_000;

const BLOCK_ADF_TYPES = new Set([
  "paragraph",
  "heading",
  "listItem",
  "codeBlock",
  "blockquote",
  "panel",
]);

/** Convert Atlassian Document Format (or plain text) to a plain string. */
export function adfToText(node: unknown, depth = 0): string {
  if (depth > 30) return "";
  if (typeof node === "string") return node;
  if (Array.isArray(node)) return node.map((n) => adfToText(n, depth + 1)).join(" ");
  if (!node || typeof node !== "object") return "";

  const n = node as Record<string, any>;
  if (n.type === "text" && typeof n.text === "string") return n.text;
  if (typeof n.value === "string" && !n.content) return n.value;

  const children = Array.isArray(n.content) ? n.content : [];
  const inner = children.map((c: unknown) => adfToText(c, depth + 1)).join("");
  if (BLOCK_ADF_TYPES.has(String(n.type))) return `${inner}\n`;
  return inner;
}

export function truncate(value: string, max = MAX_DESCRIPTION_LENGTH): string {
  if (value.length <= max) return value;
  return `${value.slice(0, max)}… [truncated]`;
}

function firstString(...values: unknown[]): string | null {
  for (const value of values) {
    if (typeof value === "string" && value.trim() !== "") return value;
  }
  return null;
}

function stringArray(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.filter((v): v is string => typeof v === "string");
}

function nameOf(value: unknown): string | null {
  if (typeof value === "string") return value.trim() !== "" ? value : null;
  if (!value || typeof value !== "object") return null;
  const maybeName = (value as Record<string, any>).name;
  return typeof maybeName === "string" && maybeName.trim() !== "" ? maybeName : null;
}

function displayNameOf(value: unknown): string | null {
  if (typeof value === "string") return value.trim() !== "" ? value : null;
  if (!value || typeof value !== "object") return null;
  const record = value as Record<string, any>;
  if (typeof record.displayName === "string" && record.displayName.trim() !== "") {
    return record.displayName;
  }
  return null;
}

/** Normalize a Jira project object from GET /rest/api/3/project/{idOrKey}. */
export function normalizeJiraProject(raw: unknown): JiraProject {
  const project = (raw && typeof raw === "object" ? raw : {}) as Record<string, any>;
  const id = firstString(project.id, project.key) ?? "";
  const key = firstString(project.key) ?? "";
  const name = firstString(project.name) ?? "";
  if (!id || !key || !name) {
    throw new Error("JIRA_PROJECT_INVALID: response is missing id, key, or name");
  }
  return {
    id,
    key,
    name,
    projectType: firstString(project.projectType, project.projectTypeName),
    url: firstString(project.url),
    description: typeof project.description === "string" ? project.description : null,
  };
}

/** Normalize a raw Jira issue (with a `fields` object) or an already-normalized issue. */
export function normalizeJiraIssue(raw: unknown): JiraIssue {
  const issue = (raw && typeof raw === "object" ? raw : {}) as Record<string, any>;
  const fields = issue.fields && typeof issue.fields === "object" ? issue.fields : issue;

  const id = firstString(issue.id, fields.id) ?? "";
  const key = firstString(issue.key) ?? "";
  const summary = firstString(fields.summary) ?? "";
  if (!id || !key) {
    throw new Error("JIRA_ISSUE_INVALID: issue is missing id or key");
  }

  const descriptionRaw = fields.description ?? null;
  const description =
    descriptionRaw === null || descriptionRaw === undefined
      ? null
      : truncate(adfToText(descriptionRaw).trim());

  return {
    id,
    key,
    summary,
    description: description && description.length > 0 ? description : null,
    issueType: nameOf(fields.issuetype),
    status: nameOf(fields.status),
    priority: nameOf(fields.priority),
    assignee: displayNameOf(fields.assignee),
    reporter: displayNameOf(fields.reporter),
    created: firstString(fields.created),
    updated: firstString(fields.updated),
    labels: stringArray(fields.labels),
  };
}

function buildDataQuality(issueCount: number): DataQuality {
  const verified = [
    "Jira project id/key/name",
    "Jira issue ids/keys, issue types, statuses, priorities, created/updated dates, and labels",
  ];
  const extractedUnverified = [
    "Issue summaries and descriptions (free text)",
    "Assignee/reporter display names (identity context only)",
  ];
  const missing = [
    "Structured quantities and units",
    "Costs, budgets, and supplier quotations",
    "Equipment condition/ownership/transfer-authorization records",
    "Financial intelligence and scheduling data",
  ];
  const insufficientEvidence: string[] = [];
  if (issueCount === 0) {
    insufficientEvidence.push(
      "No issues were retrieved for the project; there is no issue-level context for the agents.",
    );
  }
  insufficientEvidence.push(
    "No structured construction data was extracted from Jira; agents may report insufficient evidence rather than false confidence.",
  );
  return { verified, extractedUnverified, missing, insufficientEvidence };
}

function buildMapping(): JiraMapping {
  return {
    source: "jira",
    extractionNotes: [
      "Issue summaries and descriptions are preserved as unverified free text.",
      "Assignee/reporter display names are included for context only; no emails or account IDs are included.",
      "Issue metadata (key, type, status, priority, dates, labels) is preserved as Jira-sourced values.",
      "No quantities, costs, supplier quotes, equipment condition records, or financial values were inferred.",
    ],
    limitations: [
      "Jira issues are not automatically construction material records.",
      "Issue descriptions are unverified text and require human verification before use as evidence.",
      "The absence of a field in Jira is reported as missing, not defaulted to zero or a neutral value.",
      "If the available Jira information is insufficient for an agent, the agent should report the limitation.",
    ],
    unverifiedTextFields: ["summary", "description", "assignee", "reporter"],
    structuredDataExtracted: [],
  };
}

/** Build a normalized Jira context from raw project/issue payloads. */
export function normalizeJiraContext(
  rawProject: unknown,
  rawIssues: unknown[],
  options: { retrievedAt?: string; jiraSite?: string | null } = {},
): NormalizedJiraContext {
  const project = normalizeJiraProject(rawProject);
  const issues = rawIssues.map(normalizeJiraIssue);
  const dataQuality = buildDataQuality(issues.length);
  const mapping = buildMapping();
  return {
    source: "jira",
    retrievedAt: options.retrievedAt ?? new Date().toISOString(),
    jiraSite: options.jiraSite ?? null,
    project,
    issueCount: issues.length,
    issues,
    dataQuality,
    mapping,
  };
}

/** Build a bounded, clearly-labelled request text for the Nexus orchestrator. */
export function buildNexusRequestText(context: NormalizedJiraContext): string {
  const lines: string[] = [];
  lines.push("Jira-derived context — UNVERIFIED free text. This is not a construction material record.");
  lines.push(`Jira site: ${context.jiraSite ?? "unknown"}.`);
  lines.push(
    `Project: ${context.project.key} — ${context.project.name} (id: ${context.project.id}).`,
  );
  lines.push(`Issues retrieved: ${context.issueCount} (bounded by the Forge integration limit).`);
  lines.push("");

  const tail: string[] = ["", "Mapping notes:"];
  for (const note of context.mapping.extractionNotes) tail.push(`- ${note}`);
  tail.push("Limitations:");
  for (const limit of context.mapping.limitations) tail.push(`- ${limit}`);
  tail.push("Missing information:");
  for (const item of context.dataQuality.missing) tail.push(`- ${item}`);
  tail.push("Insufficient evidence:");
  for (const item of context.dataQuality.insufficientEvidence) tail.push(`- ${item}`);

  const budget = Math.max(
    0,
    MAX_REQUEST_TEXT_LENGTH -
      (lines.join("\n").length + tail.join("\n").length + 1),
  );
  const issueLines: string[] = [];
  let used = 0;
  let omitted = false;

  if (context.issues.length === 0) {
    issueLines.push("No issues were retrieved. The engine should report insufficient evidence.");
  } else {
    for (const issue of context.issues) {
      const meta = [
        issue.issueType ? `type: ${issue.issueType}` : null,
        issue.status ? `status: ${issue.status}` : null,
        issue.priority ? `priority: ${issue.priority}` : null,
        issue.updated ? `updated: ${issue.updated}` : null,
        issue.labels.length > 0 ? `labels: ${issue.labels.join(", ")}` : null,
      ]
        .filter(Boolean)
        .join("; ");
      const block = [`- ${issue.key} — ${issue.summary}${meta ? ` (${meta})` : ""}`];
      if (issue.description) block.push(`  Description: ${issue.description}`);
      const blockLen = block.reduce((sum, line) => sum + line.length + 1, 0);
      if (used + blockLen > budget) {
        omitted = true;
        break;
      }
      issueLines.push(...block);
      used += blockLen;
    }
    if (omitted) {
      issueLines.push(
        "...[remaining Jira issue descriptions omitted to respect the request size limit]",
      );
    }
  }

  lines.push(...issueLines);
  lines.push(...tail);
  return lines.join("\n");
}

/**
 * Collect Jira issues using token pagination.
 * The page fetcher is injectable for tests. Stops at maxIssues, maxPages,
 * isLast, or when a page has no nextPageToken.
 */
export async function collectJiraIssues<T>(
  fetchPage: (pageToken?: string) => Promise<JiraSearchPage<T>>,
  maxIssues: number,
  maxPages = 20,
): Promise<CollectedIssues<T>> {
  const issues: T[] = [];
  const seenTokens = new Set<string>();
  let pageToken: string | undefined;
  let pages = 0;
  let truncated = false;

  while (pages < maxPages) {
    const page = await fetchPage(pageToken);
    pages += 1;

    for (const issue of page.issues ?? []) {
      if (issues.length >= maxIssues) {
        truncated = true;
        break;
      }
      issues.push(issue);
    }
    if (issues.length >= maxIssues) break;

    const hasMore = page.isLast !== true && Boolean(page.nextPageToken);
    if (!hasMore) break;

    const next = page.nextPageToken as string;
    if (seenTokens.has(next)) break;
    seenTokens.add(next);
    pageToken = next;
  }

  return { issues, pages, truncated };
}