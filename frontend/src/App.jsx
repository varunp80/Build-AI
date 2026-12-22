import { lazy, Suspense } from 'react';
import { Link, Navigate, Outlet, Route, Routes } from 'react-router-dom';
import { ArrowLeft, Compass } from 'lucide-react';
import { AppProvider, useApp } from './context/AppContext';
import AppLayout from './components/AppLayout';

const UnifiedRecommendation = lazy(() => import('./pages/UnifiedRecommendation'));

const Dashboard = lazy(() => import('./pages/Dashboard'));
const Projects = lazy(() => import('./pages/Projects'));
const ProjectDetails = lazy(() => import('./pages/ProjectDetails'));
const MaterialIntelligence = lazy(() => import('./pages/MaterialIntelligence'));
const WasteIntelligence = lazy(() => import('./pages/WasteIntelligence'));
const ConstructionMemory = lazy(() => import('./pages/ConstructionMemory'));
const Procurement = lazy(() => import('./pages/Procurement'));
const AIRecommendations = lazy(() => import('./pages/AIRecommendations'));
const AtlassianIntegration = lazy(() => import('./pages/AtlassianIntegration'));
const HistoricalIntelligence = lazy(() => import('./pages/HistoricalIntelligence'));
const AgentCenter = lazy(() => import('./pages/AgentCenter'));
const Recovery = lazy(() => import('./pages/Recovery'));
const DecisionCenter = lazy(() => import('./pages/DecisionCenter'));
const ProjectRisk = lazy(() => import('./pages/ProjectRisk'));
const Reports = lazy(() => import('./pages/Reports'));
const Settings = lazy(() => import('./pages/Settings'));
const Login = lazy(() => import('./pages/Login'));

function PageFallback() {
  return (
    <div className="flex min-h-[50vh] flex-col items-center justify-center gap-3">
      <span className="h-8 w-8 animate-spin rounded-full border-2 border-primary border-t-transparent" />
      <p className="text-xs font-semibold text-slate-400">Loading workspace view…</p>
    </div>
  );
}

function LazyPage({ children }) {
  return <Suspense fallback={<PageFallback />}>{children}</Suspense>;
}

function NotFound() {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center px-4 text-center fade-up">
      <span className="grid h-14 w-14 place-items-center rounded-2xl bg-blue-50 text-primary">
        <Compass size={26} />
      </span>
      <p className="mt-4 text-4xl font-extrabold tracking-tight text-navy">404</p>
      <h1 className="mt-1 text-lg font-bold text-navy">This workspace view does not exist</h1>
      <p className="mt-1 max-w-md text-sm text-slate-500">
        The page may have moved, or the link may be incomplete. Return to the dashboard to continue
        exploring Nexus Cycle AI.
      </p>
      <Link to="/" className="btn-primary mt-5">
        <ArrowLeft size={15} /> Back to Dashboard
      </Link>
    </div>
  );
}

function ProtectedRoute({ children }) {
  const { isAuthenticated } = useApp();
  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }
  return children ? <>{children}</> : <Outlet />;
}

export default function App() {
  return (
    <AppProvider>
      <Routes>
        <Route path="/login" element={<LazyPage><Login /></LazyPage>} />
        <Route element={<AppLayout />}>
          <Route element={<ProtectedRoute />}>
            <Route path="/" element={<LazyPage><Dashboard /></LazyPage>} />
            <Route path="/projects" element={<LazyPage><Projects /></LazyPage>} />
            <Route path="/projects/:id" element={<LazyPage><ProjectDetails /></LazyPage>} />
            <Route path="/historical" element={<LazyPage><HistoricalIntelligence /></LazyPage>} />
            <Route path="/materials" element={<LazyPage><MaterialIntelligence /></LazyPage>} />
            <Route path="/memory" element={<LazyPage><ConstructionMemory /></LazyPage>} />
            <Route path="/agents" element={<LazyPage><AgentCenter /></LazyPage>} />
            <Route path="/procurement" element={<LazyPage><Procurement /></LazyPage>} />
            <Route path="/recovery" element={<LazyPage><Recovery /></LazyPage>} />
            <Route path="/recommendations" element={<LazyPage><AIRecommendations /></LazyPage>} />
            <Route path="/unified-recommendation" element={<LazyPage><UnifiedRecommendation /></LazyPage>} />
            <Route path="/risk" element={<LazyPage><ProjectRisk /></LazyPage>} />
            <Route path="/atlassian" element={<LazyPage><AtlassianIntegration /></LazyPage>} />
            <Route path="/waste" element={<LazyPage><WasteIntelligence /></LazyPage>} />
            <Route path="/decisions" element={<LazyPage><DecisionCenter /></LazyPage>} />
            <Route path="/reports" element={<LazyPage><Reports /></LazyPage>} />
            <Route path="/settings" element={<LazyPage><Settings /></LazyPage>} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Route>
      </Routes>
    </AppProvider>
  );
}
