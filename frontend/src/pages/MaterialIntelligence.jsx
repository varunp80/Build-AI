import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  Box,
  CheckCircle2,
  FileSpreadsheet,
  Layers,
  Loader2,
  PackagePlus,
  Pencil,
  Plus,
  Search,
  Sparkles,
  UploadCloud,
  Wallet,
  X,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import Badge, { statusTone } from '../components/Badge';
import DataTable from '../components/DataTable';
import Modal from '../components/Modal';
import { SectionCard, DemoTag, InfoBanner, ProgressBar, EmptyState, LoadingState } from '../components/Ui';
import { DonutChart, DonutLegend } from '../components/Charts';
import { formatCurrency, formatNumber } from '../utils/format';

const categories = ['Binder', 'Reinforcement', 'Aggregate', 'Masonry', 'General'];
const units = ['bags', 'kg', 'tons', 'nos', 'sq. ft.', 'litres'];
const emptyMaterial = { name: '', category: 'Binder', unit: 'bags', required: '', available: '', rate: '', grade: '', supplier: '', location: 'Central Store', reorderLevel: '' };

export default function MaterialIntelligence() {
  const {
    inventory,
    updateInventory,
    addInventoryMaterial,
    calculateMaterials,
    getHistoricalAnalysis,
    backendConnected,
    addToast,
  } = useApp();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('all');

  // Jump straight to a material when arriving from an alert or global search.
  useEffect(() => {
    const material = searchParams.get('material');
    if (material) {
      setSearch(material);
      const match = inventory.find((item) => item.name.toLowerCase().includes(material.toLowerCase()));
      if (match) setAnalysisMaterialId(match.id);
    }
    // React only to URL changes; inventory lookups should not reset a user's search.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  const [updateOpen, setUpdateOpen] = useState(false);
  const [updateTargetId, setUpdateTargetId] = useState(inventory[0]?.id || '');
  const [updateQty, setUpdateQty] = useState(inventory[0]?.available ?? 0);
  const [updateReserved, setUpdateReserved] = useState(inventory[0]?.reserved ?? 0);
  const [updateLeftover, setUpdateLeftover] = useState(inventory[0]?.leftover ?? 0);
  const [updateNote, setUpdateNote] = useState('');

  const [addOpen, setAddOpen] = useState(false);
  const [newMaterial, setNewMaterial] = useState(emptyMaterial);
  const [formErrors, setFormErrors] = useState({});

  const [boqOpen, setBoqOpen] = useState(false);
  const [boqFile, setBoqFile] = useState(null);
  const [parsing, setParsing] = useState(false);
  const [parsedRows, setParsedRows] = useState([]);

  const [analysisOpen, setAnalysisOpen] = useState(false);
  const [analysisMaterialId, setAnalysisMaterialId] = useState('mat-cement');
  const [analysisArea, setAnalysisArea] = useState(2500);
  const [analysisRequired, setAnalysisRequired] = useState('');
  const [useStoreStock, setUseStoreStock] = useState(false);
  const [analysing, setAnalysing] = useState(false);
  const [analysis, setAnalysis] = useState(null);

  const selectedUpdateMaterial = inventory.find((m) => m.id === updateTargetId);
  const selectedAnalysisMaterial = inventory.find((m) => m.id === analysisMaterialId) || inventory[0];

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    return inventory.filter((material) => {
      const matchesSearch = !term || `${material.name} ${material.grade} ${material.supplier} ${material.location}`.toLowerCase().includes(term);
      const matchesCategory = category === 'all' || material.category === category;
      return matchesSearch && matchesCategory;
    });
  }, [inventory, search, category]);

  const requiredValue = inventory.reduce((sum, m) => sum + m.required * m.rate, 0);
  const inventoryValue = inventory.reduce((sum, m) => sum + m.available * m.rate, 0);
  const shortageCount = inventory.filter((m) => m.required > m.available).length;
  const criticalCount = inventory.filter((m) => m.required > 0 && m.available / m.required < 0.1).length;

  const valueData = useMemo(() => {
    const grouped = new Map();
    inventory.forEach((material) => {
      const val = (Number(material.available) || 0) * (Number(material.rate) || 0);
      grouped.set(material.name, (grouped.get(material.name) || 0) + val);
    });
    return Array.from(grouped.entries()).map(([name, val]) => ({
      name,
      value: Math.round(val / 100) / 10,
    }));
  }, [inventory]);

  const openUpdate = (material) => {
    const target = material || inventory[0];
    if (!target) {
      addToast('info', 'No inventory yet', 'Add a material before updating stock.');
      return;
    }
    setUpdateTargetId(target.id);
    setUpdateQty(target.available);
    setUpdateReserved(target.reserved ?? 0);
    setUpdateLeftover(target.leftover ?? 0);
    setUpdateNote('');
    setUpdateOpen(true);
  };

  const handleUpdate = async (e) => {
    e.preventDefault();
    if (updateQty === '' || Number(updateQty) < 0 || Number(updateReserved) < 0 || Number(updateLeftover) < 0) {
      addToast('error', 'Invalid quantity', 'Inventory quantities cannot be negative.');
      return;
    }
    await updateInventory(updateTargetId, {
      available: Number(updateQty),
      reserved: Number(updateReserved),
      leftover: Number(updateLeftover),
      note: updateNote,
    });
    setUpdateOpen(false);
  };

  const handleAdd = (e) => {
    e.preventDefault();
    const errors = {};
    if (!newMaterial.name.trim()) errors.name = 'Material name is required.';
    if (!newMaterial.unit) errors.unit = 'Unit is required.';
    if (newMaterial.required === '' || Number(newMaterial.required) < 0) errors.required = 'Enter a valid required quantity.';
    if (newMaterial.available === '' || Number(newMaterial.available) < 0) errors.available = 'Enter a valid available quantity.';
    if (!newMaterial.rate || Number(newMaterial.rate) < 0) errors.rate = 'Enter a valid rate.';
    if (!errors.name && inventory.some((item) => item.name.trim().toLowerCase() === newMaterial.name.trim().toLowerCase())) {
      errors.name = 'A material with this name already exists. Update its stock instead.';
    }
    setFormErrors(errors);
    if (Object.keys(errors).length > 0) return;
    addInventoryMaterial({
      ...newMaterial,
      required: Number(newMaterial.required),
      available: Number(newMaterial.available),
      rate: Number(newMaterial.rate),
      reorderLevel: Number(newMaterial.reorderLevel) || Math.round(Number(newMaterial.required) * 0.1),
    });
    setAddOpen(false);
    setNewMaterial(emptyMaterial);
  };

  const startBOQ = () => {
    setBoqOpen(true);
    setBoqFile(null);
    setParsedRows([]);
    setParsing(false);
  };

  const handleBOQFile = async (file) => {
    if (!file) return;
    setBoqFile(file);
    setParsing(true);
    try {
      const text = await file.text();
      const lines = text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
      const parsed = [];
      for (const line of lines.slice(1)) {
        const cols = line.split(',').map((c) => c.trim().replace(/^"|"$/g, ''));
        if (!cols[0]) continue;
        const qty = Number(cols[1]);
        const match = inventory.find((m) => m.name.toLowerCase() === cols[0].toLowerCase());
        if (Number.isFinite(qty) && qty > 0) {
          parsed.push({
            id: match?.id || null,
            name: cols[0],
            unit: cols[2] || match?.unit || 'bags',
            quantity: qty,
            wastage: 3,
          });
        }
      }
      setParsedRows(parsed);
      addToast('info', 'BOQ CSV read', `${parsed.length} material lines parsed from ${file.name}.`);
    } catch {
      addToast('error', 'BOQ parse failed', 'Provide a UTF-8 CSV with columns: Material,Required,Unit.');
    } finally {
      setParsing(false);
    }
  };

  const importBOQ = async () => {
    for (const row of parsedRows) {
      if (row.id) {
        await updateInventory(row.id, { required: row.quantity }, { silent: true });
      } else {
        await addInventoryMaterial({ name: row.name, unit: row.unit, required: row.quantity, available: 0, rate: 0 });
      }
    }
    setBoqOpen(false);
    addToast('success', 'BOQ imported to SQLite', `${parsedRows.length} requirement lines persisted.`);
  };

  const executeBackendCalc = async (target, area, reqOverride, includeStore) => {
    setAnalysing(true);
    setAnalysis(null);
    try {
      const explicitReq = reqOverride !== '' && reqOverride !== null && reqOverride !== undefined
        ? Number(reqOverride)
        : undefined;
      const [calcRes, histRes] = await Promise.all([
        calculateMaterials({
          area: Number(area),
          useStoreStock: Boolean(includeStore),
          items: [{ name: target.name, required: explicitReq, unit: target.unit, rate: target.rate }],
        }),
        getHistoricalAnalysis({ area: Number(area), constructionType: 'Residential' }),
      ]);
      const line = calcRes.items?.[0];
      if (!line) throw new Error('Backend returned empty calculation result');
      setAnalysis({
        estimate: line.required,
        available: line.usableLeftover,
        availableLeftover: line.availableLeftover,
        additional: line.recommendedNewPurchase,
        unit: line.unit,
        confidence: histRes.confidence || 91,
        costImpact: line.estimatedPurchaseCost,
        estimatedSavings: line.estimatedSavings,
        gateWarnings: line.gateWarnings || [],
        breakdown: [
          { label: 'Required quantity', value: `${formatNumber(line.required)} ${line.unit}` },
          { label: 'SQLite leftover stock', value: `${formatNumber(line.availableLeftover)} ${line.unit}` },
          { label: 'Verified leftover (G1/G4 pass)', value: `${formatNumber(line.verifiedLeftover)} ${line.unit}` },
          { label: 'Usable stock deducted', value: `${formatNumber(line.usableLeftover)} ${line.unit}` },
          { label: 'Recommended new purchase', value: `${formatNumber(line.recommendedNewPurchase)} ${line.unit}` },
        ],
        historicalUsed: histRes.comparableProjects || [],
        assumptions: [
          'Calculated server-side by POST /api/v1/materials/calculate against Dev 1 SQLite records.',
          ...(line.gateWarnings?.length ? line.gateWarnings : ['All available leftover lots passed safety gate checks or were itemized.']),
        ],
      });
    } catch (err) {
      addToast('error', 'Calculation failed', err.message);
    } finally {
      setAnalysing(false);
    }
  };

  const openAnalysis = async (material) => {
    const target = material || selectedAnalysisMaterial;
    const area = Number(analysisArea);
    if (!target) {
      addToast('info', 'No inventory yet', 'Add a material before running a requirement analysis.');
      return;
    }
    if (!area || area <= 0) {
      addToast('error', 'Enter a valid area', 'Analysis area must be greater than zero.');
      return;
    }
    const defaultReq = target.required ? String(target.required) : '';
    setAnalysisMaterialId(target.id);
    setAnalysisRequired(defaultReq);
    setAnalysisOpen(true);
    await executeBackendCalc(target, area, defaultReq, useStoreStock);
  };

  const rerunAnalysis = async () => {
    const area = Number(analysisArea);
    if (!selectedAnalysisMaterial) {
      addToast('info', 'No material selected', 'Choose a material before re-running the analysis.');
      return;
    }
    if (!area || area <= 0) {
      addToast('error', 'Enter a valid area', 'Analysis area must be greater than zero.');
      return;
    }
    await executeBackendCalc(selectedAnalysisMaterial, area, analysisRequired, useStoreStock);
  };

  const columns = [
    {
      key: 'name',
      header: 'Material',
      render: (m) => (
        <div className="flex items-center gap-2.5">
          <span className="grid h-8 w-8 place-items-center rounded-lg bg-slate-100 text-slate-500"><Box size={14} /></span>
          <div>
            <p className="text-xs font-bold text-navy">{m.name}</p>
            <p className="text-[10px] text-slate-400">{m.grade}</p>
          </div>
        </div>
      ),
    },
    { key: 'category', header: 'Category', render: (m) => <span className="text-[11px] text-slate-500">{m.category}</span> },
    { key: 'required', header: 'Required', render: (m) => <span className="text-xs font-medium text-slate-700">{formatNumber(m.required)} <span className="text-[10px] text-slate-400">{m.unit}</span></span> },
    { key: 'available', header: 'Available', render: (m) => <span className="text-xs font-semibold text-navy">{formatNumber(m.available)} <span className="text-[10px] font-normal text-slate-400">{m.unit}</span></span> },
    {
      key: 'shortage',
      header: 'Shortage',
      render: (m) => {
        const shortage = Math.max(0, m.required - m.available);
        return shortage > 0
          ? <Badge tone={m.available / m.required < 0.1 ? 'danger' : 'warning'}>{formatNumber(shortage)} {m.unit}</Badge>
          : <Badge tone="success">Covered</Badge>;
      },
    },
    {
      key: 'coverage',
      header: 'Coverage',
      render: (m) => {
        const coverage = m.required ? Math.min(100, Math.round((m.available / m.required) * 100)) : 0;
        return <div className="w-20"><ProgressBar value={coverage} tone={coverage < 10 ? 'red' : coverage < 50 ? 'amber' : 'green'} /><p className="mt-1 text-right text-[9px] text-slate-400">{coverage}%</p></div>;
      },
    },
    { key: 'rate', header: 'Rate', align: 'right', render: (m) => <span className="text-xs text-slate-600">{formatCurrency(m.rate)}</span> },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (m) => (
        <div className="flex justify-end gap-1">
          <button onClick={() => openUpdate(m)} className="btn-ghost p-2" aria-label={`Update ${m.name}`}><Pencil size={13} /></button>
          <button onClick={() => openAnalysis(m)} className="btn-secondary py-1.5 text-[10px]">Analyse</button>
        </div>
      ),
    },
  ];

  return (
    <div className="fade-up">
      <PageHeader
        title="Material Intelligence"
        subtitle="Track requirements, inventory and purchase gaps calculated by the FastAPI SQLite engine."
        badge={<DemoTag tone={backendConnected ? 'emerald' : 'danger'}>{backendConnected ? 'SQLite Requirement Engine' : 'Offline'}</DemoTag>}
        actions={
          <>
            <button onClick={() => setAddOpen(true)} className="btn-secondary"><Plus size={15} /> Add Material</button>
            <button onClick={() => openUpdate()} className="btn-secondary"><PackagePlus size={15} /> Update Inventory</button>
            <button onClick={startBOQ} className="btn-secondary"><UploadCloud size={15} /> Upload BOQ</button>
            <button onClick={() => openAnalysis(inventory[0])} className="btn-primary"><Sparkles size={15} /> Analyse Requirements</button>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { label: 'Materials Tracked', value: inventory.length, sub: `${categories.length - 1} material categories`, icon: Layers, tone: 'bg-blue-50 text-primary' },
          { label: 'Requirement Value', value: formatCurrency(requiredValue, true), sub: 'Based on current project requirements', icon: Wallet, tone: 'bg-violet-50 text-violet-600' },
          { label: 'Inventory Value', value: formatCurrency(inventoryValue, true), sub: 'Available stock at recorded rates', icon: Box, tone: 'bg-emerald-50 text-success' },
          { label: 'Critical Shortages', value: criticalCount, sub: `${shortageCount} materials below requirement`, icon: AlertTriangle, tone: 'bg-red-50 text-danger' },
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

      <div className="mt-5 card">
        <div className="flex flex-col gap-3 border-b border-slate-100 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-sm font-bold text-navy">Material Inventory & Requirements</h2>
            <p className="mt-0.5 text-[11px] text-slate-500">Project Beta requirement basis · 2,500 sq. ft.</p>
          </div>
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
            <div className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 sm:w-60">
              <Search size={14} className="text-slate-400" />
              <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search inventory..." className="w-full bg-transparent text-xs focus:outline-none" />
              {search && <button onClick={() => setSearch('')} aria-label="Clear material search"><X size={12} className="text-slate-400" /></button>}
            </div>
            <select value={category} onChange={(e) => setCategory(e.target.value)} className="input w-auto py-2 text-xs" aria-label="Filter by category">
              <option value="all">All categories</option>
              {categories.map((item) => <option key={item}>{item}</option>)}
            </select>
          </div>
        </div>
        {filtered.length === 0 ? (
          <EmptyState icon={Box} title="No materials match" description="Try clearing the category filter or adding a new material." action={<button onClick={() => { setSearch(''); setCategory('all'); }} className="btn-secondary text-xs">Clear filters</button>} />
        ) : (
          <DataTable columns={columns} rows={filtered} />
        )}
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-12">
        <SectionCard className="xl:col-span-5" title="Inventory Value Mix" subtitle="Available stock value by material · ₹ thousands">
          <DonutChart data={valueData} height={210} unit="K" centerLabel="Total value" centerValue={formatCurrency(inventoryValue, true)} />
          <DonutLegend data={valueData} unit="K" />
        </SectionCard>

        <SectionCard
          className="xl:col-span-4"
          title="Stock Coverage"
          subtitle="Available quantity vs project requirement"
          action={<Badge tone="danger">{criticalCount} critical</Badge>}
        >
          <div className="space-y-3.5">
            {inventory.slice(0, 5).map((material) => {
              const coverage = material.required ? Math.min(100, Math.round((material.available / material.required) * 100)) : 0;
              return (
                <div key={material.id}>
                  <div className="mb-1 flex items-center justify-between gap-2 text-[11px]">
                    <span className="font-medium text-slate-600">{material.name}</span>
                    <span className={`font-bold ${coverage < 10 ? 'text-danger' : coverage < 50 ? 'text-warning' : 'text-success'}`}>{coverage}%</span>
                  </div>
                  <ProgressBar value={coverage} tone={coverage < 10 ? 'red' : coverage < 50 ? 'amber' : 'green'} />
                  <p className="mt-1 text-[9px] text-slate-400">{formatNumber(material.available)} {material.unit} available · {formatNumber(material.required)} required</p>
                </div>
              );
            })}
          </div>
        </SectionCard>

        <SectionCard
          className="xl:col-span-3"
          title="Action Queue"
          subtitle="Suggested next steps"
          bodyClassName="pt-3"
        >
          <div className="space-y-2">
            {[
              { label: 'Analyse cement requirement', action: () => openAnalysis(inventory[0]), tone: 'text-primary bg-blue-50' },
              { label: 'Update steel stock', action: () => openUpdate(inventory[1]), tone: 'text-violet-600 bg-violet-50' },
              { label: 'Upload revised BOQ', action: startBOQ, tone: 'text-amber-600 bg-amber-50' },
              { label: 'Compare cement suppliers', action: () => navigate('/procurement'), tone: 'text-emerald-600 bg-emerald-50' },
            ].map((item) => (
              <button key={item.label} onClick={item.action} className="flex w-full items-center gap-2.5 rounded-lg border border-slate-100 p-2.5 text-left transition-colors hover:border-slate-200 hover:bg-slate-50">
                <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-lg ${item.tone}`}><ArrowRight size={13} /></span>
                <span className="text-[11px] font-semibold text-slate-600">{item.label}</span>
              </button>
            ))}
          </div>
          <InfoBanner tone="info" title="Live SQLite Inventory">
            Requirement calculations run in FastAPI against verified leftover lots and unreserved store inventory.
          </InfoBanner>
        </SectionCard>
      </div>

      <Modal
        open={updateOpen}
        onClose={() => setUpdateOpen(false)}
        title="Update Inventory"
        subtitle="Record the latest available quantity at site or central store."
        footer={
          <>
            <button onClick={() => setUpdateOpen(false)} className="btn-secondary text-xs">Cancel</button>
            <button onClick={handleUpdate} className="btn-primary text-xs"><CheckCircle2 size={14} /> Save Inventory</button>
          </>
        }
      >
        <div className="space-y-4">
          <div>
            <label className="label" htmlFor="update-material">Material</label>
            <select
              id="update-material"
              value={updateTargetId}
              onChange={(e) => {
                const target = inventory.find((m) => m.id === e.target.value);
                setUpdateTargetId(e.target.value);
                setUpdateQty(target?.available ?? 0);
                setUpdateReserved(target?.reserved ?? 0);
                setUpdateLeftover(target?.leftover ?? 0);
              }}
              className="input"
            >
              {inventory.map((material) => <option key={material.id} value={material.id}>{material.name} · {material.grade}</option>)}
            </select>
          </div>
          {selectedUpdateMaterial && (
            <div className="grid grid-cols-2 gap-3 rounded-xl bg-slate-50 p-4">
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Current available</p>
                <p className="mt-0.5 text-sm font-bold text-navy">{formatNumber(selectedUpdateMaterial.available)} {selectedUpdateMaterial.unit}</p>
              </div>
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Required</p>
                <p className="mt-0.5 text-sm font-bold text-navy">{formatNumber(selectedUpdateMaterial.required)} {selectedUpdateMaterial.unit}</p>
              </div>
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Location</p>
                <p className="mt-0.5 text-xs font-semibold text-slate-600">{selectedUpdateMaterial.location}</p>
              </div>
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Last updated</p>
                <p className="mt-0.5 text-xs font-semibold text-slate-600">{selectedUpdateMaterial.lastUpdated}</p>
              </div>
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="label" htmlFor="update-qty">Available *</label>
              <input id="update-qty" type="number" min="0" value={updateQty} onChange={(e) => setUpdateQty(e.target.value)} className="input" />
            </div>
            <div>
              <label className="label" htmlFor="update-reserved">Reserved</label>
              <input id="update-reserved" type="number" min="0" value={updateReserved} onChange={(e) => setUpdateReserved(e.target.value)} className="input" />
            </div>
            <div>
              <label className="label" htmlFor="update-leftover">Leftover</label>
              <input id="update-leftover" type="number" min="0" value={updateLeftover} onChange={(e) => setUpdateLeftover(e.target.value)} className="input" />
            </div>
          </div>
          <p className="text-[10px] text-slate-400">Changes persist directly to SQLite (`{selectedUpdateMaterial?.unit}`).</p>
          <div>
            <label className="label" htmlFor="update-note">Note (optional)</label>
            <textarea id="update-note" rows={2} value={updateNote} onChange={(e) => setUpdateNote(e.target.value)} className="input resize-none" placeholder="Reason for adjustment, issue slip reference..." />
          </div>
        </div>
      </Modal>

      <Modal
        open={addOpen}
        onClose={() => setAddOpen(false)}
        title="Add Material"
        subtitle="Track a new material in the demo inventory."
        size="lg"
        footer={
          <>
            <button onClick={() => setAddOpen(false)} className="btn-secondary text-xs">Cancel</button>
            <button onClick={handleAdd} className="btn-primary text-xs"><Plus size={14} /> Add Material</button>
          </>
        }
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="label" htmlFor="new-name">Material name *</label>
            <input id="new-name" value={newMaterial.name} onChange={(e) => setNewMaterial((prev) => ({ ...prev, name: e.target.value }))} className={`input ${formErrors.name ? 'border-danger' : ''}`} placeholder="e.g. Cement" />
            {formErrors.name && <p className="mt-1 text-[10px] text-danger">{formErrors.name}</p>}
          </div>
          <div>
            <label className="label" htmlFor="new-category">Category</label>
            <select id="new-category" value={newMaterial.category} onChange={(e) => setNewMaterial((prev) => ({ ...prev, category: e.target.value }))} className="input">
              {categories.map((item) => <option key={item}>{item}</option>)}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="new-required">Required quantity *</label>
            <input id="new-required" type="number" min="0" value={newMaterial.required} onChange={(e) => setNewMaterial((prev) => ({ ...prev, required: e.target.value }))} className={`input ${formErrors.required ? 'border-danger' : ''}`} />
            {formErrors.required && <p className="mt-1 text-[10px] text-danger">{formErrors.required}</p>}
          </div>
          <div>
            <label className="label" htmlFor="new-available">Available quantity *</label>
            <input id="new-available" type="number" min="0" value={newMaterial.available} onChange={(e) => setNewMaterial((prev) => ({ ...prev, available: e.target.value }))} className={`input ${formErrors.available ? 'border-danger' : ''}`} />
            {formErrors.available && <p className="mt-1 text-[10px] text-danger">{formErrors.available}</p>}
          </div>
          <div>
            <label className="label" htmlFor="new-unit">Unit *</label>
            <select id="new-unit" value={newMaterial.unit} onChange={(e) => setNewMaterial((prev) => ({ ...prev, unit: e.target.value }))} className="input">
              {units.map((unit) => <option key={unit}>{unit}</option>)}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="new-rate">Rate (₹ per unit) *</label>
            <input id="new-rate" type="number" min="0" value={newMaterial.rate} onChange={(e) => setNewMaterial((prev) => ({ ...prev, rate: e.target.value }))} className={`input ${formErrors.rate ? 'border-danger' : ''}`} />
            {formErrors.rate && <p className="mt-1 text-[10px] text-danger">{formErrors.rate}</p>}
          </div>
          <div>
            <label className="label" htmlFor="new-grade">Grade / specification</label>
            <input id="new-grade" value={newMaterial.grade} onChange={(e) => setNewMaterial((prev) => ({ ...prev, grade: e.target.value }))} className="input" placeholder="e.g. OPC 53 Grade" />
          </div>
          <div>
            <label className="label" htmlFor="new-supplier">Supplier</label>
            <input id="new-supplier" value={newMaterial.supplier} onChange={(e) => setNewMaterial((prev) => ({ ...prev, supplier: e.target.value }))} className="input" placeholder="Supplier name" />
          </div>
          <div>
            <label className="label" htmlFor="new-location">Storage location</label>
            <input id="new-location" value={newMaterial.location} onChange={(e) => setNewMaterial((prev) => ({ ...prev, location: e.target.value }))} className="input" />
          </div>
          <div>
            <label className="label" htmlFor="new-reorder">Reorder level</label>
            <input id="new-reorder" type="number" min="0" value={newMaterial.reorderLevel} onChange={(e) => setNewMaterial((prev) => ({ ...prev, reorderLevel: e.target.value }))} className="input" placeholder="Optional" />
          </div>
        </div>
      </Modal>

      <Modal
        open={boqOpen}
        onClose={() => setBoqOpen(false)}
        title="Upload BOQ"
        subtitle="Simulated BOQ parsing for the frontend prototype."
        size="lg"
        footer={
          <>
            <button onClick={() => setBoqOpen(false)} className="btn-secondary text-xs">Cancel</button>
            <button onClick={importBOQ} disabled={parsedRows.length === 0 || parsing} className="btn-primary text-xs"><FileSpreadsheet size={14} /> Import Requirements</button>
          </>
        }
      >
        <div className="space-y-4">
          <label className={`flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed p-8 text-center transition-colors ${boqFile ? 'border-primary/30 bg-blue-50/30' : 'border-slate-200 bg-slate-50/50 hover:border-primary/30'}`}>
            {parsing ? <Loader2 size={24} className="animate-spin text-primary" /> : boqFile ? <FileSpreadsheet size={24} className="text-primary" /> : <UploadCloud size={24} className="text-slate-400" />}
            <span className="text-xs font-semibold text-slate-700">{boqFile ? boqFile.name : 'Click to choose a BOQ file'}</span>
            <span className="text-[10px] text-slate-400">CSV, XLSX or PDF · demo parsing only</span>
            <input type="file" accept=".csv,.xlsx,.xls,.pdf" className="hidden" onChange={(e) => handleBOQFile(e.target.files?.[0])} />
          </label>

          {parsing && <LoadingState label="Reading BOQ line items…" description="Simulating document parsing in the browser." />}

          {!parsing && parsedRows.length > 0 && (
            <div className="rounded-xl border border-slate-200">
              <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2.5">
                <p className="text-xs font-bold text-navy">Parsed material requirements</p>
                <Badge tone="warning">Demo extraction</Badge>
              </div>
              <div className="table-wrap">
                <table className="table">
                  <thead><tr><th className="th">Material</th><th className="th">Extracted quantity</th><th className="th">Wastage allowance</th><th className="th">Unit</th></tr></thead>
                  <tbody>
                    {parsedRows.map((row) => (
                      <tr key={row.id}>
                        <td className="td text-xs font-semibold text-navy">{row.name}</td>
                        <td className="td text-xs">{formatNumber(row.quantity)}</td>
                        <td className="td text-xs">{row.wastage}%</td>
                        <td className="td text-xs text-slate-500">{row.unit}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <InfoBanner tone="info" title="BOQ CSV Upload">
            Reads CSV rows (Material, Required, Unit) and persists requirement quantities directly to SQLite.
          </InfoBanner>
        </div>
      </Modal>

      <Modal
        open={analysisOpen}
        onClose={() => { setAnalysisOpen(false); setAnalysis(null); }}
        title="Requirement Analysis"
        subtitle="Estimated quantity, available stock and additional purchase requirement."
        size="lg"
        footer={
          <>
            <button onClick={() => { setAnalysisOpen(false); setAnalysis(null); }} className="btn-secondary text-xs">Close</button>
            <button
              onClick={() => navigate(`/procurement?material=${encodeURIComponent(selectedAnalysisMaterial?.name || 'Cement')}&qty=${analysis?.additional || 580}`)}
              disabled={!analysis}
              className="btn-primary text-xs"
            >
              Smart Procurement <ArrowRight size={14} />
            </button>
          </>
        }
      >
        <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div>
            <label className="label" htmlFor="analysis-material">Material</label>
            <select
              id="analysis-material"
              value={analysisMaterialId}
              onChange={(e) => {
                const nextId = e.target.value;
                const mat = inventory.find((m) => m.id === nextId);
                setAnalysisMaterialId(nextId);
                setAnalysisRequired(mat?.required ? String(mat.required) : '');
                setAnalysis(null);
              }}
              className="input py-2 text-xs"
            >
              {inventory.map((material) => <option key={material.id} value={material.id}>{material.name}</option>)}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="analysis-required">Required quantity (optional override)</label>
            <input
              id="analysis-required"
              type="number"
              min="0"
              placeholder="Auto from area"
              value={analysisRequired}
              onChange={(e) => { setAnalysisRequired(e.target.value); setAnalysis(null); }}
              className="input py-2 text-xs"
            />
          </div>
          <div>
            <label className="label" htmlFor="analysis-area">Project area (sq. ft.)</label>
            <div className="flex gap-2">
              <input id="analysis-area" type="number" min="100" value={analysisArea} onChange={(e) => { setAnalysisArea(e.target.value); setAnalysis(null); }} className="input py-2 text-xs" />
              <button onClick={rerunAnalysis} className="btn-primary px-3 py-2 text-xs" aria-label="Recalculate"><Sparkles size={13} /></button>
            </div>
          </div>
        </div>
        <label className="mb-4 flex items-center gap-2 text-xs font-medium text-slate-600">
          <input type="checkbox" checked={useStoreStock} onChange={(e) => { setUseStoreStock(e.target.checked); setAnalysis(null); }} />
          Also subtract unallocated central store stock (otherwise subtracts project leftover lots only)
        </label>

        {analysing && <LoadingState label={`Estimating ${selectedAnalysisMaterial?.name || 'material'} requirement…`} description="Comparing historical rates with current inventory." />}

        {!analysing && !analysis && (
          <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-slate-200 bg-slate-50/50 py-10 text-center">
            <Sparkles size={24} className="text-primary" />
            <p className="text-sm font-bold text-navy">Run the analysis</p>
            <p className="max-w-sm text-xs text-slate-500">Choose the material and project area, then generate a deterministic requirement estimate.</p>
            <button onClick={rerunAnalysis} className="btn-primary mt-2 text-xs">Analyse Requirements</button>
          </div>
        )}

        {!analysing && analysis && (
          <div className="space-y-4 fade-up">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                { label: 'Estimated quantity', value: `${formatNumber(analysis.estimate)} ${analysis.unit}`, tone: 'border-blue-100 bg-blue-50/60 text-primary' },
                { label: 'Available inventory', value: `${formatNumber(analysis.available)} ${analysis.unit}`, tone: 'border-emerald-100 bg-emerald-50/60 text-success' },
                { label: 'Additional purchase', value: `${formatNumber(analysis.additional)} ${analysis.unit}`, tone: 'border-amber-100 bg-amber-50/60 text-warning' },
                { label: 'Confidence', value: `${analysis.confidence}%`, tone: 'border-slate-200 bg-slate-50 text-navy' },
              ].map((item) => (
                <div key={item.label} className={`rounded-xl border p-3 ${item.tone}`}>
                  <p className="text-[9px] font-bold uppercase tracking-wide opacity-70">{item.label}</p>
                  <p className="mt-1 text-sm font-extrabold">{item.value}</p>
                </div>
              ))}
            </div>

            <div className="grid gap-4 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-200 p-4">
                <p className="text-xs font-bold text-navy">Calculation breakdown</p>
                <div className="mt-2.5 space-y-1.5">
                  {analysis.breakdown.map((row) => (
                    <div key={row.label} className="flex items-center justify-between gap-3 border-b border-slate-50 py-1 text-[11px] last:border-0">
                      <span className="text-slate-500">{row.label}</span>
                      <span className="font-semibold text-slate-700">{row.value}</span>
                    </div>
                  ))}
                </div>
                <p className="mt-2 text-[10px] text-slate-400">Estimated cost impact: <strong className="text-slate-600">{formatCurrency(analysis.costImpact)}</strong></p>
              </div>

              <div className="space-y-3">
                <div className="rounded-xl border border-slate-200 p-4">
                  <p className="text-xs font-bold text-navy">Historical data used</p>
                  <div className="mt-2 space-y-2">
                    {analysis.historicalUsed.map((project) => (
                      <div key={project.name} className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 px-2.5 py-2">
                        <span className="text-[11px] font-medium text-slate-600">{project.name}</span>
                        <span className="text-[10px] text-slate-400">{formatNumber(project.area)} sq. ft. · {project.accuracy}%</span>
                      </div>
                    ))}
                  </div>
                </div>
                <div className="rounded-xl border border-amber-100 bg-amber-50/40 p-4">
                  <p className="text-xs font-bold text-amber-800">Assumptions</p>
                  <ul className="mt-1.5 space-y-1">
                    {analysis.assumptions.map((assumption) => (
                      <li key={assumption} className="flex gap-1.5 text-[10px] leading-relaxed text-amber-800/90">
                        <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-amber-500" />{assumption}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>

            <InfoBanner tone="success" title="Backend SQLite Calculation Complete">
              Calculated server-side via <code className="rounded bg-white px-1">POST /api/v1/materials/calculate</code>. Estimated recovery savings: <strong>{formatCurrency(analysis.estimatedSavings || 0)}</strong>.
            </InfoBanner>
          </div>
        )}
      </Modal>
    </div>
  );
}
