import { useMemo } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Bot,
  Box,
  CheckCircle2,
  CircleDollarSign,
  Clock,
  FolderKanban,
  Plus,
  Recycle,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import StatCard from '../components/StatCard';
import Badge, { riskTone, statusTone } from '../components/Badge';
import { SectionCard, DemoTag, ProgressBar, EmptyState, InfoBanner, LoadingState } from '../components/Ui';
import { ConsumptionChart, PlannedVsActualChart, ProjectDistributionChart, WasteTrendChart } from '../components/Charts';
import { formatCurrency, formatDate, formatNumber } from '../utils/format';
import { toWasteTrendData } from '../utils/wasteChart';

const activityTone = {
  blue: 'bg-blue-50 text-primary',
  violet: 'bg-violet-50 text-violet-600',
  green: 'bg-emerald-50 text-success',
  amber: 'bg-amber-50 text-warning',
  red: 'bg-red-50 text-danger',
};

const activityIcon = {
  folder: FolderKanban,
  sparkles: Sparkles,
  shield: ShieldCheck,
  alert: AlertTriangle,
  upload: Box,
  check: CheckCircle2,
  recycle: Recycle,
  activity: Activity,
};

export default function Dashboard() {
  const navigate = useNavigate();
  const {
    projects, inventory, recommendations, wasteRecords, activities, stats,
    demoMode, modeLabel, connectionState, workspaceReady, loading, apiError, dbStatus,
  } = useApp();

  const recentProjects = [...projects]
    .sort((a, b) => (b.lastUpdated || '').localeCompare(a.lastUpdated || ''))
    .slice(0, 5);
  const recentRecommendations = recommendations.slice(0, 3);
  const pending = recommendations.filter((r) => r.status === 'pending').slice(0, 3);

  const liveShortageAlerts = inventory
    .filter((m) => (Number(m.required) || 0) > (Number(m.available) || 0))
    .slice(0, 4)
    .map((m) => {
      const ratio = (Number(m.available) || 0) / Math.max(1, Number(m.required) || 1);
      const proj = projects.find((p) => p.id === m.projectId);
      return {
        material: m.name,
        project: proj?.name || 'Portfolio',
        available: m.available,
        needed: m.required,
        unit: m.unit,
        severity: ratio < 0.25 ? 'Critical' : ratio < 0.6 ? 'High' : 'Medium',
        eta: demoMode ? 'Simulated demo' : dbStatus.backend ? `${dbStatus.backend} live` : 'Live',
      };
    });

  const livePlannedVsActual = inventory.slice(0, 5).map((m) => ({
    material: m.name,
    planned: 100,
    actual: m.required > 0 ? Math.round(((Number(m.consumed) || 0) / m.required) * 100) : 0,
  }));

  const liveProjectDist = projects.slice(0, 5).map((p) => ({
    name: p.name.replace('Project ', ''),
    value: Math.round(((p.materials || []).reduce((s, m) => s + (Number(m.required) || 0) * (Number(m.rate) || 0), 0) || p.budget * 0.25) / 1000),
  }));

  // Chart data computed from real context (waste records, inventory, projects)
  const liveMonthlyConsumption = useMemo(
    () =>
      inventory.slice(0, 12).map((m, i) => ({
        name: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][i % 12],
        value: Math.round(((Number(m.consumed) || 0) + (Number(m.available) || 0)) * 10) / 10,
      })),
    [inventory],
  );

  const liveWasteTrend = useMemo(
    () => toWasteTrendData(wasteRecords),
    [wasteRecords],
  );

  return (
    <div className="fade-up">
      <PageHeader
        title="Construction Intelligence Dashboard"
        subtitle={demoMode
          ? 'Offline synthetic dataset for exploring smarter material planning and waste reduction.'
          : 'Live workspace metrics derived from backend projects, inventory and recommendations.'}
        badge={<DemoTag tone={demoMode ? 'violet' : workspaceReady ? 'emerald' : 'danger'}>{modeLabel}</DemoTag>}
        actions={
          <>
            <Link to="/agents" className="btn-secondary">
              <Sparkles size={15} /> Run Intelligence
            </Link>
            <Link to="/projects?new=1" className="btn-primary">
              <Plus size={16} /> Create New Project
            </Link>
          </>
        }
      />

      {loading && !demoMode ? (
        <div className="card"><LoadingState label="Connecting to FastAPI workspace…" description="Loading live projects, inventory, recommendations and activity." /></div>
      ) : !workspaceReady ? (
        <div className="card">
          <EmptyState
            title="Live workspace unavailable"
            description={apiError || 'The backend could not be reached. No synthetic figures are substituted in Live Mode; switch to Demo Mode for offline synthetic data.'}
          />
        </div>
      ) : (
        <>
      {demoMode && (
        <div className="mb-4">
          <InfoBanner tone="warning" title="Demo Mode · Synthetic Data">
            Every metric and chart below is derived from the offline synthetic Demo Mode dataset. No backend requests are made and no production records are changed.
          </InfoBanner>
        </div>
      )}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard icon={FolderKanban} label="Active Projects" value={stats.activeProjects} sub={demoMode ? 'Synthetic demo portfolio' : 'Active backend projects'} tone="blue" onClick={() => navigate('/projects?status=active')} />
        <StatCard icon={CheckCircle2} label="Completed Projects" value={stats.completedProjects} sub={demoMode ? 'Synthetic history sample' : 'Completed backend projects'} tone="green" onClick={() => navigate('/historical')} />
        <StatCard icon={Box} label="Materials Tracked" value={formatNumber(stats.materialsTracked)} sub={`${formatCurrency(stats.inventoryValue, true)} current inventory value`} tone="violet" onClick={() => navigate('/materials')} />
        <StatCard icon={CircleDollarSign} label="Potential Savings" value={formatCurrency(stats.potentialSavings, true)} sub="Avoided purchases + recovery value" tone="green" onClick={() => navigate('/reports')} />
        <StatCard icon={Recycle} label="Recovery Opportunities" value={stats.recoveryOpportunities} sub="Surplus materials in recovery pool" tone="amber" onClick={() => navigate('/recovery')} />
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-12">
        <SectionCard
          className="xl:col-span-8"
          title="Monthly Material Consumption"
          subtitle={demoMode ? 'Synthetic material movement across demo sites' : 'Indexed material movement across active sites'}
          action={<Link to="/reports" className="text-xs font-semibold text-primary hover:underline">View report</Link>}
        >
          {liveMonthlyConsumption.length ? <ConsumptionChart data={liveMonthlyConsumption} height={262} /> : <EmptyState title="No inventory lines" description="Add materials to see indexed consumption." />}
        </SectionCard>

        <SectionCard
          className="xl:col-span-4"
          title="Planned vs Actual"
          subtitle={`Consumed % vs planned requirement (${demoMode ? 'synthetic demo' : dbStatus.dbLabel})`}
          action={<Badge tone="info">{livePlannedVsActual.length} lines</Badge>}
        >
          {livePlannedVsActual.length ? <PlannedVsActualChart data={livePlannedVsActual} height={262} /> : <EmptyState title="No requirement lines" description="No material requirements are recorded." />}
        </SectionCard>

        <SectionCard
          className="xl:col-span-4"
          title="Material Waste Trends"
          subtitle={demoMode ? 'Synthetic waste as a share of total consumption' : 'Waste as a share of total consumption'}
        >
          {liveWasteTrend.length ? <WasteTrendChart data={liveWasteTrend} height={238} /> : <EmptyState title="No waste records" description="No consumption variance periods are available." />}
        </SectionCard>

        <SectionCard
          className="xl:col-span-4"
          title="Project-wise Material Distribution"
          subtitle="Estimated material value by project · ₹ thousands"
        >
          {liveProjectDist.length ? <ProjectDistributionChart data={liveProjectDist} height={238} /> : <EmptyState title="No projects" description="Create a project to see distribution." />}
        </SectionCard>

        <SectionCard
          className="xl:col-span-4"
          title="Material Shortage Alerts"
          subtitle={demoMode ? 'Synthetic requirements below stock' : `Live ${dbStatus.dbLabel} requirements below stock`}
          action={<Link to="/materials" className="text-xs font-semibold text-primary hover:underline">Open inventory</Link>}
          bodyClassName="pt-3"
        >
          {liveShortageAlerts.length === 0 ? (
            <EmptyState title="No shortages" description="All tracked materials meet or exceed their recorded requirements." />
          ) : (
          <div className="space-y-2.5">
            {liveShortageAlerts.map((alert) => (
              <button
                key={alert.material}
                onClick={() => navigate(`/materials?material=${encodeURIComponent(alert.material)}`)}
                className="flex w-full items-center gap-3 rounded-xl border border-slate-100 p-3 text-left transition-colors hover:border-slate-200 hover:bg-slate-50/70"
              >
                <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-lg ${alert.severity === 'Critical' ? 'bg-red-50 text-danger' : alert.severity === 'High' ? 'bg-amber-50 text-warning' : 'bg-blue-50 text-primary'}`}>
                  <AlertTriangle size={15} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-2">
                    <span className="text-xs font-bold text-navy">{alert.material}</span>
                    <Badge tone={alert.severity === 'Critical' ? 'danger' : alert.severity === 'High' ? 'warning' : 'info'}>{alert.severity}</Badge>
                  </span>
                  <span className="mt-0.5 block truncate text-[10px] text-slate-500">
                    {alert.project} · {formatNumber(alert.available)} / {formatNumber(alert.needed)} {alert.unit} available
                  </span>
                </span>
                <span className="text-[10px] font-semibold text-slate-400">{alert.eta}</span>
              </button>
            ))}
          </div>
          )}
        </SectionCard>
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-12">
        <SectionCard
          className="xl:col-span-7"
          title="Recent Projects"
          subtitle={demoMode ? 'Synthetic demo project portfolio' : 'Latest activity across the project portfolio'}
          action={<Link to="/projects" className="text-xs font-semibold text-primary hover:underline">All projects</Link>}
          bodyClassName="pt-2"
        >
          {recentProjects.length === 0 ? (
            <EmptyState title="No projects" description="No project records are available in this workspace." />
          ) : (
          <div className="divide-y divide-slate-100">
            {recentProjects.map((project) => (
              <button
                key={project.id}
                onClick={() => navigate(`/projects/${project.id}`)}
                className="flex w-full items-center gap-3 py-3 text-left transition-colors hover:bg-slate-50/60 rounded-lg px-1"
              >
                <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-slate-100 text-slate-500">
                  <FolderKanban size={16} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-bold text-navy">{project.name}</span>
                    <Badge tone={statusTone(project.status)} dot>{project.status}</Badge>
                  </span>
                  <span className="mt-0.5 block text-[10px] text-slate-400">
                    {project.location} · {formatNumber(project.area)} sq. ft. · {project.constructionType}
                  </span>
                </span>
                <span className="hidden w-24 sm:block">
                  <ProgressBar value={project.progress} tone={project.status === 'completed' ? 'green' : 'blue'} />
                  <span className="mt-1 block text-right text-[9px] font-semibold text-slate-400">{project.progress}%</span>
                </span>
                <ArrowRight size={14} className="shrink-0 text-slate-300" />
              </button>
            ))}
          </div>
          )}
        </SectionCard>

        <SectionCard
          className="xl:col-span-5"
          title="Recent AI Recommendations"
          subtitle={demoMode ? 'Simulated 8-agent workflow · requires human approval' : '8-agent orchestrator · requires human approval'}
          action={<Link to="/decisions" className="text-xs font-semibold text-primary hover:underline">Decision Center</Link>}
          bodyClassName="pt-2"
        >
          {recentRecommendations.length === 0 ? (
            <EmptyState title="No recommendations" description="Run the 8-agent workflow to generate reviewable recommendations." />
          ) : (
          <div className="space-y-2.5">
            {recentRecommendations.map((rec) => (
              <button
                key={rec.id}
                onClick={() => navigate('/decisions')}
                className="w-full rounded-xl border border-slate-100 p-3 text-left transition-colors hover:border-primary/20 hover:bg-blue-50/30"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="grid h-7 w-7 place-items-center rounded-lg bg-blue-50 text-primary">
                      <Bot size={13} />
                    </span>
                    <span className="text-[10px] font-medium text-slate-400">{rec.agent}</span>
                  </div>
                  <Badge tone={riskTone(rec.risk)}>{rec.risk}</Badge>
                </div>
                <p className="mt-2 text-xs font-bold leading-snug text-navy">{rec.title}</p>
                <div className="mt-2 flex items-center justify-between text-[10px] text-slate-400">
                  <span>Confidence: <strong className={rec.confidence >= 90 ? 'text-success' : 'text-warning'}>{rec.confidence}%</strong></span>
                  <span className="font-semibold text-primary">Review →</span>
                </div>
              </button>
            ))}
          </div>
          )}
        </SectionCard>
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-12">
        <SectionCard
          className="xl:col-span-5"
          title="Pending Approvals"
          subtitle={`${pending.length} recommendation${pending.length === 1 ? '' : 's'} awaiting a human decision`}
          action={<Badge tone="warning" dot>{pending.length} pending</Badge>}
          bodyClassName="pt-2"
        >
          {pending.length === 0 ? (
            <div className="flex items-center gap-2 rounded-lg bg-emerald-50 p-4 text-xs text-emerald-700">
              <CheckCircle2 size={16} /> All recommendations have been reviewed.
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {pending.map((rec) => (
                <div key={rec.id} className="flex items-start gap-3 py-3">
                  <span className="mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-amber-50 text-warning">
                    <Clock size={13} />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-xs font-semibold leading-snug text-navy">{rec.title}</p>
                    <p className="mt-0.5 text-[10px] text-slate-400">{rec.agent} · {rec.confidence}% confidence</p>
                  </div>
                  <button onClick={() => navigate('/decisions')} className="btn-secondary py-1.5 text-[10px]">Review</button>
                </div>
              ))}
            </div>
          )}
          <button onClick={() => navigate('/decisions')} className="btn-ghost mt-2 w-full py-2 text-xs">
            Open Decision Center <ArrowRight size={13} />
          </button>
        </SectionCard>

        <SectionCard
          className="xl:col-span-7"
          title="Recent Activity"
          subtitle="Project, inventory and decision events"
          action={<span className="text-[10px] font-semibold text-slate-400">{demoMode ? 'Simulated demo activity log' : 'Live backend audit log'}</span>}
          bodyClassName="pt-3"
        >
          {activities.length === 0 ? (
            <EmptyState title="No activity yet" description="Workspace actions will appear here as they are recorded." />
          ) : (
          <div className="space-y-3.5">
            {activities.slice(0, 5).map((activity, index) => {
              const Icon = activityIcon[activity.icon] || Activity;
              return (
                <div key={activity.id} className="relative flex gap-3">
                  {index < Math.min(4, activities.length - 1) && <span className="absolute left-[15px] top-8 h-full w-px bg-slate-100" />}
                  <span className={`relative z-10 grid h-8 w-8 shrink-0 place-items-center rounded-lg ${activityTone[activity.tone] || activityTone.blue}`}>
                    <Icon size={14} />
                  </span>
                  <div className="min-w-0 flex-1 pb-1">
                    <p className="text-xs font-semibold text-navy">{activity.title}</p>
                    <p className="mt-0.5 text-[11px] leading-relaxed text-slate-500">{activity.detail}</p>
                    <p className="mt-0.5 text-[10px] text-slate-400">{activity.time}</p>
                  </div>
                </div>
              );
            })}
          </div>
          )}
        </SectionCard>
      </div>

      <div className="mt-5 rounded-2xl border border-blue-100 bg-blue-50/50 p-5 sm:p-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-white text-primary ring-1 ring-blue-100">
            <Recycle size={19} />
          </span>
          <div>
            <p className="text-sm font-bold text-navy">Nexus Cycle AI learns from yesterday's construction to optimize tomorrow's construction.</p>
            <p className="mt-0.5 text-xs text-slate-500">Prevent excess purchases first. Reuse existing material second. Recover or resell unavoidable surplus last.</p>
          </div>
        </div>
        <button onClick={() => navigate('/historical?analyse=1')} className="btn-primary shrink-0">
          <Sparkles size={15} /> Analyse Historical Projects
        </button>
      </div>
        </>
      )}
    </div>
  );
}
