import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Bell,
  Bot,
  Box,
  CheckCheck,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  Command,
  FolderKanban,
  LayoutDashboard,
  LogOut,
  Menu,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import { useClickOutside } from '../hooks/useClickOutside';
import { initials } from '../utils/format';
import { navSections } from './Sidebar';

const pageMeta = {
  '/': { title: 'Dashboard', section: 'Main' },
  '/projects': { title: 'Projects', section: 'Main' },
  '/materials': { title: 'Material Intelligence', section: 'Main' },
  '/waste': { title: 'Waste Intelligence', section: 'Main' },
  '/memory': { title: 'Construction Memory', section: 'Main' },
  '/procurement': { title: 'Procurement', section: 'Operations' },
  '/recommendations': { title: 'AI Recommendations', section: 'Operations' },
  '/atlassian': { title: 'Atlassian Integration', section: 'System' },
  '/settings': { title: 'Settings', section: 'System' },
  '/historical': { title: 'Historical Intelligence', section: 'Analytics' },
  '/agents': { title: 'AI Agent Center', section: 'Operations' },
  '/recovery': { title: 'Material Recovery', section: 'Operations' },
  '/decisions': { title: 'Decision Center', section: 'Operations' },
  '/reports': { title: 'Reports & Analytics', section: 'Analytics' },
};

const notifTone = {
  danger: 'bg-red-50 text-danger',
  success: 'bg-emerald-50 text-success',
  warning: 'bg-amber-50 text-warning',
  info: 'bg-blue-50 text-primary',
};

export default function Topbar({ onMenu, collapsed }) {
  const location = useLocation();
  const navigate = useNavigate();
  const {
    projects, inventory, recommendations, notifications, user, stats,
    markNotificationRead, markAllNotificationsRead, resetDemoData,
    setSelectedProjectId, logout, authenticationMode,
    mode, switchMode, connectionState,
  } = useApp();
  const [query, setQuery] = useState('');
  const [searchOpen, setSearchOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [mobileSearch, setMobileSearch] = useState(false);
  const searchRef = useRef(null);
  const notifRef = useRef(null);
  const profileRef = useRef(null);
  const inputRef = useRef(null);
  const mobileInputRef = useRef(null);

  const isProjectDetails = location.pathname.startsWith('/projects/');
  const project = isProjectDetails
    ? projects.find((item) => `/projects/${item.id}` === location.pathname)
    : null;
  const meta = isProjectDetails
    ? { title: project?.name || 'Project Details', section: 'Main' }
    : pageMeta[location.pathname] || { title: 'Nexus Cycle AI', section: 'Workspace' };

  useClickOutside(searchRef, () => setSearchOpen(false), searchOpen);
  useClickOutside(notifRef, () => setNotifOpen(false), notifOpen);
  useClickOutside(profileRef, () => setProfileOpen(false), profileOpen);

  useEffect(() => {
    const handler = (event) => {
      if (event.key === '/' && !['INPUT', 'TEXTAREA'].includes(document.activeElement?.tagName)) {
        event.preventDefault();
        inputRef.current?.focus();
        setSearchOpen(true);
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, []);

  useEffect(() => {
    setSearchOpen(false);
    setNotifOpen(false);
    setProfileOpen(false);
    setMobileSearch(false);
  }, [location.pathname]);

  const searchResults = useMemo(() => {
    const term = query.trim().toLowerCase();
    if (!term) return [];
    const results = [];

    projects
      .filter((p) => `${p.name} ${p.location} ${p.code}`.toLowerCase().includes(term))
      .slice(0, 4)
      .forEach((p) => results.push({
        id: p.id, type: 'Project', label: p.name, sub: `${p.location} · ${p.status}`,
        icon: FolderKanban, onClick: () => { setSelectedProjectId(p.id); navigate(`/projects/${p.id}`); },
      }));

    inventory
      .filter((m) => `${m.name} ${m.grade}`.toLowerCase().includes(term))
      .slice(0, 3)
      .forEach((m) => results.push({
        id: m.id, type: 'Material', label: m.name, sub: `${m.available} ${m.unit} available`,
        icon: Box, onClick: () => navigate(`/materials?material=${encodeURIComponent(m.name)}`),
      }));

    recommendations
      .filter((r) => `${r.title} ${r.agent}`.toLowerCase().includes(term))
      .slice(0, 2)
      .forEach((r) => results.push({
        id: r.id, type: 'Recommendation', label: r.title, sub: r.agent,
        icon: ShieldCheck, onClick: () => navigate('/decisions'),
      }));

    navSections.flatMap((s) => s.items)
      .filter((item) => item.label.toLowerCase().includes(term))
      .slice(0, 3)
      .forEach((item) => results.push({
        id: item.to, type: 'Page', label: item.label, sub: 'Navigate to page',
        icon: item.icon, onClick: () => navigate(item.to),
      }));

    return results.slice(0, 8);
  }, [query, projects, inventory, recommendations, navigate, setSelectedProjectId]);

  const handleSearch = (value) => {
    setQuery(value);
    setSearchOpen(true);
  };

  const goto = (result) => {
    result.onClick();
    setSearchOpen(false);
    setMobileSearch(false);
    setQuery('');
  };

  const unread = stats.unreadNotifications;

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/95 backdrop-blur">
      <div className="flex h-16 items-center gap-3 px-4 sm:px-6">
        <button
          type="button"
          onClick={onMenu}
          className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden"
          aria-label="Open navigation menu"
        >
          <Menu size={20} />
        </button>

        <div className="min-w-0 flex-1">
          <nav className="hidden sm:flex items-center gap-1.5 text-[11px] text-slate-400 mb-0.5" aria-label="Breadcrumb">
            <Link to="/" className="hover:text-slate-600">Workspace</Link>
            <ChevronRight size={11} />
            <span>{meta.section}</span>
            <ChevronRight size={11} />
            <span className="font-medium text-slate-500 truncate">{meta.title}</span>
          </nav>
          <h1 className="truncate text-[15px] font-bold text-navy sm:text-base">{meta.title}</h1>
        </div>

        <div className="flex items-center gap-1 sm:gap-2">
          <div
            className="flex items-center rounded-lg border border-slate-200 bg-slate-100/80 p-0.5"
            role="group"
            aria-label="Workspace data mode"
            data-testid="mode-selector"
          >
            <button
              type="button"
              onClick={() => switchMode('demo')}
              aria-pressed={mode === 'demo'}
              data-testid="mode-demo"
              title="Offline Demo Mode with clearly labelled synthetic data"
              className={`rounded-md px-2 py-1.5 text-[11px] font-bold transition-colors ${mode === 'demo' ? 'bg-amber-400 text-navy shadow-sm' : 'text-slate-500 hover:text-slate-700'}`}
            >
              <span className="hidden sm:inline">Demo Mode</span>
              <span className="sm:hidden">Demo</span>
            </button>
            <button
              type="button"
              onClick={() => switchMode('live')}
              aria-pressed={mode === 'live'}
              data-testid="mode-live"
              title="Live Mode using the real FastAPI backend and database"
              className={`flex items-center gap-1 rounded-md px-2 py-1.5 text-[11px] font-bold transition-colors ${mode === 'live' ? 'bg-navy text-white shadow-sm' : 'text-slate-500 hover:text-slate-700'}`}
            >
              {mode === 'live' && connectionState === 'CONNECTING' && <Sparkles size={10} className="animate-pulse" />}
              <span className="hidden sm:inline">Live Mode</span>
              <span className="sm:hidden">Live</span>
            </button>
          </div>

          <div className="hidden md:block relative" ref={searchRef}>
            <div className="flex w-[260px] items-center gap-2 rounded-lg border border-slate-200 bg-slate-50/80 px-3 py-2 focus-within:border-primary focus-within:ring-2 focus-within:ring-primary/15 transition">
              <Search size={15} className="shrink-0 text-slate-400" />
              <input
                ref={inputRef}
                value={query}
                onChange={(event) => handleSearch(event.target.value)}
                onFocus={() => setSearchOpen(true)}
                placeholder="Search projects, materials..."
                className="w-full bg-transparent text-xs text-slate-700 placeholder:text-slate-400 focus:outline-none"
                aria-label="Global search"
              />
              <span className="hidden items-center gap-0.5 rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[10px] font-semibold text-slate-400 xl:flex">
                <Command size={9} /> /
              </span>
            </div>
            {searchOpen && (
              <div className="absolute right-0 top-[calc(100%+8px)] w-[380px] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-lift fade-up">
                <div className="border-b border-slate-100 bg-slate-50/70 px-3 py-2 flex items-center justify-between">
                  <p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                    {query ? 'Search results' : 'Search Nexus Cycle AI'}
                  </p>
                  {query && <span className="text-[10px] text-slate-400">{searchResults.length} found</span>}
                </div>
                {!query && (
                  <div className="p-3">
                    <p className="text-xs text-slate-500 mb-2">Try searching for:</p>
                    <div className="flex flex-wrap gap-1.5">
                      {['Cement', 'Project Beta', 'Supplier', 'Waste'].map((term) => (
                        <button key={term} onClick={() => handleSearch(term)} className="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-200">
                          {term}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                {query && searchResults.length === 0 && (
                  <p className="px-4 py-8 text-center text-xs text-slate-500">No results for “{query}”.</p>
                )}
                {query && searchResults.map((result) => {
                  const Icon = result.icon;
                  return (
                    <button
                      type="button"
                      key={`${result.type}-${result.id}`}
                      onClick={() => goto(result)}
                      className="flex w-full items-center gap-3 border-b border-slate-50 px-3 py-2.5 text-left hover:bg-blue-50/50 transition-colors"
                    >
                      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-slate-100 text-slate-500">
                        <Icon size={15} />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-xs font-semibold text-slate-700">{result.label}</span>
                        <span className="block truncate text-[10px] text-slate-400">{result.sub}</span>
                      </span>
                      <span className="text-[9px] font-bold uppercase tracking-wide text-slate-400">{result.type}</span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={() => { setMobileSearch((v) => !v); setTimeout(() => mobileInputRef.current?.focus(), 50); }}
            className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 md:hidden"
            aria-label="Toggle search"
          >
            <Search size={19} />
          </button>

          <div className="relative" ref={notifRef}>
            <button
              type="button"
              onClick={() => { setNotifOpen((v) => !v); setProfileOpen(false); }}
              className="relative rounded-lg p-2 text-slate-500 hover:bg-slate-100 transition-colors"
              aria-label={`Notifications (${unread} unread)`}
            >
              <Bell size={19} />
              {unread > 0 && (
                <span className="absolute right-1 top-1 grid h-4 min-w-4 place-items-center rounded-full bg-danger px-1 text-[9px] font-bold text-white ring-2 ring-white">
                  {unread}
                </span>
              )}
            </button>
            {notifOpen && (
              <div className="absolute right-0 top-[calc(100%+10px)] w-[calc(100vw-2rem)] max-w-[360px] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-lift fade-up">
                <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
                  <div>
                    <p className="text-sm font-bold text-navy">Notifications</p>
                    <p className="text-[10px] text-slate-400">{unread} unread alerts</p>
                  </div>
                  <button onClick={markAllNotificationsRead} className="flex items-center gap-1 text-[11px] font-semibold text-primary hover:underline">
                    <CheckCheck size={13} /> Mark all read
                  </button>
                </div>
                <div className="max-h-[320px] overflow-y-auto">
                  {notifications.map((notification) => (
                    <button
                      key={notification.id}
                      onClick={() => markNotificationRead(notification.id)}
                      className={`flex w-full gap-3 border-b border-slate-50 px-4 py-3 text-left hover:bg-slate-50 ${notification.read ? 'opacity-60' : ''}`}
                    >
                      <span className={`mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-lg ${notifTone[notification.tone] || notifTone.info}`}>
                        <Bell size={13} />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="flex items-start justify-between gap-2">
                          <span className="text-xs font-semibold text-slate-700">{notification.title}</span>
                          {!notification.read && <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-primary" />}
                        </span>
                        <span className="mt-0.5 block text-[11px] leading-relaxed text-slate-500">{notification.detail}</span>
                        <span className="mt-1 block text-[10px] text-slate-400">{notification.time}</span>
                      </span>
                    </button>
                  ))}
                </div>
                <button onClick={() => navigate('/decisions')} className="block w-full bg-slate-50/70 px-4 py-2.5 text-center text-[11px] font-semibold text-primary hover:bg-slate-100">
                  Open Decision Center
                </button>
              </div>
            )}
          </div>

          <div className="relative" ref={profileRef}>
            <button
              type="button"
              onClick={() => { setProfileOpen((v) => !v); setNotifOpen(false); }}
              className="flex items-center gap-2 rounded-lg p-1 pl-1.5 hover:bg-slate-100 transition-colors"
              aria-label="Open user menu"
            >
              <span className="grid h-8 w-8 place-items-center rounded-lg bg-navy text-[11px] font-bold text-white">
                {initials(user.name)}
              </span>
              <span className="hidden xl:block text-left">
                <span className="block text-xs font-semibold leading-tight text-navy">{user.name}</span>
                <span className="block text-[10px] text-slate-400">{user.role}</span>
              </span>
              <ChevronDown size={14} className="hidden text-slate-400 xl:block" />
            </button>
            {profileOpen && (
              <div className="absolute right-0 top-[calc(100%+10px)] w-60 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-lift fade-up">
                <div className="border-b border-slate-100 px-4 py-3">
                  <p className="text-sm font-bold text-navy">{user.name}</p>
                  <p className="text-[11px] text-slate-500">{user.email}</p>
                  <span className="mt-2 inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-700">
                    <Sparkles size={10} /> {authenticationMode === 'demo-local' ? 'Demo session · No backend auth' : 'Authenticated session'}
                  </span>
                </div>
                <div className="p-1.5">
                  <button onClick={() => navigate('/settings')} className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100">
                    <Settings size={14} /> Account settings
                  </button>
                  <button onClick={() => navigate('/agents')} className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100">
                    <Bot size={14} /> AI Agent Center
                  </button>
                  <button onClick={() => navigate('/')} className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100">
                    <LayoutDashboard size={14} /> Dashboard
                  </button>
                  <button
                    onClick={() => { Promise.resolve(resetDemoData()).catch(() => {}); setProfileOpen(false); }}
                    className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100"
                  >
                    <CircleHelp size={14} /> {mode === 'demo' ? 'Restore demo baseline' : 'Reset workspace baseline'}
                  </button>
                  <button
                    onClick={() => { logout(); setProfileOpen(false); navigate('/login'); }}
                    className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100"
                  >
                    <LogOut size={14} /> {authenticationMode === 'demo-local' ? 'End demo session' : 'Sign out'}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {mobileSearch && (
        <div className="border-t border-slate-100 bg-white px-4 py-2.5 md:hidden">
          <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
            <Search size={15} className="text-slate-400" />
            <input
              ref={mobileInputRef}
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search projects, materials, pages..."
              aria-label="Search projects, materials and pages"
              className="w-full bg-transparent text-sm focus:outline-none"
            />
            <button onClick={() => { setMobileSearch(false); setQuery(''); }} aria-label="Close search">
              <X size={15} className="text-slate-400" />
            </button>
          </div>
          {query && (
            <div className="mt-2 rounded-lg border border-slate-200 bg-white max-h-64 overflow-y-auto">
              {searchResults.length === 0 && <p className="p-4 text-xs text-slate-500">No results found.</p>}
              {searchResults.map((result) => {
                const Icon = result.icon;
                return (
                  <button key={`${result.type}-${result.id}`} onClick={() => goto(result)} className="flex w-full items-center gap-3 border-b border-slate-50 px-3 py-2.5 text-left">
                    <Icon size={15} className="text-slate-400" />
                    <span className="min-w-0">
                      <span className="block truncate text-xs font-semibold text-slate-700">{result.label}</span>
                      <span className="block truncate text-[10px] text-slate-400">{result.sub}</span>
                    </span>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      )}
    </header>
  );
}
