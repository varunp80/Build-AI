import assert from 'node:assert/strict';
import test from 'node:test';
import {
  formatActivityTimestamp,
  normalizeActivities,
  normalizeActivity,
  normalizeEvidenceDetail,
  normalizeResolvedEvidence,
} from '../src/utils/adapters.js';
import {
  AGENT_IDS,
  agentCompleteness,
  agentStatusLabel,
  agentStatusTone,
} from '../src/utils/agentStatus.js';

test('normalizeEvidenceDetail maps source_document_id and does not conflate issuer with doc_type', () => {
  const normalized = normalizeEvidenceDetail(
    {
      record_version: 2,
      record: {
        evidence_id: 'EV-000017',
        source_document_id: 'DOC-TX-VERIF',
        issuer: 'Site Inspector',
        extracted_passage: 'Serial verified',
      },
    },
    'EV-FALLBACK',
  );

  assert.equal(normalized.evidence_id, 'EV-000017');
  assert.equal(normalized.document_id, 'DOC-TX-VERIF');
  assert.equal(normalized.doc_type, 'Not specified');
  assert.equal(normalized.issuer, 'Site Inspector');
  assert.equal(normalized.evidence_tier, 'UNSPECIFIED');
  assert.equal(normalized.data_origin, 'UNKNOWN');
  assert.equal(normalized.excerpt, 'Serial verified');
  assert.equal(normalized.record_version, 2);
});

test('normalizeResolvedEvidence maps source_document_id to document_id', () => {
  const rows = normalizeResolvedEvidence([
    { evidence_id: 'EV-1', source_document_id: 'DOC-1', evidence_tier: 'T1' },
    { evidence_id: 'EV-2' },
  ]);
  assert.equal(rows[0].document_id, 'DOC-1');
  assert.equal(rows[0].evidence_tier, 'T1');
  assert.equal(rows[1].document_id, '—');
  assert.equal(rows[1].evidence_tier, 'UNSPECIFIED');
});

test('normalizeActivities derives time from created_at when time is absent', () => {
  const items = normalizeActivities([
    { id: 'a1', title: 'Bootstrapped', created_at: '2026-12-22T09:00:00Z' },
    { id: 'a2', title: 'Local', time: 'Just now' },
    { id: 'a3', title: 'No timestamp' },
  ]);
  assert.ok(items[0].time && items[0].time !== '—');
  assert.equal(items[1].time, 'Just now');
  assert.equal(items[2].time, '—');
  assert.equal(formatActivityTimestamp('not-a-date'), 'not-a-date');
  assert.equal(normalizeActivity(null), null);
});

test('agentCompleteness tracks all 8 canonical agents and detects missing/partial entries', () => {
  assert.equal(AGENT_IDS.length, 8);

  const empty = agentCompleteness(null);
  assert.equal(empty.total, 8);
  assert.equal(empty.reported, 0);
  assert.equal(empty.missing.length, 8);
  assert.equal(empty.isComplete, false);

  const partial = agentCompleteness({
    agent_contributions: AGENT_IDS.slice(0, 7).map((id, idx) => ({
      agent_id: id,
      status: idx === 5 ? 'PARTIAL' : 'COMPLETE',
    })),
  });
  assert.equal(partial.reported, 7);
  assert.deepEqual(partial.missing, ['construction_memory']);
  assert.deepEqual(partial.nonComplete, ['waste_intelligence']);
  assert.equal(partial.isComplete, false);

  const complete = agentCompleteness({
    agent_contributions: AGENT_IDS.map((id) => ({ agent_id: id, status: 'COMPLETE' })),
  });
  assert.equal(complete.reported, 8);
  assert.deepEqual(complete.missing, []);
  assert.deepEqual(complete.nonComplete, []);
  assert.equal(complete.isComplete, true);

  assert.equal(agentStatusLabel(null), 'NOT REPORTED');
  assert.equal(agentStatusLabel({ status: 'PARTIAL' }), 'PARTIAL');
  assert.equal(agentStatusTone('COMPLETE'), 'success');
  assert.equal(agentStatusTone('PARTIAL'), 'warning');
  assert.equal(agentStatusTone('NOT REPORTED'), 'danger');
});
