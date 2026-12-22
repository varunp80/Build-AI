import { useState } from 'react';
import {
  BarChart3,
  Download,
  FileSpreadsheet,
  History,
  Leaf,
  LineChart as LineChartIcon,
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
import { SectionCard, DemoTag, InfoBanner, LoadingState } from '../components/Ui';
import {
  DonutChart,
  DonutLegend,
  ProjectPerformanceChart,
  RecoveryChart,
  SavingsChart,
  WasteTrendChart,
} from '../components/Charts';
import { reportData } from '../data/mockData';
import { formatCurrency, formatNumber } from '../utils/format';

const reportCatalog = [
  { id: 'consumption', title: 'Material Consumption', description: 'Material-wise usage share and planned vs actual context.', icon: BarChart3, rows: [['Material', 'Share %'], ...reportData.consumptionByMaterial.map((m) => [m.name, m.value])] },
  { id: 'historical', title: 'Historical Project Performance', description: 'Estimation accuracy across completed projects.', icon: History, rows: [['Project', 'Planned baseline', 'Actual accuracy'], ...reportData.projectPerformance.map((p) => [p.name, `${p.planned}%`, `${p.actual}%`])] },
  { id: 'purchases', title: 'Purchase History', description: 'Recent purchase orders and delivery status.', icon: ShoppingBag, rows: [['PO', 'Date', 'Supplier', 'Material', 'Quantity', 'Amount', 'Status'], ...reportData.purchaseHistory.map((p) => [p.id, p.date, p.supplier, p.material, p.quantity, p.amount, p.status])] },
  { id: 'recovery', title: 'Material Recovery', description: 'Transfers completed and value recovered over time.', icon: Recycle, rows: [['Month', 'Transfers', 'Value recovered (INR K)'], ...reportData.recoverySummary.map((r) => [r.month, r.transfers, r.value])] },
  { id: 'waste', title: 'Waste Trends', description: 'Monthly waste percentage against the 6% target.', icon: Leaf, rows: [['Month', 'Waste %', 'Target %'], ...reportData.wasteTrend.map((w) => [w.month, w.waste, w.target])] },
  { id: 'savings', title: 'Estimated Savings', description: 'Savings and avoided purchases by month.', icon: Wallet, rows: [['Month', 'Savings (INR K)', 'Purchase avoided (INR K)'], ...reportData.savingsByMonth.map((s) => [s.month, s.savings, s.avoided])] },
];

export default function Reports() {
  const { backendConnected, stats, refreshWorkspace, addToast } = useApp();
  const [range, setRange] = useState('last-6');
  const [generating, setGenerating] = useState(false);
  const rangeLabels = { 'last-3': 'Last 3 months', 'last-6': 'Last 6 months', year: 'This year (Jul–Dec available)' };
  const rangeLabel = rangeLabels[range] || rangeLabels['last-6'];
  const windowMonths = range === 'last-3' ? 3 : reportData.savingsByMonth.length;
  const savingsData = reportData.savingsByMonth.slice(-windowMonths);
  const recoveryData = reportData.recoverySummary.slice(-windowMonths);
  const wasteData = reportData.wasteTrend.slice(-windowMonths);

  const totalSavings = savingsData.reduce((sum, month) => sum + month.savings, 0) * 1000;
  const avoided = savingsData.reduce((sum, month) => sum + month.avoided, 0) * 1000;
  const recoveryValue = recoveryData.reduce((sum, month) => sum + month.value, 0) * 1000;
  const averageAccuracy = reportData.projectPerformance.length
    ? Math.round(reportData.projectPerformance.reduce((sum, row) => sum + row.actual, 0) / reportData.projectPerformance.length)
    : 0;
  const latestWaste = wasteData[wasteData.length - 1]?.waste ?? 0;

  const downloadCSV = (report) => {
    const csv = report.rows.map((row) => row.map((cell) => `"${cell ?? ''}"`).join(',')).join('\n');
    const blob = new Blob([`"Nexus Cycle AI — ${report.title}"\n"Generated ${new Date().toLocaleString('en-IN')}"\n\n${csv}`], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `buildcycle-${report.id}-report.csv`;
    link.click();
    URL.revokeObjectURL(url);
    addToast('success', 'Report downloaded', `${report.title} CSV generated.`);
  };

  const generateAll = async () => {
    setGenerating(true);
    try {
      await refreshWorkspace({ silent: true });
      const summary = [
        ['Nexus Cycle AI — Analytics Summary'],
        ['Reporting range', rangeLabel],
        ['Live backend potential savings', stats.potentialSavings],
        ['Total estimated savings', totalSavings],
        ['Purchase value avoided', avoided],
        ['Recovery value', recoveryValue],
        ['Average estimation accuracy', `${averageAccuracy}%`],
        ['Latest waste rate', `${latestWaste}%`],
      ];
      const csv = summary.map((row) => row.map((cell) => `"${cell}"`).join(',')).join('\n');
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'buildcycle-analytics-summary.csv';
      link.click();
      URL.revokeObjectURL(url);
      addToast(
        'info',
        'Analytics summary generated',
        'Live workspace totals were refreshed; chart and catalog figures in this CSV remain synthetic demo datasets.',
      );
    } finally {
      setGenerating(false);
    }
  };

  const purchaseColumns = [
    { key: 'id', header: 'PO Number', render: (row) => <span className="text-xs font-bold text-primary">{row.id}</span> },
    { key: 'date', header: 'Date', render: (row) => <span className="text-[11px] text-slate-500">{row.date}</span> },
    { key: 'supplier', header: 'Supplier', render: (row) => <span className="text-[11px] text-slate-600">{row.supplier}</span> },
    { key: 'material', header: 'Material', render: (row) => <span className="text-[11px] font-medium text-slate-700">{row.material}</span> },
    { key: 'quantity', header: 'Quantity', render: (row) => <span className="text-[11px] text-slate-500">{row.quantity}</span> },
    { key: 'amount', header: 'Amount', align: 'right', render: (row) => <span className="text-xs font-semibold text-navy">{formatCurrency(row.amount)}</span> },
    { key: 'status', header: 'Status', render: (row) => <Badge tone={statusTone(row.status)}>{row.status}</Badge> },
  ];

  return (
    <div className="fade-up">
      <PageHeader
        title="Reports & Analytics"
        subtitle="Understand material consumption, estimation performance, recovery value and waste trends."
        badge={<DemoTag>Synthetic analytics</DemoTag>}
        actions={
          <>
            <select value={range} onChange={(e) => setRange(e.target.value)} className="input w-auto py-2.5 text-xs" aria-label="Reporting range">
              <option value="last-3">Last 3 months</option>
              <option value="last-6">Last 6 months</option>
              <option value="year">This year</option>
            </select>
            <button onClick={generateAll} disabled={generating} className="btn-primary">
              {generating ? <Sparkles size={15} className="animate-pulse" /> : <Download size={15} />}
              {generating ? 'Generating…' : 'Generate Report'}
            </button>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { label: 'Total Estimated Savings', value: formatCurrency(totalSavings, true), sub: 'Estimated savings across the demo window', icon: Wallet, tone: 'bg-emerald-50 text-success' },
          { label: 'Purchase Value Avoided', value: formatCurrency(avoided, true), sub: 'Through reuse and recovery', icon: ShoppingBag, tone: 'bg-blue-50 text-primary' },
          { label: 'Recovery Value', value: formatCurrency(recoveryValue, true), sub: 'Transferred surplus material', icon: Recycle, tone: 'bg-violet-50 text-violet-600' },
          { label: 'Waste Rate', value: `${latestWaste}%`, sub: 'Latest month · target 6%', icon: TrendingDown, tone: 'bg-amber-50 text-warning' },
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
        <div className="mt-5 card"><LoadingState label="Preparing analytics summary…" description="Consolidating demo report data into a downloadable summary." /></div>
      )}

      <div className="mt-5">
        <InfoBanner tone="info" title="Live backend snapshot vs. synthetic report charts">
          {backendConnected
            ? `Live FastAPI workspace metrics: ${stats.activeProjects} active projects, ${stats.completedProjects} completed projects, ${stats.recoveryOpportunities} recovery opportunities, ${formatCurrency(stats.potentialSavings, true)} potential savings. The charts, purchase history, and CSV catalog below are static synthetic demo data (no backend reports endpoint exists yet).`
            : 'Backend offline. The charts, purchase history, and CSV catalog below use static synthetic demo data.'}
        </InfoBanner>
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-12">
        <SectionCard
          className="xl:col-span-8"
          title="Estimated Savings Trend"
          subtitle={`Savings and avoided purchases · ${rangeLabel} · ₹ thousands`}
          action={<Badge tone="success">₹{formatNumber(totalSavings / 1000)}K total</Badge>}
        >
          <SavingsChart data={savingsData} height={290} />
        </SectionCard>

        <SectionCard className="xl:col-span-4" title="Material Consumption Mix" subtitle="Share of tracked consumption">
          <DonutChart data={reportData.consumptionByMaterial} height={210} unit="%" centerLabel="Materials" centerValue="5" />
          <DonutLegend data={reportData.consumptionByMaterial} unit="%" />
        </SectionCard>

        <SectionCard className="xl:col-span-6" title="Historical Project Performance" subtitle="Planned baseline vs actual estimation accuracy">
          <ProjectPerformanceChart data={reportData.projectPerformance} height={260} />
        </SectionCard>

        <SectionCard className="xl:col-span-6" title="Material Recovery Trend" subtitle="Completed transfers and value recovered · ₹ thousands">
          <RecoveryChart data={recoveryData} height={260} />
        </SectionCard>

        <SectionCard className="xl:col-span-7" title="Waste Trend vs Target" subtitle="Monthly waste percentage against a 6% operating target">
          <WasteTrendChart data={wasteData} height={250} showTarget />
        </SectionCard>

        <SectionCard className="xl:col-span-5" title="Purchase Status" subtitle="Demo purchase order pipeline" action={<Badge tone="info">30 orders</Badge>}>
          <DonutChart data={reportData.purchaseStatus} height={205} unit="" centerLabel="Total POs" centerValue="30" />
          <DonutLegend data={reportData.purchaseStatus} />
        </SectionCard>
      </div>

      <div className="mt-5">
        <SectionCard title="Purchase History" subtitle="Recent demo purchase orders" bodyClassName="p-0">
          <DataTable columns={purchaseColumns} rows={reportData.purchaseHistory} />
          <div className="flex items-center justify-between border-t border-slate-100 p-4 text-[10px] text-slate-400">
            <span>All purchase records are synthetic demonstration data.</span>
            <button onClick={() => downloadCSV(reportCatalog[2])} className="flex items-center gap-1 font-semibold text-primary hover:underline"><Download size={11} /> Export purchase history</button>
          </div>
        </SectionCard>
      </div>

      <div className="mt-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-bold text-navy">Report Catalogue</h2>
            <p className="text-[11px] text-slate-500">Download individual demo reports as CSV files.</p>
          </div>
          <Badge tone="neutral"><FileSpreadsheet size={11} /> 6 reports available</Badge>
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
                  <span className="text-[9px] text-slate-400">Synthetic CSV · Demo dataset</span>
                  <button onClick={() => downloadCSV(report)} className="flex items-center gap-1 text-[10px] font-bold text-primary hover:underline"><Download size={11} /> Download</button>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      <div className="mt-5">
        <InfoBanner tone="warning" title="Demo analytics">
          All reports use synthetic demo data and deterministic aggregation. Figures are not financial records and should not be used for real reporting without validated operational data.
        </InfoBanner>
      </div>
    </div>
  );
}
