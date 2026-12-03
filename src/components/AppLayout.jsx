import { useEffect, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import Sidebar from './Sidebar';
import Topbar from './Topbar';
import ToastHost from './ToastHost';
import { useApp } from '../context/AppContext';

const COLLAPSE_KEY = 'buildcycle.sidebar.collapsed';

export default function AppLayout() {
  const { settings } = useApp();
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
          <Outlet />
        </main>
        <footer className="px-4 pb-6 sm:px-6 lg:px-8 max-w-[1600px] mx-auto">
          <div className="flex flex-col gap-1.5 border-t border-slate-200 pt-4 text-[11px] text-slate-400 sm:flex-row sm:items-center sm:justify-between">
            <p>BuildCycle AI · {new Date().getFullYear()} · Kaya AI Grand Challenge demonstration</p>
            <p>Simulated data · Frontend prototype · Backend integration ready</p>
          </div>
        </footer>
      </div>
      <ToastHost />
    </div>
  );
}
