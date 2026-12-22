import { useEffect, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import Sidebar from './Sidebar';
import Topbar from './Topbar';
import ToastHost from './ToastHost';
import { useApp } from '../context/AppContext';
import { API_BASE_URL } from '../services/api';

const COLLAPSE_KEY = 'buildcycle.sidebar.collapsed';

export default function AppLayout() {
  const { settings, loading, backendConnected, apiError, refreshWorkspace, dbStatus, demoMode, connectionState, mode, switchMode } = useApp();
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(COLLAPSE_KEY) === 'true');
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    localStorage.setItem(COLLAPSE_KEY, String(collapsed));
  }, [collapsed]);

  // Apply the saved theme preference to native controls without restyling the app shell.
  useEffect(() => {
    const theme = settings.preferences?.theme === 'system' ? 'system' : 'light';
    document.documentElement.dataset.theme = theme;
    document.documentElement.style.colorScheme = theme === 'system' ? 'light dark' : 'light';
  }, [settings.preferences?.theme]);

  useEffect(() => {
    setMobileOpen(false);
    window.scrollTo({ top: 0, behavior: 'instant' });
  }, [location.pathname]);

  return (
    <div className="min-h-screen bg-canvas">
      <Sidebar
        collapsed={collapsed}
        setCollapsed={setCollapsed}
        mobileOpen={mobileOpen}
        closeMobile={() => setMobileOpen(false)}
      />
      <div className={`min-w-0 transition-all duration-300 ${collapsed ? 'lg:pl-[78px]' : 'lg:pl-[264px]'}`}>
        <Topbar onMenu={() => setMobileOpen(true)} collapsed={collapsed} />
        <main className="px-4 py-6 sm:px-6 lg:px-8 max-w-[1600px] mx-auto">
          {demoMode && (
            <div
              className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900"
              data-testid="demo-mode-banner"
            >
              <div>
                <p className="font-bold">Demo Mode · Synthetic Dataset (Offline)</p>
                <p className="text-[11px] text-amber-800">
                  All projects, materials, quotations, recommendations and agent results shown here are simulated for demonstration. No backend requests are made, and no production data is modified. Simulated actions are clearly labelled.
                </p>
              </div>
              <button
                type="button"
                onClick={() => switchMode('live')}
                className="rounded-lg border border-amber-300 bg-white px-3 py-1.5 text-[11px] font-bold text-amber-900 hover:bg-amber-100"
              >
                Switch to Live Mode
              </button>
            </div>
          )}
          {mode === 'live' && loading && connectionState === 'CONNECTING' && (
            <div className="mb-5 rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-xs text-blue-800" data-testid="connecting-banner">
              <p className="font-bold">Connecting to FastAPI backend…</p>
              <p className="text-[11px]">Loading live workspace records from {API_BASE_URL}. No synthetic data is displayed while connecting.</p>
            </div>
          )}
          {mode === 'live' && !loading && backendConnected && connectionState === 'EMPTY_DATA' && (
            <div className="mb-5 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-700" data-testid="empty-data-banner">
              <p className="font-bold">Live Mode · Empty Workspace</p>
              <p className="text-[11px]">Connected to the backend ({dbStatus.footerLabel}), but no workspace records exist yet. Create a project to get started, or switch to Demo Mode to explore synthetic data.</p>
            </div>
          )}
          {mode === 'live' && !loading && !backendConnected && apiError && (
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800" data-testid="disconnected-banner">
              <div>
                <p className="font-bold">Live Mode · FastAPI backend unreachable</p>
                <p className="text-[11px] text-red-700">{apiError}. Configured API URL: {API_BASE_URL}. No mock data is shown in Live Mode.</p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => switchMode('demo')}
                  className="rounded-lg border border-red-200 bg-white px-3 py-1.5 text-[11px] font-bold text-red-800 hover:bg-red-100"
                >
                  Use Demo Mode
                </button>
                <button
                  type="button"
                  onClick={() => refreshWorkspace().catch(() => {})}
                  className="btn-danger text-xs"
                >
                  Retry Connection
                </button>
              </div>
            </div>
          )}
          <Outlet />
        </main>
        <footer className="px-4 pb-6 sm:px-6 lg:px-8 max-w-[1600px] mx-auto">
          <div className="flex flex-col gap-1.5 border-t border-slate-200 pt-4 text-[11px] text-slate-400 sm:flex-row sm:items-center sm:justify-between">
            <p>Nexus Cycle AI · {new Date().getFullYear()} · Integrated Intelligence Platform</p>
            <p>{demoMode ? 'Demo Mode · Synthetic Offline Dataset' : dbStatus.footerLabel}</p>
          </div>
        </footer>
      </div>
      <ToastHost />
    </div>
  );
}
