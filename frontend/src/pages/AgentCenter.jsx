import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Bot,
  CheckCircle2,
  Clock,
  Cpu,
  FileText,
  Loader2,
  Play,
  ShieldCheck,
  Sparkles,
  Workflow,
  Zap,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import AgentCard from '../components/AgentCard';
import Modal from '../components/Modal';
import WorkflowDiagram from '../components/WorkflowDiagram';
import Badge from '../components/Badge';
import { SectionCard, DemoTag, InfoBanner, ProgressBar } from '../components/Ui';
import { workflowSteps } from '../data/mockData';
import { normalizeResolvedEvidence } from '../utils/adapters';
import { agentCompleteness } from '../utils/agentStatus';

const scenarios = [
  { id: 'A', label: 'Scenario A · Verified Transformer Reuse (CLEARED)' },
  { id: 'B', label: 'Scenario B · Physical Availability Unverified (UNRESOLVED)' },
  { id: 'C', label: 'Scenario C · Voltage Mismatch (ELIMINATED)' },
  { id: 'D', label: 'Scenario D · Condition Inspection Required (UNRESOLVED)' },
  { id: 'E', label: 'Scenario E · Transfer Authorization Missing (UNRESOLVED)' },
  { id: 'F_UNRESOLVED', label: 'Scenario F · Unresolved Spec Conflict (UNRESOLVED)' },
  { id: 'F_RECONCILED', label: 'Scenario F-R · T1 Conflict Reconciled (CLEARED)' },
  { id: 'G', label: 'Scenario G · Commercial Budget Exceeded (ELIMINATED)' },
];

const gateTone = (status) =>
  status === 'PASS' ? 'success' : status === 'FAIL' ? 'danger' : 'warning';

export default function AgentCenter() {
  const {
    agents,
    agentRuns,
    latestWorkflowResult,
    runAgentWorkflow,
    getEvidenceDetail,
    backendConnected,
    stats,
    addToast,
  } = useApp();

  const [scenario, setScenario] = useState('A');
  const [activeStep, setActiveStep] = useState(6);
  const [selectedStep, setSelectedStep] = useState(5);
  const [running, setRunning] = useState(false);
  const [selectedAgent, setSelectedAgent] = useState(null);
  const [evidenceModal, setEvidenceModal] = useState(null);
  const [loadingEvidence, setLoadingEvidence] = useState(false);

  const statsSummary = useMemo(() => {
    const runs = agents.reduce((sum, agent) => sum + (Number(agent.runs) || 0), 0);
    const withRuns = agents.filter((agent) => Number(agent.runs) > 0 && agent.successRate !== null && agent.successRate !== undefined);
    const avg = withRuns.length
      ? Math.round(withRuns.reduce((sum, agent) => sum + Number(agent.successRate), 0) / withRuns.length)
      : null;
    const registered = agents.filter((a) => a.status === 'Active' || a.status === 'Registered').length;
    return { runs, avg, registered };
  }, [agents]);

  const executeWorkflow = async () => {
    if (running) return;
    setRunning(true);
    setActiveStep(0);
    try {
      const payload = scenario === 'A' ? {} : { scenario };
      await runAgentWorkflow(payload);
      setActiveStep(6);
      setSelectedStep(6);
    } catch {
      // Toast handled by AppContext
    } finally {
      setRunning(false);
    }
  };

  const inspectEvidence = async (evidenceId) => {
    setLoadingEvidence(true);
    try {
      const detail = await getEvidenceDetail(evidenceId);
      setEvidenceModal(detail);
    } catch (err) {
      addToast('error', 'Evidence lookup failed', err.message);
    } finally {
      setLoadingEvidence(false);
    }
  };

  const selectedWorkflow = workflowSteps[selectedStep] || workflowSteps[0];
  const rec = latestWorkflowResult?.recommendation;
  const primaryOpt = rec?.option_assessments?.[0];
  const gates = primaryOpt?.dimensions || {};
  const runList = latestWorkflowResult?.agentRuns || agentRuns;
  const resolvedEvidence = normalizeResolvedEvidence(latestWorkflowResult?.resolvedEvidence);
  const completeness = rec ? agentCompleteness(rec) : null;

  return (
    <div className="fade-up">
      <PageHeader
        title="AI Agent Center"
        subtitle="Execute the real 8-agent orchestrator via FastAPI, inspect Dev 1 canonical runs, gate findings, and EV-* evidence."
        badge={<DemoTag tone={backendConnected ? 'emerald' : 'danger'}>{backendConnected ? '8-Agent Orchestrator' : 'Offline'}</DemoTag>}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Orchestrator test scenario"
              value={scenario}
              onChange={(e) => setScenario(e.target.value)}
              className="input py-2 text-xs"
            >
              {scenarios.map((s) => (
                <option key={s.id} value={s.id}>{s.label}</option>
              ))}
            </select>
            <button onClick={executeWorkflow} disabled={running} className="btn-primary shrink-0">
              {running ? <Loader2 size={15} className="animate-spin" /> : <Play size={15} />}
              {running ? 'Running 8 Agents…' : 'Run Full Agent Workflow'}
            </button>
          </div>
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { label: 'Registered Agents', value: `${statsSummary.registered} / ${agents.length}`, sub: 'From MCP dispatcher registry', icon: Bot, tone: 'bg-blue-50 text-primary' },
          { label: 'Backend Agent Runs', value: statsSummary.runs, sub: 'Persisted in agent_runs table', icon: Zap, tone: 'bg-violet-50 text-violet-600' },
          { label: 'Run Success Rate', value: statsSummary.avg === null ? '—' : `${statsSummary.avg}%`, sub: statsSummary.avg === null ? 'No persisted runs yet' : 'Across agents with runs', icon: CheckCircle2, tone: 'bg-emerald-50 text-success' },
          { label: 'Pending Human Reviews', value: stats.pendingApprovals, sub: 'Gated in Decision Center', icon: Clock, tone: 'bg-amber-50 text-warning' },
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

      <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {agents.map((agent) => (
          <AgentCard
            key={agent.id}
            agent={agent}
            selected={selectedAgent?.id === agent.id}
            onView={(item) => setSelectedAgent(item)}
          />
        ))}
      </div>

      {rec && (
        <div className="mt-5 card p-5 fade-up border-l-4 border-l-primary">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone={primaryOpt?.tier === 'CLEARED' ? 'success' : primaryOpt?.tier === 'ELIMINATED' ? 'danger' : 'warning'} dot>
                  {primaryOpt?.tier || 'EVALUATED'}
                </Badge>
                <Badge tone="info">{rec.decision}</Badge>
                <span className="text-[11px] text-slate-400">ID: {rec.recommendation_id}</span>
              </div>
              <h2 className="mt-2 text-base font-extrabold text-navy">
                Latest Orchestrator Outcome: {rec.decision}
              </h2>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">{rec.rationale}</p>
            </div>
            <Link to="/decisions" className="btn-primary text-xs">
              Open Decision Center <ArrowRight size={13} />
            </Link>
          </div>

          {completeness && !completeness.isComplete && (
            <div className="mt-4">
              <InfoBanner tone="warning" title={`Incomplete eight-agent analysis (${completeness.reported}/${completeness.total} reported)`}>
                {completeness.missing.length > 0 && `Missing: ${completeness.missing.join(', ')}. `}
                {completeness.nonComplete.length > 0 && `Non-COMPLETE: ${completeness.nonComplete.join(', ')}. `}
                Missing or partial agents are not reported as complete.
              </InfoBanner>
            </div>
          )}

          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {Object.entries(gates).map(([gateKey, dim]) => (
              <div key={gateKey} className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
                <div className="flex items-center justify-between gap-1">
                  <p className="text-[10px] font-bold text-navy">{gateKey}</p>
                  <Badge tone={gateTone(dim.status)}>{dim.status}</Badge>
                </div>
                <p className="mt-1 text-[10px] text-slate-500">
                  Confidence: {dim.confidence?.score !== undefined ? `${Math.round(dim.confidence.score * 100)}% (${dim.confidence.band})` : 'N/A'}
                </p>
                {dim.missing_items?.length > 0 && (
                  <p className="mt-1 text-[10px] font-medium text-danger">
                    Missing: {dim.missing_items.join(', ')}
                  </p>
                )}
                {dim.evidence_ids?.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {dim.evidence_ids.slice(0, 4).map((eid) => (
                      <button
                        key={eid}
                        type="button"
                        onClick={() => inspectEvidence(eid)}
                        className="rounded bg-white px-1.5 py-0.5 text-[9px] font-semibold text-primary ring-1 ring-blue-200 hover:bg-blue-50"
                      >
                        {eid}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>

          {(rec.unresolved_contradictions?.length > 0 || rec.required_human_reviews?.length > 0) && (
            <div className="mt-4 grid gap-3 lg:grid-cols-2">
              {rec.unresolved_contradictions?.length > 0 && (
                <div className="rounded-xl border border-red-200 bg-red-50/60 p-3 text-xs text-red-900">
                  <p className="flex items-center gap-1.5 font-bold"><AlertTriangle size={13} /> Unresolved Contradictions</p>
                  <ul className="mt-1 space-y-1 text-[11px]">
                    {rec.unresolved_contradictions.map((c, idx) => (
                      <li key={idx}>• {c.summary || c.attribute_key || JSON.stringify(c)}</li>
                    ))}
                  </ul>
                </div>
              )}
              {rec.required_human_reviews?.length > 0 && (
                <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-3 text-xs text-amber-900">
                  <p className="flex items-center gap-1.5 font-bold"><ShieldCheck size={13} /> Required Human Reviews</p>
                  <ul className="mt-1 space-y-1 text-[11px]">
                    {rec.required_human_reviews.map((r, idx) => (
                      <li key={idx}>• {r.description || r.gate || r.review_id || JSON.stringify(r)}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {resolvedEvidence.length > 0 && (
            <div className="mt-4 border-t border-slate-100 pt-3">
              <p className="text-[11px] font-bold text-navy">Resolved Source Documents ({resolvedEvidence.length} EV-* links verified in Dev 1 canonical)</p>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {resolvedEvidence.map((ev) => (
                  <button
                    key={ev.evidence_id}
                    type="button"
                    onClick={() => inspectEvidence(ev.evidence_id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[10px] font-semibold text-slate-700 hover:border-primary/40 hover:text-primary"
                  >
                    <FileText size={11} />
                    {ev.evidence_id} · {ev.source_document_id || ev.document_id || '—'} ({ev.evidence_tier})
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-12">
        <SectionCard
          className="xl:col-span-7"
          title="Multi-Agent Pipeline"
          subtitle="MCP Dispatcher -> 8 Specialist Agents -> Decision Engine & Safety Gates"
          action={<Badge tone={running ? 'info' : 'success'} dot>{running ? 'Executing Orchestrator' : 'Ready'}</Badge>}
        >
          <WorkflowDiagram
            steps={workflowSteps}
            activeStep={activeStep}
            onSelect={(index) => { setSelectedStep(index); setActiveStep(index); }}
          />

          <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50/60 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="grid h-7 w-7 place-items-center rounded-lg bg-white text-primary ring-1 ring-slate-200">
                  <Workflow size={14} />
                </span>
                <p className="text-xs font-bold text-navy">{selectedWorkflow.name}</p>
              </div>
              <Badge tone="info">Stage {selectedStep + 1} / {workflowSteps.length}</Badge>
            </div>
            <p className="mt-2 text-[11px] leading-relaxed text-slate-500">{selectedWorkflow.description}</p>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {['Dev 1 canonical', 'MCP Allowlist Enforced', 'EV-* Hash Verified', 'Safety Gates G1-G4 + C'].map((tag) => (
                <span key={tag} className="rounded-md bg-white px-2 py-1 text-[9px] font-semibold text-slate-500 ring-1 ring-slate-200">{tag}</span>
              ))}
            </div>
          </div>

          <div className="mt-3">
            <ProgressBar value={running ? 45 : 100} tone="blue" label="Orchestration status" right={running ? 'Executing…' : 'Synchronized'} />
          </div>
        </SectionCard>

        <SectionCard
          className="xl:col-span-5"
          title="Backend Agent Runs Log"
          subtitle="Live execution telemetry from agent_runs table"
          action={<Badge tone="success">{runList.length} runs</Badge>}
        >
          <div className="space-y-2.5 max-h-[360px] overflow-y-auto pr-1">
            {runList.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-200 py-8 text-center text-xs text-slate-400">
                Click "Run Full Agent Workflow" to execute all 8 specialist agents against Dev 1 canonical.
              </div>
            ) : (
              runList.map((run) => (
                <div key={run.run_id} className="flex items-center justify-between gap-2 rounded-xl border border-slate-100 bg-slate-50/60 p-3">
                  <div className="min-w-0">
                    <p className="truncate text-xs font-bold text-navy">{run.agent_id}</p>
                    <p className="text-[10px] text-slate-400">Run: {run.run_id}</p>
                  </div>
                  <Badge tone={run.status === 'SUCCEEDED' || run.status === 'COMPLETED' ? 'success' : 'info'}>
                    {run.status}
                  </Badge>
                </div>
              ))
            )}
          </div>
          <div className="mt-4">
            <InfoBanner tone="info" title="Evidence & Safety Gate Policy">
              Every recommendation above originates from the real <code className="rounded bg-white px-1">POST /api/v1/workflows/run</code> orchestrator endpoint and requires explicit human sign-off before execution.
            </InfoBanner>
          </div>
        </SectionCard>
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-3">
        <SectionCard title="Orchestration Rules" subtitle="Backend invariant enforcement" className="lg:col-span-2">
          <div className="grid gap-3 sm:grid-cols-2">
            {[
              { icon: Cpu, title: 'Read-only specialist agents', detail: 'Agents cannot fabricate EV-* IDs, promote evidence tiers, or write VerificationEvents.' },
              { icon: Activity, title: 'Evidence-first resolution', detail: 'Every gate assertion resolves to real documents in backend.' },
              { icon: CheckCircle2, title: 'Human-in-the-loop approval', detail: 'Non-CLEARED options remain blocked with HTTP 409 until mandatory gates PASS.' },
              { icon: Sparkles, title: 'Canonical transformer + portfolio', detail: 'Supports transformer scenarios A–G and portfolio material reuse.' },
            ].map((rule) => {
              const Icon = rule.icon;
              return (
                <div key={rule.title} className="flex gap-2.5 rounded-xl border border-slate-100 p-3">
                  <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-slate-100 text-slate-500"><Icon size={14} /></span>
                  <div>
                    <p className="text-[11px] font-bold text-navy">{rule.title}</p>
                    <p className="mt-0.5 text-[10px] leading-relaxed text-slate-500">{rule.detail}</p>
                  </div>
                </div>
              );
            })}
          </div>
        </SectionCard>

        <SectionCard title="Trigger Portfolio Evaluation" subtitle="Quick scenario actions">
          <div className="space-y-2.5 text-[11px]">
            <div className="flex justify-between border-b border-slate-50 pb-2"><span className="text-slate-500">Selected scenario</span><span className="font-bold text-navy">{scenario}</span></div>
            <div className="flex justify-between border-b border-slate-50 pb-2"><span className="text-slate-500">Backend runs recorded</span><span className="font-bold text-navy">{agentRuns.length}</span></div>
            <div className="flex justify-between pb-1"><span className="text-slate-500">Pending human approvals</span><span className="font-bold text-navy">{stats.pendingApprovals}</span></div>
          </div>
          <button onClick={executeWorkflow} disabled={running} className="btn-primary mt-4 w-full py-2 text-xs">
            <Play size={13} /> Execute Scenario {scenario}
          </button>
        </SectionCard>
      </div>

      <Modal
        open={Boolean(selectedAgent)}
        onClose={() => setSelectedAgent(null)}
        title={selectedAgent?.name}
        subtitle="Specialist agent telemetry persisted in backend"
        size="md"
        footer={
          <>
            <button onClick={() => setSelectedAgent(null)} className="btn-secondary text-xs">Close</button>
            <button onClick={() => { setSelectedAgent(null); executeWorkflow(); }} className="btn-primary text-xs">
              <Play size={14} /> Execute Orchestrator
            </button>
          </>
        }
      >
        {selectedAgent && (
          <div className="space-y-4">
            <div className="flex items-center gap-3 rounded-xl border border-slate-200 p-4">
              <span className="grid h-11 w-11 place-items-center rounded-xl bg-blue-50 text-primary"><Bot size={21} /></span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-sm font-bold text-navy">{selectedAgent.name || selectedAgent.short}</p>
                  <Badge tone={selectedAgent.status === 'Registered' || selectedAgent.status === 'Active' ? 'success' : 'warning'} dot>{selectedAgent.status}</Badge>
                </div>
                <p className="mt-0.5 text-[11px] leading-relaxed text-slate-500">{selectedAgent.description}</p>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {[
                ['Runs', selectedAgent.runs],
                ['Success', Number(selectedAgent.runs) > 0 && selectedAgent.successRate !== null && selectedAgent.successRate !== undefined ? `${selectedAgent.successRate}%` : '—'],
                ['Last run', selectedAgent.lastExecution || 'No runs recorded'],
                ['Mode', 'FastAPI MCP'],
              ].map(([label, value]) => (
                <div key={label} className="rounded-lg bg-slate-50 p-2.5">
                  <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">{label}</p>
                  <p className="mt-0.5 text-[11px] font-bold text-navy">{value}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(evidenceModal) || loadingEvidence}
        onClose={() => setEvidenceModal(null)}
        title={evidenceModal ? `Evidence Record · ${evidenceModal.evidence_id}` : 'Loading evidence…'}
        subtitle="Canonical Dev 1 canonical Evidence & Source Document"
        size="md"
      >
        {loadingEvidence ? (
          <div className="py-8 text-center text-xs text-slate-500">Fetching from Dev 1 canonical store…</div>
        ) : evidenceModal && (
          <div className="space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-2 rounded-lg bg-slate-50 p-3">
              <div><p className="text-[10px] text-slate-400">Evidence Tier</p><Badge tone="info">{evidenceModal.evidence_tier}</Badge></div>
              <div><p className="text-[10px] text-slate-400">Source Document</p><p className="font-bold text-navy">{evidenceModal.document_id}</p></div>
              <div><p className="text-[10px] text-slate-400">Doc Type</p><p className="font-semibold text-slate-700">{evidenceModal.doc_type}</p></div>
              {evidenceModal.issuer && (
                <div><p className="text-[10px] text-slate-400">Issuer</p><p className="font-semibold text-slate-700">{evidenceModal.issuer}</p></div>
              )}
              <div><p className="text-[10px] text-slate-400">Data Origin</p><p className="font-semibold text-slate-700">{evidenceModal.data_origin}</p></div>
            </div>
            <div className="rounded-xl border border-slate-200 p-3">
              <p className="text-[10px] font-bold uppercase text-slate-400">Extracted Passage Excerpt</p>
              <pre className="mt-1.5 whitespace-pre-wrap font-sans text-xs text-slate-700">{evidenceModal.excerpt}</pre>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
