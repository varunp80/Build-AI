import { asUser, route, type RequestInit as ForgeRequestInit } from "@forge/api";
import Resolver from "@forge/resolver";
import {
  collectJiraIssues,
  type NormalizedJiraContext,
} from "./jiraMapping";
import { createNexusResolver, type JiraResolverDeps } from "./jiraResolver";
import { callNexusJson } from "./nexusClient";

const JIRA_SEARCH_FIELDS = [
  "summary",
  "description",
  "issuetype",
  "status",
  "priority",
  "assignee",
  "reporter",
  "created",
  "updated",
  "labels",
  "project",
  "key",
  "id",
];

const MAX_ISSUES = 50;
const MAX_PAGES = 20;
const JIRA_LOOKBACK_DAYS = 180;
const JIRA_TIMEOUT_MS = 15_000;
const NEXUS_TIMEOUT_MS = 60_000;

function jiraError(message: string, code = "JIRA_REQUEST_ERROR"): Error {
  return Object.assign(new Error(message), { code });
}

function assertProjectKey(key: string): string {
  const value = key.trim();
  if (!/^[A-Za-z0-9_]+$/.test(value)) {
    throw jiraError("Invalid Jira project key", "VALIDATION_ERROR");
  }
  return value;
}

function requireBackendUrl(): string {
  const base = process.env.BACKEND_EGRESS_URL;
  if (!base || base.trim() === "") {
    throw Object.assign(
      new Error(
        "Backend URL not configured. Set BACKEND_EGRESS_URL via: forge variables set BACKEND_EGRESS_URL <backend-url>",
      ),
      { code: "CONFIGURATION_ERROR" },
    );
  }
  return base.trim();
}

function requireBackendSecret(): string {
  const secret = process.env.BACKEND_SHARED_SECRET;
  if (!secret || secret.trim() === "") {
    throw Object.assign(
      new Error(
        "Backend shared secret not configured. Set BACKEND_SHARED_SECRET via: forge variables set BACKEND_SHARED_SECRET <secret>",
      ),
      { code: "CONFIGURATION_ERROR" },
    );
  }
  return secret;
}

function withTimeout<T>(promise: Promise<T>, message: string): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const timer = setTimeout(
      () => reject(Object.assign(new Error(message), { code: "TIMEOUT_ERROR" })),
      JIRA_TIMEOUT_MS,
    );
    promise.then(
      (value) => {
        clearTimeout(timer);
        resolve(value);
      },
      (error) => {
        clearTimeout(timer);
        reject(error);
      },
    );
  });
}

async function jiraRequest(
  path: string,
  init?: ForgeRequestInit,
): Promise<unknown> {
  return withTimeout(
    (async () => {
      const response = await asUser().requestJira(route`${path}`, init);
      if (!response.ok) {
        const detail = await response.text().catch(() => "");
        throw jiraError(`Jira request failed (${response.status})${detail ? `: ${detail}` : ""}`);
      }
      return response.json();
    })(),
    "Jira request timed out.",
  );
}

async function fetchJiraProject(projectIdOrKey: string): Promise<unknown> {
  return jiraRequest(`/rest/api/3/project/${encodeURIComponent(projectIdOrKey)}`);
}

async function fetchJiraIssues(
  projectKey: string,
  maxIssues: number,
): Promise<{ rawIssues: unknown[]; pages: number; truncated: boolean }> {
  const key = assertProjectKey(projectKey);
  const cappedMax = Math.min(MAX_ISSUES, Math.max(1, Math.floor(maxIssues)));
  const jql = `project = "${key}" AND updated >= -${JIRA_LOOKBACK_DAYS}d ORDER BY updated DESC`;

  const fetchPage = async (pageToken?: string) => {
    return withTimeout(
      (async () => {
        const body: Record<string, unknown> = {
          jql,
          fields: JIRA_SEARCH_FIELDS,
          maxResults: 50,
        };
        if (pageToken) body.nextPageToken = pageToken;

        const response = await asUser().requestJira(route`/rest/api/3/search/jql`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });

        if (!response.ok) {
          const detail = await response.text().catch(() => "");
          throw jiraError(
            `Jira issue search failed (${response.status})${detail ? `: ${detail}` : ""}`,
          );
        }
        return (await response.json()) as {
          issues: unknown[];
          isLast?: boolean;
          nextPageToken?: string | null;
        };
      })(),
      "Jira issue search timed out.",
    );
  };

  const collected = await collectJiraIssues(fetchPage, cappedMax, MAX_PAGES);
  return {
    rawIssues: collected.issues,
    pages: collected.pages,
    truncated: collected.truncated,
  };
}

async function checkNexusHealth(): Promise<unknown> {
  const url = new URL("/api/v1/health", requireBackendUrl()).toString();
  const response = await fetch(url, { headers: { Accept: "application/json" } });
  if (!response.ok) {
    throw Object.assign(
      new Error(`Nexus health check failed (${response.status})`),
      { code: "NEXUS_REQUEST_ERROR" },
    );
  }
  return response.json();
}

async function callNexus(payload: {
  jiraContext: NormalizedJiraContext;
}): Promise<unknown> {
  const url = new URL("/api/v1/jira/recommendation", requireBackendUrl()).toString();
  const secret = requireBackendSecret();
  const site = payload.jiraContext.jiraSite;
  if (!site) {
    throw Object.assign(
      new Error(
        "Jira site is not configured. Set JIRA_SITE via: forge variables set JIRA_SITE <jira-site>",
      ),
      { code: "CONFIGURATION_ERROR" },
    );
  }

  const result = await callNexusJson({
    url,
    timeoutMs: NEXUS_TIMEOUT_MS,
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      Authorization: `Bearer ${secret}`,
    },
    body: JSON.stringify({
      jiraSite: site,
      jiraProject: payload.jiraContext.project,
      issues: payload.jiraContext.issues,
      dataQuality: payload.jiraContext.dataQuality,
      mapping: payload.jiraContext.mapping,
    }),
  });

  if (!result.ok) {
    throw Object.assign(new Error(result.message), {
      code: result.code,
      status: result.status,
    });
  }

  const nexusResponse = result.data;
  if (
    !nexusResponse ||
    typeof nexusResponse !== "object" ||
    !(nexusResponse as any).recommendation ||
    typeof (nexusResponse as any).recommendation !== "object"
  ) {
    throw Object.assign(
      new Error("Nexus backend response is missing a recommendation object."),
      { code: "INVALID_RESPONSE" },
    );
  }
  return nexusResponse;
}

const deps: JiraResolverDeps = {
  fetchJiraProject,
  fetchJiraIssues,
  callNexus,
  checkNexusHealth,
  getJiraSite: () => process.env.JIRA_SITE,
};

const resolver = new Resolver();

resolver.define("nexusResolver", async ({ payload }: { payload: any }) => {
  const operation = payload?.operation;
  return createNexusResolver(deps).handle(operation, payload ?? {});
});

export const handler = resolver.getDefinitions();