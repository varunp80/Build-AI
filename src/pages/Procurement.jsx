import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  ArrowRight,
  BadgeCheck,
  Check,
  CheckCircle2,
  Clock,
  Download,
  FileText,
  Loader2,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Star,
  Target,
  Truck,
  Wallet,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import Badge from '../components/Badge';
import Modal from '../components/Modal';
import DataTable from '../components/DataTable';
import { SectionCard, DemoTag, InfoBanner, ProgressBar, LoadingState } from '../components/Ui';
import { SupplierScoreChart } from '../components/Charts';
import { compareSuppliers, delay, generatePurchaseOrder } from '../services/mockService';
import { formatCurrency, formatNumber } from '../utils/format';

const materialMeta = {
  cement: { label: 'Cement', unit: 'bags', defaultQty: 580, rate: 350 },
  steel: { label: 'Steel', unit: 'kg', defaultQty: 2000, rate: 62 },
};

export default function Procurement() {
  const { suppliers, inventory, recommendations, addRecommendation, addToast } = useApp();
  const [searchParams] = useSearchParams();
  const materialParam = (searchParams.get('material') || 'cement').toLowerCase();
  const initialMaterial = materialParam.includes('steel') ? 'steel' : 'cement';
  const [materialKey, setMaterialKey] = useState(initialMaterial);
  const [quantity, setQuantity] = useState(() => Math.max(1, Number(searchParams.get('qty')) || materialMeta[initialMaterial].defaultQty));
  const [selectedId, setSelectedId] = useState(null);
  const [comparing, setComparing] = useState(false);
  const [comparisonVersion, setComparisonVersion] = useState(1);
  const [quoteModal, setQuoteModal] = useState(null);
  const [poOpen, setPoOpen] = useState(false);
  const [po, setPo] = useState(null);
  const [approvalOpen, setApprovalOpen] = useState(false);
  const [approvalNote, setApprovalNote] = useState('');

  // Re-apply deep-linked material and quantity when the URL changes (back/forward or new link).
  useEffect(() => {
    const nextMaterial = (searchParams.get('material') || 'cement').toLowerCase().includes('steel') ? 'steel' : 'cement';
    setMaterialKey(nextMaterial);
    const nextQuantity = Number(searchParams.get('qty'));
    if (Number.isFinite(nextQuantity) && nextQuantity > 0) {
      setQuantity(String(Math.max(1, Math.round(nextQuantity))));
    }
  }, [searchParams]);

  const material = materialMeta[materialKey];
  const rateUnit = materialKey === 'steel' ? 'kg' : 'bag';
  const effectiveQuantity = Math.max(1, Math.round(Number(quantity) || 1));
  const quotes = useMemo(
    () => suppliers.filter((supplier) => supplier.material === materialKey),
    [suppliers, materialKey],
  );

  const comparison = useMemo(
    () => compareSuppliers(quotes, effectiveQuantity, material.unit),
    [quotes, effectiveQuantity, material.unit, comparisonVersion],
  );

  const selectedSupplier = comparison.ranked.find((quote) => quote.id === selectedId) || comparison.recommended;
  const recommended = comparison.recommended;
  const requestKey = selectedSupplier
    ? `proc-${materialKey}-${effectiveQuantity}-${selectedSupplier.id}`
    : null;
  const requested = Boolean(requestKey && recommendations.some((rec) => rec.requestKey === requestKey));
  const topReliability = comparison.ranked.length
    ? comparison.ranked.reduce((a, b) => (a.reliability >= b.reliability ? a : b))
    : null;
  const priceDelta = Math.max(0, (recommended?.price ?? 0) - (comparison.cheapest?.price ?? 0));
  const deliveryGain = (comparison.cheapest?.deliveryDays ?? 0) - (recommended?.deliveryDays ?? 0);

  const changeMaterial = (key) => {
    setMaterialKey(key);
    const item = inventory.find((m) => m.name.toLowerCase() === key);
    const gap = item ? Math.max(0, Math.round(item.required - item.available)) : materialMeta[key].defaultQty;
    setQuantity(gap || materialMeta[key].defaultQty);
    setSelectedId(null);
  };

  const refreshComparison = async () => {
    setComparing(true);
    await delay(900);
    setComparisonVersion((v) => v + 1);
    setComparing(false);
    addToast('success', 'Supplier quotes compared', 'Ranking refreshed using price, delivery and reliability weights.');
  };

  const openPO = () => {
    if (!selectedSupplier) {
      addToast('error', 'No supplier selected', 'Choose a supplier before generating a purchase order.');
      return;
    }
    const draft = generatePurchaseOrder(comparison, material.label, selectedSupplier);
    setPo(draft);
    setPoOpen(true);
  };

  const downloadPO = () => {
    if (!po) return;
    const lines = [
      'BuildCycle AI — Purchase Order Draft (DEMO)',
      `PO Number: ${po.poNumber}`,
      `Date: ${new Date(po.date).toLocaleDateString('en-IN')}`,
      '',
      `Supplier: ${po.supplier.name} (${po.supplier.company})`,
      `Material: ${po.material}`,
      `Quantity: ${formatNumber(po.quantity)} ${material.unit}`,
      `Unit price: ${formatCurrency(po.supplier.price)}`,
      `Transport: ${formatCurrency(po.supplier.transportation)}`,
      `Total estimated cost: ${formatCurrency(po.supplier.totalCost)}`,
      `Delivery: ${po.supplier.deliveryDays} days`,
      '',
      'Status: DRAFT — This is a frontend demo. No purchase has been executed.',
    ];
    const blob = new Blob([lines.join('\n')], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${po.poNumber.toLowerCase()}-draft.txt`;
    link.click();
    URL.revokeObjectURL(url);
    addToast('info', 'PO draft downloaded', 'The file is marked as a non-binding demo document.');
  };

  const submitApproval = () => {
    if (!selectedSupplier) {
      addToast('error', 'No supplier selected', 'Choose a supplier before requesting approval.');
      return;
    }
    if (requested) {
      addToast('info', 'Approval already requested', 'This purchase is already in the Decision Center.');
      return;
    }
    const note = approvalNote.trim();
    addRecommendation({
      id: `rec-proc-${Date.now()}`,
      requestKey,
      title: `Approve purchase of ${formatNumber(effectiveQuantity)} ${material.unit} of ${material.label} from ${selectedSupplier.name}`,
      agent: 'Procurement Optimization Agent',
      type: 'Procurement',
      explanation: `${material.label} procurement is proposed through ${selectedSupplier.company}. The weighted comparison ranks this supplier at ${selectedSupplier.weightedScore}/100 after price, delivery time and reliability are considered.${note ? ` Approver note: ${note}` : ''}`,
      supportingData: [
        `Price: ${formatCurrency(selectedSupplier.price)}/${rateUnit || 'unit'}`,
        `Delivery: ${selectedSupplier.deliveryDays} days`,
        `Reliability: ${selectedSupplier.reliability}%`,
        `Total estimated: ${formatCurrency(selectedSupplier.totalCost)}`,
        ...(note ? [`Requester note: ${note}`] : []),
      ],
      confidence: Math.min(96, selectedSupplier.weightedScore + 2),
      risk: selectedSupplier.deliveryDays > 5 ? 'Medium' : 'Low',
      assumptions: ['Supplier stock is available at the quoted price', 'Transport estimate is valid for the site route', 'Quantity is within the project requirement'],
      impact: `${formatCurrency(selectedSupplier.totalCost)} estimated purchase value`,
      status: 'pending',
    });
    setApprovalOpen(false);
    setPoOpen(false);
    setApprovalNote('');
  };

  const columns = [
    {
      key: 'select',
      header: '',
      render: (quote) => (
        <button
          onClick={() => setSelectedId(quote.id)}
          className={`grid h-5 w-5 place-items-center rounded-full border-2 transition-colors ${selectedSupplier.id === quote.id ? 'border-primary bg-primary text-white' : 'border-slate-300 bg-white'}`}
          aria-label={`Select ${quote.name}`}
        >
          {selectedSupplier.id === quote.id && <Check size={11} />}
        </button>
      ),
    },
    {
      key: 'name',
      header: 'Supplier',
      render: (quote) => (
        <div>
          <div className="flex items-center gap-1.5">
            <p className="text-xs font-bold text-navy">{quote.name}</p>
            {quote.recommended && <Badge tone="success"><Sparkles size={9} /> Recommended</Badge>}
          </div>
          <p className="text-[10px] text-slate-400">{quote.company} · {quote.location}</p>
        </div>
      ),
    },
    { key: 'price', header: 'Price', render: (q) => <span className="text-xs font-semibold text-navy">{formatCurrency(q.price)} <span className="text-[10px] font-normal text-slate-400">/{rateUnit || 'unit'}</span></span> },
    {
      key: 'deliveryDays',
      header: 'Delivery',
      render: (q) => (
        <span className={`inline-flex items-center gap-1 text-xs font-medium ${q.deliveryDays <= 3 ? 'text-success' : q.deliveryDays <= 5 ? 'text-warning' : 'text-slate-500'}`}>
          <Clock size={11} /> {q.deliveryDays} days
        </span>
      ),
    },
    {
      key: 'reliability',
      header: 'Reliability',
      render: (q) => <div className="w-20"><div className="flex items-center justify-between text-[10px]"><span className="font-semibold text-slate-600">{q.reliability}%</span></div><ProgressBar value={q.reliability} tone={q.reliability >= 95 ? 'green' : 'amber'} /></div>,
    },
    { key: 'transportation', header: 'Transport', render: (q) => <span className="text-xs text-slate-500">{formatCurrency(q.transportation)}</span> },
    { key: 'totalCost', header: 'Total est. cost', render: (q) => <span className="text-xs font-bold text-navy">{formatCurrency(q.totalCost)}</span> },
    {
      key: 'score',
      header: 'AI score',
      render: (q) => <Badge tone={q.weightedScore >= 85 ? 'success' : q.weightedScore >= 70 ? 'warning' : 'neutral'}>{q.weightedScore}/100</Badge>,
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (q) => <button onClick={() => setQuoteModal(q)} className="btn-ghost py-1.5 text-[10px]">View quote</button>,
    },
  ];

  return (
    <div className="fade-up">
      <PageHeader
        title="Smart Procurement"
        subtitle="Compare supplier quotes, quantify trade-offs and route purchase decisions for human approval."
        badge={<DemoTag>No live purchases</DemoTag>}
        actions={
          <>
            <button onClick={refreshComparison} disabled={comparing} className="btn-secondary">
              <RefreshCw size={15} className={comparing ? 'animate-spin' : ''} /> Compare Suppliers
            </button>
            <button onClick={openPO} className="btn-secondary"><FileText size={15} /> Generate Purchase Order</button>
            <button onClick={() => setApprovalOpen(true)} className="btn-primary"><ShieldCheck size={15} /> Request Approval</button>
          </>
        }
      />

      <div className="card mb-5 p-4 sm:p-5">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label className="label" htmlFor="proc-material">Material</label>
              <select id="proc-material" value={materialKey} onChange={(e) => changeMaterial(e.target.value)} className="input w-auto py-2 text-xs">
                <option value="cement">Cement</option>
                <option value="steel">Steel</option>
              </select>
            </div>
            <div>
              <label className="label" htmlFor="proc-quantity">Required quantity ({material.unit})</label>
              <input id="proc-quantity" type="number" min="1" value={quantity} onChange={(e) => {
                const raw = e.target.value;
                setQuantity(raw === '' ? '' : String(Math.max(1, Math.floor(Number(raw) || 1))));
                setSelectedId(null);
              }} onBlur={() => setQuantity((value) => String(Math.max(1, Math.round(Number(value) || 1))))} className="input w-32 py-2 text-xs" />
            </div>
            <div className="rounded-lg bg-slate-50 px-3 py-2 ring-1 ring-slate-100">
              <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">Inventory position</p>
              <p className="text-[11px] font-semibold text-slate-600">
                {formatNumber(inventory.find((m) => m.name.toLowerCase() === materialKey)?.available || 0)} {material.unit} available
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2 text-[11px] text-slate-400">
            <Truck size={14} /> Quotes from {quotes.length} demo suppliers
          </div>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { label: 'Lowest Goods Price', value: `${formatCurrency(comparison.cheapest?.price)} / ${rateUnit}`, sub: comparison.cheapest?.name, icon: Wallet, tone: 'bg-emerald-50 text-success' },
          { label: 'Fastest Delivery', value: `${comparison.fastest?.deliveryDays} days`, sub: comparison.fastest?.name, icon: Clock, tone: 'bg-blue-50 text-primary' },
          { label: 'Highest Reliability', value: `${topReliability?.reliability ?? '—'}%`, sub: topReliability?.name, icon: BadgeCheck, tone: 'bg-violet-50 text-violet-600' },
          { label: 'Recommended Total', value: formatCurrency(recommended?.totalCost, true), sub: `${recommended?.name} · ${recommended?.weightedScore}/100 score`, icon: Sparkles, tone: 'bg-amber-50 text-warning' },
        ].map((stat) => {
          const Icon = stat.icon;
          return (
            <div key={stat.label} className="card p-4">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">{stat.label}</p>
                  <p className="mt-1 truncate text-base font-extrabold text-navy">{stat.value}</p>
                  <p className="truncate text-[10px] text-slate-400">{stat.sub}</p>
                </div>
                <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-lg ${stat.tone}`}><Icon size={15} /></span>
              </div>
            </div>
          );
        })}
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-12">
        <div className="xl:col-span-8">
          <div className="card overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 p-4">
              <div>
                <h2 className="text-sm font-bold text-navy">Supplier Comparison</h2>
                <p className="mt-0.5 text-[11px] text-slate-500">{formatNumber(effectiveQuantity)} {material.unit} of {material.label} · all costs in ₹</p>
              </div>
              <Badge tone="info">Weighted model: price 45% · delivery 25% · reliability 30%</Badge>
            </div>
            {comparing ? (
              <LoadingState label="Refreshing supplier comparison…" description="Re-scoring demo quotes for the selected quantity." />
            ) : (
              <DataTable columns={columns} rows={comparison.ranked} />
            )}
            <div className="flex flex-col gap-2 border-t border-slate-100 bg-slate-50/50 p-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-center gap-2 text-[11px] text-slate-500">
                <CheckCircle2 size={14} className="text-success" />
                Selected: <strong className="text-navy">{selectedSupplier?.name}</strong> · {formatCurrency(selectedSupplier?.totalCost)} total
              </div>
              <div className="flex gap-2">
                <button onClick={refreshComparison} className="btn-secondary py-2 text-xs"><RefreshCw size={13} /> Compare Suppliers</button>
                <button onClick={openPO} className="btn-primary py-2 text-xs"><FileText size={13} /> Generate PO</button>
              </div>
            </div>
          </div>

          <div className="mt-5 grid gap-5 sm:grid-cols-2">
            <SectionCard title="Supplier Score Comparison" subtitle="Weighted score vs reliability">
              <SupplierScoreChart data={comparison.ranked} height={235} />
            </SectionCard>
            <SectionCard title="Selected Cost Breakdown" subtitle={`${selectedSupplier?.name} · ${formatNumber(effectiveQuantity)} ${material.unit}`}>
              <div className="space-y-2.5">
                {[
                  ['Goods cost', formatCurrency(selectedSupplier?.goodsCost)],
                  ['Transportation', formatCurrency(selectedSupplier?.transportation)],
                  ['Cost per unit', `${formatCurrency(selectedSupplier?.costPerUnit)} / ${rateUnit}`],
                  ['Delivery window', `${selectedSupplier?.deliveryDays} days`],
                  ['Payment terms', selectedSupplier?.paymentTerms],
                ].map(([label, value]) => (
                  <div key={label} className="flex items-center justify-between gap-2 border-b border-slate-50 pb-2 text-[11px] last:border-0">
                    <span className="text-slate-500">{label}</span>
                    <span className="font-semibold text-slate-700">{value}</span>
                  </div>
                ))}
                <div className="rounded-lg bg-navy p-3 text-white">
                  <div className="flex items-center justify-between text-[10px] text-slate-300"><span>Total estimated cost</span><span>Incl. transport</span></div>
                  <p className="mt-1 text-xl font-extrabold">{formatCurrency(selectedSupplier?.totalCost)}</p>
                </div>
              </div>
            </SectionCard>
          </div>
        </div>

        <div className="space-y-4 xl:col-span-4">
          <section className="card overflow-hidden">
            <div className="border-b border-blue-100 bg-blue-50/60 p-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="grid h-8 w-8 place-items-center rounded-lg bg-white text-primary ring-1 ring-blue-100"><Sparkles size={15} /></span>
                  <div>
                    <p className="text-xs font-bold text-navy">AI Recommendation</p>
                    <p className="text-[9px] uppercase tracking-wide text-blue-500">Simulated procurement agent</p>
                  </div>
                </div>
                <DemoTag />
              </div>
            </div>
            <div className="p-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-lg font-extrabold text-navy">{recommended?.name}</p>
                  <p className="text-[11px] text-slate-500">{recommended?.company}</p>
                  <Badge tone="success" className="mt-2"><Star size={10} /> Recommended supplier</Badge>
                </div>
                <div className="relative grid h-16 w-16 place-items-center">
                  <svg viewBox="0 0 36 36" className="h-16 w-16 -rotate-90">
                    <path d="M18 2.5a15.5 15.5 0 1 1 0 31 15.5 15.5 0 0 1 0-31" fill="none" stroke="#E8EDF4" strokeWidth="3" />
                    <path d="M18 2.5a15.5 15.5 0 1 1 0 31 15.5 15.5 0 0 1 0-31" fill="none" stroke="#2563EB" strokeWidth="3" strokeDasharray={`${(recommended?.weightedScore || 0) * 0.974} 100`} strokeLinecap="round" />
                  </svg>
                  <span className="absolute text-sm font-extrabold text-navy">{recommended?.weightedScore}</span>
                </div>
              </div>
              <p className="mt-3 text-[11px] leading-relaxed text-slate-600">
                {recommended?.name} provides the strongest balance of price, reliability and delivery speed. {priceDelta > 0 ? `It costs ${formatCurrency(priceDelta)} more per ${rateUnit} than the cheapest quote` : 'It matches the lowest unit price'} {deliveryGain > 0 ? `but reduces delivery time by ${deliveryGain} days` : 'while maintaining comparable delivery speed'}.
              </p>
              <div className="mt-3 grid grid-cols-3 gap-1.5">
                {[['Price', recommended?.priceScore], ['Delivery', recommended?.deliveryScore], ['Reliability', recommended?.reliability]].map(([label, score]) => (
                  <div key={label} className="rounded-lg bg-slate-50 p-2 text-center">
                    <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">{label}</p>
                    <p className="text-[11px] font-bold text-navy">{score}%</p>
                  </div>
                ))}
              </div>
              <div className="mt-3 space-y-1.5">
                <button onClick={() => { setSelectedId(recommended.id); addToast('success', 'Recommendation selected', `${recommended.name} is now the chosen supplier for this draft.`); }} className="btn-primary w-full py-2 text-xs">
                  <CheckCircle2 size={13} /> Select Recommendation
                </button>
                <button onClick={() => setApprovalOpen(true)} className="btn-secondary w-full py-2 text-xs">
                  <ShieldCheck size={13} /> Request Approval
                </button>
              </div>
              {requested && <p className="mt-2 rounded-lg bg-emerald-50 px-2.5 py-1.5 text-center text-[10px] font-semibold text-emerald-700">Approval request sent to Decision Center</p>}
            </div>
          </section>

          <SectionCard title="Procurement Guidance" subtitle="Demo decision rules">
            <div className="space-y-2.5">
              {[
                { icon: Target, title: 'Prevent excess purchase', detail: 'Procure only after inventory and recovery options are evaluated.' },
                { icon: Truck, title: 'Balance urgency and cost', detail: 'Fastest delivery is not always the lowest total cost.' },
                { icon: ShieldCheck, title: 'Human approval required', detail: 'No order is placed automatically in this prototype.' },
              ].map((item) => {
                const Icon = item.icon;
                return (
                  <div key={item.title} className="flex gap-2.5 rounded-lg border border-slate-100 p-2.5">
                    <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-slate-100 text-slate-500"><Icon size={13} /></span>
                    <div>
                      <p className="text-[11px] font-bold text-navy">{item.title}</p>
                      <p className="text-[10px] leading-relaxed text-slate-500">{item.detail}</p>
                    </div>
                  </div>
                );
              })}
            </div>
            <InfoBanner tone="warning" title="No live purchase">
              Supplier data, scores and purchase orders are simulated. The frontend does not place orders.
            </InfoBanner>
          </SectionCard>
        </div>
      </div>

      <Modal
        open={Boolean(quoteModal)}
        onClose={() => setQuoteModal(null)}
        title={quoteModal ? `${quoteModal.name} — Quote Details` : 'Quote Details'}
        subtitle="Simulated supplier quotation"
        footer={
          <>
            <button onClick={() => setQuoteModal(null)} className="btn-secondary text-xs">Close</button>
            <button onClick={() => { setSelectedId(quoteModal.id); setQuoteModal(null); addToast('success', 'Supplier selected', `${quoteModal.name} is selected for the draft purchase.`); }} className="btn-primary text-xs">
              <CheckCircle2 size={14} /> Select Supplier
            </button>
          </>
        }
      >
        {quoteModal && (
          <div className="space-y-4">
            <div className="flex items-center justify-between rounded-xl border border-slate-200 p-4">
              <div>
                <p className="text-sm font-bold text-navy">{quoteModal.company}</p>
                <p className="text-[11px] text-slate-500">{quoteModal.location} · {quoteModal.paymentTerms}</p>
                <div className="mt-1 flex items-center gap-1 text-[11px] text-amber-500">
                  <Star size={12} fill="currentColor" /> {quoteModal.rating} rating
                </div>
              </div>
              <div className="text-right">
                <p className="text-[10px] uppercase tracking-wide text-slate-400">Weighted score</p>
                <p className="text-2xl font-extrabold text-primary">{quoteModal.weightedScore}/100</p>
              </div>
            </div>
            <div className="table-wrap rounded-lg border border-slate-200">
              <table className="table">
                <tbody>
                  {[
                    ['Price', `${formatCurrency(quoteModal.price)} per ${rateUnit}`],
                    ['Delivery time', `${quoteModal.deliveryDays} days`],
                    ['Reliability', `${quoteModal.reliability}%`],
                    ['Transportation', formatCurrency(quoteModal.transportation)],
                    ['Available stock', `${formatNumber(quoteModal.stock)} ${material.unit}`],
                    ['Minimum order', `${formatNumber(quoteModal.minOrder)} ${material.unit}`],
                    ['Goods cost', formatCurrency(quoteModal.goodsCost)],
                    ['Total estimated cost', formatCurrency(quoteModal.totalCost)],
                  ].map(([label, value]) => (
                    <tr key={label}>
                      <td className="td text-xs text-slate-500">{label}</td>
                      <td className="td text-right text-xs font-semibold text-slate-700">{value}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <InfoBanner tone="neutral">Quotes are deterministic demo data and should not be used for real purchasing.</InfoBanner>
          </div>
        )}
      </Modal>

      <Modal
        open={poOpen}
        onClose={() => setPoOpen(false)}
        title="Purchase Order Draft"
        subtitle="Generated locally · no order has been placed"
        size="md"
        footer={
          <>
            <button onClick={() => setPoOpen(false)} className="btn-secondary text-xs">Close</button>
            <button onClick={downloadPO} className="btn-secondary text-xs"><Download size={14} /> Download Draft</button>
            <button onClick={() => { setPoOpen(false); setApprovalOpen(true); }} disabled={requested} className="btn-primary text-xs"><ShieldCheck size={14} /> Request Approval</button>
          </>
        }
      >
        {po && (
          <div className="space-y-4">
            <div className="flex items-start justify-between gap-3 border-b border-slate-100 pb-4">
              <div>
                <p className="text-sm font-bold text-navy">BuildCycle AI</p>
                <p className="text-[11px] text-slate-400">Draft purchase order · DEMO</p>
              </div>
              <div className="text-right">
                <p className="text-xs font-bold text-primary">{po.poNumber}</p>
                <p className="text-[10px] text-slate-400">{new Date(po.date).toLocaleDateString('en-IN')}</p>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-lg bg-slate-50 p-3">
                <p className="text-[9px] font-bold uppercase tracking-wide text-slate-400">Supplier</p>
                <p className="mt-1 text-xs font-semibold text-navy">{po.supplier.name}</p>
                <p className="text-[10px] text-slate-500">{po.supplier.company}</p>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <p className="text-[9px] font-bold uppercase tracking-wide text-slate-400">Delivery</p>
                <p className="mt-1 text-xs font-semibold text-navy">{po.supplier.deliveryDays} days</p>
                <p className="text-[10px] text-slate-500">{po.supplier.paymentTerms}</p>
              </div>
            </div>
            <div className="table-wrap rounded-lg border border-slate-200">
              <table className="table">
                <thead><tr><th className="th">Item</th><th className="th">Qty</th><th className="th">Rate</th><th className="th text-right">Amount</th></tr></thead>
                <tbody>
                  <tr>
                    <td className="td text-xs font-semibold text-navy">{po.material}</td>
                    <td className="td text-xs">{formatNumber(po.quantity)} {material.unit}</td>
                    <td className="td text-xs">{formatCurrency(po.supplier.price)}</td>
                    <td className="td text-right text-xs font-semibold">{formatCurrency(po.supplier.goodsCost)}</td>
                  </tr>
                  <tr>
                    <td className="td text-xs text-slate-500" colSpan={3}>Transportation</td>
                    <td className="td text-right text-xs">{formatCurrency(po.supplier.transportation)}</td>
                  </tr>
                  <tr>
                    <td className="td text-xs font-bold text-navy" colSpan={3}>Total estimated cost</td>
                    <td className="td text-right text-sm font-extrabold text-navy">{formatCurrency(po.supplier.totalCost)}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <InfoBanner tone="warning" title="Draft only">
              This purchase order is a frontend demonstration. It will not be sent to a supplier or create a financial obligation.
            </InfoBanner>
          </div>
        )}
      </Modal>

      <Modal
        open={approvalOpen}
        onClose={() => setApprovalOpen(false)}
        title="Request Purchase Approval"
        subtitle="Route this draft to the Decision Center for a human decision."
        footer={
          <>
            <button onClick={() => setApprovalOpen(false)} className="btn-secondary text-xs">Cancel</button>
            <button onClick={submitApproval} disabled={requested} className="btn-primary text-xs">
              {requested ? 'Already requested' : <><ShieldCheck size={14} /> Submit for Approval</>}
            </button>
          </>
        }
      >
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-200 p-4">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-bold text-navy">{material.label} purchase</p>
              <Badge tone="success">{selectedSupplier?.weightedScore}/100 score</Badge>
            </div>
            <p className="mt-1 text-[11px] text-slate-500">{formatNumber(effectiveQuantity)} {material.unit} from {selectedSupplier?.name} · {selectedSupplier?.company}</p>
            <p className="mt-2 text-sm font-extrabold text-navy">{formatCurrency(selectedSupplier?.totalCost)} <span className="text-[10px] font-normal text-slate-400">estimated total</span></p>
          </div>
          <div>
            <label className="label" htmlFor="approval-note">Note for the approver (optional)</label>
            <textarea id="approval-note" rows={3} value={approvalNote} onChange={(e) => setApprovalNote(e.target.value)} className="input resize-none" placeholder="Urgency, delivery constraints, alternatives considered..." />
          </div>
          <InfoBanner tone="info" title="Human decision required">
            This creates a pending recommendation only. No purchase is executed until a human approves it in the Decision Center.
          </InfoBanner>
        </div>
      </Modal>
    </div>
  );
}
