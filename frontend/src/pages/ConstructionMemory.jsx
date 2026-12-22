import { useCallback, useMemo, useState } from 'react';
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Clock,
  History,
  Info,
  Layers,
  Loader2,
  MapPin,
  RefreshCw,
  Ruler,
  Sparkles,
  Target,
  TrendingDown,
  TrendingUp,
  Wallet,
  AlertTriangle,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import Badge, { statusTone } from '../components/Badge';
import DataTable from '../components/DataTable';
import Modal from '../components/Modal';
import {
  SectionCard,
  DemoTag,
  InfoBanner,
  ProgressBar,
  LoadingState,
  EmptyState,
} from '../components/Ui';
import { formatCurrency, formatNumber, formatDate } from '../utils/format';

export default function ConstructionMemory() {
  const {
    projects: portfolioProjects,
    constructionMemory,
    getConstructionMemory,
    demoMode,
    workspaceReady,
    addToast,
  } = useApp();

  const [runLoading, setRunLoading] = useState(false);
  const [error, setError] = useState(null);
  const [detailModal, setDetailModal] = useState(null);

  const projectIds = useMemo(() => portfolioProjects.map((p) => p.id), [portfolioProjects]);

  const runConstructionMemory = useCallback(async () => {
    setError(null);
    setRunLoading(true);
    try {
      await getConstructionMemory(projectIds);
    } catch (err) {
      setError(err.message || 'Construction memory analysis failed');
      addToast('error', 'Construction memory failed', err.message);
    } finally {
      setRunLoading(false);
    }
  }, [getConstructionMemory, projectIds, addToast]);

  const payload = useMemo(() => constructionMemory?.payload || {}, [constructionMemory]);
  const reuseOpportunities = payload.reuse_opportunities || [];
  const learningFeedback = payload.learning_feedback || [];
  const totalEstimatedSavings = payload.total_estimated_savings || 0;
  const status = constructionMemory?.status || null;

  const sourceProjects = useMemo(() => {
    const map = new Map();
    reuseOpportunities.forEach((o) => {
      map.set(o.source_project_id, o.source_project_name || o.source_project_id);
    });
    return Array.from(map.entries());
  }, [reuseOpportunities]);

  const destProjects = useMemo(() => {
    const map = new Map();
    reuseOpportunities.forEach((o) => {
      map.set(o.dest_project_id, o.dest_project_name || o.dest_project_id);
    });
    return Array.from(map.entries());
  }, [reuseOpportunities]);

  const empty = !runLoading && status !== null && reuseOpportunities.length === 0 && learningFeedback.length === 0;

  return (
    <div className="fade-up">
      <PageHeader
        title="Construction Memory"
        subtitle={demoMode ? 'Simulated cross-project material reuse matches from the offline Demo Mode dataset.' : 'Cross-project material reuse matches and consumption feedback from completed projects.'}
        badge={<DemoTag tone={demoMode ? 'violet' : workspaceReady ? 'emerald' : 'danger'}>{demoMode ? 'Demo · Simulated Memory Agent' : workspaceReady ? 'FastAPI · Construction Memory Agent' : 'Offline'}</DemoTag>}
        actions={
          <>
            <button onClick={runConstructionMemory} disabled={runLoading || !workspaceReady} className="btn-primary">
              {runLoading ? <Loader2 size={15} className="animate-spin" /> : <RefreshCw size={15} />}
              {runLoading ? 'Analysing…' : 'Run Memory Analysis'}
            </button>
          </>
        }
      />

      {demoMode && (
        <div className="mb-5">
          <InfoBanner tone="warning" title="Demo Mode · Simulated Construction Memory">
            Reuse opportunities and savings shown below are synthetic offline records, not verified live surplus.
          </InfoBanner>
        </div>
      )}

      {error && (
        <div className="mb-5 rounded-xl border border-red-200 bg-red-50 p-4 text-xs text-red-800">
          <p className="font-bold">Unable to load construction memory</p>
          <p className="mt-0.5">{error}</p>
          <button
            onClick={runConstructionMemory}
            className="mt-2 text-[10px] font-semibold text-primary underline underline-offset-4 hover:text-primary/80"
          >
            Retry
          </button>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          {
            label: 'Reuse Opportunities',
            value: reuseOpportunities.length,
            sub: 'Cross-project surplus matches',
            icon: Layers,
            tone: 'bg-blue-50 text-primary',
          },
          {
            label: 'Estimated Savings',
            value: formatCurrency(totalEstimatedSavings),
            sub: 'From verified reusable surplus',
            icon: Wallet,
            tone: 'bg-emerald-50 text-success',
          },
          {
            label: 'Learning Feedback',
            value: learningFeedback.length,
            sub: 'Consumption rate comparisons',
            icon: BookOpen,
            tone: 'bg-violet-50 text-violet-600',
          },
          {
            label: 'Source Projects',
            value: sourceProjects.length,
            sub: 'Projects with verified surplus',
            icon: MapPin,
            tone: 'bg-slate-100 text-slate-600',
          },
        ].map((stat) => {
          const Icon = stat.icon;
          return (
            <div key={stat.label} className="card p-4 sm:p-5">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">{stat.label}</p>
                  <p className="mt-1.5 text-lg font-extrabold text-navy">{stat.value}</p>
                  <p className="mt-0.5 text-[10px] text-slate-400">{stat.sub}</p>
                </div>
                <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-xl ${stat.tone}`}><Icon size={17} /></span>
              </div>
            </div>
          );
        })}
      </div>

      {runLoading && status === null ? (
        <div className="mt-5 card"><LoadingState label="Matching surplus across projects…" description="Comparing verified, authorized surplus against active project needs." /></div>
      ) : empty ? (
        <div className="mt-5">
          <EmptyState
            title="No reuse opportunities found"
            description="The Construction Memory Agent found no verified, authorized READY_FOR_REUSE surplus matching active project needs, or no consumption feedback records for the selected projects."
            icon={Info}
            action={
              <button onClick={runConstructionMemory} className="btn-secondary text-xs py-2 px-4">
                Run Analysis
              </button>
            }
          />
        </div>
      ) : (
        <>
          <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-2">
            <SectionCard
              title="Reuse Opportunities"
              subtitle="Verified surplus from completed projects matched to active project needs"
              bodyClassName="p-0"
            >
              <DataTable
                columns={[
                  { key: 'material', header: 'Material', render: (o) => <span className="text-xs font-bold text-navy">{o.material_name}</span> },
                  { key: 'source', header: 'Source Project', render: (o) => <span className="text-[11px] text-slate-500">{o.source_project_name}</span> },
                  { key: 'dest', header: 'Destination Project', render: (o) => <span className="text-[11px] text-slate-500">{o.dest_project_name}</span> },
                  { key: 'match', header: 'Match Qty', align: 'right', render: (o) => <span className="text-xs text-slate-600">{formatNumber(o.match_qty)} {o.unit}</span> },
                  { key: 'available', header: 'Available', align: 'right', render: (o) => <span className="text-xs text-slate-500">{formatNumber(o.available_qty)} {o.unit}</span> },
                  { key: 'savings', header: 'Est. Savings', align: 'right', render: (o) => <span className="text-xs font-semibold text-success">{formatCurrency(o.estimated_savings)}</span> },
                  { key: 'confidence', header: 'Confidence', render: (o) => <Badge tone={statusTone(o.confidence >= 0.8 ? 'high' : o.confidence >= 0.5 ? 'medium' : 'low')}>{Math.round((o.confidence || 0) * 100)}%</Badge> },
                  { key: 'actions', header: '', render: (o) => (
                    <button
                      onClick={() => setDetailModal(o)}
                      className="text-[10px] font-semibold text-primary hover:underline"
                    >
                      View details <ArrowRight size={10} />
                    </button>
                  )},
                ]}
                rows={reuseOpportunities.map((o, i) => ({ ...o, id: `reuse-${i}` }))}
                emptyTitle="No reuse opportunities"
                emptyHint="Only verified, authorized READY_FOR_REUSE surplus from a different project is eligible for reuse."
              />
            </SectionCard>

            <SectionCard
              title="Consumption Feedback"
              subtitle="Estimated vs actual consumption rates from completed projects"
              bodyClassName="p-0"
            >
              <DataTable
                columns={[
                  { key: 'project', header: 'Project', render: (f) => <span className="text-xs font-bold text-navy">{f.project_id}</span> },
                  { key: 'material', header: 'Material', render: (f) => <span className="text-[11px] text-slate-500">{f.material_name}</span> },
                  { key: 'estimated', header: 'Est. Rate', align: 'right', render: (f) => <span className="text-xs text-slate-600">{formatNumber(f.estimated_rate)}</span> },
                  { key: 'actual', header: 'Actual Rate', align: 'right', render: (f) => <span className="text-xs text-slate-600">{formatNumber(f.actual_rate)}</span> },
                  { key: 'variance', header: 'Variance %', align: 'right', render: (f) => <Badge tone={Math.abs(f.variance_pct) >= 10 ? 'danger' : Math.abs(f.variance_pct) >= 5 ? 'warning' : 'success'}>{f.variance_pct > 0 ? '+' : ''}{f.variance_pct}%</Badge> },
                  { key: 'confidence', header: 'Confidence', render: (f) => <Badge tone={statusTone(f.confidence >= 0.8 ? 'high' : f.confidence >= 0.5 ? 'medium' : 'low')}>{Math.round((f.confidence || 0) * 100)}%</Badge> },
                ]}
                rows={learningFeedback.map((f, i) => ({ ...f, id: `feedback-${i}` }))}
                emptyTitle="No consumption feedback"
                emptyHint="No consumption feedback records found for the selected projects."
              />
            </SectionCard>
          </div>

          {totalEstimatedSavings > 0 && (
            <SectionCard title="Estimated Savings Summary" subtitle="Aggregate reuse value across identified opportunities">
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div className="card p-4">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Total Estimated Savings</p>
                  <p className="mt-1 text-xl font-extrabold text-navy">{formatCurrency(totalEstimatedSavings)}</p>
                  <p className="mt-0.5 text-[10px] text-slate-400">From {reuseOpportunities.length} reuse opportunity(ies)</p>
                </div>
                <div className="card p-4">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Average Confidence</p>
                  <p className="mt-1 text-xl font-extrabold text-navy">
                    {reuseOpportunities.length > 0 ? `${Math.round((reuseOpportunities.reduce((s, o) => s + (o.confidence || 0), 0) / reuseOpportunities.length) * 100)}%` : '—'}
                  </p>
                  <p className="mt-0.5 text-[10px] text-slate-400">Across reuse matches</p>
                </div>
                <div className="card p-4">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Source Projects</p>
                  <p className="mt-1 text-xl font-extrabold text-navy">{sourceProjects.length}</p>
                  <p className="mt-0.5 text-[10px] text-slate-400">{sourceProjects.map(([, name]) => name).join(', ') || '—'}</p>
                </div>
                <div className="card p-4">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Destination Projects</p>
                  <p className="mt-1 text-xl font-extrabold text-navy">{destProjects.length}</p>
                  <p className="mt-0.5 text-[10px] text-slate-400">{destProjects.map(([, name]) => name).join(', ') || '—'}</p>
                </div>
              </div>
            </SectionCard>
          )}

          <div className="mt-5 rounded-xl border border-amber-100 bg-amber-50/50 p-5 sm:p-6">
            <div className="flex items-start gap-3">
              <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-amber-100 text-amber-700"><Info size={18} /></span>
              <div>
                <p className="text-sm font-bold text-navy">Reuse requires verification and authorization.</p>
                <p className="mt-0.5 text-[10px] leading-relaxed text-amber-700">
                  Only surplus stock that is physically verified, authorized, and in READY_FOR_REUSE condition is eligible for cross-project reuse. Estimated savings are derived from stored surplus quantities and unit rates; confirm quantities and condition at the source site before authorising any transfer.
                </p>
              </div>
            </div>
          </div>

          <Modal
            open={Boolean(detailModal)}
            onClose={() => setDetailModal(null)}
            title="Reuse Opportunity Details"
            subtitle="Evidence and confidence for the selected surplus match."
            footer={
              <>
                <button onClick={() => setDetailModal(null)} className="btn-secondary text-xs">Close</button>
              </>
            }
          >
            {detailModal && (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Material</p>
                    <p className="mt-0.5 text-sm font-bold text-navy">{detailModal.material_name}</p>
                  </div>
                  <div>
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Unit</p>
                    <p className="mt-0.5 text-sm font-bold text-navy">{detailModal.unit}</p>
                  </div>
                  <div>
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Source Project</p>
                    <p className="mt-0.5 text-sm font-bold text-navy">{detailModal.source_project_name}</p>
                  </div>
                  <div>
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Destination Project</p>
                    <p className="mt-0.5 text-sm font-bold text-navy">{detailModal.dest_project_name}</p>
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Available Qty</p>
                    <p className="mt-0.5 text-sm font-bold text-navy">{formatNumber(detailModal.available_qty)} {detailModal.unit}</p>
                  </div>
                  <div>
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Needed Qty</p>
                    <p className="mt-0.5 text-sm font-bold text-navy">{formatNumber(detailModal.needed_qty)} {detailModal.unit}</p>
                  </div>
                  <div>
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Match Qty</p>
                    <p className="mt-0.5 text-sm font-bold text-navy">{formatNumber(detailModal.match_qty)} {detailModal.unit}</p>
                  </div>
                  <div>
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Estimated Savings</p>
                    <p className="mt-0.5 text-sm font-bold text-success">{formatCurrency(detailModal.estimated_savings)}</p>
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 p-4">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Confidence</p>
                  <p className="mt-0.5 text-sm font-bold text-navy">{Math.round((detailModal.confidence || 0) * 100)}%</p>
                  <p className="mt-1 text-[10px] text-slate-500">Derived from evidence availability for the surplus lot.</p>
                </div>
                {detailModal.evidence_ids && detailModal.evidence_ids.length > 0 && (
                  <div className="rounded-xl border border-slate-200 p-4">
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Evidence IDs</p>
                    <ul className="mt-1 space-y-1 text-[11px] text-slate-600">
                      {detailModal.evidence_ids.map((eid) => (
                        <li key={eid}>• {eid}</li>
                      ))}
                    </ul>
                  </div>
                )}
                <InfoBanner tone="info">
                  This match is a candidate for human review. Confirm physical stock, condition, and transport logistics before authorising transfer.
                </InfoBanner>
              </div>
            )}
          </Modal>
        </>
      )}
    </div>
  );
}
