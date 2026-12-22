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
import { formatCurrency, formatNumber } from '../utils/format';

const materialMeta = {
  cement: { label: 'Cement', unit: 'bags', defaultQty: 460, rate: 350 },
  steel: { label: 'Steel', unit: 'kg', defaultQty: 2000, rate: 62 },
};

function normalizeQuote(q, recId, qty, minTotal, minDays) {
  const totalCost = q.total ?? Math.round((Number(q.price) || 0) * qty + (Number(q.transportCost ?? q.transportation) || 0));
  const deliveryDays = q.leadTimeDays ?? q.deliveryDays ?? null;
  const priceScore = minTotal > 0 ? Math.round((minTotal / Math.max(1, totalCost)) * 100) : null;
  const deliveryScore = minDays > 0 && deliveryDays ? Math.round((minDays / Math.max(1, deliveryDays)) * 100) : null;
  return {
    ...q,
    company: q.location || q.name,
    deliveryDays,
    transportation: q.transportCost ?? q.transportation ?? null,
    goodsCost: q.goodsTotal ?? Math.round((Number(q.price) || 0) * qty),
    totalCost,
    costPerUnit: Math.round((totalCost / Math.max(1, qty)) * 100) / 100,
    weightedScore: q.score ?? q.weightedScore ?? null,
    priceScore,
    deliveryScore,
    stock: q.availableQty ?? null,
    minOrder: q.minOrder ?? null,
    recommended: q.id === recId,
    availableQty: q.availableQty ?? null,
    payment: q.paymentTerms ?? null,
    paymentTerms: q.paymentTerms ?? null,
    rating: q.rating ?? null,
    warranty: q.warranty ?? null,
  };
}

export default function Procurement() {
  const {
    suppliers,
    equipmentQuotations,
    inventory,
    recommendations,
    compareSuppliers,
    addRecommendation,
    loading,
    backendConnected,
    demoMode,
    workspaceReady,
    dbStatus,
    addToast,
  } = useApp();
  const [searchParams] = useSearchParams();
  const materialParam = (searchParams.get('material') || 'cement').toLowerCase();
  const initialMaterial = materialParam.includes('steel') ? 'steel' : 'cement';
  const [materialKey, setMaterialKey] = useState(initialMaterial);
  const [quantity, setQuantity] = useState(() => Math.max(1, Number(searchParams.get('qty')) || materialMeta[initialMaterial].defaultQty));
  const [selectedId, setSelectedId] = useState(null);
  const [comparing, setComparing] = useState(false);
  const [comparisonVersion, setComparisonVersion] = useState(1);
  const [backendComparison, setBackendComparison] = useState(null);
  const [comparisonError, setComparisonError] = useState(null);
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

  useEffect(() => {
    let cancelled = false;
    if (!workspaceReady) {
      setBackendComparison(null);
      setComparisonError(null);
      setComparing(false);
      return () => { cancelled = true; };
    }
    setComparing(true);
    setComparisonError(null);
    compareSuppliers({ material: materialKey, quantity: effectiveQuantity })
      .then((res) => {
        if (!cancelled) setBackendComparison(res);
      })
      .catch((err) => {
        if (!cancelled) {
          setBackendComparison(null);
          setComparisonError(err.message || 'Supplier comparison failed');
        }
      })
      .finally(() => {
        if (!cancelled) setComparing(false);
      });
    return () => { cancelled = true; };
  }, [materialKey, effectiveQuantity, comparisonVersion, compareSuppliers, workspaceReady]);

  const comparison = useMemo(() => {
    const recId = backendComparison?.recommended?.id;
    const rawRanked = backendComparison?.ranked || [];
    const minTotal = rawRanked.length ? Math.min(...rawRanked.map((q) => q.total || 0)) : 0;
    const minDays = rawRanked.length ? Math.min(...rawRanked.map((q) => q.leadTimeDays || 1)) : 1;
    const ranked = rawRanked.map((q) => normalizeQuote(q, recId, effectiveQuantity, minTotal, minDays));
    const recommendedRow = ranked.find((q) => q.id === recId) || ranked[0] || null;
    const cheapestRow = ranked.find((q) => q.id === backendComparison?.cheapest?.id) || recommendedRow;
    const fastestRow = ranked.find((q) => q.id === backendComparison?.fastest?.id) || recommendedRow;
    return {
      ranked,
      recommended: recommendedRow,
      cheapest: cheapestRow,
      fastest: fastestRow,
      quantity: effectiveQuantity,
      unit: material.unit,
    };
  }, [backendComparison, effectiveQuantity, material.unit]);

  const selectedSupplier = comparison.ranked.find((quote) => quote.id === selectedId) || comparison.recommended;
  const recommended = comparison.recommended;
  const requestKey = selectedSupplier
    ? `proc-${materialKey}-${effectiveQuantity}-${selectedSupplier.id}`
    : null;
  const requestTitle = selectedSupplier
    ? `Approve purchase of ${formatNumber(effectiveQuantity)} ${material.unit} of ${material.label} from ${selectedSupplier.name}`
    : null;
  const requested = Boolean(
    requestKey && recommendations.some(
      (rec) => rec.requestKey === requestKey || (requestTitle && rec.title === requestTitle),
    ),
  );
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
    setComparisonError(null);
    try {
      const res = await compareSuppliers({ material: materialKey, quantity: effectiveQuantity });
      setBackendComparison(res);
      setComparisonVersion((v) => v + 1);
      addToast(
        'success',
        demoMode ? 'Simulated supplier quotes compared' : 'Supplier quotes compared',
        demoMode
          ? 'Ranked within the offline Demo Mode synthetic dataset.'
          : 'Ranked by the FastAPI procurement optimizer and computation recorded.',
      );
    } catch (err) {
      setBackendComparison(null);
      setComparisonError(err.message || 'Supplier comparison failed');
      addToast('error', 'Comparison failed', err.message);
    } finally {
      setComparing(false);
    }
  };

  const openPO = () => {
    if (!selectedSupplier) {
      addToast('error', 'No supplier selected', 'Choose a supplier before generating a purchase order.');
      return;
    }
    const draft = {
      poNumber: `PO-BC-${Date.now().toString().slice(-6)}`,
      date: new Date().toISOString(),
      supplier: selectedSupplier,
      material: material.label,
      quantity: effectiveQuantity,
      unit: material.unit,
    };
    setPo(draft);
    setPoOpen(true);
  };

  const downloadPO = () => {
    if (!po) return;
    const lines = [
      'Nexus Cycle AI — Purchase Order Draft (Human Sign-off Required)',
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
      'Status: DRAFT — Pending human approval in Decision Center.',
    ];
    const blob = new Blob([lines.join('\n')], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${po.poNumber.toLowerCase()}-draft.txt`;
    link.click();
    URL.revokeObjectURL(url);
    addToast('info', 'PO draft downloaded', 'Saved locally for human review.');
  };

  const submitApproval = async () => {
    if (!selectedSupplier) {
      addToast('error', 'No supplier selected', 'Choose a supplier before requesting approval.');
      return;
    }
    if (requested) {
      addToast('info', 'Approval already requested', 'This purchase is already in the Decision Center.');
      return;
    }
    const note = approvalNote.trim();
    try {
      // No self-certified PASS gates: commercial and technical safety gates require
      // recorded evidence and human approval before any purchase can be cleared.
      await addRecommendation({
        title: requestTitle,
        agent: demoMode ? 'Demo Procurement Optimization Agent (SIMULATED)' : 'Procurement Optimization Agent',
        type: 'Procurement',
        explanation: `${material.label} procurement is proposed through ${selectedSupplier.company}. ${demoMode ? 'Simulated demo' : 'Backend'} optimization ranks this supplier at ${selectedSupplier.weightedScore ?? 'n/a'}/100 after price, delivery time and reliability are considered. Commercial and technical gates remain unverified until human approval and stored evidence are provided.${note ? ` Approver note: ${note}` : ''}`,
        supportingData: [
          `Price: ${formatCurrency(selectedSupplier.price)}/${rateUnit || 'unit'}`,
          `Delivery: ${selectedSupplier.deliveryDays ?? 'unknown'} days`,
          `Reliability: ${selectedSupplier.reliability ?? 'unknown'}%`,
          `Total estimated: ${formatCurrency(selectedSupplier.totalCost)}`,
          ...(note ? [`Requester note: ${note}`] : []),
        ],
        confidence: selectedSupplier.weightedScore != null ? Math.min(96, Math.round(selectedSupplier.weightedScore + 2)) : 0,
        risk: (selectedSupplier.deliveryDays ?? 0) > 5 ? 'Medium' : 'Low',
        assumptions: [
          'Supplier stock is available at the quoted price (unverified)',
          'Transport estimate is valid for the site route (unverified)',
          'Quantity is within the project requirement (unverified)',
        ],
        impact: `${formatCurrency(selectedSupplier.totalCost)} estimated purchase value`,
        requestKey,
        gates: {},
        simulated: demoMode,
      });
      addToast(
        'success',
        demoMode ? 'Simulated approval requested' : 'Approval requested',
        demoMode
          ? 'Draft recommendation added to the offline Demo Mode Decision Center. No purchase is authorised.'
          : 'Pending recommendation created in Decision Center. No purchase is executed without human approval.',
      );
      setApprovalOpen(false);
      setPoOpen(false);
      setApprovalNote('');
    } catch {
      // Error toast is raised by addRecommendation; keep the modal open for correction.
    }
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
        subtitle={demoMode
          ? 'Compare simulated supplier quotes in the offline Demo Mode dataset and route draft requests to the Demo Decision Center.'
          : 'Compare supplier quotes via the FastAPI procurement optimizer and route purchase requests to the Decision Center.'}
        badge={
          <DemoTag tone={demoMode ? 'violet' : loading ? 'violet' : backendConnected ? 'emerald' : 'danger'}>
            {demoMode ? 'Demo Mode · Simulated Quotes' : loading ? 'Connecting…' : backendConnected ? 'Backend Procurement API' : 'Offline'}
          </DemoTag>
        }
        actions={
          <>
            <button onClick={refreshComparison} disabled={comparing || !workspaceReady} className="btn-secondary">
              <RefreshCw size={15} className={comparing ? 'animate-spin' : ''} /> Compare Suppliers
            </button>
            <button onClick={openPO} disabled={!selectedSupplier} className="btn-secondary"><FileText size={15} /> Generate Purchase Order</button>
            <button onClick={() => setApprovalOpen(true)} disabled={!selectedSupplier || requested} className="btn-primary"><ShieldCheck size={15} /> Request Approval</button>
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
            <Truck size={14} /> {quotes.length} supplier quotes · {equipmentQuotations.length} equipment RFQ {demoMode ? 'in demo dataset' : 'in backend'}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { label: 'Lowest Goods Price', value: comparison.cheapest ? `${formatCurrency(comparison.cheapest.price)} / ${rateUnit}` : '—', sub: comparison.cheapest?.name || (comparing ? 'Comparing…' : 'No quotes'), icon: Wallet, tone: 'bg-emerald-50 text-success' },
          { label: 'Fastest Delivery', value: comparison.fastest?.deliveryDays != null ? `${comparison.fastest.deliveryDays} days` : '—', sub: comparison.fastest?.name || (comparing ? 'Comparing…' : 'No quotes'), icon: Clock, tone: 'bg-blue-50 text-primary' },
          { label: 'Highest Reliability', value: topReliability?.reliability != null ? `${topReliability.reliability}%` : '—', sub: topReliability?.name || (comparing ? 'Comparing…' : 'No quotes'), icon: BadgeCheck, tone: 'bg-violet-50 text-violet-600' },
          { label: 'Recommended Total', value: recommended ? formatCurrency(recommended.totalCost, true) : '—', sub: recommended ? `${recommended.name} · ${recommended.weightedScore ?? 'n/a'}/100 score` : (comparing ? 'Comparing…' : 'No quotes'), icon: Sparkles, tone: 'bg-amber-50 text-warning' },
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
              <Badge tone="info">Weighted model: price 45% · delivery 30% · reliability 25%</Badge>
            </div>
            {comparing ? (
              <LoadingState
                label={demoMode ? 'Comparing simulated supplier quotes…' : 'Comparing supplier quotes in FastAPI…'}
                description="Calculating weighted total landed cost, lead time & reliability."
              />
            ) : comparisonError ? (
              <InfoBanner tone="danger" title="Comparison unavailable">{comparisonError}</InfoBanner>
            ) : comparison.ranked.length === 0 ? (
              <InfoBanner tone="warning" title="No supplier quotations found">
                {demoMode
                  ? 'The offline Demo Mode dataset has no quotations for this material.'
                  : `No live supplier quotations were returned for ${material.label}. No quotes are fabricated in Live Mode.`}
              </InfoBanner>
            ) : (
              <DataTable columns={columns} rows={comparison.ranked} />
            )}
            <div className="flex flex-col gap-2 border-t border-slate-100 bg-slate-50/50 p-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-center gap-2 text-[11px] text-slate-500">
                <CheckCircle2 size={14} className={selectedSupplier ? 'text-success' : 'text-slate-300'} />
                {selectedSupplier
                  ? <>Selected: <strong className="text-navy">{selectedSupplier.name}</strong> · {formatCurrency(selectedSupplier.totalCost)} total</>
                  : 'No supplier selected'}
              </div>
              <div className="flex gap-2">
                <button onClick={refreshComparison} disabled={comparing || !workspaceReady} className="btn-secondary py-2 text-xs"><RefreshCw size={13} /> Compare Suppliers</button>
                <button onClick={openPO} disabled={!selectedSupplier} className="btn-primary py-2 text-xs"><FileText size={13} /> Generate PO</button>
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
                  ['Payment terms', selectedSupplier?.paymentTerms || 'Not provided'],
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
                    <p className="text-[9px] uppercase tracking-wide text-blue-500">{demoMode ? 'Simulated demo optimizer' : 'FastAPI procurement optimizer'}</p>
                  </div>
                </div>
                <DemoTag tone={demoMode ? 'violet' : 'emerald'}>{demoMode ? 'Simulated · Demo' : dbStatus.liveTag}</DemoTag>
              </div>
            </div>
            <div className="p-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-lg font-extrabold text-navy">{recommended?.name || 'No recommendation'}</p>
                  <p className="text-[11px] text-slate-500">{recommended?.company || (comparing ? 'Comparing supplier quotes…' : 'No quotations available')}</p>
                  {recommended && <Badge tone="success" className="mt-2"><Star size={10} /> Recommended supplier</Badge>}
                </div>
                <div className="relative grid h-16 w-16 place-items-center">
                  <svg viewBox="0 0 36 36" className="h-16 w-16 -rotate-90">
                    <path d="M18 2.5a15.5 15.5 0 1 1 0 31 15.5 15.5 0 0 1 0-31" fill="none" stroke="#E8EDF4" strokeWidth="3" />
                    <path d="M18 2.5a15.5 15.5 0 1 1 0 31 15.5 15.5 0 0 1 0-31" fill="none" stroke="#2563EB" strokeWidth="3" strokeDasharray={`${(recommended?.weightedScore || 0) * 0.974} 100`} strokeLinecap="round" />
                  </svg>
                  <span className="absolute text-sm font-extrabold text-navy">{recommended?.weightedScore ?? '—'}</span>
                </div>
              </div>
              {recommended ? (
                <p className="mt-3 text-[11px] leading-relaxed text-slate-600">
                  {recommended.name} provides the strongest balance of price, reliability and delivery speed. {priceDelta > 0 ? `It costs ${formatCurrency(priceDelta)} more per ${rateUnit} than the cheapest quote` : 'It matches the lowest unit price'} {deliveryGain > 0 ? `but reduces delivery time by ${deliveryGain} days` : 'while maintaining comparable delivery speed'}.
                </p>
              ) : (
                <p className="mt-3 text-[11px] leading-relaxed text-slate-500">{comparisonError || 'No supplier recommendation is available for this material.'}</p>
              )}
              <div className="mt-3 grid grid-cols-3 gap-1.5">
                {[['Price', recommended?.priceScore], ['Delivery', recommended?.deliveryScore], ['Reliability', recommended?.reliability]].map(([label, score]) => (
                  <div key={label} className="rounded-lg bg-slate-50 p-2 text-center">
                    <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">{label}</p>
                    <p className="text-[11px] font-bold text-navy">{score != null ? `${score}%` : '—'}</p>
                  </div>
                ))}
              </div>
              <div className="mt-3 space-y-1.5">
                <button onClick={() => { if (!recommended) return; setSelectedId(recommended.id); addToast('success', demoMode ? 'Simulated supplier selected' : 'Supplier selected', `${recommended.name} is now the chosen supplier for this draft.`); }} disabled={!recommended} className="btn-primary w-full py-2 text-xs">
                  <CheckCircle2 size={13} /> Select Recommendation
                </button>
                <button onClick={() => setApprovalOpen(true)} disabled={!selectedSupplier || requested} className="btn-secondary w-full py-2 text-xs">
                  <ShieldCheck size={13} /> Request Approval
                </button>
              </div>
              {requested && <p className="mt-2 rounded-lg bg-slate-50 px-2.5 py-1.5 text-center text-[10px] font-semibold text-slate-600">Approval request recorded in Decision Center</p>}
            </div>
          </section>

      <SectionCard title="Procurement Guidance" subtitle="Decision rules">
        <div className="space-y-2.5">
          {[
            { icon: Target, title: 'Prevent excess purchase', detail: 'Procure only after inventory and recovery options are evaluated.' },
            { icon: Truck, title: 'Balance urgency and cost', detail: 'Fastest delivery is not always the lowest total cost.' },
            { icon: ShieldCheck, title: 'Human approval required', detail: 'No order is executed without human sign-off in Decision Center.' },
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
        <InfoBanner tone={demoMode ? 'warning' : 'info'} title={demoMode ? 'Demo Mode · Simulated Comparison' : 'FastAPI Comparison Active'}>
          {demoMode
            ? 'Supplier quotes are ranked locally from the offline synthetic Demo Mode dataset. No production quotations are used or modified.'
            : 'Supplier quotes are ranked via POST /api/v1/suppliers/compare and require human approval in the Decision Center. Safety gates are never self-certified.'}
        </InfoBanner>
      </SectionCard>
        </div>
      </div>

      <Modal
        open={Boolean(quoteModal)}
        onClose={() => setQuoteModal(null)}
        title={quoteModal ? `${quoteModal.name} — Quote Details` : 'Quote Details'}
        subtitle={demoMode ? 'Simulated quotation from the offline Demo Mode dataset' : 'Supplier quotation ranked by FastAPI backend'}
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
                <p className="text-[11px] text-slate-500">{quoteModal.location} · {quoteModal.paymentTerms || 'Terms not stated'}</p>
                {quoteModal.rating != null && (
                  <div className="mt-1 flex items-center gap-1 text-[11px] text-amber-500">
                    <Star size={12} fill="currentColor" /> {quoteModal.rating} rating
                  </div>
                )}
              </div>
              <div className="text-right">
                <p className="text-[10px] uppercase tracking-wide text-slate-400">Weighted score</p>
                <p className="text-2xl font-extrabold text-primary">{quoteModal.weightedScore ?? '—'}{quoteModal.weightedScore != null ? '/100' : ''}</p>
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
                    ['Available stock', quoteModal.stock != null ? `${formatNumber(quoteModal.stock)} ${material.unit}` : 'Not provided'],
                    ['Minimum order', quoteModal.minOrder != null ? `${formatNumber(quoteModal.minOrder)} ${material.unit}` : 'Not provided'],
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
            <InfoBanner tone={demoMode ? 'warning' : 'neutral'}>
              {demoMode
                ? 'Simulated Demo Mode quotation. Any approval request stays offline in the synthetic dataset.'
                : 'Purchase approvals are routed to the Decision Center for human sign-off before ordering.'}
            </InfoBanner>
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
                <p className="text-sm font-bold text-navy">Nexus Cycle AI</p>
                <p className="text-[11px] text-slate-400">Draft purchase order · Pending Approval</p>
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
