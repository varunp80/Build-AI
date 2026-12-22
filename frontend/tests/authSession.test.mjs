import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  SESSION_STATES,
  enterTransitionMode,
  performLogin,
} from '../src/utils/authSession.js';

test('performLogin succeeds asynchronously in Live Mode and returns backend token', async () => {
  let called = false;
  let storedToken = null;
  const res = await performLogin({
    demoMode: false,
    username: 'operator',
    password: 'valid-password',
    createSession: async () => {
      called = true;
      return { data: { token: 'hmac.signed.token' } };
    },
    onLiveSession: (_user, token) => {
      storedToken = token;
    },
  });
  assert.equal(called, true);
  assert.equal(res.ok, true);
  assert.equal(res.token, 'hmac.signed.token');
  assert.equal(storedToken, 'hmac.signed.token');
  assert.equal(res.sessionState, SESSION_STATES.LIVE_AUTHENTICATED);
});

test('performLogin handles HTTP 503 SESSION_AUTH_NOT_CONFIGURED without fabricating a token', async () => {
  const res = await performLogin({
    demoMode: false,
    username: 'operator',
    password: 'any-password',
    createSession: async () => {
      const err = new Error('Browser operator authentication is not configured on this backend');
      err.status = 503;
      err.detail = { code: 'SESSION_AUTH_NOT_CONFIGURED' };
      throw err;
    },
  });
  assert.equal(res.ok, false);
  assert.equal(res.token, null);
  assert.equal(res.status, 503);
  assert.equal(res.sessionState, SESSION_STATES.UNAUTHENTICATED);
  assert.match(res.error, /HTTP 503/);
  assert.match(res.error, /Live Transition Mode/);
});

test('performLogin handles invalid credentials cleanly without fabricating a token', async () => {
  const res = await performLogin({
    demoMode: false,
    username: 'operator',
    password: 'wrong',
    createSession: async () => {
      const err = new Error('Invalid operator credentials');
      err.status = 401;
      throw err;
    },
  });
  assert.equal(res.ok, false);
  assert.equal(res.token, null);
  assert.equal(res.sessionState, SESSION_STATES.UNAUTHENTICATED);
  assert.match(res.error, /Invalid operator credentials/);
});

test('Demo Mode login works offline without calling backend authentication or creating a token', async () => {
  let backendCalled = false;
  let demoUser = '';
  const res = await performLogin({
    demoMode: true,
    username: 'a.mehta@nexuscycle.ai',
    password: 'demo-password',
    createSession: async () => {
      backendCalled = true;
      return {};
    },
    onDemoSession: (u) => {
      demoUser = u;
    },
  });
  assert.equal(backendCalled, false);
  assert.equal(res.ok, true);
  assert.equal(res.token, null);
  assert.equal(demoUser, 'a.mehta@nexuscycle.ai');
  assert.equal(res.sessionState, SESSION_STATES.DEMO_OFFLINE);
});

test('enterTransitionMode only succeeds when backend confirms authentication is not enforced and never fabricates a token', () => {
  const blockedWhenEnforced = enterTransitionMode({
    demoMode: false,
    authenticationEnforced: true,
  });
  assert.equal(blockedWhenEnforced.ok, false);
  assert.equal(blockedWhenEnforced.token, null);

  const blockedWhenUnknown = enterTransitionMode({
    demoMode: false,
    authenticationEnforced: null,
  });
  assert.equal(blockedWhenUnknown.ok, false);

  let entered = false;
  const allowed = enterTransitionMode({
    demoMode: false,
    authenticationEnforced: false,
    onEnterTransition: () => {
      entered = true;
    },
  });
  assert.equal(allowed.ok, true);
  assert.equal(entered, true);
  assert.equal(allowed.token, null);
  assert.equal(allowed.sessionState, SESSION_STATES.LIVE_TRANSITION_UNAUTHENTICATED);
});

test('Login.jsx awaits login before navigating and guards against duplicate submissions', () => {
  const loginSource = fs.readFileSync(
    path.resolve('frontend/src/pages/Login.jsx'),
    'utf8',
  );
  assert.match(loginSource, /await login\(\{\s*username,\s*password\s*\}\)/);
  assert.match(loginSource, /if \(submitting\) return;/);
  assert.match(loginSource, /res\?\.ok/);
});

test('App.jsx ProtectedRoute renders Outlet for nested React Router layout routes', () => {
  const appSource = fs.readFileSync(
    path.resolve('frontend/src/App.jsx'),
    'utf8',
  );
  assert.match(appSource, /import\s*\{[^}]*\bOutlet\b[^}]*\}\s*from\s*['"]react-router-dom['"]/);
  assert.match(appSource, /<Outlet\s*\/>/);
});

test('HistoricalIntelligence.jsx does not interpolate dbStatus.footerLabel into prose', () => {
  const histSource = fs.readFileSync(
    path.resolve('frontend/src/pages/HistoricalIntelligence.jsx'),
    'utf8',
  );
  assert.doesNotMatch(histSource, /dbStatus\.footerLabel/);
  assert.match(histSource, /dbStatus\.backend/);
});
