import { test } from "node:test";
import assert from "node:assert/strict";
import { createNexusResolver } from "../src/jiraResolver.ts";

const project = { id: "10001", key: "ABC", name: "Alpha Bridge" };

const issueRaw = {
  id: "10002",
  key: "ABC-1",
  fields: {
    summary: "Replace main beam",
    description: "Unverified note",
    issuetype: { name: "Task" },
    status: { name: "In Progress" },
    priority: { name: "High" },
    assignee: { displayName: "Alice", emailAddress: "alice@example.com" },
    reporter: { displayName: "Bob" },
    created: "2026-01-01T00:00:00.000Z",
    updated: "2026-02-01T00:00:00.000Z",
    labels: ["structural"],
  },
};

function makeDeps(overrides: Record<string, unknown> = {}) {
  const calls = { project: [] as string[], issues: [] as Array<[string, number]>, nexus: [] as unknown[] };
  const deps = {
    fetchJiraProject: async (key: string) => {
      calls.project.push(key);
      return project;
    },
    fetchJiraIssues: async (key: string, max: number) => {
      calls.issues.push([key, max]);
      return { rawIssues: [issueRaw], pages: 1, truncated: false };
    },
    callNexus: async (payload: unknown) => {
      calls.nexus.push(payload);
      return { decision: "TRANSFER_AND_REUSE" };
    },
    ...overrides,
  };
  return { deps, calls };
}

test("getProjectContext returns the normalized project and zero issues", async () => {
  const { deps, calls } = makeDeps();
  const resolver = createNexusResolver(deps as any);
  const result = await resolver.handle("getProjectContext", { projectIdOrKey: "ABC" });
  assert.equal(result.success, true);
  assert.equal(result.status, 200);
  assert.equal(result.data.project.key, "ABC");
  assert.equal(result.data.issueCount, 0);
  assert.deepEqual(calls.project, ["ABC"]);
});

test("getProjectContext requires a project id or key", async () => {
  const { deps } = makeDeps();
  const resolver = createNexusResolver(deps as any);
  const result = await resolver.handle("getProjectContext", {});
  assert.equal(result.success, false);
  assert.equal(result.error?.code, "VALIDATION_ERROR");
});

test("getIssues caps the requested count at 50 and returns normalized issues", async () => {
  const { deps, calls } = makeDeps();
  const resolver = createNexusResolver(deps as any);
  const result = await resolver.handle("getIssues", {
    projectKey: "ABC",
    project,
    maxIssues: 100,
  });
  assert.equal(result.success, true);
  assert.equal(result.data.issueCount, 1);
  assert.equal(result.data.issues[0].assignee, "Alice");
  assert.ok(!JSON.stringify(result.data.issues[0]).includes("example.com"));
  assert.equal(result.data.pagination.maxIssues, 50);
  assert.deepEqual(calls.issues, [["ABC", 50]]);
});

test("getIssues accepts a project object and does not refetch it", async () => {
  const { deps, calls } = makeDeps();
  const resolver = createNexusResolver(deps as any);
  const result = await resolver.handle("getIssues", { projectKey: "ABC", project });
  assert.equal(result.success, true);
  assert.deepEqual(calls.project, []);
});

test("runRecommendation sends the normalized context without a client Nexus project id", async () => {
  const { deps, calls } = makeDeps({
    callNexus: async (payload: unknown) => {
      calls.nexus.push(payload);
      return {
        recommendation: { decision: "TRANSFER_AND_REUSE" },
        nexusProjectId: "nexus-123",
        nexusProjectName: "Alpha Bridge Nexus",
      };
    },
  });
  const resolver = createNexusResolver(deps as any);
  const result = await resolver.handle("runRecommendation", {
    jiraContext: {
      source: "jira",
      retrievedAt: new Date().toISOString(),
      jiraSite: "https://example.atlassian.net",
      project,
      issueCount: 1,
      issues: [issueRaw],
      dataQuality: {
        verified: [],
        extractedUnverified: [],
        missing: [],
        insufficientEvidence: [],
      },
      mapping: {
        source: "jira",
        extractionNotes: [],
        limitations: [],
        unverifiedTextFields: [],
        structuredDataExtracted: [],
      },
    },
  });
  assert.equal(result.success, true);
  assert.equal(result.data.recommendation.decision, "TRANSFER_AND_REUSE");
  assert.equal((calls.nexus[0] as any).nexusProjectId, undefined);
  assert.equal((calls.nexus[0] as any).jiraContext.jiraSite, "https://example.atlassian.net");
  assert.equal((calls.nexus[0] as any).jiraContext.project.key, "ABC");
  assert.equal(result.data.nexus.nexusProjectId, "nexus-123");
});

test("runRecommendation rejects a context without a jira site", async () => {
  const { deps, calls } = makeDeps();
  const resolver = createNexusResolver(deps as any);
  const result = await resolver.handle("runRecommendation", {
    jiraContext: { project, issues: [] },
  });
  assert.equal(result.success, false);
  assert.equal(result.error?.code, "CONFIGURATION_ERROR");
  assert.equal(calls.nexus.length, 0);
});

test("runRecommendation rejects a missing jiraContext", async () => {
  const { deps } = makeDeps();
  const resolver = createNexusResolver(deps as any);
  const result = await resolver.handle("runRecommendation", {});
  assert.equal(result.success, false);
  assert.equal(result.error?.code, "VALIDATION_ERROR");
});

test("unknown operations return VALIDATION_ERROR", async () => {
  const { deps } = makeDeps();
  const resolver = createNexusResolver(deps as any);
  const result = await resolver.handle("nope", {});
  assert.equal(result.success, false);
  assert.equal(result.error?.code, "VALIDATION_ERROR");
  assert.match(result.error?.message ?? "", /Unknown operation/);
});

test("dependency errors are surfaced with their code", async () => {
  const { deps } = makeDeps({
    fetchJiraProject: async () => {
      throw Object.assign(new Error("boom"), { code: "JIRA_REQUEST_ERROR" });
    },
  });
  const resolver = createNexusResolver(deps as any);
  const result = await resolver.handle("getProjectContext", { projectIdOrKey: "ABC" });
  assert.equal(result.success, false);
  assert.equal(result.error?.code, "JIRA_REQUEST_ERROR");
  assert.equal(result.error?.message, "boom");
});

test("healthCheck reports NOT_IMPLEMENTED when no health dependency is configured", async () => {
  const { deps } = makeDeps();
  const resolver = createNexusResolver(deps as any);
  const result = await resolver.handle("healthCheck", {});
  assert.equal(result.success, false);
  assert.equal(result.error?.code, "NOT_IMPLEMENTED");
});