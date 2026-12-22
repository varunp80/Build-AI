import { useMemo, useRef, useState } from 'react';
import { AlertCircle, Check, ChevronLeft, ChevronRight, FileText, Loader2, Plus, Trash2, UploadCloud } from 'lucide-react';
import { formatNumber } from '../utils/format';

const constructionTypes = ['Residential', 'Commercial', 'Institutional', 'Industrial', 'Mixed-use'];
const foundations = ['Raft Foundation', 'Isolated Footing', 'Pile Foundation', 'Strip Foundation'];
const structures = ['RCC Frame', 'Steel Frame', 'Load Bearing', 'Composite Structure'];
const activitiesCatalog = ['Excavation', 'Foundation', 'RCC Structure', 'Steel Erection', 'Brickwork', 'Plastering', 'Facade', 'Roofing', 'MEP', 'Interior Fit-out'];
const units = ['bags', 'kg', 'tons', 'nos', 'sq. ft.', 'litres'];

const emptyMaterial = { name: '', required: '', available: '', unit: 'bags', rate: '' };

const steps = [
  { id: 1, label: 'Basic details' },
  { id: 2, label: 'Construction details' },
  { id: 3, label: 'Materials & BOQ' },
];

export default function ProjectForm({ project, onSubmit, onCancel, mode = 'create', submitting }) {
  const [step, setStep] = useState(1);
  const [errors, setErrors] = useState({});
  const [boqFile, setBoqFile] = useState(null);
  const fileRef = useRef(null);

  const [values, setValues] = useState(() => ({
    name: project?.name || '',
    location: project?.location || '',
    constructionType: project?.constructionType || 'Residential',
    area: project?.area ?? '',
    floors: project?.floors ?? 1,
    startDate: project?.startDate || '',
    expectedCompletion: project?.expectedCompletion || '',
    budget: project?.budget ?? '',
    foundationType: project?.foundationType || 'Raft Foundation',
    structuralSystem: project?.structuralSystem || 'RCC Frame',
    activities: project?.activities || ['Foundation', 'RCC Structure', 'Brickwork'],
    materialSpecifications: project?.materialSpecifications || 'Cement: OPC 53 grade · Steel: TMT Fe500D · Sand: Zone II river sand · Aggregate: 20mm crushed stone',
    materials: project?.materials?.map((m) => ({
      name: m.name,
      required: m.required ?? '',
      available: m.available ?? '',
      unit: m.unit || 'bags',
      rate: m.rate ?? '',
    })) || [],
  }));
  const [draftMaterial, setDraftMaterial] = useState(emptyMaterial);

  const set = (key, value) => {
    setValues((prev) => ({ ...prev, [key]: value }));
    setErrors((prev) => ({ ...prev, [key]: undefined }));
  };

  const toggleActivity = (activity) => {
    setValues((prev) => ({
      ...prev,
      activities: prev.activities.includes(activity)
        ? prev.activities.filter((a) => a !== activity)
        : [...prev.activities, activity],
    }));
    setErrors((prev) => ({ ...prev, activities: undefined }));
  };

  const addMaterial = () => {
    const required = Number(draftMaterial.required);
    const available = Number(draftMaterial.available);
    const rate = Number(draftMaterial.rate);
    if (!draftMaterial.name.trim() || required <= 0) {
      setErrors((prev) => ({ ...prev, material: 'Enter a material name and required quantity.' }));
      return;
    }
    if ((draftMaterial.available !== '' && available < 0) || (draftMaterial.rate !== '' && rate < 0)) {
      setErrors((prev) => ({ ...prev, material: 'In-stock quantity and rate cannot be negative.' }));
      return;
    }
    const existingIndex = values.materials.findIndex((m) => m.name.toLowerCase() === draftMaterial.name.trim().toLowerCase());
    if (existingIndex >= 0) {
      setValues((prev) => ({
        ...prev,
        materials: prev.materials.map((m, i) => (i === existingIndex ? { ...m, ...draftMaterial } : m)),
      }));
    } else {
      setValues((prev) => ({ ...prev, materials: [...prev.materials, { ...draftMaterial }] }));
    }
    setDraftMaterial(emptyMaterial);
    setErrors((prev) => ({ ...prev, material: undefined }));
  };

  const removeMaterial = (index) => {
    setValues((prev) => ({ ...prev, materials: prev.materials.filter((_, i) => i !== index) }));
  };

  const validateStep = (targetStep) => {
    const nextErrors = {};
    if (targetStep >= 1) {
      if (!values.name.trim()) nextErrors.name = 'Project name is required.';
      if (!values.location.trim()) nextErrors.location = 'Location is required.';
      if (!values.area || Number(values.area) <= 0) nextErrors.area = 'Enter a valid construction area.';
      if (!values.floors || Number(values.floors) < 1) nextErrors.floors = 'At least one floor is required.';
      if (!values.startDate) nextErrors.startDate = 'Start date is required.';
      if (!values.expectedCompletion) nextErrors.expectedCompletion = 'Expected completion date is required.';
      if (values.budget !== '' && Number(values.budget) < 0) nextErrors.budget = 'Budget cannot be negative.';
      if (values.startDate && values.expectedCompletion && values.expectedCompletion <= values.startDate) {
        nextErrors.expectedCompletion = 'Completion date must be after the start date.';
      }
    }
    if (targetStep >= 2) {
      if (!values.foundationType) nextErrors.foundationType = 'Select a foundation type.';
      if (!values.structuralSystem) nextErrors.structuralSystem = 'Select a structural system.';
      if (values.activities.length === 0) nextErrors.activities = 'Select at least one major activity.';
    }
    setErrors(nextErrors);
    return Object.keys(nextErrors).length === 0;
  };

  const goNext = () => {
    if (validateStep(step)) setStep((prev) => Math.min(3, prev + 1));
  };

  const submit = (event) => {
    event.preventDefault();
    if (!validateStep(3)) {
      setStep(1);
      return;
    }
    onSubmit?.({
      ...values,
      area: Number(values.area),
      floors: Number(values.floors),
      budget: Number(values.budget) || undefined,
      materials: values.materials.map((m) => ({
        ...m,
        required: Number(m.required) || 0,
        available: Number(m.available) || 0,
        rate: Number(m.rate) || 0,
        consumed: 0,
        purchased: 0,
      })),
      boqFile: boqFile?.name || null,
    });
  };

  const completion = useMemo(() => Math.round((step / steps.length) * 100), [step]);

  return (
    <form onSubmit={submit}>
      <div className="mb-5">
        <div className="flex items-center justify-between gap-2 mb-2">
          {steps.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                if (item.id < step) setStep(item.id);
                else if (item.id === step + 1 && validateStep(step)) setStep(item.id);
              }}
              aria-label={`Step ${item.id}: ${item.label}`}
              aria-current={step === item.id ? 'step' : undefined}
              className={`flex items-center gap-1.5 text-[11px] font-semibold transition-colors ${step === item.id ? 'text-primary' : item.id < step ? 'text-success' : 'text-slate-400'}`}
            >
              <span className={`grid h-5 w-5 place-items-center rounded-full text-[9px] ${step === item.id ? 'bg-primary text-white' : item.id < step ? 'bg-emerald-50 text-success ring-1 ring-emerald-100' : 'bg-slate-100'}`}>
                {item.id < step ? <Check size={11} /> : item.id}
              </span>
              <span className="hidden sm:inline">{item.label}</span>
            </button>
          ))}
        </div>
        <div className="progress-track"><div className="progress-fill" style={{ width: `${completion}%`, background: '#2563EB' }} /></div>
      </div>

      {step === 1 && (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="project-name">Project Name *</label>
              <input id="project-name" className={`input ${errors.name ? 'border-danger' : ''}`} value={values.name} onChange={(e) => set('name', e.target.value)} placeholder="e.g. Project Aurora" />
              {errors.name && <p className="mt-1 text-[10px] font-medium text-danger">{errors.name}</p>}
            </div>
            <div>
              <label className="label" htmlFor="project-location">Location *</label>
              <input id="project-location" className={`input ${errors.location ? 'border-danger' : ''}`} value={values.location} onChange={(e) => set('location', e.target.value)} placeholder="City, State" />
              {errors.location && <p className="mt-1 text-[10px] font-medium text-danger">{errors.location}</p>}
            </div>
            <div>
              <label className="label" htmlFor="project-type">Construction Type *</label>
              <select id="project-type" className="input" value={values.constructionType} onChange={(e) => set('constructionType', e.target.value)}>
                {constructionTypes.map((type) => <option key={type}>{type}</option>)}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="project-budget">Estimated Budget (₹)</label>
              <input id="project-budget" type="number" min="0" className={`input ${errors.budget ? 'border-danger' : ''}`} value={values.budget} onChange={(e) => set('budget', e.target.value)} placeholder="Optional" />
              {errors.budget && <p className="mt-1 text-[10px] font-medium text-danger">{errors.budget}</p>}
            </div>
            <div>
              <label className="label" htmlFor="project-area">Total Construction Area (sq. ft.) *</label>
              <input id="project-area" type="number" min="1" className={`input ${errors.area ? 'border-danger' : ''}`} value={values.area} onChange={(e) => set('area', e.target.value)} placeholder="2500" />
              {errors.area && <p className="mt-1 text-[10px] font-medium text-danger">{errors.area}</p>}
            </div>
            <div>
              <label className="label" htmlFor="project-floors">Number of Floors *</label>
              <input id="project-floors" type="number" min="1" max="60" className={`input ${errors.floors ? 'border-danger' : ''}`} value={values.floors} onChange={(e) => set('floors', e.target.value)} />
              {errors.floors && <p className="mt-1 text-[10px] font-medium text-danger">{errors.floors}</p>}
            </div>
            <div>
              <label className="label" htmlFor="project-start">Start Date *</label>
              <input id="project-start" type="date" className={`input ${errors.startDate ? 'border-danger' : ''}`} value={values.startDate} onChange={(e) => set('startDate', e.target.value)} />
              {errors.startDate && <p className="mt-1 text-[10px] font-medium text-danger">{errors.startDate}</p>}
            </div>
            <div>
              <label className="label" htmlFor="project-end">Expected Completion *</label>
              <input id="project-end" type="date" className={`input ${errors.expectedCompletion ? 'border-danger' : ''}`} value={values.expectedCompletion} onChange={(e) => set('expectedCompletion', e.target.value)} />
              {errors.expectedCompletion && <p className="mt-1 text-[10px] font-medium text-danger">{errors.expectedCompletion}</p>}
            </div>
          </div>
        </div>
      )}

      {step === 2 && (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="foundation">Foundation Type *</label>
              <select id="foundation" className="input" value={values.foundationType} onChange={(e) => set('foundationType', e.target.value)}>
                {foundations.map((item) => <option key={item}>{item}</option>)}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="structure">Structural System *</label>
              <select id="structure" className="input" value={values.structuralSystem} onChange={(e) => set('structuralSystem', e.target.value)}>
                {structures.map((item) => <option key={item}>{item}</option>)}
              </select>
            </div>
          </div>
          <div>
            <label className="label">Major Construction Activities *</label>
            <div className="flex flex-wrap gap-1.5">
              {activitiesCatalog.map((activity) => {
                const active = values.activities.includes(activity);
                return (
                  <button key={activity} type="button" onClick={() => toggleActivity(activity)} className={`rounded-lg border px-2.5 py-1.5 text-[11px] font-medium transition-colors ${active ? 'border-primary/30 bg-blue-50 text-primary' : 'border-slate-200 text-slate-500 hover:border-slate-300'}`}>
                    {active && <Check size={10} className="mr-1 inline" />}{activity}
                  </button>
                );
              })}
            </div>
            {errors.activities && <p className="mt-1.5 text-[10px] font-medium text-danger">{errors.activities}</p>}
          </div>
          <div>
            <label className="label" htmlFor="specs">Material Specifications</label>
            <textarea id="specs" rows={4} className="input resize-none" value={values.materialSpecifications} onChange={(e) => set('materialSpecifications', e.target.value)} placeholder="Grades, brands and technical specifications..." />
          </div>
          <div className="rounded-lg bg-blue-50/60 p-3 text-[11px] leading-relaxed text-blue-700">
            These details are persisted to backend and evaluated by the Historical & Material Requirement engine.
          </div>
        </div>
      )}

      {step === 3 && (
        <div className="space-y-5">
          <div>
            <label className="label">Upload BOQ</label>
            <button type="button" onClick={() => fileRef.current?.click()} className="flex w-full flex-col items-center gap-1.5 rounded-xl border-2 border-dashed border-slate-200 bg-slate-50/50 px-4 py-6 text-center hover:border-primary/40 hover:bg-blue-50/30 transition-colors">
              {boqFile ? <FileText size={22} className="text-primary" /> : <UploadCloud size={22} className="text-slate-400" />}
              <span className="text-xs font-semibold text-slate-600">{boqFile ? boqFile.name : 'Click to upload BOQ'}</span>
              <span className="text-[10px] text-slate-400">CSV, XLSX or PDF · attach BOQ reference</span>
            </button>
            <input ref={fileRef} type="file" accept=".csv,.xlsx,.xls,.pdf" className="hidden" onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) setBoqFile(file);
            }} />
            {boqFile && <p className="mt-1.5 text-[10px] text-success">BOQ file attached ({boqFile.name}) — add or confirm material lines below to store in backend.</p>}
          </div>

          <div className="rounded-xl border border-slate-200 p-3.5">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-bold text-navy">Add Material Manually / Existing Inventory</p>
              <span className="text-[10px] text-slate-400">{values.materials.length} added</span>
            </div>
            <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-7">
              <input aria-label="Material name" className="input col-span-2 py-2 text-xs" placeholder="Material" value={draftMaterial.name} onChange={(e) => setDraftMaterial((prev) => ({ ...prev, name: e.target.value }))} />
              <input aria-label="Required quantity" className="input py-2 text-xs" type="number" min="0" placeholder="Required" value={draftMaterial.required} onChange={(e) => setDraftMaterial((prev) => ({ ...prev, required: e.target.value }))} />
              <select aria-label="Material unit" className="input py-2 text-xs" value={draftMaterial.unit} onChange={(e) => setDraftMaterial((prev) => ({ ...prev, unit: e.target.value }))}>
                {units.map((unit) => <option key={unit}>{unit}</option>)}
              </select>
              <input aria-label="In-stock quantity" className="input py-2 text-xs" type="number" min="0" placeholder="In stock" value={draftMaterial.available} onChange={(e) => setDraftMaterial((prev) => ({ ...prev, available: e.target.value }))} />
              <input aria-label="Material rate in rupees" className="input py-2 text-xs" type="number" min="0" placeholder="Rate (₹)" value={draftMaterial.rate} onChange={(e) => setDraftMaterial((prev) => ({ ...prev, rate: e.target.value }))} />
              <button type="button" onClick={addMaterial} className="btn-primary py-2 text-xs"><Plus size={13} /> Add</button>
            </div>
            {errors.material && <p className="mt-1.5 text-[10px] font-medium text-danger">{errors.material}</p>}
            {values.materials.length > 0 && (
              <div className="mt-3 space-y-1.5">
                {values.materials.map((material, index) => (
                  <div key={`${material.name}-${index}`} className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-2 text-[11px]">
                    <span className="font-semibold text-slate-700">{material.name}</span>
                    <span className="text-slate-500">
                      Req. {formatNumber(material.required)} {material.unit} · In stock {formatNumber(material.available)} {material.unit}
                    </span>
                    <button type="button" onClick={() => removeMaterial(index)} className="text-slate-400 hover:text-danger" aria-label={`Remove ${material.name}`}>
                      <Trash2 size={12} />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-lg bg-blue-50/70 p-3 text-[11px] leading-relaxed text-blue-800">
            <AlertCircle size={13} className="mr-1 inline" />
            Material lines saved here persist to the backend workspace store and feed Requirement & Recovery matching.
          </div>

          {errors.name && (
            <p className="text-[10px] font-medium text-danger">Please complete the basic details before creating the project.</p>
          )}
        </div>
      )}

      <div className="mt-6 flex items-center justify-between gap-3 border-t border-slate-100 pt-4">
        <button type="button" onClick={step === 1 ? onCancel : () => setStep((prev) => prev - 1)} className="btn-secondary py-2 text-xs">
          <ChevronLeft size={14} /> {step === 1 ? 'Cancel' : 'Back'}
        </button>
        {step < 3 ? (
          <button key="btn-next-step" type="button" onClick={goNext} className="btn-primary py-2 text-xs">
            Continue <ChevronRight size={14} />
          </button>
        ) : (
          <button key="btn-submit-project" type="submit" disabled={submitting} className="btn-primary py-2 text-xs">
            {submitting ? <><Loader2 size={14} className="animate-spin" /> Saving…</> : <><Check size={14} /> {mode === 'edit' ? 'Save Changes' : 'Create Project'}</>}
          </button>
        )}
      </div>
    </form>
  );
}
