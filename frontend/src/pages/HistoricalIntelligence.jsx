import { useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  ArrowRight,
  BookOpenCheck,
  CheckCircle2,
  Database,
  History,
  Info,
  Layers,
  Loader2,
  Ruler,
  Sparkles,
  Target,
  TrendingUp,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import Badge from '../components/Badge';
import DataTable from '../components/DataTable';
import { SectionCard, DemoTag, InfoBanner, ProgressBar, LoadingState } from '../components/Ui';
import {
  AccuracyChart,
  ConsumptionRateChart,
  HistoricalComparisonChart,
  LeftoverTrendChart,
} from '../components/Charts';
import { historicalProjects, materialChartData } from '../data/mockData';
import { formatCurrency, formatNumber } from '../utils/format';

const analysisStages = [
  'Querying completed projects…',
  'Normalising material consumption rates…',
  'Comparing project dimensions and specifications…',
  'Returning historical baseline from FastAPI…',
];

export default function HistoricalIntelligence() {
  const { getHistoricalAnalysis, backendConnected, dbStatus, addToast } = useApp();
  const [searchParams] = useSearchParams();
  const analysisRef = useRef(null);
  const stageTimerRef = useRef(null);
  const [selectedId, setSelectedId] = useState(historicalProjects[0].id);
  const [targetArea, setTargetArea] = useState(Number(searchParams.get('area')) || 2500);
  const [targetType, setTargetType] = useState(searchParams.get('type') || 'Residential');
  const [runSample, setRunSample] = useState('residential');
  const [loading, setLoading] = useState(false);
  const [stage, setStage] = useState(0);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const lastAutoKey = useRef(null);

  const selected = historicalProjects.find((project) => project.id === selectedId) || historicalProjects[0];

  const totalCement = historicalProjects.reduce((sum, p) => sum + p.materials.find((m) => m.name === 'Cement').purchased, 0);
  const totalSteel = historicalProjects.reduce((sum, p) => sum + p.materials.find((m) => m.name === 'Steel').purchased, 0);
  const averageAccuracy = Math.round(historicalProjects.reduce((sum, p) => sum + p.accuracy, 0) / historicalProjects.length);

  const comparisonData = selected.materials.map((m) => ({
    name: m.name,
    planned: m.planned,
    actual: m.actual,
  }));

  const runAnalysis = async (overrides = {}) => {
    const area = Number(overrides.area ?? targetArea);
    const constructionType = overrides.type ?? targetType;
    if (!area || area <= 0) {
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
      setStage((prev) => Math.min(prev + 1, analysisStages.length - 1));
    }, 300);
    try {
      const apiRes = await getHistoricalAnalysis({ area, constructionType, sample: runSample });
      const cementRow = apiRes.materials?.find((m) => m.name === 'Cement') || apiRes.materials?.[0];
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
          `Derived from ${apiRes.comparableProjects?.length || 0} completed project(s) persisted in backend.`,
          'Baseline represents unadjusted net consumption before structural BOQ contingency.',
        ],
        recommendations: [
          `Check verified leftover stock for ${cementRow?.name || 'Cement'} before issuing a new PO for ${formatNumber(area)} sq. ft.`,
          'Validate area-based rates against structural BOQ drawings before final procurement.',
          'Review comparable completed project variances in Waste Intelligence prior to bulk ordering.',
          'Route final material purchase proposals through Decision Center approval.',
        ],
      });
      addToast('success', 'Historical analysis complete', 'Computed by FastAPI from completed projects.');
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

  const columns = [
    { key: 'name', header: 'Material', render: (m) => <span className="text-xs font-bold text-navy">{m.name}</span> },
    { key: 'planned', header: 'Planned', render: (m) => <span className="text-xs font-medium">{formatNumber(m.planned)} {m.unit}</span> },
    { key: 'actual', header: 'Actual', render: (m) => <span className="text-xs">{formatNumber(m.actual)} {m.unit}</span> },
    {
      key: 'remaining',
      header: 'Remaining',
      render: (m) => <Badge tone={m.remaining > 0 ? 'info' : 'neutral'}>{formatNumber(m.remaining)} {m.unit}</Badge>,
    },
    {
      key: 'variance',
      header: 'Variance',
      render: (m) => {
        const diff = m.actual - m.planned;
        return <span className={`text-xs font-semibold ${diff > 0 ? 'text-danger' : diff < 0 ? 'text-success' : 'text-slate-500'}`}>{diff > 0 ? '+' : ''}{formatNumber(diff)} {m.unit}</span>;
      },
    },
    {
      key: 'accuracy',
      header: 'Accuracy',
      render: (m) => {
        const accuracy = Math.round((1 - Math.abs(m.actual - m.planned) / m.planned) * 100);
        return <span className={`text-xs font-bold ${accuracy >= 95 ? 'text-success' : accuracy >= 90 ? 'text-warning' : 'text-danger'}`}>{accuracy}%</span>;
      },
    },
  ];

  const resultRows = result?.materials || [];

  return (
    <div className="fade-up">
      <PageHeader
        title="Historical Intelligence"
        subtitle="Learn from completed construction projects to produce tighter, evidence-based material estimates."
        badge={<DemoTag tone={backendConnected ? 'amber' : 'danger'}>{backendConnected ? 'Mixed: Live Analysis + Synthetic Reference' : 'Offline'}</DemoTag>}
        actions={
          <button onClick={runAnalysis} disabled={loading} className="btn-primary">
            {loading ? <Loader2 size={15} className="animate-spin" /> : <Sparkles size={15} />}
            {loading ? 'Analysing…' : 'Analyse Historical Projects'}
          </button>
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { label: 'Historical Projects', value: historicalProjects.length, sub: 'Completed projects with material records', icon: Database, tone: 'bg-blue-50 text-primary' },
          { label: 'Cement Purchased', value: `${formatNumber(totalCement)} bags`, sub: 'Across the historical sample', icon: Layers, tone: 'bg-violet-50 text-violet-600' },
          { label: 'Steel Purchased', value: `${formatNumber(totalSteel)} kg`, sub: 'TMT reinforcement consumed', icon: TrendingUp, tone: 'bg-amber-50 text-warning' },
          { label: 'Average Accuracy', value: `${averageAccuracy}%`, sub: 'Planned vs actual material quantities', icon: Target, tone: 'bg-emerald-50 text-success' },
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

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-12">
        <SectionCard
          className="xl:col-span-7"
          title="Historical Project Database"
          subtitle="Synthetic reference sample (not live backend rows)"
          action={<Badge tone="warning"><BookOpenCheck size={11} /> {historicalProjects.length} synthetic</Badge>}
          bodyClassName="pt-3"
        >
          <div className="space-y-3">
            {historicalProjects.map((project) => {
              const cement = project.materials.find((m) => m.name === 'Cement');
              const steel = project.materials.find((m) => m.name === 'Steel');
              const sand = project.materials.find((m) => m.name === 'Sand');
              const isSelected = selected.id === project.id;
              return (
                <button
                  key={project.id}
                  onClick={() => setSelectedId(project.id)}
                  className={`w-full rounded-xl border p-4 text-left transition-all ${isSelected ? 'border-primary/30 bg-blue-50/40 shadow-sm' : 'border-slate-200 bg-white hover:border-slate-300'}`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="flex items-start gap-3">
                      <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg ${isSelected ? 'bg-primary text-white' : 'bg-slate-100 text-slate-500'}`}>
                        <History size={16} />
                      </span>
                      <div>
                        <p className="text-xs font-bold text-navy">{project.name}</p>
                        <p className="mt-0.5 flex items-center gap-1 text-[10px] text-slate-400">
                          <Ruler size={10} /> {formatNumber(project.area)} sq. ft. · {project.location} · {project.constructionType}
                        </p>
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <Badge tone="success" dot>Completed</Badge>
                      <Badge tone="neutral">{project.accuracy}% accuracy</Badge>
                    </div>
                  </div>
                  <div className="mt-3 grid grid-cols-3 gap-2 rounded-lg bg-white/80 p-2.5 ring-1 ring-slate-100">
                    <div>
                      <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">Cement purchased</p>
                      <p className="text-xs font-bold text-navy">{formatNumber(cement.purchased)} bags</p>
                      <p className="text-[9px] text-slate-400">Consumed {cement.actual} · Left {cement.remaining}</p>
                    </div>
                    <div>
                      <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">Steel consumed</p>
                      <p className="text-xs font-bold text-navy">{formatNumber(steel.actual)} kg</p>
                      <p className="text-[9px] text-slate-400">Left {formatNumber(steel.remaining)} kg</p>
                    </div>
                    <div>
                      <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">Sand consumed</p>
                      <p className="text-xs font-bold text-navy">{formatNumber(sand.actual)} tons</p>
                      <p className="text-[9px] text-slate-400">Left {sand.remaining} tons</p>
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </SectionCard>

        <SectionCard
          className="xl:col-span-5"
          title="Consumption Analysis"
          subtitle={`${selected.name} · planned vs actual vs remaining`}
          action={<Badge tone="success">{selected.accuracy}% accurate</Badge>}
          bodyClassName="p-0"
        >
          <DataTable columns={columns} rows={selected.materials.map((m) => ({ ...m, id: m.name }))} dense />
          <div className="border-t border-slate-100 p-4">
            <div className="flex items-center justify-between text-[11px]">
              <span className="font-medium text-slate-500">Historical completion accuracy</span>
              <span className="font-bold text-success">{selected.accuracy}%</span>
            </div>
            <div className="mt-1.5"><ProgressBar value={selected.accuracy} tone="green" /></div>
            <p className="mt-2 text-[10px] leading-relaxed text-slate-400">
              Accuracy compares planned quantities with recorded actual consumption. It is not a guarantee of future performance.
            </p>
          </div>
        </SectionCard>
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-2">
        <SectionCard
          title="Material Consumption per Sq. Ft."
          subtitle="Average historical rate by material"
          action={<Badge tone="info">Rate basis</Badge>}
        >
          <ConsumptionRateChart data={materialChartData.consumptionPerSqft} height={230} />
          <div className="mt-2 flex flex-wrap gap-1.5">
            {materialChartData.consumptionPerSqft.map((item) => (
              <span key={item.material} className="rounded-md bg-slate-50 px-2 py-1 text-[10px] font-medium text-slate-500 ring-1 ring-slate-100">
                {item.material}: {item.rate} {item.unit}
              </span>
            ))}
          </div>
        </SectionCard>

        <SectionCard
          title="Planned vs Actual Consumption"
          subtitle={`${selected.name} · recorded units by material`}
        >
          <HistoricalComparisonChart data={comparisonData} height={230} />
        </SectionCard>

        <SectionCard
          title="Leftover Inventory Trend"
          subtitle="Estimated value of surplus material at completed sites · ₹ thousands"
          action={<Badge tone="violet">Recovery pipeline</Badge>}
        >
          <LeftoverTrendChart data={materialChartData.leftoverTrend} height={230} />
        </SectionCard>

        <SectionCard
          title="Historical Estimation Accuracy"
          subtitle="Project-level planned vs actual accuracy"
          action={<Badge tone="success">Avg {averageAccuracy}%</Badge>}
        >
          <AccuracyChart data={historicalProjects.map((p) => ({ name: p.name.replace('Project ', ''), accuracy: p.accuracy }))} height={230} />
        </SectionCard>
      </div>

      <div ref={analysisRef} className="mt-5 scroll-mt-24">
        <section className="card overflow-hidden">
          <div className="border-b border-slate-100 bg-gradient-to-r from-white to-blue-50/40 p-5 sm:p-6">
            <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <span className="grid h-9 w-9 place-items-center rounded-xl bg-primary text-white"><Sparkles size={17} /></span>
                  <div>
                    <h2 className="text-sm font-bold text-navy">Analyse Historical Projects</h2>
                    <p className="text-xs text-slate-500">Generate a preliminary material baseline for a new construction area.</p>
                  </div>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2 sm:flex sm:items-end">
                <div>
                  <label className="label" htmlFor="target-area">Target area (sq. ft.)</label>
                  <input id="target-area" type="number" min="100" value={targetArea} onChange={(e) => setTargetArea(e.target.value)} className="input w-full py-2 text-xs sm:w-32" />
                </div>
                <div>
                  <label className="label" htmlFor="target-type">Construction type</label>
                  <select id="target-type" value={targetType} onChange={(e) => setTargetType(e.target.value)} className="input w-full py-2 text-xs sm:w-36">
                    {['Residential', 'Commercial', 'Institutional', 'Industrial', 'Mixed-use'].map((type) => <option key={type}>{type}</option>)}
                  </select>
                </div>
                <button onClick={runAnalysis} disabled={loading} className="btn-primary col-span-2 py-2 text-xs sm:col-span-1">
                  {loading ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />}
                  {loading ? 'Analysing…' : 'Run Analysis'}
                </button>
              </div>
            </div>
            <label className="mt-3 inline-flex items-center gap-1.5 text-[10px] text-slate-500">
              <input type="checkbox" checked={runSample === 'all'} onChange={(e) => setRunSample(e.target.checked ? 'all' : 'residential')} className="rounded border-slate-300 text-primary focus:ring-primary/30" />
              Include commercial projects in the comparison sample
            </label>
          </div>

          <div className="p-5 sm:p-6">
            {loading && (
              <div className="rounded-xl border border-dashed border-blue-200 bg-blue-50/30 py-4">
                <LoadingState label={analysisStages[stage]} description="Running historical baseline analysis against the FastAPI backend." />
                <div className="mx-auto max-w-md px-8">
                  <div className="progress-track"><div className="progress-fill" style={{ width: `${((stage + 1) / analysisStages.length) * 100}%`, background: '#2563EB' }} /></div>
                  <div className="mt-2 flex justify-between text-[10px] text-slate-400">
                    <span>Step {stage + 1} of {analysisStages.length}</span>
                    <span>{dbStatus.sidebarBadge}</span>
                  </div>
                </div>
              </div>
            )}

            {!loading && error && (
              <div className="mb-4 rounded-xl border border-red-200 bg-red-50 p-4 text-xs text-red-900">
                <p className="font-bold text-red-800">Historical analysis failed</p>
                <p className="mt-1">{error}</p>
                <button onClick={() => runAnalysis()} className="btn-secondary mt-3 py-1.5 text-xs">
                  Retry analysis
                </button>
              </div>
            )}

            {!loading && !result && !error && (
              <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50/50 py-10 text-center">
                <span className="grid h-11 w-11 place-items-center rounded-full bg-white text-primary ring-1 ring-slate-200"><Sparkles size={20} /></span>
                <p className="mt-3 text-sm font-bold text-navy">No analysis generated yet</p>
                <p className="mt-1 max-w-md text-xs text-slate-500">
                  Choose a target area and run the analysis. Nexus Cycle AI will compare completed projects and show consumption rates, assumptions and confidence.
                </p>
                <button onClick={runAnalysis} className="btn-secondary mt-4 py-2 text-xs">Generate preliminary baseline <ArrowRight size={13} /></button>
              </div>
            )}

            {!loading && result && (
              <div className="space-y-5 fade-up">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <Badge tone="success" dot>Analysis complete</Badge>
                      <DemoTag>Backend Result</DemoTag>
                    </div>
                    <h3 className="mt-2 text-base font-extrabold text-navy">Preliminary baseline for {formatNumber(result.area)} sq. ft.</h3>
                    <p className="mt-0.5 text-xs text-slate-500">
                      Based on {result.comparableProjects.length} comparable projects · {result.constructionType} · generated {new Date(result.generatedAt).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })}
                    </p>
                  </div>
                  <div className="rounded-xl border border-emerald-100 bg-emerald-50/60 px-4 py-3 text-center">
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-emerald-600">Confidence level</p>
                    <p className="text-2xl font-extrabold text-success">{result.confidence}%</p>
                    <p className="text-[9px] text-emerald-600/80">Preliminary estimate</p>
                  </div>
                </div>

                <div className="grid gap-3 lg:grid-cols-3">
                  <div className="rounded-xl border border-blue-100 bg-blue-50/60 p-4">
                    <p className="text-[10px] font-bold uppercase tracking-wide text-blue-600">Historical cement consumption</p>
                    <p className="mt-1 text-sm font-bold text-navy">{result.materials?.[0]?.example || '—'}</p>
                    <p className="mt-1 text-[11px] text-slate-500">Consumption rate: <strong className="text-navy">{result.summary.cementRate ?? '—'} {result.summary.cementRate !== null ? 'bags per sq. ft.' : ''}</strong></p>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-white p-4">
                    <p className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Target project area</p>
                    <p className="mt-1 text-sm font-bold text-navy">{formatNumber(result.area)} sq. ft.</p>
                    <p className="mt-1 text-[11px] text-slate-500">{result.constructionType} construction</p>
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
                        {['Material', 'Historical rate', 'Baseline estimate', 'Planning range', 'Est. cost'].map((header, index) => (
                          <th key={header} className={`th ${index === 4 ? 'text-right' : ''}`}>{header}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {resultRows.map((material) => (
                        <tr key={material.name} className="hover:bg-slate-50/60">
                          <td className="td"><span className="text-xs font-bold text-navy">{material.name}</span></td>
                          <td className="td"><span className="text-xs text-slate-600">{material.rate} {material.unit}/sq. ft.</span></td>
                          <td className="td"><span className="text-xs font-semibold text-navy">{formatNumber(material.baseline)} {material.unit}</span><span className="ml-1 text-[9px] text-slate-400">+3%: {formatNumber(material.adjusted)}</span></td>
                          <td className="td"><span className="text-xs text-slate-500">{formatNumber(material.rangeLow)} – {formatNumber(material.rangeHigh)} {material.unit}</span></td>
                          <td className="td text-right"><span className="text-xs font-semibold text-slate-600">{formatCurrency(material.cost, true)}</span></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="grid gap-4 lg:grid-cols-2">
                  <div className="rounded-xl border border-slate-200 p-4">
                    <div className="flex items-center gap-2">
                      <Database size={14} className="text-primary" />
                      <p className="text-xs font-bold text-navy">Comparable projects</p>
                    </div>
                    <div className="mt-3 space-y-2.5">
                      {result.comparableProjects.map((project) => (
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
    </div>
  );
}
