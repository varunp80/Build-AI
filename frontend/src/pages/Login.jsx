import { useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { ArrowRight, Lock, ShieldAlert, Sparkles, User } from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import { SectionCard, InfoBanner } from '../components/Ui';

export default function Login() {
  const { login, isAuthenticated } = useApp();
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
    setError('');
    setSubmitting(true);
    try {
      const ok = login({ username, password });
      if (ok) {
        navigate('/');
      } else {
        setError('Login failed. Please check your credentials.');
      }
    } catch (err) {
      setError(err.message || 'Login failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-canvas flex items-center justify-center px-4">
      <SectionCard className="w-full max-w-md p-8 sm:p-10">
        <div className="text-center mb-8">
          <div className="flex items-center justify-center gap-2 mb-3">
            <span className="grid h-10 w-10 place-items-center rounded-xl bg-primary text-white shadow-lg">
              <Lock size={20} strokeWidth={2.4} />
            </span>
            <span className="text-[18px] font-extrabold leading-tight tracking-tight text-navy">
              Nexus Cycle <span className="text-blue-400">AI</span>
            </span>
          </div>
          <p className="text-sm font-semibold text-navy">Construction Intelligence</p>
          <p className="mt-1 text-[11px] text-slate-500">Local demo session</p>
        </div>

        {error && (
          <div className="mb-6 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            <ShieldAlert size={14} className="mr-2" />
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-2">
            <label className="block text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              Workspace email
            </label>
            <input
              type="email"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="a.mehta@nexuscycle.ai"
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
                <Sparkles size={14} className="animate-spin mr-2" /> Starting demo session…
              </>
            ) : (
              <>
                <ArrowRight size={15} className="mr-2" /> Start demo session
              </>
            )}
          </button>
        </form>

        <InfoBanner tone="info" title="Demo authentication only">
          Any email and password are accepted. This creates a local browser session and a
          Bearer header for API requests, but the FastAPI backend does not authenticate it.
          No production login or identity check is performed.
        </InfoBanner>

        <div className="mt-6 text-center">
          <p className="text-[10px] text-slate-500">
            Nexus Cycle AI · FastAPI Backend · {new Date().getFullYear()}
          </p>
        </div>
      </SectionCard>
    </div>
  );
}
