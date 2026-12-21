import { test } from "node:test";
import assert from "node:assert/strict";
import { AGENT_IDS, agentCompleteness } from "../src/agentStatus.ts";

function contribution(agentId: string, status: string) {
  return { agent_id: agentId, status };
}

test("agentCompleteness reports all eight agents complete", () => {
  const recommendation = {
    agent_contributions: AGENT_IDS.map((id) => contribution(id, "COMPLETE")),
  };
  const completeness = agentCompleteness(recommendation);
  assert.equal(completeness.reported, 8);
  assert.deepEqual(completeness.missing, []);
  assert.deepEqual(completeness.nonComplete, []);
  assert.equal(completeness.isComplete, true);
});

test("agentCompleteness reports missing agents explicitly", () => {
  const recommendation = {
    agent_contributions: AGENT_IDS.slice(0, 7).map((id) => contribution(id, "COMPLETE")),
  };
  const completeness = agentCompleteness(recommendation);
  assert.equal(completeness.reported, 7);
  assert.deepEqual(completeness.missing, ["construction_memory"]);
  assert.deepEqual(completeness.nonComplete, []);
  assert.equal(completeness.isComplete, false);
});

test("agentCompleteness reports non-COMPLETE statuses", () => {
  const recommendation = {
    agent_contributions: AGENT_IDS.map((id) => {
      if (id === "assess_condition") return contribution(id, "PARTIAL");
      if (id === "project_risk") return contribution(id, "FAILED");
      return contribution(id, "COMPLETE");
    }),
  };
  const completeness = agentCompleteness(recommendation);
  assert.equal(completeness.reported, 8);
  assert.deepEqual(completeness.missing, []);
  assert.deepEqual(completeness.nonComplete, ["assess_condition", "project_risk"]);
  assert.equal(completeness.isComplete, false);
});

test("agentCompleteness handles missing contributions and duplicates", () => {
  const completeness = agentCompleteness(null);
  assert.equal(completeness.reported, 0);
  assert.equal(completeness.missing.length, AGENT_IDS.length);
  assert.equal(completeness.isComplete, false);

  const duplicate = agentCompleteness({
    agent_contributions: [
      contribution("discover_assets", "FAILED"),
      contribution("discover_assets", "COMPLETE"),
      ...AGENT_IDS.slice(1).map((id) => contribution(id, "COMPLETE")),
    ],
  });
  assert.equal(duplicate.reported, 8);
  assert.deepEqual(duplicate.nonComplete, ["discover_assets"]);
  assert.equal(duplicate.isComplete, false);
});