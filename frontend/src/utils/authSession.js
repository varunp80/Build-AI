/**
 * Centralized authentication & session-state helpers for Demo Mode, Live Mode,
 * and unauthenticated Live Transition Mode. Never fabricates tokens.
 */

export const SESSION_STATES = {
  DEMO_OFFLINE: 'DEMO_OFFLINE',
  LIVE_AUTHENTICATED: 'LIVE_AUTHENTICATED',
  LIVE_TRANSITION_UNAUTHENTICATED: 'LIVE_TRANSITION_UNAUTHENTICATED',
  UNAUTHENTICATED: 'UNAUTHENTICATED',
};

export async function performLogin({
  demoMode,
  username,
  password,
  createSession,
  onDemoSession,
  onLiveSession,
}) {
  const cleanUser = String(username || '').trim();
  const cleanPass = String(password || '');
  if (!cleanUser || !cleanPass) {
    return {
      ok: false,
      error: 'Workspace email and password are required.',
      code: 'MISSING_CREDENTIALS',
      status: null,
      token: null,
      sessionState: SESSION_STATES.UNAUTHENTICATED,
    };
  }

  if (demoMode) {
    onDemoSession?.(cleanUser);
    return {
      ok: true,
      error: '',
      code: null,
      status: null,
      token: null,
      sessionState: SESSION_STATES.DEMO_OFFLINE,
    };
  }

  try {
    const res = await createSession({ username: cleanUser, password: cleanPass });
    const token = res?.data?.token || res?.token || null;
    if (!token) {
      return {
        ok: false,
        error: 'Backend did not return a session token.',
        code: 'MISSING_TOKEN',
        status: null,
        token: null,
        sessionState: SESSION_STATES.UNAUTHENTICATED,
      };
    }
    onLiveSession?.(cleanUser, token);
    return {
      ok: true,
      error: '',
      code: null,
      status: 200,
      token,
      sessionState: SESSION_STATES.LIVE_AUTHENTICATED,
    };
  } catch (err) {
    const status = err?.status ?? err?.response?.status ?? null;
    const code = err?.detail?.code || err?.response?.data?.detail?.code || null;
    const message =
      status === 503 || code === 'SESSION_AUTH_NOT_CONFIGURED'
        ? 'Live operator login is not configured on the backend (HTTP 503). Switch to Demo Mode or continue in unauthenticated Live Transition Mode.'
        : err?.message || 'Live authentication failed.';
    return {
      ok: false,
      error: message,
      code: code || (status ? `HTTP_${status}` : 'AUTH_ERROR'),
      status,
      token: null,
      sessionState: SESSION_STATES.UNAUTHENTICATED,
    };
  }
}

export function enterTransitionMode({ demoMode, authenticationEnforced, onEnterTransition }) {
  if (demoMode) {
    return {
      ok: false,
      error: 'Switch to Live Mode before continuing in Live Transition Mode.',
      token: null,
      sessionState: SESSION_STATES.UNAUTHENTICATED,
    };
  }
  if (authenticationEnforced !== false) {
    return {
      ok: false,
      error: 'Backend enforces operator authentication. Please sign in with valid operator credentials.',
      token: null,
      sessionState: SESSION_STATES.UNAUTHENTICATED,
    };
  }
  onEnterTransition?.();
  return {
    ok: true,
    error: '',
    token: null,
    sessionState: SESSION_STATES.LIVE_TRANSITION_UNAUTHENTICATED,
  };
}
