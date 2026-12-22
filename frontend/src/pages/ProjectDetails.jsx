import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Box,
  Building2,
  CalendarDays,
  CheckCircle2,
  Download,
  Layers,
  MapPin,
  Pencil,
  Recycle,
  Ruler,
  Sparkles,
  User,
  Wallet,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import Badge, { statusTone } from '../components/Badge';
import Modal from '../components/Modal';
import ProjectForm from '../components/ProjectForm';
import DataTable from '../components/DataTable';
import { SectionCard, ProgressBar, EmptyState, InfoBanner, DemoTag } from '../components/Ui';
import { formatCurrency, formatDate, formatNumber } from '../utils/format';
import { getCementEstimationState } from '../utils/estimationInsight';

const materialRates = { Cement: 350, Steel: 64, Sand: 1500, Aggregate: 1100, Bricks: 9 };

export default function ProjectDetails() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { projects, updateProject, recordProjectLeftover, getHistoricalAnalysis, setSelectedProjectId, addToast } = useApp();
  const [editOpen, setEditOpen] = useState(false);
  const [leftoverOpen, setLeftoverOpen] = useState(false);
  const [leftoverForm, setLeftoverForm] = useState({
    name: 'Cement',
    unit: 'bags',
    grade: 'OPC 53',
    leftoverQty: '40',
    consumedQty: '440',
    conditionStatus: 'READY_FOR_REUSE',
    physicalVerified: true,
    authorizationGranted: true,
    verifierName: 'Site Engineer',
    issuerName: 'Project Director',
    markCompleted: true,
  });
  const [submitting, setSubmitting] = useState(false);
  const [historical, setHistorical] = useState(null);
  const [historicalLoading, setHistoricalLoading] = useState(false);
  const [historicalError, setHistoricalError] = useState('');

  const project = projects.find((item) => item.id === id);

  useEffect(() => {
    if (project) setSelectedProjectId(project.id);
  }, [project, setSelectedProjectId]);

  useEffect(() => {
    let cancelled = false;
    if (!project || !project.area || Number(project.area) <= 0) {
      setHistorical(null);
      setHistoricalLoading(false);
      setHistoricalError('');
      return undefined;
    }
    setHistoricalLoading(true);
    setHistoricalError('');
    getHistoricalAnalysis({ area: project.area, constructionType: project.constructionType })
      .then((data) => {
        if (!cancelled) {
          setHistorical(data);
          setHistoricalLoading(false);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setHistorical(null);
          setHistoricalError(err?.message || 'Historical cement baseline is currently unavailable.');
          setHistoricalLoading(false);
        }
      });
    return () => { cancelled = true; };
  }, [project?.id, project?.area, project?.constructionType, getHistoricalAnalysis]);

  if (!project) {
    return (
      <div className="card fade-up">
        <EmptyState
          icon={Building2}
          title="Project not found"
          description="This project may have been removed or the link is incorrect."
          action={<Link to="/projects" className="btn-primary text-xs"><ArrowLeft size={14} /> Back to projects</Link>}
        />
      </div>
    );
  }

  const spentPct = project.budget ? Math.round((project.spent / project.budget) * 100) : 0;
  const materials = (project.materials || []).map((material) => {
    const required = Number(material.required ?? material.qty ?? 0);
    const available = Number(material.available ?? 0);
    const consumed = Number(material.consumed ?? 0);
    const rate = Number(material.rate || materialRates[material.name] || 0);
    return {
      ...material,
      required,
      available,
      consumed,
      rate,
      shortage: Math.max(0, required - available),
      value: required * rate,
    };
  });
  const totalMaterialValue = materials.reduce((sum, material) => sum + material.value, 0);
  const cementEstimateState = getCementEstimationState({
    historical,
    loading: historicalLoading,
    error: historicalError,
  });

  const handleUpdate = async (data) => {
    setSubmitting(true);
    try {
      await updateProject(project.id, data);
      setEditOpen(false);
    } finally {
      setSubmitting(false);
    }
  };

  const handleRecordLeftover = async (event) => {
    event.preventDefault();
    const qty = Number(leftoverForm.leftoverQty);
    if (!Number.isFinite(qty) || qty < 0) return;
    setSubmitting(true);
    try {
      await recordProjectLeftover(project.id, {
        markCompleted: leftoverForm.markCompleted,
        items: [{
          name: leftoverForm.name,
          unit: leftoverForm.unit,
          grade: leftoverForm.grade,
          leftoverQty: qty,
          consumedQty: Number(leftoverForm.consumedQty) || undefined,
          conditionStatus: leftoverForm.conditionStatus,
          physicalVerified: leftoverForm.physicalVerified,
          authorizationGranted: leftoverForm.authorizationGranted,
          verifierName: leftoverForm.verifierName,
          issuerName: leftoverForm.issuerName,
        }],
      });
      setLeftoverOpen(false);
    } finally {
      setSubmitting(false);
    }
  };

  const exportSummary = () => {
    const rows = [
      ['Nexus Cycle AI — Project Summary'],
      ['Project', project.name],
      ['Code', project.code],
      ['Location', project.location],
      ['Construction type', project.constructionType],
      ['Area (sq. ft.)', project.area],
      ['Floors', project.floors],
      ['Foundation', project.foundationType],
      ['Structural system', project.structuralSystem],
      ['Status', project.status],
      ['Progress', `${project.progress}%`],
      ['Start date', project.startDate],
      ['Expected completion', project.expectedCompletion],
      ['Budget (INR)', project.budget],
      ['Spent (INR)', project.spent],
      [],
      ['Material', 'Required', 'Available', 'Shortage', 'Unit'],
      ...materials.map((m) => [m.name, m.required, m.available, m.shortage, m.unit]),
    ];
    const csv = rows.map((row) => row.map((cell) => `"${cell ?? ''}"`).join(',')).join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${project.name.replace(/\s+/g, '-').toLowerCase()}-summary.csv`;
    link.click();
    URL.revokeObjectURL(url);
    addToast('success', 'Summary exported', 'A CSV project summary has been downloaded.');
  };

  const columns = [
    { key: 'name', header: 'Material', render: (m) => <span className="text-xs font-bold text-navy">{m.name}</span> },
    { key: 'required', header: 'Required', render: (m) => <span className="text-xs font-medium">{formatNumber(m.required)} {m.unit}</span> },
    { key: 'available', header: 'Available', render: (m) => <span className="text-xs">{formatNumber(m.available)} {m.unit}</span> },
    { key: 'consumed', header: 'Consumed', render: (m) => <span className="text-xs text-slate-500">{formatNumber(m.consumed)} {m.unit}</span> },
    {
      key: 'shortage',
      header: 'Shortage',
      render: (m) => m.shortage > 0
        ? <Badge tone="danger">{formatNumber(m.shortage)} {m.unit}</Badge>
        : <Badge tone="success">Covered</Badge>,
    },
    { key: 'value', header: 'Est. value', align: 'right', render: (m) => <span className="text-xs font-semibold text-slate-600">{formatCurrency(m.value, true)}</span> },
  ];

  return (
    <div className="fade-up">
      <Link to="/projects" className="mb-4 inline-flex items-center gap-1.5 text-[11px] font-semibold text-slate-500 hover:text-primary">
        <ArrowLeft size={13} /> Back to projects
      </Link>

      <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between mb-6">
        <div className="flex items-start gap-3">
          <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-navy text-white">
            <Building2 size={22} />
          </span>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-extrabold tracking-tight text-navy">{project.name}</h1>
              <Badge tone={statusTone(project.status)} dot>{project.status}</Badge>
            </div>
            <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
              <span className="inline-flex items-center gap-1"><MapPin size={12} /> {project.location}</span>
              <span className="inline-flex items-center gap-1"><Layers size={12} /> {project.code}</span>
              <span className="inline-flex items-center gap-1"><User size={12} /> {project.manager}</span>
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button onClick={exportSummary} className="btn-secondary" title="Download a CSV summary">
            <Download size={15} /> Export
          </button>
          <button onClick={() => setEditOpen(true)} className="btn-secondary">
            <Pencil size={15} /> Edit Project
          </button>
          <button onClick={() => setLeftoverOpen(true)} className="btn-secondary">
            <Recycle size={15} /> Record Leftover
          </button>
          <button
            onClick={() => document.getElementById('project-material-plan')?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
            className="btn-primary"
          >
            <Box size={15} /> Material Plan
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { label: 'Construction Area', value: `${formatNumber(project.area)} sq. ft.`, icon: Ruler, tone: 'text-primary bg-blue-50' },
          { label: 'Floors', value: `${project.floors} floors`, icon: Layers, tone: 'text-violet-600 bg-violet-50' },
          { label: 'Budget', value: formatCurrency(project.budget, true), icon: Wallet, tone: 'text-success bg-emerald-50' },
          { label: 'Material Value', value: formatCurrency(totalMaterialValue, true), icon: Box, tone: 'text-warning bg-amber-50' },
        ].map((stat) => {
          const Icon = stat.icon;
          return (
            <div key={stat.label} className="card p-4 sm:p-5">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">{stat.label}</p>
                <span className={`grid h-8 w-8 place-items-center rounded-lg ${stat.tone}`}><Icon size={15} /></span>
              </div>
              <p className="mt-2 text-lg font-extrabold text-navy">{stat.value}</p>
            </div>
          );
        })}
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-12">
        <div className="space-y-5 xl:col-span-8">
          <SectionCard title="Project Overview" subtitle="Core project and construction information">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {[
                ['Construction type', project.constructionType],
                ['Foundation type', project.foundationType],
                ['Structural system', project.structuralSystem],
                ['Start date', formatDate(project.startDate)],
                ['Expected completion', formatDate(project.expectedCompletion)],
                ['Completed on', project.completedDate ? formatDate(project.completedDate) : 'Not yet completed'],
                ['Project manager', project.manager],
                ['Last updated', formatDate(project.lastUpdated)],
                ['Documents', project.boqFile || 'BOQ not attached'],
              ].map(([label, value]) => (
                <div key={label} className="rounded-lg bg-slate-50/70 p-3">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">{label}</p>
                  <p className="mt-1 text-xs font-semibold text-slate-700">{value}</p>
                </div>
              ))}
            </div>
            <div className="mt-4">
              <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Description</p>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">{project.description || 'No project description recorded.'}</p>
            </div>
            <div className="mt-4 flex flex-wrap gap-1.5">
              {project.activities?.map((activity) => (
                <span key={activity} className="chip bg-slate-100 text-slate-600">{activity}</span>
              ))}
            </div>
          </SectionCard>

          <SectionCard
            id="project-material-plan"
            title="Material Plan"
            subtitle="Required, available and shortage quantities for this project"
            action={<Link to="/materials" className="text-xs font-semibold text-primary hover:underline">Manage inventory</Link>}
            bodyClassName="p-0"
          >
            {materials.length === 0 ? (
              <EmptyState
                icon={Box}
                title="No materials added yet"
                description="Open Material Intelligence to add the BOQ or record existing inventory for this project."
                action={<Link to="/materials" className="btn-primary text-xs">Add materials</Link>}
              />
            ) : (
              <DataTable columns={columns} rows={materials.map((m, index) => ({ ...m, id: `${m.name}-${index}` }))} />
            )}
          </SectionCard>

          <SectionCard
            title="AI Estimation Insight"
            subtitle="Backend historical benchmark · requires BOQ validation"
            action={<DemoTag />}
          >
            <div className="flex items-start gap-3 rounded-xl border border-blue-100 bg-blue-50/50 p-4">
              <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-white text-primary ring-1 ring-blue-100">
                <Sparkles size={17} />
              </span>
              <div>
                <p className="text-xs font-bold text-navy">Historical cement baseline for {formatNumber(project.area)} sq. ft.</p>
                {cementEstimateState.status === 'ready' ? (
                  <p className="mt-1 text-xs leading-relaxed text-slate-600">
                    Using completed projects, the preliminary baseline is approximately <strong>{formatNumber(cementEstimateState.baseline)} cement bags</strong> at {cementEstimateState.rate} bags per sq. ft.
                    This is an area-based estimate, not a BOQ quantity. Confirm structural drawings and specifications before procurement.
                  </p>
                ) : (
                  <p className="mt-1 text-xs leading-relaxed text-slate-600">
                    {cementEstimateState.reason}
                  </p>
                )}
                <div className="mt-3 flex flex-wrap gap-2">
                  <Link to={`/historical?analyse=1&area=${project.area}`} className="btn-secondary py-1.5 text-[10px]">
                    View historical analysis <ArrowRight size={11} />
                  </Link>
                  <Link to="/materials?material=Cement" className="btn-secondary py-1.5 text-[10px]">
                    Open material estimate <ArrowRight size={11} />
                  </Link>
                </div>
              </div>
            </div>
            <div className="mt-3 grid gap-2 sm:grid-cols-3">
              {historical?.materials.slice(0, 3).map((material) => (
                <div key={material.name} className="rounded-lg border border-slate-100 p-3">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">{material.name}</p>
                  <p className="mt-0.5 text-sm font-bold text-navy">{formatNumber(material.baseline)} <span className="text-[10px] font-medium text-slate-400">{material.unit}</span></p>
                  <p className="text-[10px] text-slate-400">{material.rangeLow}–{material.rangeHigh} range</p>
                </div>
              ))}
            </div>
          </SectionCard>
        </div>

        <div className="space-y-5 xl:col-span-4">
          <SectionCard title="Delivery Progress" subtitle="Current status of the project">
            <div className="space-y-5">
              <div>
                <ProgressBar value={project.progress} tone={project.status === 'completed' ? 'green' : 'blue'} label="Construction progress" right={`${project.progress}%`} />
              </div>
              <div>
                <ProgressBar value={Math.min(100, spentPct)} tone={spentPct > 100 ? 'red' : 'amber'} label="Budget utilisation" right={`${spentPct}%`} />
                <div className="mt-2 flex justify-between text-[10px] text-slate-400">
                  <span>Spent {formatCurrency(project.spent, true)}</span>
                  <span>Budget {formatCurrency(project.budget, true)}</span>
                </div>
              </div>
              {project.status === 'completed' ? (
                <div className="flex items-center gap-2 rounded-lg bg-emerald-50 p-3 text-[11px] font-medium text-emerald-700">
                  <CheckCircle2 size={14} /> Project closed and included in historical data.
                </div>
              ) : (
                <div className="flex items-center gap-2 rounded-lg bg-blue-50/70 p-3 text-[11px] font-medium text-blue-700">
                  <CalendarDays size={14} /> Target completion {formatDate(project.expectedCompletion)}
                </div>
              )}
              <button onClick={() => setEditOpen(true)} className="btn-secondary w-full py-2 text-xs">
                <Pencil size={13} /> Update project details
              </button>
            </div>
          </SectionCard>

          <SectionCard title="Material Health" subtitle="Against current project requirements">
            <div className="space-y-3">
              {materials.slice(0, 4).map((material) => {
                const coverage = material.required ? Math.min(100, Math.round((material.available / material.required) * 100)) : 100;
                return (
                  <div key={material.name}>
                    <div className="mb-1 flex items-center justify-between text-[11px]">
                      <span className="font-medium text-slate-600">{material.name}</span>
                      <span className={`font-bold ${coverage < 20 ? 'text-danger' : coverage < 60 ? 'text-warning' : 'text-success'}`}>{coverage}%</span>
                    </div>
                    <div className="progress-track"><div className="progress-fill" style={{ width: `${coverage}%`, background: coverage < 20 ? '#DC2626' : coverage < 60 ? '#F59E0B' : '#16A34A' }} /></div>
                  </div>
                );
              })}
              {materials.length === 0 && <p className="text-xs text-slate-400">No materials recorded for this project.</p>}
            </div>
            <div className="mt-4">
              <InfoBanner tone={materials.some((m) => m.shortage > 0) ? 'warning' : 'success'} title={materials.some((m) => m.shortage > 0) ? 'Shortages detected' : 'Stock looks healthy'}>
                {materials.some((m) => m.shortage > 0)
                  ? `${materials.filter((m) => m.shortage > 0).length} material${materials.filter((m) => m.shortage > 0).length === 1 ? ' is' : 's are'} below the required quantity. Review procurement and recovery options.`
                  : 'Current inventory covers the recorded project requirements.'}
              </InfoBanner>
            </div>
          </SectionCard>

          <SectionCard title="Key Milestones" subtitle="Upcoming and completed phases">
            <div className="space-y-3">
              {(project.activities || []).slice(0, 5).map((activity, index, array) => {
                const done = project.progress >= ((index + 1) / Math.max(array.length, 1)) * 100;
                return (
                  <div key={activity} className="relative flex items-start gap-3">
                    {index < array.length - 1 && <span className="absolute left-[9px] top-5 h-[calc(100%-4px)] w-px bg-slate-100" />}
                    <span className={`relative z-10 mt-0.5 grid h-[19px] w-[19px] shrink-0 place-items-center rounded-full border-2 ${done ? 'border-success bg-success text-white' : 'border-slate-200 bg-white'}`}>
                      {done && <CheckCircle2 size={10} />}
                    </span>
                    <div>
                      <p className={`text-xs font-semibold ${done ? 'text-slate-600' : 'text-slate-400'}`}>{activity}</p>
                      <p className="text-[10px] text-slate-400">{done ? 'Completed' : 'Planned'}</p>
                    </div>
                  </div>
                );
              })}
              {!project.activities?.length && <p className="text-xs text-slate-400">No activities defined.</p>}
            </div>
          </SectionCard>

          <div className="rounded-xl border border-amber-100 bg-amber-50/60 p-4">
            <p className="flex items-center gap-1.5 text-[11px] font-bold text-amber-800"><AlertTriangle size={13} /> Preliminary estimate notice</p>
            <p className="mt-1 text-[10px] leading-relaxed text-amber-700">
              Historical rates support early planning only. Always validate quantities against structural drawings, specifications and the approved BOQ.
            </p>
          </div>
        </div>
      </div>

      <Modal open={editOpen} onClose={() => setEditOpen(false)} title={`Edit ${project.name}`} subtitle="Changes are saved to backend." size="lg">
        <ProjectForm
          project={project}
          mode="edit"
          onSubmit={handleUpdate}
          onCancel={() => setEditOpen(false)}
          submitting={submitting}
        />
      </Modal>

      <Modal open={leftoverOpen} onClose={() => setLeftoverOpen(false)} title="Record Completed & Leftover Materials" subtitle="Persists reusable stock and verification/authorization evidence to Dev 1 canonical." size="md">
        <form onSubmit={handleRecordLeftover} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="label">Material</label>
              <input className="input" value={leftoverForm.name} onChange={(e) => setLeftoverForm((p) => ({ ...p, name: e.target.value }))} required />
            </div>
            <div>
              <label className="label">Grade / Spec</label>
              <input className="input" value={leftoverForm.grade} onChange={(e) => setLeftoverForm((p) => ({ ...p, grade: e.target.value }))} />
            </div>
            <div>
              <label className="label">Leftover Quantity</label>
              <input type="number" min="0" step="0.1" className="input" value={leftoverForm.leftoverQty} onChange={(e) => setLeftoverForm((p) => ({ ...p, leftoverQty: e.target.value }))} required />
            </div>
            <div>
              <label className="label">Unit</label>
              <select className="input" value={leftoverForm.unit} onChange={(e) => setLeftoverForm((p) => ({ ...p, unit: e.target.value }))}>
                <option value="bags">bags</option>
                <option value="kg">kg</option>
                <option value="tons">tons</option>
                <option value="nos">nos</option>
                <option value="unit">unit</option>
              </select>
            </div>
            <div>
              <label className="label">Condition Status</label>
              <select className="input" value={leftoverForm.conditionStatus} onChange={(e) => setLeftoverForm((p) => ({ ...p, conditionStatus: e.target.value }))}>
                <option value="READY_FOR_REUSE">READY_FOR_REUSE</option>
                <option value="INSPECTION_REQUIRED">INSPECTION_REQUIRED</option>
                <option value="NOT_RECOMMENDED">NOT_RECOMMENDED</option>
              </select>
            </div>
            <div>
              <label className="label">Verifier Name (T1)</label>
              <input className="input" value={leftoverForm.verifierName} onChange={(e) => setLeftoverForm((p) => ({ ...p, verifierName: e.target.value }))} />
            </div>
          </div>
          <div className="space-y-2 rounded-xl border border-slate-200 bg-slate-50/70 p-3 text-xs">
            <label className="flex items-center gap-2 font-medium text-slate-700">
              <input type="checkbox" checked={leftoverForm.markCompleted} onChange={(e) => setLeftoverForm((p) => ({ ...p, markCompleted: e.target.checked }))} />
              Mark {project.name} as completed (100% progress)
            </label>
            <label className="flex items-center gap-2 font-medium text-slate-700">
              <input type="checkbox" checked={leftoverForm.physicalVerified} onChange={(e) => setLeftoverForm((p) => ({ ...p, physicalVerified: e.target.checked }))} />
              Record T1 physical site verification document
            </label>
            <label className="flex items-center gap-2 font-medium text-slate-700">
              <input type="checkbox" checked={leftoverForm.authorizationGranted} onChange={(e) => setLeftoverForm((p) => ({ ...p, authorizationGranted: e.target.checked }))} />
              Record T2 inter-project transfer authorization consent
            </label>
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setLeftoverOpen(false)} className="btn-secondary text-xs">Cancel</button>
            <button type="submit" disabled={submitting} className="btn-primary text-xs">
              {submitting ? 'Saving...' : 'Save Leftover to backend'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
