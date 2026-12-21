import { useMemo, useState } from 'react';
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Clock,
  Copy,
  FileText,
  FolderKanban,
  Link,
  Loader2,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Users,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import Badge from '../components/Badge';
import Modal from '../components/Modal';
import { SectionCard, DemoTag, InfoBanner, LoadingState, EmptyState } from '../components/Ui';
import { formatNumber } from '../utils/format';

const integrations = [
  {
    id: 'jira',
    name: 'Jira',
    description: 'Project and issue tracking for construction workflows',
    icon: ShieldCheck,
    connected: true,
    connectedSince: '2026-11-10',
    instance: 'nexuscycle.atlassian.net',
    projects: 4,
    documents: 0,
    statusText: 'Connected · Sync active',
  },
  {
    id: 'confluence',
    name: 'Confluence',
    description: 'Technical documentation, BOQs and project wikis',
    icon: FileText,
    connected: true,
    connectedSince: '2026-11-12',
    instance: 'nexuscycle.atlassian.net/wiki',
    projects: 0,
    documents: 18,
    statusText: 'Connected · Sync active',
  },
];

const connectedProjects = [
  {
    id: 'proj-jira-1',
    source: 'Jira',
    key: 'NX-402',
    title: 'Project Beta — Structural pour scheduling',
    type: 'Project',
    updated: '2026-12-01',
    link: 'https://nexuscycle.atlassian.net/browse/NX-402',
  },
  {
    id: 'proj-jira-2',
    source: 'Jira',
    key: 'NX-417',
    title: 'Project Gamma — Facade installation',
    type: 'Project',
    updated: '2026-11-28',
    link: 'https://nexuscycle.atlassian.net/browse/NX-417',
  },
  {
    id: 'proj-jira-3',
    source: 'Jira',
    key: 'NX-431',
    title: 'Project Delta — MEP rough-in',
    type: 'Project',
    updated: '2026-11-25',
    link: 'https://nexuscycle.atlassian.net/browse/NX-431',
  },
  {
    id: 'proj-con-1',
    source: 'Confluence',
    key: 'CONF-88',
    title: 'BoQ v2 — Project Beta material schedule',
    type: 'Document',
    updated: '2026-11-30',
    link: 'https://nexuscycle.atlassian.net/wiki/spaces/NX/pages/88',
  },
  {
    id: 'proj-con-2',
    source: 'Confluence',
    key: 'CONF-94',
    title: 'Waste management plan — Region MP',
    type: 'Document',
    updated: '2026-11-22',
    link: 'https://nexuscycle.atlassian.net/wiki/spaces/NX/pages/94',
  },
  {
    id: 'proj-con-3',
    source: 'Confluence',
    key: 'CONF-102',
    title: 'Approved supplier register',
    type: 'Document',
    updated: '2026-11-15',
    link: 'https://nexuscycle.atlassian.net/wiki/spaces/NX/pages/102',
  },
];

const aiTaskSuggestions = [
  {
    id: 'task-1',
    title: 'Create Jira epic for Project Beta cement replenishment',
    description: 'Link the pending procurement recommendation to a Jira epic so the site team tracks purchase and delivery.',
    source: 'Procurement recommendation · rec-004',
    confidence: 92,
    action: 'Create in Jira',
  },
  {
    id: 'task-2',
    title: 'Document waste variance findings in Confluence',
    description: 'Record the Project Beta cement variance hypothesis and site reconciliation outcome in the waste management plan.',
    source: 'Waste Intelligence Agent · wst-1',
    confidence: 85,
    action: 'Draft in Confluence',
  },
  {
    id: 'task-3',
    title: 'Create Jira task for surplus cement transfer Alpha → Delta',
    description: 'Track the approved 80-bag cement transfer from Site Alpha to Site Delta as a Jira task with delivery ETA.',
    source: 'Recovery recommendation · rec-002',
    confidence: 94,
    action: 'Create in Jira',
  },
  {
    id: 'task-4',
    title: 'Confluence page for Project Gamma BOQ revisions',
    description: 'Capture revised BOQ line items and material assumptions from the latest historical analysis.',
    source: 'Historical Intelligence Agent · Project Gamma',
    confidence: 78,
    action: 'Draft in Confluence',
  },
];

export default function AtlassianIntegration() {
  const { backendConnected, addToast } = useApp();
  const [syncing, setSyncing] = useState(false);
  const [taskModal, setTaskModal] = useState(null);

  const runSync = async () => {
    setSyncing(true);
    try {
      addToast('success', 'Atlassian sync complete', 'Jira and Confluence records refreshed from the demo workspace.');
    } catch (err) {
      addToast('error', 'Sync failed', err.message);
    } finally {
      setSyncing(false);
    }
  };

  const createTask = (task) => {
    setTaskModal(null);
    addToast('success', 'Task created', `${task.title} has been created in ${task.source.split(' ')[0]}.`);
  };

  const projectColumns = [
    { key: 'source', header: 'Source', render: (p) => <span className="text-[11px] font-semibold text-slate-600 uppercase tracking-wide">{p.source}</span> },
    { key: 'key', header: 'Key', render: (p) => <span className="text-xs font-mono font-bold text-navy">{p.key}</span> },
    { key: 'title', header: 'Title', render: (p) => <span className="text-xs font-bold text-navy">{p.title}</span> },
    { key: 'type', header: 'Type', render: (p) => <Badge tone="neutral">{p.type}</Badge> },
    { key: 'updated', header: 'Updated', render: (p) => <span className="text-xs text-slate-500">{p.updated}</span> },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (p) => (
        <button
          onClick={() => { window.open(p.link, '_blank', 'noopener'); }}
          className="text-xs font-semibold text-primary hover:underline"
          title="Open in Atlassian"
        >
          Open <ArrowRight size={12} />
        </button>
      ),
    },
  ];

  return (
    <div className="fade-up">
      <PageHeader
        title="Atlassian Integration"
        subtitle="Connect Jira and Confluence to track construction work and documentation alongside material intelligence."
        badge={<DemoTag tone={backendConnected ? 'emerald' : 'danger'}>{backendConnected ? 'Integration ready' : 'Offline'}</DemoTag>}
        actions={
          <>
            <button onClick={runSync} disabled={syncing} className="btn-secondary">
              {syncing ? <Loader2 size={15} className="animate-spin" /> : <RefreshCw size={15} />}
              {syncing ? 'Syncing…' : 'Sync Now'}
            </button>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {integrations.map((integration) => {
          const Icon = integration.icon;
          return (
            <div key={integration.id} className="card p-5">
              <div className="flex items-start justify-between gap-3 mb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-xl ${integration.connected ? 'bg-emerald-50 text-emerald-600' : 'bg-red-50 text-red-600'}`}>
                      <Icon size={17} />
                    </span>
                    <h3 className="text-sm font-bold text-navy">{integration.name}</h3>
                  </div>
                  <p className="mt-0.5 text-xs text-slate-500">{integration.description}</p>
                </div>
                <Badge tone={integration.connected ? 'success' : 'danger'} dot>
                  {integration.connected ? 'Connected' : 'Disconnected'}
                </Badge>
              </div>
              <div className="space-y-2 text-xs text-slate-500">
                <div className="flex justify-between">
                  <span>Instance</span>
                  <span className="font-medium text-slate-700 truncate max-w-[120px]">{integration.instance}</span>
                </div>
                <div className="flex justify-between">
                  <span>Connected since</span>
                  <span className="font-medium text-slate-700">{integration.connectedSince}</span>
                </div>
                <div className="flex justify-between">
                  <span>Status</span>
                  <span className="font-medium text-slate-600">{integration.statusText}</span>
                </div>
              </div>
              <div className="mt-5 rounded-lg bg-slate-50 p-3 border border-slate-100">
                <div className="flex items-center justify-between gap-2 mb-2">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Linked {integration.name.toLowerCase() === 'jira' ? 'projects' : 'documents'}</p>
                  <span className="text-xs font-bold text-navy">
                    {integration.name === 'Jira' ? integration.projects : integration.documents}
                  </span>
                </div>
                <button
                  onClick={() => {
                    addToast('info', 'Reauthentication', `Reconnect ${integration.name} via OAuth (demo only).`);
                  }}
                  className="text-xs font-semibold text-primary hover:underline flex items-center gap-1"
                >
                  Reconnect <AlertCircle size={12} />
                </button>
              </div>
            </div>
          );
        })}
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-2">
        <SectionCard title="Connected Projects & Documents" subtitle="Jira issues and Confluence pages linked to this workspace">
          <div className="card overflow-hidden">
            {connectedProjects.length === 0 ? (
              <EmptyState icon={FolderKanban} title="No connected records" description="Connect Jira or Confluence to see linked projects and documents here." />
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      {projectColumns.map((column) => <th key={column.key} scope="col" className="th">{column.header}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {connectedProjects.map((project) => (
                      <tr key={project.id}>
                        {projectColumns.map((column) => (
                          <td key={column.key} className="td">{column.render ? column.render(project) : project[column.key]}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <div className="border-t border-slate-100 p-4 text-[11px] text-slate-500 flex items-center justify-between">
              <span>{connectedProjects.length} records linked</span>
              <button
                onClick={() => addToast('info', 'Copy', 'Integration connection details copied to clipboard.')}
                className="flex items-center gap-1 text-primary hover:underline"
                title="Copy connection string"
              >
                <Copy size={13} /> Copy string
              </button>
            </div>
          </div>
        </SectionCard>

        <SectionCard title="AI-Generated Task Suggestions" subtitle="Tasks drafted from recommendations and waste findings">
          <div className="space-y-3">
            {aiTaskSuggestions.map((task) => (
              <div key={task.id} className="rounded-xl border border-slate-100 p-3.5 transition-colors hover:border-slate-200">
                <div className="flex items-start justify-between gap-2 mb-2">
                  <div className="flex items-center gap-2">
                    <Badge tone={task.confidence >= 90 ? 'success' : 'warning'} dot>
                      {task.confidence}% match
                    </Badge>
                    <span className="text-[10px] text-slate-400">{task.source}</span>
                  </div>
                  <button
                    onClick={() => createTask(task)}
                    className="btn-primary py-1.5 text-[10px] shrink-0"
                    title={task.action}
                  >
                    {task.action}
                  </button>
                </div>
                <p className="text-xs font-bold text-navy leading-snug">{task.title}</p>
                <p className="mt-0.5 text-[10px] leading-relaxed text-slate-500">{task.description}</p>
              </div>
            ))}
          </div>
          <button
            onClick={() => addToast('info', 'Generate', 'New AI task suggestions will appear as recommendations are reviewed.')}
            className="btn-secondary mt-3 w-full py-2 text-xs"
          >
            <Sparkles size={13} /> Refresh suggestions
          </button>
        </SectionCard>
      </div>

      <div className="mt-5 rounded-xl border border-blue-100 bg-blue-50/50 p-5 sm:p-6">
        <div className="flex items-start gap-3">
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-blue-100 text-primary">
            <Info size={18} />
          </span>
          <div>
            <p className="text-sm font-bold text-navy">Atlassian integration is not yet wired to a live backend.</p>
            <p className="mt-0.5 text-[10px] leading-relaxed text-blue-700">
              Jira and Confluence connection status, linked records and AI task suggestions are shown with clearly labeled demo data. When the FastAPI backend is available,
              connection management and sync will call the integration endpoints. No data is written to Jira or Confluence from this frontend demo.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
