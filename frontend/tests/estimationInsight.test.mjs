import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { getCementEstimationState } from '../src/utils/estimationInsight.js';

test('getCementEstimationState returns loading while request is in flight', () => {
  const res = getCementEstimationState({ historical: null, loading: true, error: '' });
  assert.equal(res.status, 'loading');
  assert.equal(res.baseline, null);
  assert.equal(res.rate, null);
});

test('getCementEstimationState returns unavailable when historical data is missing or errored', () => {
  const missing = getCementEstimationState({ historical: null, loading: false, error: '' });
  assert.equal(missing.status, 'unavailable');
  assert.equal(missing.baseline, null);
  assert.equal(missing.rate, null);

  const errored = getCementEstimationState({ historical: null, loading: false, error: 'Request failed' });
  assert.equal(errored.status, 'unavailable');
  assert.equal(errored.reason, 'Request failed');

  const noCement = getCementEstimationState({
    historical: { materials: [{ name: 'Steel', baseline: 2250, rate: 0.9 }] },
  });
  assert.equal(noCement.status, 'unavailable');
});

test('getCementEstimationState treats zero baseline or zero rate as unavailable instead of 0 bags', () => {
  const zeroBaseline = getCementEstimationState({
    historical: { materials: [{ name: 'Cement', baseline: 0, rate: 0.22 }] },
  });
  assert.equal(zeroBaseline.status, 'unavailable');
  assert.equal(zeroBaseline.baseline, null);

  const zeroRate = getCementEstimationState({
    historical: { materials: [{ name: 'Cement', baseline: 550, rate: 0 }] },
  });
  assert.equal(zeroRate.status, 'unavailable');
  assert.equal(zeroRate.rate, null);
});

test('getCementEstimationState returns ready with actual baseline and rate when valid', () => {
  const valid = getCementEstimationState({
    historical: { materials: [{ name: 'Cement', baseline: 550, rate: 0.22 }] },
  });
  assert.equal(valid.status, 'ready');
  assert.equal(valid.baseline, 550);
  assert.equal(valid.rate, 0.22);
});

test('ProjectDetails.jsx does not hardcode a 0.24 fallback rate', () => {
  const source = fs.readFileSync(path.resolve('frontend/src/pages/ProjectDetails.jsx'), 'utf8');
  assert.doesNotMatch(source, /\|\|\s*0\.24/);
  assert.match(source, /getCementEstimationState/);
});
