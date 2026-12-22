// Shared frontend display guard. The backend remains the authority: this helper
// only prevents the UI from presenting an unsafe approval as available.

const isDecided = (rec) => !['pending', 'review'].includes(rec?.status);

export function approvalBlockReason(rec) {
  if (!rec || isDecided(rec)) return null;

  const gateEntries = Object.entries(rec.gates || {});
  if (gateEntries.length === 0) {
    return 'Approval blocked: no safety-gate evidence was recorded for this recommendation.';
  }

  const nonPassing = gateEntries
    .map(([key, value]) => [key, typeof value === 'string' ? value : value?.status])
    .filter(([, status]) => status !== 'PASS')
    .map(([key, status]) => `${key} (${status || 'MISSING'})`);

  if (nonPassing.length > 0) {
    return `Approval blocked: unresolved or failing gates must PASS first — ${nonPassing.join(', ')}.`;
  }

  if (rec.optionTier && rec.optionTier !== 'CLEARED') {
    return `Approval blocked: option tier is ${rec.optionTier}, not CLEARED.`;
  }

  const unproven = gateEntries
    .filter(([, val]) => {
      if (typeof val === 'string') return false;
      return val?.status === 'PASS' && !(val.evidence_ids?.length || val.evidenceIds?.length);
    })
    .map(([key]) => key);
  if (unproven.length) {
    return `Approval blocked: PASS gates lack stored evidence provenance — ${unproven.join(', ')}.`;
  }

  return null;
}
