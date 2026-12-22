import { useMemo, useState } from 'react';
import {
  BarChart3,
  Download,
  FileSpreadsheet,
  History,
  Leaf,
  Recycle,
  ShoppingBag,
  Sparkles,
  TrendingDown,
  Wallet,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import Badge, { statusTone } from '../components/Badge';
import DataTable from '../components/DataTable';
import { SectionCard, DemoTag, InfoBanner, LoadingState, EmptyState } from '../components/Ui';
import {
  DonutChart,
  DonutLegend,
  ProjectPerformanceChart,
  RecoveryChart,
  SavingsChart,
  WasteTrendChart,
} from '../components/Charts';
import { formatCurrency, formatNumber } from '../utils/format';

const toK = (value) => Math.round((Number(value) || 0) / 100) / 10;

export default function Reports() {
  const { reports, demoMode, backendConnected, loading, apiError, stats, getReports, addToast } = useApp();
  const [range, setRange] = useState('last-6');
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState(null);

  const rangeLabels = { 'last-3': 'Last 3 months', 'last-6': 'Last 6 months', year: 'This year (up to 6 periods available)' };
  const rangeLabel = rangeLabels[range] || rangeLabels['last-6'];

  const data = useMemo(() => {
    if (!reports) return null;
    const windowMonths = range === 'last-3' ? 3 : (reports.savingsByMonth?.length || 6);
    const slice = (rows) => (Array.isArray(rows) ? rows.slice(-windowMonths) : []);
    const savingsByMonth = slice(reports.savingsByMonth).map((row) => ({
      ...row,
      savings: toK(row.savings),
      avoided: toK(row.avoided),
    }));
    const recoverySummary = slice(reports.recoverySummary).map((row) => ({
      ...row,
      value: toK(row.value),
    }));
    const wasteTrend = slice(reports.wasteTrend);
    const consumptionByMaterial = reports.consumptionByMaterial || [];
    const projectPerformance = reports.projectPerformance || [];
    const purchaseHistory = reports.purchaseHistory || [];
    const purchaseStatus = reports.purchaseStatus || [];
    const totalSavings = (reports.savingsByMonth || []).reduce((sum, m) => sum + (Number(m.savings) || 0), 0);
    const avoided = (reports.savingsByMonth || []).reduce((sum, m) => sum + (Number(m.avoided) || 0), 0);
    const recoveryValue = (reports.recoverySummary || []).reduce((sum, m) => sum + (Number(m.value) || 0), 0);
    const averageAccuracy = projectPerformance.length
      ? Math.round(projectPerformance.reduce((sum, row) => sum + (Number(row.actual) || 0), 0) / projectPerformance.length)
      : 0;
    const latestWaste = wasteTrend[wasteTrend.length - 1]?.waste ?? 0;
    return {
      savingsByMonth, recoverySummary, wasteTrend,
      consumptionByMaterial, projectPerformance, purchaseHistory, purchaseStatus,
      totalSavings, avoided, recoveryValue, averageAccuracy, latestWaste,
    };
  }, [reports, range]);

  const reportCatalog = useMemo(() => {
    if (!data) return [];
    return [
      { id: 'consumption', title: 'Material Consumption', description: 'Material-wise usage share and planned vs actual context.', icon: BarChart3, rows: [['Material', 'Share %', 'Quantity'], ...data.consumptionByMaterial.map((m) => [m.name, m.value, m.quantity ?? ''])] },
      { id: 'historical', title: 'Project Performance', description: 'Estimation accuracy across workspace projects.', icon: History, rows: [['Project', 'Planned baseline', 'Actual accuracy'], ...data.projectPerformance.map((p) => [p.name, `${p.planned}%`, `${p.actual}%`])] },
      { id: 'purchases', title: 'Purchase History', description: 'Material purchase records from workspace inventory.', icon: ShoppingBag, rows: [['Record', 'Date', 'Supplier', 'Material', 'Quantity', 'Amount (INR)', 'Status'], ...data.purchaseHistory.map((p) => [p.id, p.date, p.supplier, p.material, p.quantity, p.amount, p.status])] },
      { id: 'recovery', title: 'Material Recovery', description: 'Recorded transfers and value recovered by month.', icon: Recycle, rows: [['Month', 'Transfers', 'Value recovered (INR)'], ...(reports?.recoverySummary || []).map((r) => [r.month, r.transfers, r.value])] },
      { id: 'waste', title: 'Waste Trends', description: 'Monthly unexplained waste percentage.', icon: Leaf, rows: [['Month', 'Waste %', 'Target %'], ...data.wasteTrend.map((w) => [w.month, w.waste, w.target ?? ''])] },
      { id: 'savings', title: 'Estimated Savings', description: 'Savings and avoided purchases by month.', icon: Wallet, rows: [['Month', 'Savings (INR)', 'Purchase avoided (INR)'], ...(reports?.savingsByMonth || []).map((s) => [s.month, s.savings, s.avoided])] },
    ];
  }, [data, reports]);

  const downloadCSV = (report) => {
    const originLine = demoMode ? '"SYNTHETIC DEMO MODE DATASET — NOT PRODUCTION RECORDS"' : '"LIVE WORKSPACE RECORDS"';
    const csv = report.rows.map((row) => row.map((cell) => `"${cell ?? ''}"`).join(',')).join('\n');
    const blob = new Blob([`"Nexus Cycle AI — ${report.title}"\n${originLine}\n"Generated ${new Date().toLocaleString('en-IN')}"\n\n${csv}`], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${demoMode ? 'demo-' : 'live-'}${report.id}-report.csv`;
    link.click();
    URL.revokeObjectURL(url);
    addToast('success', demoMode ? 'Simulated report downloaded' : 'Report downloaded', `${report.title} CSV generated from ${demoMode ? 'the offline Demo Mode dataset' : 'live workspace records'}.`);
  };

  const generateAll = async () => {
    setGenerating(true);
    setError(null);
    try {
      const fresh = await getReports();
      const source = demoMode ? 'SYNTHETIC_DEMO_DATASET' : 'LIVE_WORKSPACE_RECORDS';
      const summary = [
        ['Nexus Cycle AI — Analytics Summary'],
        ['Data origin', source],
        ['Reporting range', rangeLabel],
        ...(demoMode ? [] : [['Active projects', stats.activeProjects], ['Completed projects', stats.completedProjects], ['Recovery opportunities', stats.recoveryOpportunities], ['Potential savings (INR)', stats.potentialSavings]]),
        ['Total estimated savings (INR)', fresh?.savingsByMonth?.reduce((s, m) => s + (Number(m.savings) || 0), 0) ?? 0],
        ['Purchase value avoided (INR)', fresh?.savingsByMonth?.reduce((s, m) => s + (Number(m.avoided) || 0), 0) ?? 0],
        ['Recovery value (INR)', fresh?.recoverySummary?.reduce((s, m) => s + (Number(m.value) || 0), 0) ?? 0],
        ['Average estimation accuracy', `${data?.averageAccuracy ?? 0}%`],
        ['Latest waste rate', `${data?.latestWaste ?? 0}%`],
      ];
      const csv = summary.map((row) => row.map((cell) => `"${cell ?? ''}"`).join(',')).join('\n');
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `${demoMode ? 'demo-' : 'live-'}analytics-summary.csv`;
      link.click();
      URL.revokeObjectURL(url);
      addToast(
        'success',
        demoMode ? 'Simulated analytics summary generated' : 'Analytics summary generated',
        demoMode
          ? 'Export contains synthetic Demo Mode data only.'
          : 'Export was built from live backend workspace records.',
      );
    } catch (err) {
      setError(err.message || 'Could not load reports');
      addToast('error', 'Report generation failed', err.message);
    } finally {
      setGenerating(false);
    }
  };

  const purchaseColumns = [
    { key: 'id', header: 'Record', render: (row) => <span className="text-xs font-bold text-primary">{row.id}</span> },
    { key: 'date', header: 'Date', render: (row) => <span className="text-[11px] text-slate-500">{row.date || '—'}</span> },
    { key: 'supplier', header: 'Supplier', render: (row) => <span className="text-[11px] text-slate-600">{row.supplier}</span> },
    { key: 'material', header: 'Material', render: (row) => <span className="text-[11px] font-medium text-slate-700">{row.material}</span> },
    { key: 'quantity', header: 'Quantity', render: (row) => <span className="text-[11px] text-slate-500">{row.quantity}</span> },
    { key: 'amount', header: 'Amount', align: 'right', render: (row) => <span className="text-xs font-semibold text-navy">{formatCurrency(row.amount)}</span> },
    { key: 'status', header: 'Status', render: (row) => <Badge tone={statusTone(row.status)}>{row.status}</Badge> },
  ];

  const unavailable = demoMode ? false : (!backendConnected || Boolean(apiError));
  const isLoading = loading || generating;

  return (
    <div className="fade-up" data-testid="reports-page">
      <PageHeader
        title="Reports & Analytics"
        subtitle={demoMode
          ? 'Explore charts and CSV exports derived from the offline synthetic Demo Mode dataset.'
          : 'Analytics derived from live backend workspace records.'}
        badge={
          <DemoTag tone={demoMode ? 'violet' : backendConnected ? 'emerald' : 'danger'}>
            {demoMode ? 'Demo Mode · Synthetic Data' : backendConnected ? 'Live Workspace Records' : 'Offline'}
          </DemoTag>
        }
        actions={
          <>
            <select value={range} onChange={(e) => setRange(e.target.value)} className="input w-auto py-2.5 text-xs" aria-label="Reporting range">
              <option value="last-3">Last 3 months</option>
              <option value="last-6">Last 6 months</option>
              <option value="year">This year</option>
            </select>
            <button onClick={generateAll} disabled={generating || unavailable} className="btn-primary">
              {generating ? <Sparkles size={15} className="animate-pulse" /> : <Download size={15} />}
              {generating ? 'Generating…' : 'Generate Report'}
            </button>
          </>
        }
      />

      {isLoading && !data ? (
        <div className="card"><LoadingState label="Loading analytics…" description={demoMode ? 'Deriving charts from the Demo Mode dataset.' : 'Reading live workspace records from FastAPI.'} /></div>
      ) : unavailable || error || !data ? (
        <div className="card">
          <EmptyState
            title={error || apiError ? 'Reports unavailable' : 'Live backend disconnected'}
            description={error || apiError || 'No live reports can be generated while the backend is unreachable. Switch to Demo Mode for synthetic reports.'}
            action={!error && apiError ? <InfoBanner tone="warning">No synthetic figures are substituted in Live Mode.</InfoBanner> : null}
          />
        </div>
      ) : (
        <>
          <InfoBanner tone={demoMode ? 'warning' : 'info'} title={demoMode ? 'Synthetic Demo Mode Analytics' : 'Live Workspace Analytics'}>
            {demoMode
              ? 'All figures below are derived from the offline synthetic Demo Mode dataset. They are not production financial records. No backend requests are made.'
              : `Derived from live workspace records (${reports?.dataOrigin || 'LIVE_WORKSPACE_RECORDS'}): ${stats.activeProjects} active projects, ${stats.completedProjects} completed projects, ${stats.recoveryOpportunities} recovery opportunities, ${formatCurrency(stats.potentialSavings, true)} potential savings.`}
          </InfoBanner>

          <div className="mt-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
            {[
              { label: 'Total Estimated Savings', value: formatCurrency(data.totalSavings, true), sub: demoMode ? 'Synthetic demo window' : 'Approved savings in workspace', icon: Wallet, tone: 'bg-emerald-50 text-success' },
              { label: 'Purchase Value Avoided', value: formatCurrency(data.avoided, true), sub: 'Through reuse and recovery', icon: ShoppingBag, tone: 'bg-blue-50 text-primary' },
              { label: 'Recovery Value', value: formatCurrency(data.recoveryValue, true), sub: 'Recorded transfer value', icon: Recycle, tone: 'bg-violet-50 text-violet-600' },
              { label: 'Waste Rate', value: `${data.latestWaste}%`, sub: 'Latest period · target 6%', icon: TrendingDown, tone: 'bg-amber-50 text-warning' },
            ].map((stat) => {
              const Icon = stat.icon;
              return (
                <div key={stat.label} className="card p-4 sm:p-5">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">{stat.label}</p>
                      <p className="mt-1 text-lg font-extrabold text-navy">{stat.value}</p>
                      <p className="text-[10px] text-slate-400">{stat.sub}</p>
                    </div>
                    <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-lg ${stat.tone}`}><Icon size={15} /></span>
                  </div>
                </div>
              );
            })}
          </div>

          {generating && (
            <div className="mt-5 card"><LoadingState label="Preparing analytics summary…" description="Consolidating report data into a downloadable summary." /></div>
          )}

          <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-12">
            <SectionCard
              className="xl:col-span-8"
              title="Estimated Savings Trend"
              subtitle={`Savings and avoided purchases · ${rangeLabel} · ₹ thousands`}
              action={<Badge tone="success">₹{formatNumber(Math.round(data.totalSavings / 1000))}K total</Badge>}
            >
              {data.savingsByMonth.length ? <SavingsChart data={data.savingsByMonth} height={290} /> : <EmptyState title="No savings records" description="No approved savings or recovery transfers were recorded in this range." />}
            </SectionCard>

            <SectionCard className="xl:col-span-4" title="Material Consumption Mix" subtitle="Share of tracked consumption">
              {data.consumptionByMaterial.length ? (
                <>
                  <DonutChart data={data.consumptionByMaterial} height={210} unit="%" centerLabel="Materials" centerValue={String(data.consumptionByMaterial.length)} />
                  <DonutLegend data={data.consumptionByMaterial} unit="%" />
                </>
              ) : <EmptyState title="No consumption data" description="No consumed material quantities are recorded." />}
            </SectionCard>

            <SectionCard className="xl:col-span-6" title="Project Performance" subtitle="Planned baseline vs actual estimation accuracy">
              {data.projectPerformance.length ? <ProjectPerformanceChart data={data.projectPerformance} height={260} /> : <EmptyState title="No projects" description="Add projects with material lines to see estimation accuracy." />}
            </SectionCard>

            <SectionCard className="xl:col-span-6" title="Material Recovery Trend" subtitle="Completed transfers and value recovered · ₹ thousands">
              {data.recoverySummary.length ? <RecoveryChart data={data.recoverySummary} height={260} /> : <EmptyState title="No recovery transfers" description="Approved surplus transfers will appear here." />}
            </SectionCard>

            <SectionCard className="xl:col-span-7" title="Waste Trend vs Target" subtitle="Unexplained waste percentage against a 6% operating target">
              {data.wasteTrend.length ? <WasteTrendChart data={data.wasteTrend} height={250} showTarget /> : <EmptyState title="No waste data" description="No waste periods are recorded." />}
            </SectionCard>

            <SectionCard className="xl:col-span-5" title="Recommendation Status" subtitle={demoMode ? 'Demo Decision Center pipeline' : 'Live Decision Center pipeline'} action={<Badge tone="info">{data.purchaseStatus.reduce((s, row) => s + (Number(row.value) || 0), 0)} total</Badge>}>
              {data.purchaseStatus.length ? (
                <>
                  <DonutChart data={data.purchaseStatus} height={205} unit="" centerLabel="Records" centerValue={String(data.purchaseStatus.reduce((s, row) => s + (Number(row.value) || 0), 0))} />
                  <DonutLegend data={data.purchaseStatus} />
                </>
              ) : <EmptyState title="No recommendations" description="No recommendation statuses are recorded yet." />}
            </SectionCard>
          </div>

          <div className="mt-5">
            <SectionCard title="Purchase History" subtitle={demoMode ? 'Synthetic demo material purchase records' : 'Material purchase records from workspace inventory'} bodyClassName="p-0">
              {data.purchaseHistory.length ? (
                <>
                  <DataTable columns={purchaseColumns} rows={data.purchaseHistory} />
                  <div className="flex items-center justify-between border-t border-slate-100 p-4 text-[10px] text-slate-400">
                    <span>{demoMode ? 'Synthetic Demo Mode records only.' : 'Live workspace purchase quantity × material rate.'}</span>
                    <button onClick={() => downloadCSV(reportCatalog.find((r) => r.id === 'purchases'))} className="flex items-center gap-1 font-semibold text-primary hover:underline"><Download size={11} /> Export purchase history</button>
                  </div>
                </>
              ) : <EmptyState title="No purchase records" description="No material purchase quantities are recorded in the workspace." />}
            </SectionCard>
          </div>

          <div className="mt-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-bold text-navy">Report Catalogue</h2>
                <p className="text-[11px] text-slate-500">Download individual reports as CSV files with a clear data-origin header.</p>
              </div>
              <Badge tone="neutral"><FileSpreadsheet size={11} /> {reportCatalog.length} reports available</Badge>
            </div>
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {reportCatalog.map((report) => {
                const Icon = report.icon;
                return (
                  <div key={report.id} className="card p-4 flex flex-col">
                    <div className="flex items-start gap-2.5">
                      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-blue-50 text-primary"><Icon size={15} /></span>
                      <div>
                        <p className="text-xs font-bold text-navy">{report.title}</p>
                        <p className="mt-0.5 text-[10px] leading-relaxed text-slate-500">{report.description}</p>
                      </div>
                    </div>
                    <div className="mt-3 flex items-center justify-between gap-2 border-t border-slate-100 pt-3">
                      <span className="text-[9px] text-slate-400">{demoMode ? 'Synthetic · Demo Mode CSV' : 'Live workspace CSV'}</span>
                      <button onClick={() => downloadCSV(report)} className="flex items-center gap-1 text-[10px] font-bold text-primary hover:underline"><Download size={11} /> Download</button>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
