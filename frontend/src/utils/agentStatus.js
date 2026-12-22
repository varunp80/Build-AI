// Canonical eight-agent list and completeness helper mirroring
// atlassian-forge/src/agentStatus.ts so SPA and Forge report identical status.

export const AGENT_IDS = [
  'discover_assets',
  'assess_interoperability',
  'assess_condition',
  'assess_transfer_authorization',
  'analyse_procurement',
  'waste_intelligence',
  'project_risk',
  'construction_memory',
];

export function agentCompleteness(recommendation) {
  const contributions = Array.isArray(recommendation?.agent_contributions)
    ? recommendation.agent_contributions
    : [];
  const byId = new Map();
  for (const contribution of contributions) {
    const id = contribution?.agent_id;
    if (typeof id === 'string' && id !== '' && !byId.has(id)) {
      byId.set(id, contribution);
    }
  }

  const missing = AGENT_IDS.filter((id) => !byId.has(id));
  const nonComplete = AGENT_IDS.filter((id) => {
    const contribution = byId.get(id);
    return contribution !== undefined && contribution.status !== 'COMPLETE';
  });

  return {
    total: AGENT_IDS.length,
    reported: AGENT_IDS.length - missing.length,
    missing,
    nonComplete,
    isComplete: missing.length === 0 && nonComplete.length === 0,
    byId: Object.fromEntries(byId),
  };
}

export function agentStatusLabel(contribution) {
  if (!contribution) return 'NOT REPORTED';
  return contribution.status || 'UNKNOWN';
}

export function agentStatusTone(status) {
  if (status === 'COMPLETE') return 'success';
  if (status === 'PARTIAL') return 'warning';
  return 'danger';
}
