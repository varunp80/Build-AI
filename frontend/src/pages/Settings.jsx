import { useEffect, useState } from 'react';
import {
  Bell,
  Building2,
  CheckCircle2,
  Database,
  Info,
  Save,
  Settings2,
  ShieldCheck,
  User,
  X,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import Badge from '../components/Badge';
import Modal from '../components/Modal';
import { SectionCard, DemoTag, InfoBanner } from '../components/Ui';
import { API_BASE_URL } from '../services/api';
import { initials } from '../utils/format';

const tabs = [
  { id: 'profile', label: 'User Profile', icon: User },
  { id: 'company', label: 'Company Information', icon: Building2 },
  { id: 'notifications', label: 'Notifications', icon: Bell },
  { id: 'preferences', label: 'Application Preferences', icon: Settings2 },
  { id: 'data', label: 'Data & Integration', icon: Database },
];

function Toggle({ checked, onChange, label, description }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-slate-100 py-3.5 last:border-0">
      <div>
        <p className="text-xs font-semibold text-slate-700">{label}</p>
        {description && <p className="mt-0.5 text-[10px] leading-relaxed text-slate-400">{description}</p>}
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={label}
        onClick={() => onChange(!checked)}
        className={`relative mt-0.5 h-5 w-9 shrink-0 rounded-full transition-colors ${checked ? 'bg-primary' : 'bg-slate-200'}`}
      >
        <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white shadow-sm transition-all ${checked ? 'left-[18px]' : 'left-0.5'}`} />
      </button>
    </div>
  );
}

export default function Settings() {
  const {
    settings, user, updateSettings, resetDemoData, backendConnected, apiError, dbStatus, projects,
    demoMode, mode, switchMode, modeLabel, connectionState, settingsOrigin, settingsPersisted,
    authenticationMode, isAuthenticated, loading,
  } = useApp();
  const [tab, setTab] = useState('profile');
  const [profile, setProfile] = useState({ ...settings.profile, location: user.location || '' });
  const [company, setCompany] = useState({ ...settings.company });
  const [notifications, setNotifications] = useState({ ...settings.notifications });
  const [preferences, setPreferences] = useState({ ...settings.preferences });
  const [errors, setErrors] = useState({});
  const [resetOpen, setResetOpen] = useState(false);

  // Keep the editable forms aligned with the persisted settings, including after a demo reset.
  useEffect(() => {
    setProfile({ ...settings.profile, location: user.location || settings.profile.location || '' });
  }, [settings.profile, user.location]);

  useEffect(() => {
    setCompany({ ...settings.company });
  }, [settings.company]);

  useEffect(() => {
    setNotifications({ ...settings.notifications });
  }, [settings.notifications]);

  useEffect(() => {
    setPreferences({ ...settings.preferences });
  }, [settings.preferences]);

  const saveSection = async (section, values) => {
    try {
      await updateSettings(section, values);
    } catch {
      // A toast is shown by updateSettings; preserve the form entries for correction.
    }
  };

  const saveProfile = (e) => {
    e.preventDefault();
    const nextErrors = {};
    if (!profile.name.trim()) nextErrors.name = 'Name is required.';
    if (!profile.email.trim() || !/^\S+@\S+\.\S+$/.test(profile.email)) nextErrors.email = 'Enter a valid email address.';
    if (profile.phone.trim() && !/^[+()\-\s0-9]{7,18}$/.test(profile.phone.trim())) nextErrors.phone = 'Enter a valid phone number.';
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length) return;
    saveSection('profile', profile);
  };

  const saveCompany = (e) => {
    e.preventDefault();
    const nextErrors = {};
    if (!company.name.trim()) nextErrors.companyName = 'Company name is required.';
    if (!company.address.trim()) nextErrors.address = 'Company address is required.';
    if (company.website.trim() && !/^(https?:\/\/)?[\w.-]+\.[a-z]{2,}(\/\S*)?$/i.test(company.website.trim())) nextErrors.website = 'Enter a valid website or domain.';
    if (company.gst.trim() && !/^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/.test(company.gst.trim().toUpperCase())) nextErrors.gst = 'Enter a valid 15-character GSTIN.';
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length) return;
    saveSection('company', company);
  };

  return (
    <div className="fade-up">
      <PageHeader
        title="Settings"
        subtitle={demoMode
          ? 'Manage preferences in the offline Demo Mode dataset or switch to the live FastAPI workspace.'
          : 'Manage workspace preferences persisted to the live FastAPI backend.'}
        badge={<DemoTag tone={demoMode ? 'violet' : backendConnected ? 'emerald' : 'danger'}>{modeLabel}</DemoTag>}
      />

      <div className="grid gap-5 lg:grid-cols-[240px_1fr]">
        <aside className="card h-fit p-2 lg:sticky lg:top-24">
          <nav className="flex gap-1 overflow-x-auto lg:flex-col">
            {tabs.map((item) => {
              const Icon = item.icon;
              const active = tab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setTab(item.id)}
                  className={`flex shrink-0 items-center gap-2.5 rounded-lg px-3 py-2.5 text-left text-[11px] font-semibold transition-colors lg:w-full ${active ? 'bg-blue-50 text-primary' : 'text-slate-500 hover:bg-slate-50 hover:text-slate-700'}`}
                >
                  <Icon size={15} /> {item.label}
                </button>
              );
            })}
          </nav>
          <div className="mt-2 hidden rounded-lg bg-slate-50 p-3 lg:block">
            <p className="flex items-center gap-1.5 text-[10px] font-bold text-slate-600"><Info size={11} /> Settings storage</p>
            <p className="mt-1 text-[10px] leading-relaxed text-slate-400">
              {demoMode
                ? 'Demo Mode stores preferences in the offline synthetic dataset and browser localStorage. Switching modes never mixes records.'
                : settingsOrigin === 'LIVE_BACKEND' && settingsPersisted
                ? 'Settings are persisted in the live backend via GET/PUT /api/v1/settings.'
                : 'Live Mode settings are saved to the backend when connected; no synthetic defaults are substituted for missing backend values.'}
            </p>
          </div>
        </aside>

        <div className="min-w-0">
          {tab === 'profile' && (
            <div className="grid gap-5 xl:grid-cols-[1fr_280px]">
              <SectionCard title="User Profile" subtitle="Your personal account information">
                <form onSubmit={saveProfile} className="space-y-4">
                  <div className="flex items-center gap-4 rounded-xl border border-slate-200 p-4">
                    <span className="grid h-14 w-14 place-items-center rounded-2xl bg-navy text-lg font-extrabold text-white">{initials(profile.name)}</span>
                    <div>
                      <p className="text-sm font-bold text-navy">{profile.name || 'Your name'}</p>
                      <p className="text-[11px] text-slate-500">{profile.role || 'Role'} · {profile.location || 'Location'}</p>
                    </div>
                  </div>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <div>
                      <label className="label" htmlFor="profile-name">Full name *</label>
                      <input id="profile-name" value={profile.name} onChange={(e) => setProfile((p) => ({ ...p, name: e.target.value }))} className={`input ${errors.name ? 'border-danger' : ''}`} />
                      {errors.name && <p className="mt-1 text-[10px] text-danger">{errors.name}</p>}
                    </div>
                    <div>
                      <label className="label" htmlFor="profile-role">Role / designation</label>
                      <input id="profile-role" value={profile.role} onChange={(e) => setProfile((p) => ({ ...p, role: e.target.value }))} className="input" />
                    </div>
                    <div>
                      <label className="label" htmlFor="profile-email">Email address *</label>
                      <input id="profile-email" type="email" value={profile.email} onChange={(e) => setProfile((p) => ({ ...p, email: e.target.value }))} className={`input ${errors.email ? 'border-danger' : ''}`} />
                      {errors.email && <p className="mt-1 text-[10px] text-danger">{errors.email}</p>}
                    </div>
                    <div>
                      <label className="label" htmlFor="profile-phone">Phone number</label>
                      <input id="profile-phone" value={profile.phone} onChange={(e) => setProfile((p) => ({ ...p, phone: e.target.value }))} className={`input ${errors.phone ? 'border-danger' : ''}`} />
                      {errors.phone && <p className="mt-1 text-[10px] font-medium text-danger">{errors.phone}</p>}
                    </div>
                    <div className="sm:col-span-2">
                      <label className="label" htmlFor="profile-location">Location</label>
                      <input id="profile-location" value={profile.location} onChange={(e) => setProfile((p) => ({ ...p, location: e.target.value }))} className="input" placeholder="City, State" />
                    </div>
                  </div>
                  <div className="flex justify-end">
                    <button type="submit" className="btn-primary text-xs"><Save size={14} /> Save Profile</button>
                  </div>
                </form>
              </SectionCard>

              <div className="space-y-4">
                <SectionCard title="Account" subtitle={demoMode ? 'Offline Demo Mode session' : 'Live workspace session'}>
                  <div className="space-y-2.5">
                    <div className="flex justify-between text-[11px]"><span className="text-slate-400">Workspace</span><span className="font-semibold text-slate-700">{demoMode ? 'Nexus Cycle · Demo Mode' : 'Nexus Cycle · Live Mode'}</span></div>
                    <div className="flex justify-between text-[11px]"><span className="text-slate-400">Role</span><span className="font-semibold text-slate-700">{profile.role || '—'}</span></div>
                    <div className="flex justify-between text-[11px]"><span className="text-slate-400">Projects visible</span><span className="font-semibold text-slate-700">{projects.length}</span></div>
                    <div className="flex justify-between text-[11px]"><span className="text-slate-400">Session</span><Badge tone={isAuthenticated ? 'success' : 'warning'}>{isAuthenticated ? 'Active' : 'Signed out'}</Badge></div>
                  </div>
                </SectionCard>
                <div className="rounded-xl border border-blue-100 bg-blue-50/50 p-4">
                  <p className="flex items-center gap-1.5 text-[11px] font-bold text-navy"><ShieldCheck size={13} className="text-primary" /> Session security</p>
                  <p className="mt-1 text-[10px] leading-relaxed text-slate-500">
                    {demoMode
                      ? 'Demo Mode uses a local session with no backend credentials and makes no authenticated requests.'
                      : `Live Mode uses ${authenticationMode} (HMAC-signed browser session token), kept separate from Forge BACKEND_SHARED_SECRET.`}
                  </p>
                </div>
              </div>
            </div>
          )}

          {tab === 'company' && (
            <SectionCard title="Company Information" subtitle="Organisation details used in reports and purchase drafts">
              <form onSubmit={saveCompany} className="space-y-4">
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="sm:col-span-2">
                    <label className="label" htmlFor="company-name">Legal company name *</label>
                    <input id="company-name" value={company.name} onChange={(e) => setCompany((p) => ({ ...p, name: e.target.value }))} className={`input ${errors.companyName ? 'border-danger' : ''}`} />
                    {errors.companyName && <p className="mt-1 text-[10px] text-danger">{errors.companyName}</p>}
                  </div>
                  <div>
                    <label className="label" htmlFor="company-gst">GSTIN</label>
                    <input id="company-gst" value={company.gst} onChange={(e) => setCompany((p) => ({ ...p, gst: e.target.value }))} className={`input ${errors.gst ? 'border-danger' : ''}`} />
                    {errors.gst && <p className="mt-1 text-[10px] font-medium text-danger">{errors.gst}</p>}
                  </div>
                  <div>
                    <label className="label" htmlFor="company-website">Website</label>
                    <input id="company-website" value={company.website} onChange={(e) => setCompany((p) => ({ ...p, website: e.target.value }))} className={`input ${errors.website ? 'border-danger' : ''}`} />
                    {errors.website && <p className="mt-1 text-[10px] font-medium text-danger">{errors.website}</p>}
                  </div>
                  <div className="sm:col-span-2">
                    <label className="label" htmlFor="company-address">Registered address *</label>
                    <textarea id="company-address" rows={3} value={company.address} onChange={(e) => setCompany((p) => ({ ...p, address: e.target.value }))} className={`input resize-none ${errors.address ? 'border-danger' : ''}`} />
                    {errors.address && <p className="mt-1 text-[10px] text-danger">{errors.address}</p>}
                  </div>
                </div>
                <InfoBanner tone={demoMode ? 'warning' : 'info'} title="Company identity">
                  {demoMode
                    ? 'These simulated details are used in exported Demo Mode reports and purchase order drafts, stored only in the offline demo dataset.'
                    : 'These details are used in exported reports and purchase order drafts and are saved via the backend settings endpoint.'}
                </InfoBanner>
                <div className="flex justify-end">
                  <button type="submit" className="btn-primary text-xs"><Save size={14} /> Save Company</button>
                </div>
              </form>
            </SectionCard>
          )}

          {tab === 'notifications' && (
            <SectionCard title="Notification Preferences" subtitle={demoMode ? 'Simulated alert preferences (Demo Mode)' : 'Workspace alert preferences'}>
              <div className="divide-y divide-slate-100">
                {[
                  ['emailAlerts', 'Email alerts', 'General account and project updates by email.'],
                  ['shortageAlerts', 'Material shortage alerts', 'Notify when available stock falls below a project requirement.'],
                  ['recoveryMatches', 'Recovery match alerts', 'Notify when surplus material can be transferred to another site.'],
                  ['approvalRequests', 'Approval requests', 'Notify when agent recommendations need a human decision.'],
                  ['weeklyDigest', 'Weekly intelligence digest', 'A weekly summary of consumption, savings and waste trends.'],
                  ['smsAlerts', 'SMS alerts', 'Critical shortage notifications by text message.'],
                ].map(([key, label, description]) => (
                  <Toggle
                    key={key}
                    label={label}
                    description={description}
                    checked={notifications[key]}
                    onChange={(value) => setNotifications((prev) => ({ ...prev, [key]: value }))}
                  />
                ))}
              </div>
              <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-[10px] text-slate-400">Notification delivery is simulated; no email or SMS is sent.</p>
                <button onClick={() => saveSection('notifications', notifications)} className="btn-primary text-xs"><Save size={14} /> Save Preferences</button>
              </div>
            </SectionCard>
          )}

          {tab === 'preferences' && (
            <div className="space-y-5">
              <SectionCard title="Application Preferences" subtitle="Workspace defaults for this browser">
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="label" htmlFor="pref-currency">Currency</label>
                    <select id="pref-currency" value={preferences.currency} onChange={(e) => setPreferences((p) => ({ ...p, currency: e.target.value }))} className="input">
                      <option value="INR">INR · Indian Rupee (₹)</option>
                      <option value="USD">USD · US Dollar ($)</option>
                      <option value="EUR">EUR · Euro (€)</option>
                    </select>
                  </div>
                  <div>
                    <label className="label" htmlFor="pref-units">Measurement units</label>
                    <select id="pref-units" value={preferences.units} onChange={(e) => setPreferences((p) => ({ ...p, units: e.target.value }))} className="input">
                      <option value="metric">Metric (kg, tons, sq. ft.)</option>
                      <option value="imperial">Imperial (lb, short tons, sq. ft.)</option>
                    </select>
                  </div>
                  <div>
                    <label className="label" htmlFor="pref-project">Default project</label>
                    <select id="pref-project" value={preferences.defaultProject} onChange={(e) => setPreferences((p) => ({ ...p, defaultProject: e.target.value }))} className="input">
                      {projects.filter((p) => p.status === 'active').slice(0, 12).map((project) => <option key={project.id}>{project.name}</option>)}
                    </select>
                  </div>
                  <div>
                    <label className="label" htmlFor="pref-theme">Theme</label>
                    <select id="pref-theme" value={preferences.theme} onChange={(e) => setPreferences((p) => ({ ...p, theme: e.target.value }))} className="input">
                      <option value="light">Light (default)</option>
                      <option value="system">System (native control colours)</option>
                    </select>
                    <p className="mt-1 text-[10px] text-slate-400">The app shell stays light in this prototype; this preference only affects native browser controls.</p>
                  </div>
                </div>
                <div className="mt-4 divide-y divide-slate-100">
                  <Toggle
                    label="Auto-refresh workspace data"
                    description="Preference for periodically re-evaluating inventory and requirement calculations."
                    checked={preferences.autoRefresh}
                    onChange={(value) => setPreferences((prev) => ({ ...prev, autoRefresh: value }))}
                  />
                  <Toggle
                    label="Compact table density"
                    description="Persist a denser table preference for future table rendering."
                    checked={preferences.compactTables}
                    onChange={(value) => setPreferences((prev) => ({ ...prev, compactTables: value }))}
                  />
                </div>
                <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <p className="text-[10px] text-slate-400">{demoMode ? 'Stored locally in the offline Demo Mode dataset.' : 'Saved via PUT /api/v1/settings.'}</p>
                  <button onClick={() => saveSection('preferences', preferences)} className="btn-primary text-xs"><Save size={14} /> Save Preferences</button>
                </div>
              </SectionCard>
              <InfoBanner tone="warning" title="Display preference only">
                Currency and unit preferences are stored with your workspace settings but do not convert existing recorded amounts.
              </InfoBanner>
            </div>
          )}

          {tab === 'data' && (
            <div className="space-y-5">
              <SectionCard title="Data Mode & Integration" subtitle="Choose between the offline synthetic dataset and the live FastAPI workspace">
                <div className="mb-4 flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 p-3">
                  <button
                    onClick={() => switchMode('demo')}
                    aria-pressed={demoMode}
                    className={`rounded-lg px-3 py-1.5 text-xs font-bold ${demoMode ? 'bg-amber-400 text-navy' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}
                  >
                    Demo Mode (Synthetic · Offline)
                  </button>
                  <button
                    onClick={() => switchMode('live')}
                    aria-pressed={!demoMode}
                    className={`rounded-lg px-3 py-1.5 text-xs font-bold ${!demoMode ? 'bg-navy text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}
                  >
                    Live Mode (FastAPI Backend)
                  </button>
                  <span className="ml-auto text-[10px] font-semibold text-slate-500">{modeLabel}</span>
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="rounded-xl border border-slate-200 p-4">
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">API base URL</p>
                    <p className="mt-1 break-all font-mono text-[11px] font-semibold text-navy">{API_BASE_URL}</p>
                    <p className="mt-1 text-[10px] text-slate-500">{demoMode ? 'No requests sent in Demo Mode' : dbStatus.footerLabel}</p>
                  </div>
                  <div className="rounded-xl border border-slate-200 p-4">
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Backend health</p>
                    <div className="mt-1 flex items-center gap-2">
                      <Badge tone={demoMode ? 'warning' : backendConnected ? 'success' : 'danger'} dot>
                        {demoMode ? 'Demo Mode · Offline' : loading ? 'Connecting…' : backendConnected ? `Connected · ${dbStatus.dbLabel}` : connectionState === 'EMPTY_DATA' ? 'Connected · Empty Data' : 'Disconnected'}
                      </Badge>
                    </div>
                    {!demoMode && !backendConnected && apiError && (
                      <p className="mt-1 break-words text-[10px] text-red-600">{apiError}</p>
                    )}
                  </div>
                </div>
                <div className="mt-4 rounded-xl bg-slate-50 p-4">
                  <p className="text-xs font-bold text-navy">Integrated backend endpoints</p>
                  <div className="mt-2 grid gap-1.5 sm:grid-cols-2">
                    {['Projects CRUD + Leftover Recording', 'Historical Analysis', 'Material Requirement Engine', 'Inventory Updates', 'Supplier Comparison', 'Recovery & T1/T2 Gate Enforcement', '8-Agent Orchestrator & EV-* Evidence', 'Safety-Gate Decision Center', 'Reports & Settings Persistence'].map((item) => (
                      <p key={item} className="flex items-center gap-1.5 text-[11px] text-slate-500"><CheckCircle2 size={11} className="text-success" /> {item}</p>
                    ))}
                  </div>
                </div>
              </SectionCard>

              <SectionCard
                title={demoMode ? 'Restore Demo Baseline' : 'Workspace Baseline Reset'}
                subtitle={demoMode
                  ? 'Restore the original offline synthetic dataset locally.'
                  : 'Restore default workspace seed records via POST /api/v1/workspace/reset-demo (protected by workspace auth and the demo reset guard).'}
              >
                <div className="flex flex-col gap-3 rounded-xl border border-red-100 bg-red-50/40 p-4 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <p className="text-xs font-bold text-red-800">{demoMode ? 'Restore demo dataset' : 'Reset workspace baseline'}</p>
                    <p className="mt-0.5 text-[11px] leading-relaxed text-red-700/80">
                      {demoMode
                        ? 'Resets local Demo Mode projects, materials, approvals and agent history to the initial synthetic baseline. Never touches the backend.'
                        : 'Restores baseline projects, inventory, recovery lots, and transformer evidence in the backend. Requires configured workspace authentication and BUILDCYCLE_ALLOW_DEMO_RESET.'}
                    </p>
                  </div>
                  <button onClick={() => setResetOpen(true)} className="btn-danger shrink-0 text-xs">
                    {demoMode ? 'Restore Demo Baseline' : 'Reset Workspace Baseline'}
                  </button>
                </div>
              </SectionCard>
            </div>
          )}
        </div>
      </div>

      <Modal
        open={resetOpen}
        onClose={() => setResetOpen(false)}
        title={demoMode ? 'Restore Demo Baseline?' : 'Reset Workspace Baseline?'}
        subtitle="This action cannot be undone."
        size="sm"
        footer={
          <>
            <button onClick={() => setResetOpen(false)} className="btn-secondary text-xs">Cancel</button>
            <button
              onClick={() => { Promise.resolve(resetDemoData()).catch(() => {}); setResetOpen(false); }}
              className="btn-danger text-xs"
            >
              {demoMode ? 'Restore Demo Dataset' : 'Reset Workspace Baseline'}
            </button>
          </>
        }
      >
        <div className="rounded-xl border border-red-100 bg-red-50/50 p-4">
          <p className="text-xs font-bold text-red-800">
            {demoMode ? 'All Demo Mode changes will be replaced' : 'Backend operational records will be replaced'}
          </p>
          <ul className="mt-2 space-y-1 text-[11px] text-red-700">
            {(demoMode
              ? [
                  'Demo projects, inventory and recovery lots you created or edited',
                  'Simulated recommendation decisions and transfer records',
                  'Simulated 8-agent history and demo reports',
                  'No backend requests will be made',
                ]
              : [
                  'Projects created or edited in the live workspace',
                  'Inventory updates and material additions in the live workspace',
                  'Recommendation decisions and transfer records in the live workspace',
                  'Baseline transformer evidence (browser preferences are separate)',
                ]
            ).map((item) => (
              <li key={item} className="flex items-center gap-1.5"><X size={10} /> {item}</li>
            ))}
          </ul>
        </div>
      </Modal>
    </div>
  );
}
