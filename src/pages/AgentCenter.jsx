import { useMemo, useState } from 'react';
import {
  Activity,
  ArrowDown,
  Bot,
  CheckCircle2,
  Clock,
  Cpu,
  Loader2,
  Play,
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
import { agents as initialAgents, agentTimeline, workflowSteps } from '../data/mockData';
import { delay } from '../services/mockService';

const stepTimelineCopy = [
  { title: 'Historical Intelligence Agent activated', detail: 'Completed project records loaded for comparison' },
  { title: 'Previous projects analysed', detail: 'Consumption rates normalised by area and construction type' },
  { title: 'Material estimation generated', detail: 'Preliminary baseline produced for Project Beta' },
  { title: 'Inventory checked', detail: 'Available stock compared against requirement' },
  { title: 'Procurement optimisation completed', detail: 'Supplier quotes scored on price, delivery and reliability' },
  { title: 'Recovery opportunities identified', detail: 'Surplus cement and steel matched across sites' },
  { title: 'Human decision required', detail: 'Recommendations routed to the Decision Center' },
];

export default function AgentCenter() {
  const { stats, addToast, addActivity } = useApp();
  const [agents, setAgents] = useState(initialAgents);
  const [activeStep, setActiveStep] = useState(6);
  const [selectedStep, setSelectedStep] = useState(5);
  const [timeline, setTimeline] = useState(agentTimeline);
  const [running, setRunning] = useState(false);
  const [selectedAgent, setSelectedAgent] = useState(null);
  const [agentRunning, setAgentRunning] = useState(false);
  const [agentResult, setAgentResult] = useState(null);

  const statsSummary = useMemo(() => {
    const runs = agents.reduce((sum, agent) => sum + agent.runs, 0);
    const avg = Math.round(agents.reduce((sum, agent) => sum + agent.successRate, 0) / agents.length);
    return { runs, avg, active: agents.filter((a) => a.status === 'Active').length };
  }, [agents]);

  const runWorkflow = async () => {
    if (running) return;
    setRunning(true);
    setAgentResult(null);
    setActiveStep(0);
    setTimeline([]);
    addToast('info', 'Agent workflow started', 'Simulated orchestration is running in demo mode.');

    for (let index = 0; index < workflowSteps.length; index += 1) {
      setActiveStep(index);
      setSelectedStep(index);
      await delay(950);
      setTimeline((prev) => [
        ...prev,
        {
          time: new Date().toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' }),
          title: stepTimelineCopy[index].title,
          detail: `${stepTimelineCopy[index].detail} · DEMO`,
          status: index === workflowSteps.length - 1 ? 'active' : 'done',
        },
      ]);
    }

    setRunning(false);
    setActiveStep(6);
    addActivity({
      icon: 'sparkles',
      tone: 'violet',
      title: 'Agent workflow simulated',
      detail: 'Historical intelligence → estimation → inventory → procurement → recovery → waste → human decision',
    });
    addToast('success', 'Workflow complete', 'The simulated recommendation is ready for human review.');
  };

  const runSingleAgent = async () => {
    if (!selectedAgent || agentRunning) return;
    setAgentRunning(true);
    setAgentResult(null);
    await delay(1400);
    setAgents((prev) => prev.map((agent) => (
      agent.id === selectedAgent.id
        ? { ...agent, runs: agent.runs + 1, lastExecution: 'Just now', status: 'Active' }
        : agent
    )));
    setSelectedAgent((prev) => (prev ? { ...prev, runs: prev.runs + 1, lastExecution: 'Just now', status: 'Active' } : prev));
    setAgentRunning(false);
    setAgentResult({
      summary: `Simulated ${selectedAgent.short} run completed. No live model was invoked.`,
      output: [
        'Read local demo records',
        'Applied deterministic calculation rules',
        'Generated reviewable output for the Decision Center',
      ],
    });
    addToast('success', `${selectedAgent.short} executed`, 'Simulated execution completed in DEMO MODE.');
    addActivity({
      icon: 'bot',
      tone: 'blue',
      title: `${selectedAgent.name} executed`,
      detail: 'Simulated run completed in the AI Agent Center.',
    });
  };

  const selectedWorkflow = workflowSteps[selectedStep];

  return (
    <div className="fade-up">
      <PageHeader
        title="AI Agent Center"
        subtitle="Coordinate the intelligence agents that turn historical project data into reviewable recommendations."
        badge={<DemoTag>Demo mode · no live models</DemoTag>}
        actions={
          <button onClick={runWorkflow} disabled={running} className="btn-primary">
            {running ? <Loader2 size={15} className="animate-spin" /> : <Play size={15} />}
            {running ? 'Running workflow…' : 'Run Full Agent Workflow'}
          </button>
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { label: 'Active Agents', value: `${statsSummary.active} / ${agents.length}`, sub: 'Available for orchestration', icon: Bot, tone: 'bg-blue-50 text-primary' },
          { label: 'Total Executions', value: statsSummary.runs, sub: 'Simulated agent runs', icon: Zap, tone: 'bg-violet-50 text-violet-600' },
          { label: 'Average Success Rate', value: `${statsSummary.avg}%`, sub: 'Across demo simulations', icon: CheckCircle2, tone: 'bg-emerald-50 text-success' },
          { label: 'Pending Human Decisions', value: stats.pendingApprovals, sub: 'Recommendations awaiting approval', icon: Clock, tone: 'bg-amber-50 text-warning' },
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
            onView={(item) => { setSelectedAgent(item); setAgentResult(null); }}
          />
        ))}
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-12">
        <SectionCard
          className="xl:col-span-7"
          title="Agent Workflow"
          subtitle="Sequential orchestration from historical analysis to human decision"
          action={<Badge tone={running ? 'info' : 'success'} dot>{running ? 'Running simulation' : 'Ready'}</Badge>}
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
              <Badge tone={selectedStep < activeStep ? 'success' : selectedStep === activeStep ? 'info' : 'neutral'}>
                {selectedStep < activeStep ? 'Completed' : selectedStep === activeStep ? 'Current step' : 'Not started'}
              </Badge>
            </div>
            <p className="mt-2 text-[11px] leading-relaxed text-slate-500">{selectedWorkflow.description}</p>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {['Demo orchestration', 'Human-in-the-loop', 'Deterministic calculations', 'No live AI model'].map((tag) => (
                <span key={tag} className="rounded-md bg-white px-2 py-1 text-[9px] font-semibold text-slate-500 ring-1 ring-slate-200">{tag}</span>
              ))}
            </div>
          </div>

          <div className="mt-3 flex items-center gap-2">
            <button onClick={runWorkflow} disabled={running} className="btn-primary flex-1 py-2 text-xs">
              {running ? <><Loader2 size={14} className="animate-spin" /> Simulating workflow…</> : <><Play size={14} /> Run Simulated Workflow</>}
            </button>
            <button
              onClick={() => { setActiveStep(6); setSelectedStep(6); setTimeline(agentTimeline); addToast('info', 'Workflow reset', 'The demonstration timeline has been restored.'); }}
              className="btn-secondary py-2 text-xs"
            >
              Reset
            </button>
          </div>
          <div className="mt-3">
            <ProgressBar value={((activeStep + 1) / workflowSteps.length) * 100} tone="blue" label="Workflow progress" right={`${Math.round(((activeStep + 1) / workflowSteps.length) * 100)}%`} />
          </div>
        </SectionCard>

        <SectionCard
          className="xl:col-span-5"
          title="Agent Activity Timeline"
          subtitle="Simulated orchestration events"
          action={<Badge tone="violet">DEMO MODE</Badge>}
        >
          <div className="relative">
            {timeline.length === 0 && (
              <div className="flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-slate-200 py-10 text-center">
                <Loader2 size={20} className="animate-spin text-primary" />
                <p className="text-xs font-medium text-slate-500">Agent activity will appear here…</p>
              </div>
            )}
            {timeline.map((entry, index) => (
              <div key={`${entry.time}-${index}`} className="relative flex gap-3 pb-4 last:pb-0">
                {index < timeline.length - 1 && <span className="absolute left-[15px] top-8 h-[calc(100%-1.5rem)] w-px bg-slate-200" />}
                <span className={`relative z-10 mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full text-[9px] font-bold ${entry.status === 'active' ? 'bg-primary text-white ring-4 ring-blue-50' : 'bg-emerald-50 text-success ring-1 ring-emerald-100'}`}>
                  {entry.status === 'active' ? <Sparkles size={13} /> : <CheckCircle2 size={13} />}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-[11px] font-bold leading-snug text-navy">{entry.title}</p>
                    <span className="shrink-0 text-[9px] font-semibold text-slate-400">{entry.time}</span>
                  </div>
                  <p className="mt-0.5 text-[10px] leading-relaxed text-slate-500">{entry.detail}</p>
                </div>
              </div>
            ))}
          </div>
          <div className="mt-4">
            <InfoBanner tone="warning" title="Simulation disclosure">
              All agent executions and outputs on this page are simulated frontend demonstrations. They are not generated by a production AI model.
            </InfoBanner>
          </div>
        </SectionCard>
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-3">
        <SectionCard title="Orchestration Rules" subtitle="How the demo agent chain behaves" className="lg:col-span-2">
          <div className="grid gap-3 sm:grid-cols-2">
            {[
              { icon: Cpu, title: 'Deterministic calculations', detail: 'Each step applies explicit frontend rules. No external model call is made.' },
              { icon: Activity, title: 'Evidence-first output', detail: 'Recommendations expose the historical data and assumptions used.' },
              { icon: CheckCircle2, title: 'Human in the loop', detail: 'The workflow always ends at a human decision. Agents cannot purchase or transfer materials.' },
              { icon: Sparkles, title: 'Backend-ready', detail: 'Stages map to future FastAPI endpoints for each specialist agent.' },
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

        <SectionCard title="Execution Summary" subtitle="Latest simulated cycle">
          <div className="space-y-3">
            {[
              ['Projects analysed', '3 completed'],
              ['Material lines evaluated', '15'],
              ['Comparable rate basis', 'Area + construction type'],
              ['Decisions awaiting review', `${stats.pendingApprovals}`],
            ].map(([label, value]) => (
              <div key={label} className="flex items-center justify-between gap-3 border-b border-slate-50 pb-2 text-[11px] last:border-0">
                <span className="text-slate-500">{label}</span>
                <span className="font-bold text-navy">{value}</span>
              </div>
            ))}
          </div>
          <button onClick={runWorkflow} disabled={running} className="btn-secondary mt-4 w-full py-2 text-xs">
            <Play size={13} /> Re-run workflow
          </button>
        </SectionCard>
      </div>

      <Modal
        open={Boolean(selectedAgent)}
        onClose={() => { setSelectedAgent(null); setAgentResult(null); }}
        title={selectedAgent?.name}
        subtitle="Simulated agent configuration and recent activity"
        size="md"
        footer={
          <>
            <button onClick={() => { setSelectedAgent(null); setAgentResult(null); }} className="btn-secondary text-xs">Close</button>
            <button onClick={runSingleAgent} disabled={agentRunning} className="btn-primary text-xs">
              {agentRunning ? <><Loader2 size={14} className="animate-spin" /> Executing…</> : <><Play size={14} /> Run Simulated Execution</>}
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
                  <p className="text-sm font-bold text-navy">{selectedAgent.short}</p>
                  <Badge tone="success" dot>{selectedAgent.status}</Badge>
                </div>
                <p className="mt-0.5 text-[11px] leading-relaxed text-slate-500">{selectedAgent.description}</p>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {[
                ['Runs', selectedAgent.runs],
                ['Success', `${selectedAgent.successRate}%`],
                ['Last run', selectedAgent.lastExecution],
                ['Mode', 'Simulated'],
              ].map(([label, value]) => (
                <div key={label} className="rounded-lg bg-slate-50 p-2.5">
                  <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">{label}</p>
                  <p className="mt-0.5 text-[11px] font-bold text-navy">{value}</p>
                </div>
              ))}
            </div>
            <div>
              <p className="text-xs font-bold text-navy">Recent simulated outputs</p>
              <div className="mt-2 space-y-1.5">
                {['Consumption rates by material', 'Requirement baseline for Project Beta', 'Recovery candidates ranked by confidence'].map((item, index) => (
                  <div key={item} className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-2">
                    <span className="text-[11px] text-slate-600">{item}</span>
                    <span className="text-[9px] text-slate-400">{index + 1}h ago</span>
                  </div>
                ))}
              </div>
            </div>
            {agentRunning && (
              <div className="rounded-xl border border-blue-100 bg-blue-50/50 p-4">
                <div className="flex items-center gap-2 text-xs font-semibold text-primary"><Loader2 size={14} className="animate-spin" /> Running deterministic demo analysis…</div>
              </div>
            )}
            {agentResult && (
              <div className="rounded-xl border border-emerald-100 bg-emerald-50/50 p-4 fade-up">
                <p className="flex items-center gap-1.5 text-xs font-bold text-emerald-800"><CheckCircle2 size={14} /> Execution complete</p>
                <p className="mt-1 text-[11px] text-emerald-700">{agentResult.summary}</p>
                <ul className="mt-2 space-y-1">
                  {agentResult.output.map((line) => <li key={line} className="text-[10px] text-emerald-700/90">• {line}</li>)}
                </ul>
              </div>
            )}
            <InfoBanner tone="warning">
              This agent is a frontend simulation. Results are deterministic demo outputs, not live AI decisions.
            </InfoBanner>
          </div>
        )}
      </Modal>
    </div>
  );
}
