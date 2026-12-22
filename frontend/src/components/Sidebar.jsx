import { NavLink, useNavigate } from 'react-router-dom';
  import {
    Activity,
    AlertTriangle,
    BarChart3,
    Bot,
    Boxes,
    ChevronLeft,
    ChevronRight,
    ClipboardCheck,
    Cpu,
    FolderKanban,
    History,
    LayoutDashboard,
    LayoutGrid,
    Link,
    LogOut,
    Recycle,
    Settings,
    ShieldCheck,
    ShoppingCart,
    Trash2,
    TriangleAlert,
    X,
  } from 'lucide-react';
import { useApp } from '../context/AppContext';
import { initials } from '../utils/format';

export const navSections = [
  {
    label: 'Main',
    items: [
      { label: 'Dashboard', to: '/', icon: LayoutDashboard },
      { label: 'Projects', to: '/projects', icon: FolderKanban },
      { label: 'Material Intelligence', to: '/materials', icon: Boxes },
      { label: 'Waste Intelligence', to: '/waste', icon: Trash2 },
      { label: 'Construction Memory', to: '/memory', icon: History, accent: true },
    ],
  },
  {
    label: 'Operations',
    items: [
      { label: 'Procurement', to: '/procurement', icon: ShoppingCart },
      { label: 'Project Risk', to: '/risk', icon: TriangleAlert },
      { label: 'AI Recommendations', to: '/recommendations', icon: AlertTriangle },
      { label: 'Unified Recommendation', to: '/unified-recommendation', icon: Cpu },
      { label: 'Atlassian Integration', to: '/atlassian', icon: Link },
    ],
  },
  {
    label: 'Analytics',
    items: [{ label: 'Reports & Analytics', to: '/reports', icon: BarChart3 }],
  },
  {
    label: 'System',
    items: [{ label: 'Settings', to: '/settings', icon: Settings }],
  },
];

function BrandMark({ compact }) {
  return (
    <div className="flex items-center gap-2.5 min-w-0">
      <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-primary text-white shadow-lg shadow-blue-900/20">
        <Recycle size={20} strokeWidth={2.4} />
      </span>
      {!compact && (
        <span className="min-w-0">
            <span className="block text-[15px] font-extrabold leading-tight tracking-tight text-white">
              Nexus Cycle <span className="text-blue-400">AI</span>
            </span>
          <span className="block text-[10px] font-medium tracking-wide text-slate-400">
            CONSTRUCTION INTELLIGENCE
          </span>
        </span>
      )}
    </div>
  );
}

export default function Sidebar({ collapsed, setCollapsed, mobileOpen, closeMobile }) {
  const { user, stats, addToast, logout, backendConnected, loading, dbStatus, mode, demoMode, modeLabel, connectionState } = useApp();
  const navigate = useNavigate();

  const signOut = () => {
    logout();
    navigate('/login');
  };

  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-navy/50 backdrop-blur-[2px] lg:hidden"
          onClick={closeMobile}
          aria-hidden="true"
        />
      )}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex flex-col bg-navy text-slate-300 transition-all duration-300
          ${collapsed ? 'lg:w-[78px]' : 'lg:w-[264px]'}
          w-[276px] ${mobileOpen ? 'translate-x-0' : '-translate-x-full'} lg:translate-x-0`}
      >
        <div className={`flex h-16 items-center border-b border-white/10 ${collapsed ? 'lg:justify-center lg:px-0' : ''} px-5`}>
          <BrandMark compact={collapsed} />
          <button
            type="button"
            onClick={closeMobile}
            className="ml-auto rounded-lg p-2 text-slate-400 hover:bg-white/10 hover:text-white lg:hidden"
            aria-label="Close navigation"
          >
            <X size={18} />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
          {navSections.map((section) => (
            <div key={section.label}>
              {!collapsed && (
                <p className="px-3 pb-2 text-[10px] font-bold uppercase tracking-[0.14em] text-slate-500">
                  {section.label}
                </p>
              )}
              <ul className="space-y-0.5">
                {section.items.map((item) => {
                  const Icon = item.icon;
                  const badge = item.badgeKey === 'approvals' ? stats.pendingApprovals : null;
                  return (
                    <li key={item.to}>
                      <NavLink
                        to={item.to}
                        end={item.to === '/'}
                        onClick={closeMobile}
                        title={collapsed ? item.label : undefined}
                        className={({ isActive }) => `group relative flex items-center gap-3 rounded-lg py-2.5 text-[13px] font-medium transition-all
                          ${collapsed ? 'lg:justify-center lg:px-2' : ''}
                          px-3 ${isActive
                            ? 'bg-white/[0.09] text-white'
                            : 'text-slate-400 hover:bg-white/[0.05] hover:text-slate-100'}`}
                      >
                        {({ isActive }) => (
                          <>
                            {isActive && (
                              <span className="absolute left-0 top-1/2 h-5 w-0.5 -translate-y-1/2 rounded-r bg-primary" />
                            )}
                            <Icon
                              size={17}
                              strokeWidth={2}
                              className={`shrink-0 ${isActive ? 'text-blue-400' : 'text-slate-500 group-hover:text-slate-300'}`}
                            />
                            {!collapsed && <span className="truncate">{item.label}</span>}
                            {!collapsed && badge > 0 && (
                              <span className="ml-auto rounded-full bg-amber-400/15 px-1.5 py-0.5 text-[10px] font-bold text-amber-300">
                                {badge}
                              </span>
                            )}
                            {!collapsed && item.accent && (
                              <span className="ml-auto h-1.5 w-1.5 rounded-full bg-blue-400" />
                            )}
                          </>
                        )}
                      </NavLink>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>

        {!collapsed && (
          <div className="mx-3 mb-3 rounded-xl border border-white/10 bg-white/[0.04] p-3" data-testid="connection-status">
            <div className="flex items-center gap-2">
              <span className="relative flex h-2 w-2">
                {mode === 'demo' ? null : (
                  <span className={`absolute inline-flex h-full w-full animate-ping rounded-full ${backendConnected ? 'bg-emerald-400' : 'bg-red-400'} opacity-60`} />
                )}
                <span className={`relative inline-flex h-2 w-2 rounded-full ${demoMode ? 'bg-amber-400' : backendConnected ? 'bg-emerald-400' : loading ? 'bg-blue-400' : 'bg-red-400'}`} />
              </span>
              <p className="text-[11px] font-bold text-slate-200">
                {modeLabel}
              </p>
            </div>
            <p className="mt-1 text-[10px] leading-relaxed text-slate-500">
              {demoMode
                ? 'Offline synthetic dataset. No backend calls or production actions.'
                : connectionState === 'CONNECTING'
                ? 'Connecting to the FastAPI backend…'
                : connectionState === 'CONNECTED'
                ? `${dbStatus.sidebarBadge} · live 8-agent orchestrator, evidence store & safety gates.`
                : connectionState === 'EMPTY_DATA'
                ? 'Backend connected, but this workspace has no records yet.'
                : 'Backend unreachable. Switch to Demo Mode for offline synthetic data.'}
            </p>
          </div>
        )}

        <div className="border-t border-white/10 p-3">
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => navigate('/settings')}
              className={`flex min-w-0 flex-1 items-center gap-2.5 rounded-lg p-1.5 text-left transition-colors hover:bg-white/[0.06] ${collapsed ? 'lg:justify-center' : ''}`}
              title={collapsed ? user.name : undefined}
            >
              <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-blue-500/20 text-[11px] font-bold text-blue-300 ring-1 ring-blue-400/20">
                {initials(user.name)}
              </span>
              {!collapsed && (
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-xs font-semibold text-white">{user.name}</span>
                  <span className="block truncate text-[10px] text-slate-500">{user.role}</span>
                </span>
              )}
            </button>
            {!collapsed && (
              <button
                type="button"
                onClick={signOut}
                aria-label={demoMode ? 'End demo session' : 'Sign out'}
                title={demoMode ? 'End demo session' : 'Sign out'}
                className="rounded-lg p-2 text-slate-500 transition-colors hover:bg-white/[0.06] hover:text-slate-300"
              >
                <LogOut size={14} />
              </button>
            )}
          </div>
          <button
            type="button"
            onClick={() => setCollapsed((value) => !value)}
            className="mt-2 hidden w-full items-center justify-center gap-2 rounded-lg border border-white/10 py-2 text-[11px] font-semibold text-slate-400 transition-colors hover:bg-white/[0.06] hover:text-slate-200 lg:flex"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight size={14} /> : <><ChevronLeft size={14} /> Collapse</>}
          </button>
        </div>
      </aside>
    </>
  );
}
