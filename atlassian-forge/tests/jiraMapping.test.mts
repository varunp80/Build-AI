import { test } from "node:test";
import assert from "node:assert/strict";
import {
  adfToText,
  truncate,
  normalizeJiraProject,
  normalizeJiraIssue,
  normalizeJiraContext,
  buildNexusRequestText,
  collectJiraIssues,
} from "../src/jiraMapping.ts";

const project = { id: "10001", key: "ABC", name: "Alpha Bridge" };

const issueRaw = {
  id: "10002",
  key: "ABC-1",
  fields: {
    summary: "Replace main beam",
    description: {
      type: "doc",
      content: [
        { type: "heading", content: [{ type: "text", text: "Scope" }] },
        {
          type: "paragraph",
          content: [{ type: "text", text: "Unverified note about the beam." }],
        },
      ],
    },
    issuetype: { name: "Task" },
    status: { name: "In Progress" },
    priority: { name: "High" },
    assignee: { displayName: "Alice", emailAddress: "alice@example.com" },
    reporter: { displayName: "Bob" },
    created: "2026-01-01T00:00:00.000Z",
    updated: "2026-02-01T00:00:00.000Z",
    labels: ["structural", "steel"],
  },
};

test("adfToText converts ADF nodes and plain values to text", () => {
  assert.equal(adfToText("plain"), "plain");
  assert.equal(adfToText(null), "");
  assert.equal(
    adfToText({
      type: "doc",
      content: [
        { type: "paragraph", content: [{ type: "text", text: "a" }] },
        { type: "paragraph", content: [{ type: "text", text: "b" }] },
      ],
    }),
    "a\nb\n",
  );
});

test("truncate appends a marker and keeps short values intact", () => {
  assert.equal(truncate("short"), "short");
  const long = "x".repeat(5000);
  const out = truncate(long, 100);
  assert.equal(out.length, 100 + "… [truncated]".length);
  assert.ok(out.endsWith("… [truncated]"));
});

test("normalizeJiraProject extracts id, key, name and optional metadata", () => {
  const normalized = normalizeJiraProject({
    id: "10001",
    key: "ABC",
    name: "Alpha Bridge",
    projectType: "software",
    url: "https://example.atlassian.net/browse/ABC",
  });
  assert.deepEqual(
    { id: normalized.id, key: normalized.key, name: normalized.name },
    { id: "10001", key: "ABC", name: "Alpha Bridge" },
  );
  assert.equal(normalized.projectType, "software");
});

test("normalizeJiraProject rejects payloads missing id, key or name", () => {
  assert.throws(() => normalizeJiraProject({ id: "1", name: "No key" }), /JIRA_PROJECT_INVALID/);
});

test("normalizeJiraIssue keeps display names only and never emails or account IDs", () => {
  const normalized = normalizeJiraIssue(issueRaw);
  assert.equal(normalized.id, "10002");
  assert.equal(normalized.key, "ABC-1");
  assert.equal(normalized.summary, "Replace main beam");
  assert.equal(normalized.assignee, "Alice");
  assert.equal(normalized.reporter, "Bob");
  assert.ok(!JSON.stringify(normalized).includes("example.com"));
  assert.ok(!JSON.stringify(normalized).includes("accountId"));
  assert.equal(normalized.issueType, "Task");
  assert.equal(normalized.status, "In Progress");
  assert.equal(normalized.priority, "High");
  assert.deepEqual(normalized.labels, ["structural", "steel"]);
  assert.match(normalized.description ?? "", /Unverified note/);
});

test("normalizeJiraIssue tolerates already-normalized issues and missing optional fields", () => {
  const already = normalizeJiraIssue(issueRaw);
  const again = normalizeJiraIssue(already);
  assert.equal(again.key, "ABC-1");
  assert.equal(again.assignee, "Alice");
  const bare = normalizeJiraIssue({ id: "1", key: "ABC-2", summary: "Only summary" });
  assert.equal(bare.description, null);
  assert.deepEqual(bare.labels, []);
});

test("normalizeJiraContext records data quality and mapping without inventing structured data", () => {
  const context = normalizeJiraContext(project, [issueRaw], { retrievedAt: "2026-03-01T00:00:00.000Z" });
  assert.equal(context.source, "jira");
  assert.equal(context.retrievedAt, "2026-03-01T00:00:00.000Z");
  assert.equal(context.issueCount, 1);
  assert.equal(context.mapping.source, "jira");
  assert.deepEqual(context.mapping.structuredDataExtracted, []);
  assert.ok(context.dataQuality.verified.length > 0);
  assert.ok(context.dataQuality.missing.some((item) => /quantities/i.test(item)));
});

test("normalizeJiraContext flags insufficient evidence when no issues are returned", () => {
  const context = normalizeJiraContext(project, []);
  assert.equal(context.issueCount, 0);
  assert.ok(
    context.dataQuality.insufficientEvidence.some((item) => /No issues were retrieved/i.test(item)),
  );
});

test("buildNexusRequestText labels free text unverified and reports missing information", () => {
  const context = normalizeJiraContext(project, [issueRaw]);
  const text = buildNexusRequestText(context);
  assert.match(text, /UNVERIFIED free text/);
  assert.match(text, /ABC-1/);
  assert.match(text, /Replace main beam/);
  assert.match(text, /Missing information:/);
  assert.match(text, /No quantities, costs/);
  assert.ok(!text.includes("alice@example.com"));
});

test("collectJiraIssues follows nextPageToken until isLast", async () => {
  const pages = [
    { issues: [1, 2], nextPageToken: "t2" },
    { issues: [3], isLast: true },
  ];
  let calls = 0;
  const collected = await collectJiraIssues(async (token) => {
    assert.equal(token, calls === 0 ? undefined : "t2");
    calls += 1;
    return pages[calls - 1];
  }, 50, 20);
  assert.deepEqual(collected.issues, [1, 2, 3]);
  assert.equal(collected.pages, 2);
  assert.equal(collected.truncated, false);
});

test("collectJiraIssues stops at maxIssues and marks truncation", async () => {
  const collected = await collectJiraIssues(async () => ({ issues: [1, 2, 3, 4, 5] }), 3, 20);
  assert.deepEqual(collected.issues, [1, 2, 3]);
  assert.equal(collected.truncated, true);
  assert.equal(collected.pages, 1);
});

test("collectJiraIssues stops at maxPages with unique tokens", async () => {
  let calls = 0;
  const collected = await collectJiraIssues(async () => {
    calls += 1;
    return { issues: [calls], nextPageToken: `t${calls}` };
  }, 50, 3);
  assert.equal(collected.pages, 3);
  assert.deepEqual(collected.issues, [1, 2, 3]);
});

test("collectJiraIssues detects repeated nextPageToken", async () => {
  let calls = 0;
  const collected = await collectJiraIssues(async () => {
    calls += 1;
    return { issues: [calls], nextPageToken: "same" };
  }, 50, 20);
  assert.equal(collected.pages, 2);
  assert.deepEqual(collected.issues, [1, 2]);
});