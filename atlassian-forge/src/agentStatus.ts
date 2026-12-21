export const AGENT_IDS = [
  "discover_assets",
  "assess_interoperability",
  "assess_condition",
  "assess_transfer_authorization",
  "analyse_procurement",
  "waste_intelligence",
  "project_risk",
  "construction_memory",
] as const;

export type AgentId = (typeof AGENT_IDS)[number];

export interface AgentContributionLike {
  agent_id?: string | null;
  status?: string | null;
}

export interface AgentCompleteness {
  reported: number;
  missing: string[];
  nonComplete: string[];
  isComplete: boolean;
}

/**
 * Determine whether all eight specialist agents reported COMPLETE results.
 * Missing entries and PARTIAL/FAILED results are reported explicitly; they are
 * never treated as a complete analysis.
 */
export function agentCompleteness(
  recommendation: { agent_contributions?: AgentContributionLike[] | null } | null | undefined,
): AgentCompleteness {
  const contributions = Array.isArray(recommendation?.agent_contributions)
    ? recommendation.agent_contributions
    : [];
  const byId = new Map<string, AgentContributionLike>();
  for (const contribution of contributions) {
    const id = contribution?.agent_id;
    if (typeof id === "string" && id !== "" && !byId.has(id)) {
      byId.set(id, contribution);
    }
  }

  const missing = AGENT_IDS.filter((id) => !byId.has(id));
  const nonComplete = AGENT_IDS.filter((id) => {
    const contribution = byId.get(id);
    return contribution !== undefined && contribution.status !== "COMPLETE";
  });

  return {
    reported: AGENT_IDS.length - missing.length,
    missing,
    nonComplete,
    isComplete: missing.length === 0 && nonComplete.length === 0,
  };
}