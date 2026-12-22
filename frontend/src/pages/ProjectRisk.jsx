import { useCallback, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Clock,
  History,
  Info,
  Loader2,
  RefreshCw,
  ShieldAlert,
  Target,
  TrendingUp,
  Wallet,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import Badge, { riskTone, statusTone } from '../components/Badge';
import DataTable from '../components/DataTable';
import Modal from '../components/Modal';
import { SectionCard, DemoTag, InfoBanner, LoadingState, EmptyState } from '../components/Ui';
import { DonutChart } from '../components/Charts';
import { formatCurrency, formatNumber } from '../utils/format';

const CATEGORY_LABELS = {
  SCHEDULE: 'Schedule',
  COST: 'Cost',
  SAFETY: 'Safety',
  COMPLIANCE: 'Compliance',
  TECHNICAL: 'Technical',
};

export default function ProjectRisk() {
  const {
    projects: portfolioProjects,
    projectRisk,
    getProjectRisk,
    demoMode,
    workspaceReady,
    addToast,
  } = useApp();

  const [runLoading, setRunLoading] = useState(false);
  const [error, setError] = useState(null);

  const projectIds = useMemo(() => portfolioProjects.map((p) => p.id), [portfolioProjects]);

  const runRiskAssessment = useCallback(async () => {
    setError(null);
    setRunLoading(true);
    try {
      await getProjectRisk(projectIds);
    } catch (err) {
      setError(err.message || 'Project risk assessment failed');
      addToast('error', 'Project risk assessment failed', err.message);
    } finally {
      setRunLoading(false);
    }
  }, [getProjectRisk, projectIds, addToast]);

  const payload = useMemo(() => projectRisk?.payload || {}, [projectRisk]);
  const riskRegister = payload.risk_register || [];
  const riskByCategory = payload.risk_by_category || {};
  const overallRiskScore = payload.overall_risk_score || 0;
  const topRisks = payload.top_risks || [];
  const status = projectRisk?.status || null;
  const missingInfo = projectRisk?.missing_information || [];

  const categoryChartData = useMemo(() => {
    return Object.entries(riskByCategory)
      .filter(([, value]) => value > 0)
      .map(([key, value]) => ({
        name: CATEGORY_LABELS[key] || key,
        value: Math.round(value * 100),
        color: key === 'SAFETY' ? '#DC2626' : key === 'COST' ? '#F59E0B' : key === 'COMPLIANCE' ? '#8B5CF6' : key === 'SCHEDULE' ? '#2563EB' : '#16A34A',
      }));
  }, [riskByCategory]);

  const empty = !runLoading && status !== null && riskRegister.length === 0;

  return (
    <div className="fade-up">
      <PageHeader
        title="Project Risk"
        subtitle="Risk register with probability x impact scoring across schedule, cost, safety, compliance and technical categories."
        badge={<DemoTag tone={demoMode ? 'violet' : workspaceReady ? 'emerald' : 'danger'}>{demoMode ? 'Demo · Simulated Risk Agent' : workspaceReady ? 'FastAPI · Project Risk Agent' : 'Offline'}</DemoTag>}
        actions={
          <>
            <button onClick={runRiskAssessment} disabled={runLoading || !workspaceReady} className="btn-primary">
              {runLoading ? <Loader2 size={15} className="animate-spin" /> : <RefreshCw size={15} />}
              {runLoading ? 'Assessing…' : 'Run Risk Assessment'}
            </button>
          </>
        }
      />

      {demoMode && (
        <div className="mb-5">
          <InfoBanner tone="warning" title="Demo Mode · Simulated Risk Register">
            This assessment is computed from the offline synthetic Demo Mode dataset. No backend agent ran and no production records are modified.
          </InfoBanner>
        </div>
      )}

      {error && (
        <div className="mb-5 rounded-xl border border-red-200 bg-red-50 p-4 text-xs text-red-800">
          <p className="font-bold">Unable to load project risk assessment</p>
          <p className="mt-0.5">{error}</p>
          <button
            onClick={runRiskAssessment}
            className="mt-2 text-[10px] font-semibold text-primary underline underline-offset-4 hover:text-primary/80"
          >
            Retry
          </button>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          {
            label: 'Overall Risk Score',
            value: overallRiskScore.toFixed(2),
            sub: 'Highest category score (0–1)',
            icon: Target,
            tone: overallRiskScore >= 0.66 ? 'bg-red-50 text-danger' : overallRiskScore >= 0.33 ? 'bg-amber-50 text-warning' : 'bg-emerald-50 text-success',
          },
          {
            label: 'Identified Risks',
            value: riskRegister.length,
            sub: 'Risk register entries',
            icon: ShieldAlert,
            tone: 'bg-blue-50 text-primary',
          },
          {
            label: 'Top Risk Categories',
            value: Object.keys(riskByCategory).filter((k) => riskByCategory[k] > 0).length,
            sub: 'Categories with exposure',
            icon: TrendingUp,
            tone: 'bg-violet-50 text-violet-600',
          },
          {
            label: 'Projects in Scope',
            value: projectIds.length,
            sub: 'Active projects assessed',
            icon: Wallet,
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
        <div className="mt-5 card"><LoadingState label="Assessing project risks…" description="Scoring gate statuses, recovery items and pending recommendations across projects." /></div>
      ) : empty && missingInfo.length === 0 ? (
        <div className="mt-5">
          <EmptyState
            title="No risks identified"
            description="The Project Risk Agent found no risk register entries for the selected projects. Gate statuses, recovery items and recommendations were within tolerance."
            icon={Info}
            action={
              <button onClick={runRiskAssessment} className="btn-secondary text-xs py-2 px-4">
                Re-run Assessment
              </button>
            }
          />
        </div>
      ) : (
        <>
          <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-2">
            <SectionCard
              title="Risk by Category"
              subtitle="Probability x impact score per risk category"
            >
              <div className="h-[260px]">
                <DonutChart
                  data={categoryChartData}
                  height={260}
                  centerLabel="Overall Score"
                  centerValue={overallRiskScore.toFixed(2)}
                />
              </div>
              <div className="mt-3 space-y-2">
                {categoryChartData.map((entry) => (
                  <div key={entry.name} className="flex items-center justify-between gap-3 text-xs">
                    <span className="flex items-center gap-2 text-slate-600">
                      <span className="h-2 w-2 rounded-sm" style={{ background: entry.color }} />
                      {entry.name}
                    </span>
                    <span className="font-semibold text-slate-700">{entry.value / 100}</span>
                  </div>
                ))}
                {categoryChartData.length === 0 && (
                  <p className="text-xs text-slate-400">No category exposure recorded.</p>
                )}
              </div>
            </SectionCard>

            <SectionCard
              title="Top Risks"
              subtitle="Highest-priority risk items requiring attention"
              bodyClassName="p-0"
            >
              <div className="space-y-2.5">
                {topRisks.length > 0 ? (
                  topRisks.map((risk, i) => (
                    <div key={i} className="flex items-start gap-2 rounded-xl border border-slate-100 p-3">
                      <span className={`mt-1 h-2 w-2 shrink-0 rounded-full ${i === 0 ? 'bg-danger' : i === 1 ? 'bg-warning' : 'bg-info'}`} />
                      <div>
                        <p className="text-[11px] font-bold text-navy leading-snug">{risk}</p>
                      </div>
                    </div>
                  ))
                ) : (
                  <p className="text-xs text-slate-400 text-center py-4">No top risks recorded.</p>
                )}
              </div>
            </SectionCard>
          </div>

          <SectionCard
            title="Risk Register"
            subtitle="Individual risk entries with probability, impact, score, evidence and mitigation"
            bodyClassName="p-0"
          >
            <DataTable
              columns={[
                { key: 'risk_id', header: 'Risk ID', render: (r) => <span className="text-xs font-bold text-navy">{r.risk_id}</span> },
                { key: 'project', header: 'Project', render: (r) => <span className="text-[11px] text-slate-500">{r.project_id || '—'}</span> },
                { key: 'category', header: 'Category', render: (r) => <span className="text-[11px] text-slate-500 capitalize">{CATEGORY_LABELS[r.category] || r.category}</span> },
                { key: 'gate', header: 'Gate', render: (r) => <span className="text-[11px] text-slate-500">{r.gate_id || '—'}</span> },
                { key: 'probability', header: 'Probability', render: (r) => <Badge tone={riskTone(r.probability)}>{r.probability}</Badge> },
                { key: 'impact', header: 'Impact', render: (r) => <Badge tone={riskTone(r.impact)}>{r.impact}</Badge> },
                { key: 'score', header: 'Score', align: 'right', render: (r) => <span className="text-xs font-semibold text-navy">{r.score}</span> },
                { key: 'confidence', header: 'Confidence', render: (r) => <Badge tone={statusTone(r.evidence_ids && r.evidence_ids.length > 0 ? 'high' : 'medium')}>{r.evidence_ids && r.evidence_ids.length > 0 ? 'Evidence-backed' : 'Inferred'}</Badge> },
                { key: 'actions', header: 'Mitigation', render: (r) => (
                  <button
                    onClick={() => { /* mitigation shown in description column */ }}
                    className="text-[10px] font-semibold text-primary hover:underline"
                  >
                    View detail
                  </button>
                )},
              ]}
              rows={riskRegister.map((r, i) => ({ ...r, id: `risk-${i}` }))}
              emptyTitle="No risks in register"
              emptyHint="No risk entries were identified for the selected projects."
            />
            <div className="mt-3 border-t border-slate-100 p-4 text-[11px]">
              <p className="text-slate-500">Scores are probability × impact, derived from stored gate statuses, recovery items and pending recommendations only. No outcomes are predicted beyond stored evidence.</p>
            </div>
          </SectionCard>

          <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-2">
            <SectionCard
              title="Risk Details & Mitigation"
              subtitle="Recommended actions for each identified risk"
              bodyClassName="p-0"
            >
              <div className="space-y-3">
                {riskRegister.map((r) => (
                  <div key={r.risk_id} className="rounded-xl border border-slate-100 p-4">
                    <div className="flex flex-wrap items-start justify-between gap-2 mb-2">
                      <span className={`chip bg-slate-100 text-slate-600 text-[10px] font-semibold`}>{CATEGORY_LABELS[r.category] || r.category}</span>
                      <Badge tone={riskTone(r.score >= 0.66 ? 'high' : r.score >= 0.33 ? 'medium' : 'low')} dot>
                        {r.score >= 0.66 ? 'High' : r.score >= 0.33 ? 'Medium' : 'Low'} risk
                      </Badge>
                    </div>
                    <p className="text-xs font-bold text-navy leading-snug">{r.description}</p>
                    <p className="mt-1 text-[11px] text-slate-500"><strong>Mitigation:</strong> {r.mitigation}</p>
                    {r.gate_id && (
                      <p className="mt-1 text-[10px] text-slate-400">
                        Gate: <span className="font-semibold">{r.gate_id}</span> · Project: <span className="font-semibold">{r.project_id || '—'}</span>
                      </p>
                    )}
                    {r.evidence_ids && r.evidence_ids.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {r.evidence_ids.map((eid) => (
                          <span key={eid} className="text-[10px] bg-blue-50 text-blue-700 px-1.5 py-0.5 rounded border border-blue-100">{eid}</span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
                {riskRegister.length === 0 && (
                  <p className="text-xs text-slate-400 text-center py-4">No risk details available.</p>
                )}
              </div>
            </SectionCard>

            {missingInfo.length > 0 && (
              <SectionCard
                title="Missing Information"
                subtitle="Items the risk agent could not assess due to missing data"
                bodyClassName="p-0"
              >
                <div className="space-y-2">
                  {missingInfo.map((item, i) => (
                    <div key={i} className="rounded-xl border border-amber-100 bg-amber-50 p-3">
                      <p className="text-xs font-bold text-amber-800">{item.item}</p>
                      <p className="mt-0.5 text-[10px] text-amber-700">Needed for: {item.needed_for}</p>
                      <p className="mt-0.5 text-[10px] text-amber-600">Suggested source: {item.suggested_source}</p>
                    </div>
                  ))}
                </div>
                <InfoBanner tone="warning">
                  These items were not assessed because required data is unavailable. Provide the missing information to complete the risk assessment.
                </InfoBanner>
              </SectionCard>
            )}
          </div>

          <div className="mt-5 rounded-xl border border-amber-100 bg-amber-50/50 p-5 sm:p-6">
            <div className="flex items-start gap-3">
              <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-amber-100 text-amber-700"><Info size={18} /></span>
              <div>
                <p className="text-sm font-bold text-navy">Risk scores are evidence-based, not predictive.</p>
                <p className="mt-0.5 text-[10px] leading-relaxed text-amber-700">
                  Probability and impact scores derive from stored gate statuses, recovery item verification/authorization, and pending recommendations only. The agent does not assign blame or predict project outcomes. Human engineering judgment is required before acting on any risk rating.
                </p>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
