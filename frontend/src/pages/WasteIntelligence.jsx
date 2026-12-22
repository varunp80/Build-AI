import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  ClipboardList,
  Download,
  HelpCircle,
  Loader2,
  PackageX,
  RefreshCw,
  ScanLine,
  Sparkles,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import Badge, { riskTone, statusTone } from '../components/Badge';
import DataTable from '../components/DataTable';
import Modal from '../components/Modal';
import { SectionCard, DemoTag, InfoBanner, ProgressBar, LoadingState, EmptyState } from '../components/Ui';
import { VarianceChart } from '../components/Charts';
import { formatCurrency, formatNumber } from '../utils/format';

const explanationCatalog = ['Estimation error', 'Storage damage', 'Excess usage', 'Incorrect inventory records'];

export default function WasteIntelligence() {
  const {
    inventory,
    projects: portfolioProjects,
    wasteRecords,
    wasteIntelligence,
    recommendations,
    getWasteIntelligence,
    addRecommendation,
    demoMode,
    workspaceReady,
    addToast,
  } = useApp();
  const [projectFilter, setProjectFilter] = useState('All projects');
  const [selectedMaterial, setSelectedMaterial] = useState('Cement');
  const [analysing, setAnalysing] = useState(false);
  const [lastRun, setLastRun] = useState('Live backend');
  const [reviewModal, setReviewModal] = useState(null);
  const [createdReviews, setCreatedReviews] = useState([]);

  const normalizedRecords = useMemo(
    () =>
      (wasteRecords || []).map((r) => {
        const proj = portfolioProjects.find((p) => p.id === r.project);
        const diff = Math.round((Number(r.actual || 0) - Number(r.planned || 0)) * 10) / 10;
        const absVar = Math.abs(Number(r.variance || 0));
        return {
          ...r,
          project: proj?.name || r.project || 'Portfolio',
          difference: diff,
          damaged: r.damaged !== undefined && r.damaged !== null ? Number(r.damaged) : null,
          hypotheses: [
            { label: 'Estimation error', likelihood: absVar >= 8 ? 'High' : 'Medium', note: `Planned vs actual variance of ${r.variance}% observed in ${demoMode ? 'simulated demo' : 'backend'} records.` },
            { label: 'Incorrect inventory records', likelihood: r.leftover > 0 ? 'Medium' : 'Low', note: `${formatNumber(r.leftover || 0)} ${r.unit} recorded as site leftover.` },
          ],
        };
      }),
    [wasteRecords, portfolioProjects],
  );

  const projects = ['All projects', ...Array.from(new Set(normalizedRecords.map((record) => record.project)))];
  const filteredRecords = useMemo(
    () => (projectFilter === 'All projects' ? normalizedRecords : normalizedRecords.filter((record) => record.project === projectFilter)),
    [normalizedRecords, projectFilter],
  );

  const analysis = useMemo(
    () => ({
      records: filteredRecords,
      totalCost: Math.round(filteredRecords.reduce((s, r) => s + (Number(r.costImpact) || 0), 0)),
    }),
    [filteredRecords],
  );
  const hasRecords = filteredRecords.length > 0;
  const record = filteredRecords.find((item) => item.material === selectedMaterial)
    || filteredRecords[0]
    || { material: selectedMaterial, project: 'Portfolio', unit: 'units', planned: 0, actual: 0, difference: 0, damaged: null, unexplained: 0, costImpact: 0, variance: 0, hypotheses: [] };
  const inventoryItem = inventory.find((item) => item.name === record.material);
  const variance = record.actual - record.planned;
  const variancePct = record.planned ? Math.round((variance / record.planned) * 1000) / 10 : 0;

  const runAnalysis = async () => {
    const projectIds = projectFilter === 'All projects'
      ? portfolioProjects.map((p) => p.id)
      : [portfolioProjects.find((p) => p.name === projectFilter)?.id].filter(Boolean);
    setAnalysing(true);
    try {
      await getWasteIntelligence(projectIds);
      setLastRun(new Date().toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }));
      addToast(
        'success',
        demoMode ? 'Simulated waste intelligence complete' : 'Waste intelligence analysis complete',
        demoMode
          ? 'Variance and hypotheses computed from the offline synthetic Demo Mode dataset.'
          : 'Variance and root causes computed from live backend data via Waste Intelligence Agent.',
      );
    } catch (err) {
      addToast('error', 'Waste intelligence failed', err.message);
    } finally {
      setAnalysing(false);
    }
  };

  const exportReport = () => {
    const rows = [
      ['Nexus Cycle AI — Waste Intelligence Report'],
      ['Data origin', demoMode ? 'SYNTHETIC DEMO MODE DATASET' : 'LIVE WORKSPACE RECORDS'],
      ['Project filter', projectFilter],
      ['Generated', new Date().toLocaleString('en-IN')],
      [],
      ['Material', 'Project', 'Planned', 'Actual', 'Difference', 'Variance %', 'Damaged', 'Unexplained', 'Cost impact', 'Severity'],
      ...analysis.records.map((item) => [
        item.material, item.project, item.planned, item.actual, item.difference,
        `${item.variance}%`, item.damaged === null ? 'Not reported' : item.damaged, item.unexplained, item.costImpact, item.severity,
      ]),
      [],
      ['Note', 'Possible causes are hypotheses only and require site reconciliation.'],
    ];
    const csv = rows.map((row) => row.map((cell) => `"${cell ?? ''}"`).join(',')).join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${demoMode ? 'demo-' : 'live-'}buildcycle-waste-report.csv`;
    link.click();
    URL.revokeObjectURL(url);
    addToast(
      'success',
      demoMode ? 'Simulated report exported' : 'Report exported',
      demoMode ? 'CSV waste report downloaded from the offline Demo Mode dataset.' : 'CSV waste report downloaded from live backend records.',
    );
  };

  const requestReview = async (hypothesis) => {
    const reviewId = `${record.project}-${record.material}-${hypothesis.label}`;
    const alreadyRequested = createdReviews.includes(reviewId)
      || recommendations.some((rec) => rec.title?.includes(record.material) && rec.title?.includes(hypothesis.label.toLowerCase()));
    if (alreadyRequested) {
      addToast('info', 'Review already requested', 'This investigation is already in the Decision Center.');
      return;
    }
    await addRecommendation({
      title: `Investigate possible ${hypothesis.label.toLowerCase()} for ${record.material}`,
      agent: 'Waste Intelligence Agent',
      type: 'Waste',
      explanation: `A ${variancePct}% variance was recorded for ${record.material} at ${record.project}. "${hypothesis.label}" is flagged for physical inventory reconciliation.`,
      supportingData: [
        `Planned: ${formatNumber(record.planned)} ${record.unit}`,
        `Actual: ${formatNumber(record.actual)} ${record.unit}`,
        `Difference: ${variance > 0 ? '+' : ''}${formatNumber(variance)} ${record.unit}`,
        `Hypothesis: ${hypothesis.label}`,
      ],
      confidence: 78,
      risk: Math.abs(variancePct) >= 10 ? 'High' : 'Medium',
      assumptions: ['Site issue records reflect physical dispatches', 'Physical site count required before closing variance'],
      impact: `${formatCurrency(record.costImpact)} cost exposure`,
      // Investigation drafts have no verified gate evidence and must not assert PASS gates.
      gates: { G1_AVAILABILITY: 'UNRESOLVED' },
    });
    setCreatedReviews((prev) => [...prev, reviewId]);
    setReviewModal(null);
  };

  const columns = [
    { key: 'material', header: 'Material', render: (item) => <span className="text-xs font-bold text-navy">{item.material}</span> },
    { key: 'project', header: 'Project', render: (item) => <span className="text-[11px] text-slate-500">{item.project}</span> },
    { key: 'planned', header: 'Planned', render: (item) => <span className="text-xs text-slate-600">{formatNumber(item.planned)} {item.unit}</span> },
    { key: 'actual', header: 'Actual', render: (item) => <span className="text-xs text-slate-600">{formatNumber(item.actual)} {item.unit}</span> },
    {
      key: 'difference',
      header: 'Difference',
      render: (item) => (
        <span className={`text-xs font-bold ${item.difference > 0 ? 'text-danger' : item.difference < 0 ? 'text-success' : 'text-slate-500'}`}>
          {item.difference > 0 ? '+' : ''}{formatNumber(item.difference)}
        </span>
      ),
    },
    {
      key: 'variance',
      header: 'Variance',
      render: (item) => <Badge tone={Math.abs(item.variance) >= 10 ? 'danger' : Math.abs(item.variance) >= 5 ? 'warning' : 'success'}>{item.variance > 0 ? '+' : ''}{item.variance}%</Badge>,
    },
    { key: 'damaged', header: 'Damaged', render: (item) => <span className="text-xs text-slate-500">{item.damaged === null ? 'Not reported' : formatNumber(item.damaged)}</span> },
    { key: 'unexplained', header: 'Unexplained', render: (item) => <span className="text-xs font-semibold text-warning">{formatNumber(item.unexplained)}</span> },
    { key: 'cost', header: 'Cost impact', align: 'right', render: (item) => <span className="text-xs font-semibold text-slate-600">{formatCurrency(item.costImpact)}</span> },
    {
      key: 'severity',
      header: 'Severity',
      render: (item) => <Badge tone={riskTone(item.severity)}>{item.severity}</Badge>,
    },
  ];

  return (
    <div className="fade-up">
      <PageHeader
        title="Waste Intelligence"
        subtitle={demoMode ? 'Investigate simulated consumption variances in the offline Demo Mode dataset without treating hypotheses as facts.' : 'Investigate backend consumption variances between planned and actual quantities without treating hypotheses as facts.'}
        badge={<DemoTag tone={demoMode ? 'violet' : workspaceReady ? 'emerald' : 'danger'}>{demoMode ? 'Demo · Simulated Waste Engine' : workspaceReady ? 'Waste Engine' : 'Offline'}</DemoTag>}
        actions={
          <>
            <button onClick={exportReport} className="btn-secondary"><Download size={15} /> Export Report</button>
            <button onClick={runAnalysis} disabled={analysing || !workspaceReady} className="btn-primary">
              {analysing ? <Loader2 size={15} className="animate-spin" /> : <RefreshCw size={15} />}
              {analysing ? 'Analysing…' : 'Run Waste Analysis'}
            </button>
          </>
        }
      />

      <div className="card mb-5 p-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label className="label" htmlFor="waste-project">Project scope</label>
              <select id="waste-project" value={projectFilter} onChange={(e) => {
                const nextProject = e.target.value;
                setProjectFilter(nextProject);
                const nextRecords = nextProject === 'All projects'
                  ? normalizedRecords
                  : normalizedRecords.filter((item) => item.project === nextProject);
                setSelectedMaterial(nextRecords[0]?.material || 'Cement');
              }} className="input w-auto py-2 text-xs">
                {projects.map((project) => <option key={project}>{project}</option>)}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="waste-material">Material focus</label>
              <select id="waste-material" value={record.material} onChange={(e) => setSelectedMaterial(e.target.value)} className="input w-auto py-2 text-xs">
                {filteredRecords.map((item, index) => <option key={`${item.project}-${item.material}-${index}`} value={item.material}>{item.material}</option>)}
              </select>
            </div>
          </div>
          <div className="flex items-center gap-1.5 text-[10px] text-slate-400">
            <ScanLine size={13} /> Last analysis: <span className="font-semibold text-slate-500">{demoMode ? 'Offline Demo Mode dataset' : lastRun}</span>
          </div>
        </div>
      </div>

      {demoMode && (
        <div className="mb-5">
          <InfoBanner tone="warning" title="Demo Mode · Simulated Waste Records">
            Variances, cost impacts and hypotheses are derived solely from synthetic offline records. No backend analysis is run.
          </InfoBanner>
        </div>
      )}

      {analysing ? (
        <div className="card mb-5"><LoadingState label={demoMode ? 'Reconciling simulated consumption records…' : 'Reconciling backend consumption records…'} description="Comparing planned, actual, leftover and unexplained quantities." /></div>
      ) : !hasRecords ? (
        <div className="card mb-5">
          <EmptyState
            icon={PackageX}
            title="No waste records available"
            description="No planned-vs-actual consumption records were returned for this project scope. Record material usage or run Waste Intelligence against a populated project."
            action={
              <button onClick={runAnalysis} disabled={!backendConnected || analysing} className="btn-secondary text-xs">
                <RefreshCw size={13} /> Run Waste Analysis
              </button>
            }
          />
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            {[
              { label: 'Planned Consumption', value: `${formatNumber(record.planned)} ${record.unit}`, sub: record.material, icon: ClipboardList, tone: 'bg-blue-50 text-primary' },
              { label: 'Actual Consumption', value: `${formatNumber(record.actual)} ${record.unit}`, sub: record.project, icon: TrendingUp, tone: variance > 0 ? 'bg-red-50 text-danger' : 'bg-emerald-50 text-success' },
              { label: 'Remaining Inventory', value: `${formatNumber(inventoryItem?.available ?? 0)} ${record.unit}`, sub: 'Current available stock', icon: PackageX, tone: 'bg-slate-100 text-slate-600' },
              { label: 'Material Damage', value: record.damaged === null ? 'Not reported' : `${formatNumber(record.damaged)} ${record.unit}`, sub: record.damaged === null ? 'Not provided by /waste/analyse' : 'Recorded damage/loss', icon: AlertTriangle, tone: 'bg-amber-50 text-warning' },
              { label: 'Unexplained Difference', value: `${formatNumber(record.unexplained)} ${record.unit}`, sub: 'Needs verification', icon: HelpCircle, tone: 'bg-violet-50 text-violet-600' },
            ].map((stat) => {
              const Icon = stat.icon;
              return (
                <div key={stat.label} className="card p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">{stat.label}</p>
                      <p className="mt-1 text-base font-extrabold text-navy">{stat.value}</p>
                      <p className="text-[10px] text-slate-400">{stat.sub}</p>
                    </div>
                    <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-lg ${stat.tone}`}><Icon size={13} /></span>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="mt-3 rounded-xl border border-slate-200 bg-white p-3.5 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-center gap-2 text-xs">
              <span className={`grid h-7 w-7 place-items-center rounded-lg ${variance > 0 ? 'bg-red-50 text-danger' : 'bg-emerald-50 text-success'}`}>
                {variance > 0 ? <TrendingUp size={14} /> : <TrendingDown size={14} />}
              </span>
              <span className="text-slate-600">
                {record.material} consumption at {record.project} is <strong className={variance > 0 ? 'text-danger' : 'text-success'}>{variance > 0 ? 'above' : 'below'} plan by {formatNumber(Math.abs(variance))} {record.unit} ({variancePct > 0 ? '+' : ''}{variancePct}%)</strong>.
              </span>
            </div>
            <Badge tone={Math.abs(variancePct) >= 10 ? 'danger' : Math.abs(variancePct) >= 5 ? 'warning' : 'success'}>
              {Math.abs(variancePct) >= 10 ? 'High variance' : Math.abs(variancePct) >= 5 ? 'Medium variance' : 'Within tolerance'}
            </Badge>
          </div>
        </>
      )}

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-12">
        <SectionCard
          className="xl:col-span-5"
          title="Consumption Variance Analysis"
          subtitle={`${record.material} · planned vs actual · ${record.project}`}
          action={<Badge tone={variancePct > 0 ? 'danger' : 'success'}>{variancePct > 0 ? '+' : ''}{variancePct}%</Badge>}
        >
          <div className="space-y-4">
            <div>
              <div className="mb-1.5 flex items-center justify-between text-[11px]"><span className="font-medium text-slate-500">Planned</span><span className="font-bold text-navy">{formatNumber(record.planned)} {record.unit}</span></div>
              <ProgressBar value={100} tone="blue" />
            </div>
            <div>
              <div className="mb-1.5 flex items-center justify-between text-[11px]"><span className="font-medium text-slate-500">Actual</span><span className={`font-bold ${variance > 0 ? 'text-danger' : 'text-success'}`}>{formatNumber(record.actual)} {record.unit}</span></div>
              <ProgressBar value={record.planned ? Math.min(140, (record.actual / record.planned) * 100) : 0} tone={variance > 0 ? 'red' : 'green'} />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div className="rounded-lg bg-slate-50 p-3">
                <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">Difference</p>
                <p className={`mt-0.5 text-sm font-extrabold ${variance > 0 ? 'text-danger' : 'text-success'}`}>{variance > 0 ? '+' : ''}{formatNumber(variance)} {record.unit}</p>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">Cost impact</p>
                <p className="mt-0.5 text-sm font-extrabold text-navy">{formatCurrency(record.costImpact)}</p>
              </div>
            </div>
            <div className="rounded-lg bg-amber-50/60 p-3 text-[11px] leading-relaxed text-amber-800">
              <strong>{record.material} variance:</strong>{' '}
              {record.damaged === null
                ? `damage quantity is not reported by the backend; ${formatNumber(record.unexplained)} ${record.unit} is flagged as unexplained and requires site reconciliation.`
                : `the difference includes ${formatNumber(record.damaged)} ${record.unit} recorded damage and ${formatNumber(record.unexplained)} ${record.unit} unexplained requiring site reconciliation.`}
            </div>
          </div>
        </SectionCard>

        <SectionCard
          className="xl:col-span-7"
          title="Possible Explanations"
          subtitle={`${record.material} variance · hypotheses only, not confirmed facts`}
          action={<Badge tone="warning">Unverified</Badge>}
        >
          {record.hypotheses?.length ? (
            <div className="grid gap-2.5 sm:grid-cols-2">
              {explanationCatalog.map((label) => {
                const hypothesis = record.hypotheses.find((h) => h.label === label);
                const isCreated = createdReviews.includes(`${record.project}-${record.material}-${label}`);
                return (
                  <button
                    key={label}
                    onClick={() => hypothesis && setReviewModal({ label, note: hypothesis.note, likelihood: hypothesis.likelihood })}
                    disabled={!hypothesis}
                    className={`rounded-xl border p-3 text-left transition-colors ${hypothesis ? 'border-slate-200 hover:border-primary/30 hover:bg-blue-50/30' : 'border-slate-100 bg-slate-50/50 opacity-60 cursor-not-allowed'}`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-[11px] font-bold text-navy">{label}</p>
                      {hypothesis ? <Badge tone={hypothesis.likelihood === 'High' ? 'warning' : hypothesis.likelihood === 'Medium' ? 'info' : 'neutral'}>{hypothesis.likelihood}</Badge> : <Badge tone="neutral">Not assessed</Badge>}
                    </div>
                    <p className="mt-1 text-[10px] leading-relaxed text-slate-500">
                      {hypothesis ? hypothesis.note : 'No evidence recorded for this material in the demo dataset.'}
                    </p>
                    {hypothesis && (
                      <span className={`mt-2 inline-flex items-center gap-1 text-[10px] font-semibold ${isCreated ? 'text-success' : 'text-primary'}`}>
                        {isCreated ? 'Review requested' : 'Open for review'} <ArrowRight size={10} />
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          ) : (
            <p className="text-xs text-slate-400">No explanation records available for this material.</p>
          )}
          <div className="mt-3">
            <InfoBanner tone="warning" title="Causes are hypotheses until verified">
              These are possible explanations derived from backend variance records. They must not be reported as confirmed facts until a site investigation is completed.
            </InfoBanner>
          </div>
        </SectionCard>
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-2">
        <SectionCard title="Material-wise Analysis" subtitle="Planned, actual, damage and unexplained quantities" bodyClassName="p-0">
          <DataTable columns={columns} rows={analysis.records.map((item) => ({ ...item, id: `${item.project}-${item.material}` }))} />
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 p-4 text-[11px]">
            <span className="text-slate-500">Total cost exposure <strong className="text-navy">{formatCurrency(analysis.totalCost)}</strong></span>
            <span className="text-slate-500">Materials with variance <strong className="text-navy">{analysis.records.filter((r) => r.difference !== 0).length}</strong></span>
          </div>
        </SectionCard>

        <SectionCard title="Waste Trend" subtitle="Waste as a share of monthly material consumption">
          {wasteIntelligence?.payload?.waste_records && wasteIntelligence.payload.waste_records.length > 0 ? (
            <VarianceChart data={wasteIntelligence.payload.waste_records.map((r) => ({
              name: r.material_name,
              variance: r.variance_pct,
            }))} height={250} />
          ) : (
            <div className="h-[250px] flex items-center justify-center text-xs text-slate-400">
              No waste trend data available. Run waste analysis to see material variance trends.
            </div>
          )}
          <div className="mt-2 flex flex-wrap gap-2">
            <Badge tone={analysis.totalCost > 0 ? 'warning' : 'success'}>
              Total cost exposure {formatCurrency(analysis.totalCost)}
            </Badge>
            <Badge tone="info">From backend waste records</Badge>
          </div>
        </SectionCard>

        <SectionCard title="Project Comparison" subtitle="Consumption variance by material and project">
          <VarianceChart data={analysis.records} height={250} />
          <p className="mt-2 text-[10px] text-slate-400">Positive values indicate actual consumption above plan. Negative values indicate consumption below plan.</p>
        </SectionCard>

        <SectionCard
          title="Waste Reduction Recommendations"
          subtitle="Root-cause recommendations derived from classified waste records"
          action={<Badge tone={wasteIntelligence?.payload?.recommendations && wasteIntelligence.payload.recommendations.length > 0 ? 'violet' : 'neutral'}>{wasteIntelligence?.payload?.recommendations && wasteIntelligence.payload.recommendations.length > 0 ? 'Backend' : 'None'}</Badge>}
        >
          <div className="space-y-2.5">
            {(wasteIntelligence?.payload?.recommendations || []).map((rec) => (
              <div key={`${rec.root_cause}-${rec.affected_records}`} className="flex gap-2.5 rounded-xl border border-slate-100 p-3">
                <span className={`mt-1 h-2 w-2 shrink-0 rounded-full ${rec.root_cause === 'OVER_ORDERING' ? 'bg-danger' : rec.root_cause === 'DAMAGE' ? 'bg-warning' : rec.root_cause === 'DELIVERY_ERROR' ? 'bg-info' : rec.root_cause === 'THEFT' ? 'bg-danger' : rec.root_cause === 'MEASUREMENT_ERROR' ? 'bg-amber-500' : 'bg-primary'}`} />
                <div>
                  <p className="text-[11px] font-bold text-navy">{rec.recommendation}</p>
                  <p className="mt-0.5 text-[10px] leading-relaxed text-slate-500">
                    Root cause: {rec.root_cause} · Affected records: {rec.affected_records} · Potential savings: {formatCurrency(rec.potential_savings)}
                  </p>
                </div>
              </div>
            ))}
            {(wasteIntelligence?.payload?.recommendations || []).length === 0 && (
              <p className="text-xs text-slate-400 text-center py-4">No waste reduction recommendations available. Run waste analysis to generate recommendations from classified root causes.</p>
            )}
          </div>
          <button onClick={() => navigate('/decisions')} className="btn-secondary mt-3 w-full py-2 text-xs">
            Open Decision Center <ArrowRight size={13} />
          </button>
        </SectionCard>
      </div>

      <Modal
        open={Boolean(reviewModal)}
        onClose={() => setReviewModal(null)}
        title="Request Investigation Review"
        subtitle="Create a human-review task for a possible waste explanation."
        footer={
          <>
            <button onClick={() => setReviewModal(null)} className="btn-secondary text-xs">Cancel</button>
            <button onClick={() => requestReview(reviewModal)} className="btn-primary text-xs"><ClipboardList size={14} /> Create Review Task</button>
          </>
        }
      >
        {reviewModal && (
          <div className="space-y-4">
            <div className="rounded-xl border border-slate-200 p-4">
              <p className="text-xs font-bold text-navy">{reviewModal.label}</p>
              <p className="mt-1 text-[11px] leading-relaxed text-slate-500">{reviewModal.note}</p>
              <div className="mt-2 flex gap-1.5">
                <Badge tone="warning">Possible explanation</Badge>
                <Badge tone="neutral">{reviewModal.likelihood} likelihood</Badge>
              </div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3">
              <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Evidence to verify</p>
              <ul className="mt-1.5 space-y-1 text-[11px] text-slate-600">
                <li>• Store issue slips for {record.material.toLowerCase()}</li>
                <li>• Physical stock count and damage register</li>
                <li>• Site measurement records for the affected activity</li>
              </ul>
            </div>
            <InfoBanner tone="warning">
              This creates a review task only. It does not confirm that the hypothesis is the cause of the variance.
            </InfoBanner>
          </div>
        )}
      </Modal>
    </div>
  );
}
