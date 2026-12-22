import { useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { ArrowRight, Lock, ShieldAlert, Sparkles } from 'lucide-react';
import { useApp } from '../context/AppContext';
import { SectionCard, InfoBanner } from '../components/Ui';

export default function Login() {
  const {
    demoMode,
    switchMode,
    login,
    continueInTransitionMode,
    authenticationEnforced,
    backendConnected,
    loading,
    isAuthenticated,
  } = useApp();
  const navigate = useNavigate();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  if (isAuthenticated) {
    return <Navigate to="/" replace />;
  }

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (submitting) return;
    setError('');
    setSubmitting(true);
    try {
      const res = await login({ username, password });
      if (res?.ok) {
        navigate('/');
      } else {
        setError(res?.error || 'Login failed. Please check your credentials.');
      }
    } catch (err) {
      setError(err?.message || 'Login failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleTransitionContinue = () => {
    if (submitting) return;
    setError('');
    const res = continueInTransitionMode();
    if (res?.ok) {
      navigate('/');
    } else {
      setError(res?.error || 'Transition mode is not available.');
    }
  };

  return (
    <div className="min-h-screen bg-canvas flex items-center justify-center px-4 py-8">
      <SectionCard className="w-full max-w-md p-8 sm:p-10">
        <div className="text-center mb-6">
          <div className="flex items-center justify-center gap-2 mb-3">
            <span className="grid h-10 w-10 place-items-center rounded-xl bg-primary text-white shadow-lg">
              <Lock size={20} strokeWidth={2.4} />
            </span>
            <span className="text-[18px] font-extrabold leading-tight tracking-tight text-navy">
              Nexus Cycle <span className="text-blue-400">AI</span>
            </span>
          </div>
          <p className="text-sm font-semibold text-navy">Construction Intelligence</p>
          <p className="mt-1 text-[11px] text-slate-500">
            {demoMode ? 'Offline Demo Mode (synthetic dataset)' : 'Live Mode (Render + Neon PostgreSQL)'}
          </p>
        </div>

        <div className="mb-5 grid grid-cols-2 gap-2 rounded-xl bg-slate-100 p-1">
          <button
            type="button"
            disabled={submitting}
            onClick={() => {
              setError('');
              switchMode('live');
            }}
            className={`rounded-lg py-2 text-xs font-semibold transition-colors ${
              !demoMode ? 'bg-white text-navy shadow-sm' : 'text-slate-600 hover:text-navy'
            }`}
          >
            Live Mode
          </button>
          <button
            type="button"
            disabled={submitting}
            onClick={() => {
              setError('');
              switchMode('demo');
            }}
            className={`rounded-lg py-2 text-xs font-semibold transition-colors ${
              demoMode ? 'bg-white text-navy shadow-sm' : 'text-slate-600 hover:text-navy'
            }`}
          >
            Demo Mode
          </button>
        </div>

        {error && (
          <div className="mb-5 flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">
            <ShieldAlert size={15} className="mt-0.5 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-2">
            <label className="block text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              {demoMode ? 'Demo workspace email' : 'Operator username / email'}
            </label>
            <input
              type={demoMode ? 'email' : 'text'}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder={demoMode ? 'a.mehta@nexuscycle.ai' : 'operator'}
              className="input w-full py-2.5 text-xs"
              required
            />
          </div>
          <div className="space-y-2">
            <label className="block text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              Password
            </label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="input w-full py-2.5 text-xs"
              required
            />
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="btn-primary w-full py-3 text-xs font-semibold"
          >
            {submitting ? (
              <>
                <Sparkles size={14} className="animate-spin mr-2" />
                {demoMode ? 'Starting demo session…' : 'Signing in…'}
              </>
            ) : (
              <>
                <ArrowRight size={15} className="mr-2" />
                {demoMode ? 'Start offline demo session' : 'Sign in to Live Mode'}
              </>
            )}
          </button>
        </form>

        {!demoMode && backendConnected && authenticationEnforced === false && (
          <div className="mt-4">
            <button
              type="button"
              disabled={submitting}
              onClick={handleTransitionContinue}
              className="btn-secondary w-full py-2.5 text-xs font-semibold"
            >
              Continue in Live Transition Mode (Unauthenticated)
            </button>
            <p className="mt-1.5 text-[10px] text-slate-500 text-center">
              Backend reports authentication is not enforced; no session token is created and user identity is not verified.
            </p>
          </div>
        )}

        <div className="mt-5">
          {demoMode ? (
            <InfoBanner tone="info" title="Offline Demo Mode">
              Runs entirely in your browser using the synthetic demo dataset. No backend requests,
              no database writes, and no identity verification are performed.
            </InfoBanner>
          ) : (
            <InfoBanner tone="warning" title="Live Backend Authentication">
              {loading
                ? 'Checking live backend authentication status…'
                : authenticationEnforced === false
                ? 'Operator login (/api/v1/auth/session) requires server-side credentials. Because enforcement is currently off, you may also continue in unauthenticated Live Transition Mode or switch to Demo Mode.'
                : 'Authenticates against POST /api/v1/auth/session. Protected mutations require valid operator credentials.'}
            </InfoBanner>
          )}
        </div>

        <div className="mt-6 text-center">
          <p className="text-[10px] text-slate-500">
            Nexus Cycle AI · {demoMode ? 'Offline Demo Mode' : 'FastAPI Backend'} · {new Date().getFullYear()}
          </p>
        </div>
      </SectionCard>
    </div>
  );
}
