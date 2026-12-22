// Shared response normalization adapters between FastAPI contracts and SPA views.
// Never fabricate missing backend values; expose explicit fallbacks instead.

export function normalizeEvidenceDetail(payload, evidenceId) {
  const safePayload = payload || {};
  const record = safePayload.record || safePayload;
  return {
    ...record,
    evidence_id: record.evidence_id || evidenceId || '—',
    evidence_tier: record.evidence_tier || 'UNSPECIFIED',
    document_id: record.source_document_id || record.document_id || '—',
    doc_type: record.doc_type || 'Not specified',
    issuer: record.issuer || null,
    data_origin: record.data_origin || 'UNKNOWN',
    excerpt: record.extracted_passage || record.excerpt || '',
    record_version: safePayload.record_version ?? null,
  };
}

export function normalizeResolvedEvidence(items) {
  return (Array.isArray(items) ? items : []).map((item) => ({
    ...item,
    document_id: item?.source_document_id || item?.document_id || '—',
    evidence_tier: item?.evidence_tier || 'UNSPECIFIED',
  }));
}

export function formatActivityTimestamp(raw) {
  if (!raw || typeof raw !== 'string') return null;
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) return raw;
  return parsed.toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function normalizeActivity(activity) {
  if (!activity || typeof activity !== 'object') return activity;
  const time = activity.time || formatActivityTimestamp(activity.created_at) || '—';
  return {
    ...activity,
    time,
  };
}

export function normalizeActivities(items) {
  return (Array.isArray(items) ? items : []).map(normalizeActivity);
}
