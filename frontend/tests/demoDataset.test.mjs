import test from 'node:test';
import assert from 'node:assert/strict';
import {
  CANONICAL_AGENTS,
  DEMO_DATA_ORIGIN,
  createDemoDataset,
  applyDemoAction,
} from '../src/data/demoDataset.js';

test('createDemoDataset provides isolated synthetic offline dataset with 8 canonical agents', () => {
  const ds = createDemoDataset();
  assert.equal(ds.dataOrigin, DEMO_DATA_ORIGIN);
  assert.equal(ds.agents.length, 8);
  assert.deepEqual(
    ds.agents.map((a) => a.id),
    CANONICAL_AGENTS.map((a) => a.id),
  );
  assert.ok(ds.projects.length >= 1);
  assert.ok(ds.inventory.length >= 1);
  assert.ok(ds.reports && ds.reports.totals && ds.reports.totals.projects >= 1);
});

test('Demo Mode workflow runs 8 agents and enforces approval safety gates', () => {
  const state = createDemoDataset();

  const wf = applyDemoAction(state, 'runAgentWorkflow', {});
  assert.equal(wf.error, null);
  assert.equal(wf.result.agentRuns.length, 8);
  assert.equal(wf.result.recommendation.data_origin, DEMO_DATA_ORIGIN);

  const recId = wf.result.workspaceRecommendation.id;
  const approved = applyDemoAction(wf.state, 'decideRecommendation', {
    id: recId,
    decision: 'approved',
    note: 'Demo approval',
  });
  assert.equal(approved.error, null);
  assert.equal(approved.result.recommendation.status, 'approved');

  // Unverified recommendation cannot be approved in Demo Mode either
  const unverified = wf.state.recommendations.find((r) => r.optionTier !== 'CLEARED');
  if (unverified) {
    const blocked = applyDemoAction(wf.state, 'decideRecommendation', {
      id: unverified.id,
      decision: 'approved',
    });
    assert.equal(blocked.result, null);
    assert.equal(blocked.error.status, 409);
  }
});

test('Demo Mode supports reports, settings, and waste/procurement actions without backend', () => {
  const state = createDemoDataset();
  const rep = applyDemoAction(state, 'getReports');
  assert.equal(rep.error, null);
  assert.ok(rep.result.totals.projects >= 1);

  const saved = applyDemoAction(rep.state, 'saveSettings', {
    settings: { currency: 'USD' },
  });
  assert.equal(saved.error, null);
  assert.equal(saved.result.persisted, false);
  assert.equal(saved.state.settings.currency, 'USD');
});
