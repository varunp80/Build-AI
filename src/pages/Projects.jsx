import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  ArrowRight,
  Building2,
  ChevronLeft,
  ChevronRight,
  FolderKanban,
  LayoutGrid,
  List,
  MapPin,
  Pencil,
  Plus,
  Search,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import Badge, { statusTone } from '../components/Badge';
import Modal from '../components/Modal';
import ProjectForm from '../components/ProjectForm';
import DataTable from '../components/DataTable';
import { EmptyState, ProgressBar, Tabs } from '../components/Ui';
import { formatCurrency, formatDate, formatNumber } from '../utils/format';

const PAGE_SIZE = 9;
const TABLE_PAGE_SIZE = 10;

export default function Projects() {
  const { projects, createProject, updateProject, addToast } = useApp();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState(searchParams.get('status') || 'all');
  const [view, setView] = useState('grid');
  const [sort, setSort] = useState('recent');
  const [type, setType] = useState('all');
  const [page, setPage] = useState(1);
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [showFilters, setShowFilters] = useState(false);

  useEffect(() => {
    if (searchParams.get('new') === '1') {
      setEditing(null);
      setShowForm(true);
      setSearchParams((prev) => {
        const next = new URLSearchParams(prev);
        next.delete('new');
        return next;
      }, { replace: true });
    }
  }, [searchParams, setSearchParams]);

  // Keep the status filter in sync with deep links and browser back/forward.
  useEffect(() => {
    setStatus(searchParams.get('status') || 'all');
  }, [searchParams]);

  useEffect(() => setPage(1), [search, status, sort, type, view]);

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    const list = projects.filter((project) => {
      const matchesSearch = !term || `${project.name} ${project.location} ${project.code} ${project.manager}`.toLowerCase().includes(term);
      const matchesStatus = status === 'all' || project.status === status;
      const matchesType = type === 'all' || project.constructionType === type;
      return matchesSearch && matchesStatus && matchesType;
    });
    return list.sort((a, b) => {
      if (sort === 'name') return a.name.localeCompare(b.name);
      if (sort === 'area') return b.area - a.area;
      if (sort === 'progress') return b.progress - a.progress;
      return (b.lastUpdated || '').localeCompare(a.lastUpdated || '');
    });
  }, [projects, search, status, type, sort]);

  const pageSize = view === 'grid' ? PAGE_SIZE : TABLE_PAGE_SIZE;
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const currentPage = Math.min(page, totalPages);
  const visible = filtered.slice((currentPage - 1) * pageSize, currentPage * pageSize);

  const counts = useMemo(() => ({
    all: projects.length,
    active: projects.filter((p) => p.status === 'active').length,
    completed: projects.filter((p) => p.status === 'completed').length,
  }), [projects]);

  const handleCreate = async (data) => {
    setSubmitting(true);
    try {
      const project = await createProject({ ...data, status: 'active' });
      setShowForm(false);
      navigate(`/projects/${project.id}`);
    } finally {
      setSubmitting(false);
    }
  };

  const handleEdit = async (data) => {
    if (!editing) return;
    setSubmitting(true);
    try {
      await updateProject(editing.id, data);
      setShowForm(false);
      setEditing(null);
    } finally {
      setSubmitting(false);
    }
  };

  const openEdit = (project) => {
    setEditing(project);
    setShowForm(true);
  };

  const resetFilters = () => {
    setSearch('');
    setStatus('all');
    setType('all');
    setSort('recent');
    addToast('info', 'Filters cleared', 'Showing the full project portfolio.');
  };

  const columns = [
    {
      key: 'name',
      header: 'Project',
      render: (project) => (
        <div className="flex items-center gap-2.5">
          <span className="grid h-8 w-8 place-items-center rounded-lg bg-slate-100 text-slate-500"><Building2 size={15} /></span>
          <div>
            <p className="text-xs font-bold text-navy">{project.name}</p>
            <p className="text-[10px] text-slate-400">{project.code} · {project.manager}</p>
          </div>
        </div>
      ),
    },
    { key: 'location', header: 'Location', render: (p) => <span className="text-xs text-slate-500">{p.location}</span> },
    { key: 'type', header: 'Type', render: (p) => <span className="text-xs text-slate-500">{p.constructionType}</span> },
    { key: 'area', header: 'Area', render: (p) => <span className="text-xs font-medium text-slate-600">{formatNumber(p.area)} sq. ft.</span> },
    { key: 'status', header: 'Status', render: (p) => <Badge tone={statusTone(p.status)} dot>{p.status}</Badge> },
    {
      key: 'progress',
      header: 'Progress',
      render: (p) => <div className="w-24"><ProgressBar value={p.progress} tone={p.status === 'completed' ? 'green' : 'blue'} /><p className="mt-1 text-right text-[9px] text-slate-400">{p.progress}%</p></div>,
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (p) => (
        <div className="flex justify-end gap-1">
          <button onClick={() => openEdit(p)} className="btn-ghost p-2" aria-label={`Edit ${p.name}`}><Pencil size={13} /></button>
          <button onClick={() => navigate(`/projects/${p.id}`)} className="btn-secondary py-1.5 text-[10px]">View</button>
        </div>
      ),
    },
  ];

  return (
    <div className="fade-up">
      <PageHeader
        title="Projects"
        subtitle="Manage active and completed construction projects in one workspace."
        actions={
          <button onClick={() => { setEditing(null); setShowForm(true); }} className="btn-primary">
            <Plus size={16} /> Add New Project
          </button>
        }
      />

      <div className="card mb-5 p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-1 flex-col gap-3 sm:flex-row sm:items-center">
            <div className="flex min-w-0 flex-1 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2.5 sm:max-w-xs">
              <Search size={15} className="shrink-0 text-slate-400" />
              <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search projects, locations, codes..." className="w-full bg-transparent text-xs focus:outline-none" />
              {search && <button onClick={() => setSearch('')} aria-label="Clear search"><X size={13} className="text-slate-400" /></button>}
            </div>
            <Tabs
              value={status}
              onChange={setStatus}
              tabs={[
                { value: 'all', label: 'All', count: counts.all },
                { value: 'active', label: 'Active', count: counts.active },
                { value: 'completed', label: 'Completed', count: counts.completed },
              ]}
            />
          </div>
          <div className="flex items-center gap-2">
            <button onClick={() => setShowFilters((v) => !v)} className={`btn-secondary py-2 text-xs ${showFilters ? 'border-primary/30 bg-blue-50 text-primary' : ''}`}>
              <SlidersHorizontal size={14} /> Filters
            </button>
            <select value={sort} onChange={(e) => setSort(e.target.value)} className="input w-auto py-2 text-xs" aria-label="Sort projects">
              <option value="recent">Recently updated</option>
              <option value="name">Name A–Z</option>
              <option value="area">Largest area</option>
              <option value="progress">Most progress</option>
            </select>
            <div className="flex rounded-lg border border-slate-200 bg-white p-0.5">
              <button onClick={() => setView('grid')} className={`rounded-md p-1.5 ${view === 'grid' ? 'bg-slate-100 text-navy' : 'text-slate-400'}`} aria-label="Grid view"><LayoutGrid size={15} /></button>
              <button onClick={() => setView('table')} className={`rounded-md p-1.5 ${view === 'table' ? 'bg-slate-100 text-navy' : 'text-slate-400'}`} aria-label="Table view"><List size={15} /></button>
            </div>
          </div>
        </div>
        {showFilters && (
          <div className="mt-3 flex flex-wrap items-end gap-3 border-t border-slate-100 pt-3">
            <div>
              <label className="label" htmlFor="type-filter">Construction type</label>
              <select id="type-filter" value={type} onChange={(e) => setType(e.target.value)} className="input w-auto py-2 text-xs">
                <option value="all">All types</option>
                {['Residential', 'Commercial', 'Institutional', 'Industrial', 'Mixed-use'].map((item) => <option key={item}>{item}</option>)}
              </select>
            </div>
            <button onClick={resetFilters} className="btn-ghost py-2 text-xs">Reset filters</button>
            <span className="ml-auto text-[11px] text-slate-400">{filtered.length} project{filtered.length === 1 ? '' : 's'} match</span>
          </div>
        )}
      </div>

      {filtered.length === 0 ? (
        <div className="card">
          <EmptyState
            icon={FolderKanban}
            title="No projects match your filters"
            description="Try a different search term or clear the status filter to see the complete portfolio."
            action={<button onClick={resetFilters} className="btn-secondary text-xs">Clear filters</button>}
          />
        </div>
      ) : view === 'grid' ? (
        <div className="grid gap-4 sm:grid-cols-2 2xl:grid-cols-3">
          {visible.map((project) => (
            <article key={project.id} className="card group p-5 transition-all duration-200 hover:-translate-y-0.5 hover:shadow-lift">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-3 min-w-0">
                  <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-navy text-white">
                    <Building2 size={18} />
                  </span>
                  <div className="min-w-0">
                    <h3 className="truncate text-sm font-bold text-navy">{project.name}</h3>
                    <p className="mt-0.5 flex items-center gap-1 text-[10px] text-slate-400">
                      <MapPin size={10} /> <span className="truncate">{project.location}</span>
                    </p>
                  </div>
                </div>
                <Badge tone={statusTone(project.status)} dot>{project.status}</Badge>
              </div>

              <div className="mt-4 grid grid-cols-3 gap-2 rounded-xl bg-slate-50 p-3">
                <div>
                  <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">Area</p>
                  <p className="mt-0.5 text-xs font-bold text-navy">{formatNumber(project.area)} <span className="text-[9px] font-medium text-slate-400">sq.ft.</span></p>
                </div>
                <div>
                  <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">Floors</p>
                  <p className="mt-0.5 text-xs font-bold text-navy">{project.floors}</p>
                </div>
                <div>
                  <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">Budget</p>
                  <p className="mt-0.5 text-xs font-bold text-navy">{formatCurrency(project.budget, true)}</p>
                </div>
              </div>

              <div className="mt-3 flex items-center justify-between gap-2 text-[10px] text-slate-400">
                <span>{project.constructionType} · {project.structuralSystem}</span>
                <span>{project.code}</span>
              </div>

              <div className="mt-3">
                <ProgressBar value={project.progress} tone={project.status === 'completed' ? 'green' : 'blue'} label="Completion" right={`${project.progress}%`} />
              </div>

              <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
                <p className="text-[10px] text-slate-400">Updated {formatDate(project.lastUpdated, { day: '2-digit', month: 'short' })}</p>
                <div className="flex gap-1">
                  <button onClick={() => openEdit(project)} className="btn-ghost p-2" aria-label={`Edit ${project.name}`}><Pencil size={13} /></button>
                  <button onClick={() => navigate(`/projects/${project.id}`)} className="btn-secondary py-1.5 text-[10px]">
                    View details <ArrowRight size={11} />
                  </button>
                </div>
              </div>
            </article>
          ))}
        </div>
      ) : (
        <div className="card overflow-hidden">
          <DataTable columns={columns} rows={visible} />
        </div>
      )}

      {filtered.length > 0 && (
        <div className="mt-5 flex flex-col items-center justify-between gap-3 sm:flex-row">
          <p className="text-[11px] text-slate-400">
            Showing {(currentPage - 1) * pageSize + 1}–{Math.min(currentPage * pageSize, filtered.length)} of {filtered.length} projects
          </p>
          <div className="flex items-center gap-1.5">
            <button onClick={() => setPage((p) => Math.max(1, p - 1))} disabled={currentPage === 1} className="btn-secondary p-2" aria-label="Previous page"><ChevronLeft size={14} /></button>
            {Array.from({ length: totalPages }, (_, i) => i + 1).slice(0, 7).map((num) => (
              <button key={num} onClick={() => setPage(num)} className={`h-8 w-8 rounded-lg text-xs font-semibold ${currentPage === num ? 'bg-primary text-white' : 'border border-slate-200 bg-white text-slate-500 hover:bg-slate-50'}`}>{num}</button>
            ))}
            <button onClick={() => setPage((p) => Math.min(totalPages, p + 1))} disabled={currentPage === totalPages} className="btn-secondary p-2" aria-label="Next page"><ChevronRight size={14} /></button>
          </div>
        </div>
      )}

      <Modal
        open={showForm}
        onClose={() => { setShowForm(false); setEditing(null); }}
        title={editing ? `Edit ${editing.name}` : 'Create New Project'}
        subtitle={editing ? 'Update project information. Changes are saved locally.' : 'Add a project to the BuildCycle AI intelligence workspace.'}
        size="lg"
      >
        <ProjectForm
          key={editing?.id || 'new'}
          project={editing}
          mode={editing ? 'edit' : 'create'}
          onSubmit={editing ? handleEdit : handleCreate}
          onCancel={() => { setShowForm(false); setEditing(null); }}
          submitting={submitting}
        />
      </Modal>
    </div>
  );
}
