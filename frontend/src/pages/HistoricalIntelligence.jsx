import { useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  ArrowRight,
  BookOpenCheck,
  CheckCircle2,
  Database,
  Info,
  Loader2,
  Sparkles,
  Target,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import Badge from '../components/Badge';
import { SectionCard, DemoTag, InfoBanner, LoadingState, EmptyState } from '../components/Ui';
import {
  AccuracyChart,
  ConsumptionRateChart,
  HistoricalComparisonChart,
  LeftoverTrendChart,
} from '../components/Charts';
import { formatCurrency, formatNumber } from '../utils/format';

const CONSTRUCTION_TYPES = ['Residential', 'Commercial', 'Institutional', 'Industrial', 'Mixed-use'];

const analysisStages = (demoMode) => [
  demoMode ? 'Querying synthetic completed projects…' : 'Querying completed projects from the backend…',
  'Normalising material consumption rates…',
  'Comparing project dimensions and specifications…',
  demoMode ? 'Returning offline Demo Mode baseline…' : 'Returning FastAPI historical baseline…',
];

export default function HistoricalIntelligence() {
  const { getHistoricalAnalysis, demoMode, backendConnected, dbStatus, reports, addToast } = useApp();
  const [searchParams] = useSearchParams();
  const analysisRef = useRef(null);
  const stageTimerRef = useRef(null);
  const [targetArea, setTargetArea] = useState(Number(searchParams.get('area')) || 2500);
  const [targetType, setTargetType] = useState(searchParams.get('type') || 'Residential');
  const [restrictSample, setRestrictSample] = useState(false);
  const [loading, setLoading] = useState(false);
  const [stage, setStage] = useState(0);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const lastAutoKey = useRef(null);

  const runAnalysis = async (overrides = {}) => {
    const area = Number(overrides.area ?? targetArea);
    const constructionType = overrides.type ?? targetType;
    const sample = overrides.sample ?? restrictSample;
    if (!area || area <= 0 || !Number.isFinite(area)) {
      addToast('error', 'Enter a valid area', 'Target area must be greater than zero.');
      return;
    }
    setLoading(true);
    setError(null);
    setStage(0);
    setResult(null);
    analysisRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    if (stageTimerRef.current) clearInterval(stageTimerRef.current);
    stageTimerRef.current = setInterval(() => {
      setStage((prev) => Math.min(prev + 1, analysisStages(demoMode).length - 1));
    }, 300);
    try {
      const apiRes = await getHistoricalAnalysis({ area, constructionType, sample });
      const cementRow = apiRes.materials?.find((m) => m.name === 'Cement') || apiRes.materials?.[0];
      const comparable = apiRes.comparableProjects || [];
      setResult({
        ...apiRes,
        summary: {
          cementRate: cementRow?.rate ?? null,
          cementBaseline: cementRow?.baseline ?? null,
        },
        materials: (apiRes.materials || []).map((m) => ({
          ...m,
          example: `${formatNumber(m.baseline)} ${m.unit} @ ${m.rate} ${m.rateUnit}`,
        })),
        assumptions: [
          `Derived from ${comparable.length} comparable completed project(s)${sample ? ` matching ${constructionType}` : ''}.`,
          sample ? 'Sample restricted to projects matching the selected construction type.' : 'Comparison sample includes all completed projects, with type matches prioritised.',
          'Baseline represents unadjusted net consumption before structural BOQ contingency.',
          ...(apiRes.materials || []).some((m) => m.evidenceBacked === false)
            ? ['Some material rates are default references because no matching completed consumption records exist.']
            : [],
        ],
        recommendations: [
          `Check verified leftover stock for ${cementRow?.name || 'Cement'} before issuing a new PO for ${formatNumber(area)} sq. ft.`,
          'Validate area-based rates against structural BOQ drawings before final procurement.',
          'Review comparable completed project variances in Waste Intelligence prior to bulk ordering.',
          'Route final material purchase proposals through Decision Center approval.',
        ],
      });
      addToast(
        'success',
        demoMode ? 'Simulated historical analysis complete' : 'Historical analysis complete',
        demoMode
          ? 'Computed from the offline synthetic Demo Mode dataset.'
          : 'Computed by FastAPI from completed workspace project records.',
      );
    } catch (err) {
      setError(err.message || 'Historical analysis failed.');
      addToast('error', 'Historical analysis failed', err.message);
    } finally {
      if (stageTimerRef.current) {
        clearInterval(stageTimerRef.current);
        stageTimerRef.current = null;
      }
      setLoading(false);
    }
  };

  useEffect(() => () => {
    if (stageTimerRef.current) clearInterval(stageTimerRef.current);
  }, []);

  // Keep the form aligned with deep links and browser back/forward.
  useEffect(() => {
    const area = Number(searchParams.get('area'));
    if (Number.isFinite(area) && area > 0) setTargetArea(area);
    const type = searchParams.get('type');
    if (type) setTargetType(type);
  }, [searchParams]);

  useEffect(() => {
    if (!demoMode) {
      setResult(null);
      setError(null);
      return;
    }
    const area = Number(searchParams.get('area')) || 2500;
    const type = searchParams.get('type') || 'Residential';
    const key = `${area}-${type}`;
    if (lastAutoKey.current === key) return;
    lastAutoKey.current = key;
    window.setTimeout(() => runAnalysis({ area, type, sample: false }), 50);
    // Auto-run only for offline Demo Mode; Live Mode analyses on user request.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [demoMode, searchParams]);

  useEffect(() => {
    if (searchParams.get('analyse') !== '1') return;
    const key = `${searchParams.get('area') || ''}-${searchParams.get('type') || ''}`;
    if (lastAutoKey.current === key) return;
    lastAutoKey.current = key;
    window.setTimeout(() => runAnalysis({
      area: Number(searchParams.get('area')) || undefined,
      type: searchParams.get('type') || undefined,
    }), 350);
    // Auto-run only when the requested query string changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  const derived = useMemo(() => {
    if (!result) return null;
    const comparable = result.comparableProjects || [];
    const materials = result.materials || [];
    const averageAccuracy = comparable.length
      ? Math.round(comparable.reduce((sum, p) => sum + (Number(p.accuracy) || 0), 0) / comparable.length)
      : 0;
    return {
      comparable,
      materials,
      averageAccuracy,
      rateChart: materials.map((m) => ({ material: m.name, rate: m.rate })),
      comparisonChart: materials.map((m) => ({ name: m.name, planned: m.baseline, actual: m.adjusted })),
      accuracyChart: comparable.map((p) => ({ name: p.name.replace('Project ', ''), accuracy: p.accuracy })),
      recoveryTrend: (reports?.recoverySummary || []).map((r) => ({ month: r.month, value: Math.round((Number(r.value) || 0) / 1000) })),
    };
  }, [result, reports]);

  const stages = analysisStages(demoMode);
  const unavailable = !demoMode && (!backendConnected || Boolean(error && !result));

  return (
    <div className="fade-up" data-testid="historical-intelligence">
      <PageHeader
        title="Historical Intelligence"
        subtitle={demoMode
          ? 'Explore consumption baselines derived from the offline synthetic Demo Mode dataset.'
          : 'Compute preliminary material baselines from completed projects recorded in the live backend.'}
        badge={
          <DemoTag tone={demoMode ? 'violet' : backendConnected ? 'emerald' : 'danger'}>
            {demoMode ? 'Demo Mode · Synthetic History' : backendConnected ? 'Live Completed Project Records' : 'Offline'}
          </DemoTag>
        }
        actions={
          <button onClick={() => runAnalysis()} disabled={loading || (!demoMode && !backendConnected)} className="btn-primary">
            {loading ? <Loader2 size={15} className="animate-spin" /> : <Sparkles size={15} />}
            {loading ? 'Analysing…' : 'Analyse Historical Projects'}
          </button>
        }
      />

      <div className="mb-5">
        <InfoBanner tone={demoMode ? 'warning' : 'info'} title={demoMode ? 'Synthetic Demo Mode History' : 'Live Workspace History'}>
          {demoMode
            ? 'The comparison projects and rates below come exclusively from the offline synthetic Demo Mode dataset. No backend requests are made.'
            : `Analysis honours the target area, construction type and sample scope you select, and is calculated from completed project records in ${dbStatus.backend ? `FastAPI + ${dbStatus.backend}` : 'the FastAPI workspace'}. No synthetic reference records are mixed in.`}
        </InfoBanner>
      </div>

      <div ref={analysisRef} className="scroll-mt-24">
        <section className="card overflow-hidden">
          <div className="border-b border-slate-100 bg-gradient-to-r from-white to-blue-50/40 p-5 sm:p-6">
            <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <span className="grid h-9 w-9 place-items-center rounded-xl bg-primary text-white"><Sparkles size={17} /></span>
                  <div>
                    <h2 className="text-sm font-bold text-navy">Analyse Historical Projects</h2>
                    <p className="text-xs text-slate-500">Generate a preliminary material baseline for a target area and construction type.</p>
                  </div>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2 sm:flex sm:items-end" data-testid="historical-inputs">
                <div>
                  <label className="label" htmlFor="target-area">Target area (sq. ft.)</label>
                  <input id="target-area" type="number" min="100" value={targetArea} onChange={(e) => setTargetArea(e.target.value)} className="input w-full py-2 text-xs sm:w-32" />
                </div>
                <div>
                  <label className="label" htmlFor="target-type">Construction type</label>
                  <select id="target-type" value={targetType} onChange={(e) => setTargetType(e.target.value)} className="input w-full py-2 text-xs sm:w-36">
                    {CONSTRUCTION_TYPES.map((type) => <option key={type}>{type}</option>)}
                  </select>
                </div>
                <button onClick={() => runAnalysis()} disabled={loading || (!demoMode && !backendConnected)} className="btn-primary col-span-2 py-2 text-xs sm:col-span-1" data-testid="run-historical-analysis">
                  {loading ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
                  {loading ? 'Analysing…' : 'Run Analysis'}
                </button>
              </div>
            </div>
            <label className="mt-3 inline-flex items-center gap-1.5 text-[10px] text-slate-500">
              <input
                type="checkbox"
                checked={restrictSample}
                onChange={(e) => setRestrictSample(e.target.checked)}
                data-testid="historical-sample-toggle"
                className="rounded border-slate-300 text-primary focus:ring-primary/30"
              />
              Restrict comparison sample to projects matching the selected construction type
            </label>
          </div>

          <div className="p-5 sm:p-6">
            {loading && (
              <div className="rounded-xl border border-dashed border-blue-200 bg-blue-50/30 py-4">
                <LoadingState label={stages[stage]} description={demoMode ? 'Computing baseline from the offline synthetic dataset.' : 'Computing baseline from live completed project records.'} />
                <div className="mx-auto max-w-md px-8">
                  <div className="progress-track"><div className="progress-fill" style={{ width: `${((stage + 1) / stages.length) * 100}%`, background: '#2563EB' }} /></div>
                  <div className="mt-2 flex justify-between text-[10px] text-slate-400">
                    <span>Step {stage + 1} of {stages.length}</span>
                    <span>{dbStatus.sidebarBadge}</span>
                  </div>
                </div>
              </div>
            )}

            {!loading && error && (
              <div className="mb-4 rounded-xl border border-red-200 bg-red-50 p-4 text-xs text-red-900" data-testid="historical-error">
                <p className="font-bold text-red-800">Historical analysis failed</p>
                <p className="mt-1">{error}</p>
                <button onClick={() => runAnalysis()} className="btn-secondary mt-3 py-1.5 text-xs">Retry analysis</button>
              </div>
            )}

            {!loading && !result && !error && (
              <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50/50 py-10 text-center">
                <span className="grid h-11 w-11 place-items-center rounded-full bg-white text-primary ring-1 ring-slate-200"><Sparkles size={20} /></span>
                <p className="mt-3 text-sm font-bold text-navy">No analysis generated yet</p>
                <p className="mt-1 max-w-md text-xs text-slate-500">
                  {demoMode
                    ? 'Choose a target area and construction type to generate a synthetic baseline.'
                    : 'Choose a target area and construction type to compute a baseline from completed backend project records.'}
                </p>
                <button onClick={() => runAnalysis()} disabled={!demoMode && !backendConnected} className="btn-secondary mt-4 py-2 text-xs">
                  Generate preliminary baseline <ArrowRight size={13} />
                </button>
              </div>
            )}

            {!loading && result && derived && (
              <div className="space-y-5 fade-up" data-testid="historical-result">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <Badge tone="success" dot>Analysis complete</Badge>
                      <DemoTag tone={demoMode ? 'violet' : 'emerald'}>
                        {demoMode ? 'Synthetic Demo Result' : 'Live Records Result'}
                      </DemoTag>
                    </div>
                    <h3 className="mt-2 text-base font-extrabold text-navy">Preliminary baseline for {formatNumber(result.area)} sq. ft.</h3>
                    <p className="mt-0.5 text-xs text-slate-500">
                      Based on {derived.comparable.length} comparable {demoMode ? 'synthetic ' : ''}completed project(s) · {result.constructionType || 'All types'} · {result.sample ? 'type-restricted sample' : 'all completed projects'} · generated {new Date(result.generatedAt).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })}
                    </p>
                  </div>
                  <div className="rounded-xl border border-emerald-100 bg-emerald-50/60 px-4 py-3 text-center">
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-emerald-600">Confidence level</p>
                    <p className="text-2xl font-extrabold text-success">{result.confidence}%</p>
                    <p className="text-[9px] text-emerald-600/80">Preliminary estimate</p>
                  </div>
                </div>

                {derived.comparable.length === 0 && (
                  <InfoBanner tone="warning" title="No comparable completed projects">
                    No completed project matched the selected construction type and sample scope. Rates below fall back to default references and are not evidence-backed.
                  </InfoBanner>
                )}

                <div className="grid gap-3 lg:grid-cols-3">
                  <div className="rounded-xl border border-blue-100 bg-blue-50/60 p-4">
                    <p className="text-[10px] font-bold uppercase tracking-wide text-blue-600">Historical cement consumption</p>
                    <p className="mt-1 text-sm font-bold text-navy">{result.materials?.[0]?.example || '—'}</p>
                    <p className="mt-1 text-[11px] text-slate-500">Consumption rate: <strong className="text-navy">{result.summary.cementRate ?? '—'} {result.summary.cementRate !== null ? 'bags per sq. ft.' : ''}</strong></p>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-white p-4">
                    <p className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Target project area</p>
                    <p className="mt-1 text-sm font-bold text-navy">{formatNumber(result.area)} sq. ft.</p>
                    <p className="mt-1 text-[11px] text-slate-500">{result.constructionType || 'All types'} construction · {result.sample ? 'restricted sample' : 'full sample'}</p>
                  </div>
                  <div className="rounded-xl border border-emerald-100 bg-emerald-50/60 p-4">
                    <p className="text-[10px] font-bold uppercase tracking-wide text-emerald-600">Historical baseline</p>
                    <p className="mt-1 text-sm font-bold text-navy">{formatNumber(result.summary.cementBaseline)} cement bags</p>
                    <p className="mt-1 text-[11px] text-slate-500">For the target area, before BOQ validation</p>
                  </div>
                </div>

                <div className="table-wrap rounded-xl border border-slate-200">
                  <table className="table">
                    <thead>
                      <tr>
                        {['Material', 'Historical rate', 'Baseline estimate', 'Planning range', 'Est. cost', 'Basis'].map((header, index) => (
                          <th key={header} className={`th ${index === 4 ? 'text-right' : ''}`}>{header}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {derived.materials.map((material) => (
                        <tr key={material.name} className="hover:bg-slate-50/60">
                          <td className="td"><span className="text-xs font-bold text-navy">{material.name}</span></td>
                          <td className="td"><span className="text-xs text-slate-600">{material.rate} {material.unit}/sq. ft.</span></td>
                          <td className="td"><span className="text-xs font-semibold text-navy">{formatNumber(material.baseline)} {material.unit}</span><span className="ml-1 text-[9px] text-slate-400">+3%: {formatNumber(material.adjusted)}</span></td>
                          <td className="td"><span className="text-xs text-slate-500">{formatNumber(material.rangeLow)} – {formatNumber(material.rangeHigh)} {material.unit}</span></td>
                          <td className="td text-right"><span className="text-xs font-semibold text-slate-600">{formatCurrency(material.cost, true)}</span></td>
                          <td className="td"><Badge tone={material.evidenceBacked === false ? 'warning' : 'success'}>{material.evidenceBacked === false ? 'Default reference' : demoMode ? 'Synthetic records' : 'Observed records'}</Badge></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="grid gap-4 lg:grid-cols-2">
                  <div className="rounded-xl border border-slate-200 p-4">
                    <div className="flex items-center gap-2">
                      <Database size={14} className="text-primary" />
                      <p className="text-xs font-bold text-navy">Comparable projects in this analysis</p>
                    </div>
                    {derived.comparable.length ? (
                      <div className="mt-3 space-y-2.5">
                        {derived.comparable.map((project) => (
                          <div key={project.name} className="flex items-center justify-between gap-3 rounded-lg bg-slate-50 px-3 py-2">
                            <div>
                              <p className="text-[11px] font-semibold text-slate-700">{project.name}</p>
                              <p className="text-[10px] text-slate-400">{formatNumber(project.area)} sq. ft. · {project.type}</p>
                            </div>
                            <div className="text-right">
                              <p className="text-[11px] font-bold text-navy">{project.accuracy}%</p>
                              <p className="text-[9px] text-slate-400">weight {project.weight}%</p>
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : <p className="mt-3 text-[11px] text-slate-500">No comparable projects in the selected scope.</p>}
                  </div>

                  <div className="rounded-xl border border-amber-100 bg-amber-50/40 p-4">
                    <div className="flex items-center gap-2">
                      <Info size={14} className="text-warning" />
                      <p className="text-xs font-bold text-amber-800">Estimation assumptions</p>
                    </div>
                    <ul className="mt-2.5 space-y-1.5">
                      {result.assumptions.map((assumption) => (
                        <li key={assumption} className="flex gap-2 text-[11px] leading-relaxed text-amber-800/90">
                          <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-amber-500" />{assumption}
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>

                <div className="rounded-xl border border-slate-200 p-4">
                  <div className="flex items-center gap-2">
                    <CheckCircle2 size={14} className="text-success" />
                    <p className="text-xs font-bold text-navy">Recommendations</p>
                  </div>
                  <div className="mt-2.5 grid gap-2 sm:grid-cols-2">
                    {(result.recommendations || []).map((recommendation, index) => (
                      <div key={recommendation} className="flex gap-2 rounded-lg bg-slate-50 p-2.5">
                        <span className="grid h-5 w-5 shrink-0 place-items-center rounded-full bg-white text-[9px] font-bold text-primary ring-1 ring-slate-200">{index + 1}</span>
                        <p className="text-[11px] leading-relaxed text-slate-600">{recommendation}</p>
                      </div>
                    ))}
                  </div>
                </div>

                <InfoBanner tone="warning" title="Preliminary estimate — validate before purchase">
                  Area-based calculations are preliminary estimates only and must be checked against construction specifications, structural drawings and the approved BOQ. Nexus Cycle AI does not guarantee material quantities.
                </InfoBanner>
              </div>
            )}
          </div>
        </section>
      </div>

      {derived && (
        <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-2" data-testid="historical-charts">
          <SectionCard title="Material Consumption per Sq. Ft." subtitle={demoMode ? 'Synthetic Demo Mode rate basis' : 'Observed rate basis from this analysis'} action={<Badge tone="info">Rate basis</Badge>}>
            <ConsumptionRateChart data={derived.rateChart} height={230} />
            <div className="mt-2 flex flex-wrap gap-1.5">
              {derived.rateChart.map((item) => (
                <span key={item.material} className="rounded-md bg-slate-50 px-2 py-1 text-[10px] font-medium text-slate-500 ring-1 ring-slate-100">
                  {item.material}: {item.rate}
                </span>
              ))}
            </div>
          </SectionCard>

          <SectionCard title="Baseline vs Adjusted Estimate" subtitle={`For ${formatNumber(result.area)} sq. ft. · +3% contingency`}>
            <HistoricalComparisonChart data={derived.comparisonChart} height={230} />
          </SectionCard>

          <SectionCard title="Recovery Value Trend" subtitle={demoMode ? 'Synthetic Demo Mode transfers · ₹ thousands' : 'Live workspace transfers · ₹ thousands'} action={<Badge tone="violet">Recovery pipeline</Badge>}>
            {derived.recoveryTrend.length ? <LeftoverTrendChart data={derived.recoveryTrend} height={230} /> : <EmptyState title="No recovery transfers" description="No transfer records are available yet." />}
          </SectionCard>

          <SectionCard title="Comparable Project Accuracy" subtitle="Project-level planned vs actual accuracy for this analysis" action={<Badge tone="success">Avg {derived.averageAccuracy}%</Badge>}>
            {derived.comparable.length ? <AccuracyChart data={derived.accuracyChart} height={230} /> : <EmptyState title="No comparable projects" description="Run an analysis over a broader sample to see accuracy." icon={BookOpenCheck} />}
          </SectionCard>
        </div>
      )}
    </div>
  );
}
