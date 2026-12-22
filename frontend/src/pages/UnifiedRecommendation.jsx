import { useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Clock,
  Cpu,
  FileText,
  HelpCircle,
  Loader2,
  RefreshCw,
  ShieldAlert,
  TrendingDown,
  TrendingUp,
  Wallet,
  Clock as ClockIcon,
  Info,
  CheckCircle2,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import Badge, { riskTone, statusTone } from '../components/Badge';
import { SectionCard, DemoTag, InfoBanner, LoadingState, EmptyState } from '../components/Ui';
import { formatCurrency, formatNumber } from '../utils/format';
import {
  AGENT_IDS,
  agentCompleteness,
  agentStatusLabel,
  agentStatusTone,
} from '../utils/agentStatus';

const GATE_LABELS = {
  G1_AVAILABILITY: 'G1 · Availability',
  G2_TECHNICAL: 'G2 · Technical Compatibility',
  G3_CONDITION: 'G3 · Condition Readiness',
  G4_AUTHORIZATION: 'G4 · Transfer Authorization',
  C_COMMERCIAL: 'C · Commercial Validation',
};

const DECISION_LABELS = {
  TRANSFER_AND_REUSE: 'Transfer & Reuse',
  PROCURE_NEW: 'Procure New',
  REQUEST_ENGINEERING_REVIEW: 'Request Engineering Review',
  REUSE: 'Reuse',
  TRANSFER: 'Transfer',
  PROCURE: 'Procure',
  CONDITIONAL_REUSE: 'Conditional Reuse',
  INELIGIBLE: 'Ineligible',
  INSUFFICIENT_INFORMATION: 'Insufficient Information',
};

export default function UnifiedRecommendation() {
  const { latestWorkflowResult, demoMode, workspaceReady, modeLabel, addToast, runAgentWorkflow } = useApp();
  const [refreshing, setRefreshing] = useState(false);

  const rec = latestWorkflowResult?.recommendation || null;
  const agentRuns = latestWorkflowResult?.agentRuns || [];
  const agentRunDetails = latestWorkflowResult?.agentRunDetails || [];

  const runWorkflow = async () => {
    setRefreshing(true);
    try {
      const result = await runAgentWorkflow({
        requestText: 'Evaluate equipment reuse decision',
        receivingProjectId: 'PRJ-TX-RECV',
        requirementId: 'REQ-TX-RECV-01',
        equipmentClass: 'TRANSFORMER',
        priority: 'SCHEDULE',
      });
      const completeness = agentCompleteness(result?.recommendation);
      if (!completeness.isComplete) {
        addToast('warning', 'Unified recommendation incomplete', 'One or more agents were skipped or failed; review agent execution runs.');
      }
    } catch (err) {
      addToast('error', 'Workflow failed', err.message);
    } finally {
      setRefreshing(false);
    }
  };

  if (!rec) {
    return (
      <div className="fade-up">
        <PageHeader
          title="Unified Recommendation"
          subtitle={demoMode ? 'Simulated consolidated decision intelligence from all 8 specialist agents.' : 'Consolidated decision intelligence from all 8 specialist agents.'}
          badge={<DemoTag tone={demoMode ? 'violet' : workspaceReady ? 'emerald' : 'danger'}>{demoMode ? 'Demo Mode · Simulated' : workspaceReady ? 'Ready' : 'Offline'}</DemoTag>}
          actions={
            <>
              <button
                onClick={runWorkflow}
                disabled={refreshing || !workspaceReady}
                className={`btn-primary ${!workspaceReady ? 'opacity-50 cursor-not-allowed' : ''}`}
              >
                {refreshing ? <Loader2 size={15} className="animate-spin" /> : <RefreshCw size={15} />}
                {refreshing ? 'Generating…' : 'Run 8-Agent Workflow'}
              </button>
            </>
          }
        />
        <div className="mt-5">
          <EmptyState
            icon={Cpu}
            title="No unified recommendation yet"
            description="Run the 8-agent workflow to generate a unified recommendation with financial intelligence, risk assessment, technical validation, and agent contributions."
            action={
              <button
                onClick={runWorkflow}
                disabled={!workspaceReady}
                className={`btn-secondary ${!workspaceReady ? 'opacity-50 cursor-not-allowed' : ''}`}
              >
                Run Workflow
              </button>
            }
          />
        </div>
      </div>
    );
  }

  const decision = rec.decision || '—';
  const decisionLabel = DECISION_LABELS[decision] || decision;
  const confidence = rec.decision_confidence || {};
  const confidencePct = Math.round((confidence.score || 0) * 100);
  const confidenceBand = confidence.band || '—';
  const fin = rec.financial_intelligence || {};
  const tech = rec.technical_validation_summary || {};
  const risk = rec.project_risk_summary || {};
  const waste = rec.waste_intelligence_summary || {};
  const memory = rec.construction_memory_summary || {};
  const contributions = rec.agent_contributions || [];
  const evidenceIds = rec.evidence_ids || [];
  const approvals = rec.required_approvals || [];
  const outstandingRisks = rec.outstanding_risks || [];

  const gateStatus = (gateId) => {
    const gate = tech.gates?.[gateId];
    return gate?.status || '—';
  };

  return (
    <div className="fade-up">
      <PageHeader
        title="Unified Recommendation"
        subtitle={demoMode ? 'Simulated consolidated decision intelligence from the offline Demo Mode dataset — no production action is authorised.' : 'Consolidated decision intelligence from all 8 specialist agents — financial, risk, technical, and memory insights.'}
        badge={<DemoTag tone={demoMode ? 'violet' : workspaceReady ? 'emerald' : 'danger'}>{modeLabel}</DemoTag>}
        actions={
          <>
            <button
              onClick={runWorkflow}
              disabled={refreshing || !workspaceReady}
              className={`btn-primary ${!workspaceReady ? 'opacity-50 cursor-not-allowed' : ''}`}
            >
              {refreshing ? <Loader2 size={15} className="animate-spin" /> : <RefreshCw size={15} />}
              {refreshing ? 'Regenerating…' : 'Run 8-Agent Workflow'}
            </button>
          </>
        }
      />

      {demoMode && (
        <div className="mt-5">
          <InfoBanner tone="warning" title="Demo Mode · Simulated Recommendation">
            This unified recommendation was generated locally from the offline synthetic dataset. No backend orchestrator ran and no production action is authorised.
          </InfoBanner>
        </div>
      )}

      {rec.synthetic_data_notice && !demoMode && (
        <div className="mt-5">
          <InfoBanner tone="warning" title="Synthetic or non-cleared decision">
            {rec.synthetic_data_notice} {decision === 'INSUFFICIENT_INFORMATION' ? 'Insufficient evidence was available for a cleared decision; human review is required.' : ''}
          </InfoBanner>
        </div>
      )}

      {(rec.option_assessments?.[0]?.tier === 'CONDITIONAL' || rec.option_assessments?.[0]?.tier === 'UNVERIFIED' || decision === 'INSUFFICIENT_INFORMATION') && (
        <div className="mt-5">
          <InfoBanner tone="warning" title="Decision not cleared for execution">
            The evaluated tier is {rec.option_assessments?.[0]?.tier || 'UNVERIFIED'} and the decision is {decisionLabel}. Missing evidence, failed gates or conditional findings prevent automatic approval; see Required Human Approvals and Agent Contributions below.
          </InfoBanner>
        </div>
      )}

      {/* Decision Header */}
      <div className="mt-5 rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Recommended Decision</p>
            <h2 className="mt-1 text-2xl font-extrabold text-navy">{decisionLabel}</h2>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">{rec.rationale || 'No rationale provided.'}</p>
          </div>
          <div className="flex flex-col items-end gap-2">
            <div className="rounded-lg bg-slate-50 px-3 py-2 text-center ring-1 ring-slate-100">
              <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">Confidence</p>
              <p className={`text-sm font-extrabold ${confidencePct >= 70 ? 'text-success' : confidencePct >= 40 ? 'text-warning' : 'text-danger'}`}>
                {confidencePct}% ({confidenceBand})
              </p>
            </div>
            <Badge
              tone={rec.option_assessments?.[0]?.tier === 'CLEARED' ? 'success' : rec.option_assessments?.[0]?.tier === 'ELIMINATED' ? 'danger' : 'warning'}
            >
              Tier: {rec.option_assessments?.[0]?.tier || '—'}
            </Badge>
          </div>
        </div>
      </div>

      {/* Financial Intelligence */}
      <SectionCard
        title="Financial Intelligence"
        subtitle="Verified costs and estimated savings — estimated values are never presented as realized."
        bodyClassName="p-0"
      >
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4 lg:grid-cols-4 p-4">
          <div className="card p-4">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Procurement Cost (Verified)</p>
            <p className="mt-1 text-lg font-extrabold text-navy">{formatCurrency(fin.procurement_cost_verified || 0)}</p>
            <p className="mt-0.5 text-[10px] text-slate-400">{fin.procurement_cost_currency || 'USD'} · From supplier quotations</p>
          </div>
          <div className="card p-4">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Reuse Savings (Estimated)</p>
            <p className="mt-1 text-lg font-extrabold text-emerald-600">{formatCurrency(fin.reuse_savings_estimated || 0)}</p>
            <p className="mt-0.5 text-[10px] text-slate-400">{fin.reuse_savings_currency || 'USD'} · Not realized</p>
          </div>
          <div className="card p-4">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Waste Impact (Verified)</p>
            <p className="mt-1 text-lg font-extrabold text-amber-600">{formatCurrency(fin.waste_cost_impact_verified || 0)}</p>
            <p className="mt-0.5 text-[10px] text-slate-400">{fin.waste_cost_impact_currency || 'USD'} · From variance records</p>
          </div>
          <div className="card p-4">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Cost Avoidance (Estimated)</p>
            <p className="mt-1 text-lg font-extrabold text-blue-600">{formatCurrency(fin.cost_avoidance_estimated || 0)}</p>
            <p className="mt-0.5 text-[10px] text-slate-400">{fin.cost_avoidance_currency || 'USD'} · Waste reduction only</p>
          </div>
        </div>
        <div className="border-t border-slate-100 p-4 bg-slate-50/50">
          <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400 mb-2">Net Estimated Position</p>
          <p className="text-sm font-bold text-navy">{formatCurrency(fin.net_financial_position_estimated || 0)}</p>
          <p className="mt-1 text-[10px] text-slate-500">{fin.calculation_notes || ''}</p>
          <p className="mt-1 text-[10px] text-slate-500">
            <strong>Integrity:</strong> No double-counting of reuse savings and cost avoidance. Estimated savings are not treated as realized.
          </p>
        </div>
      </SectionCard>

      {/* Technical Validation */}
      <SectionCard
        title="Technical Validation (G1–G4 & Commercial)"
        subtitle="Mandatory gates — financial savings never override safety, technical, or authorization requirements."
        bodyClassName="p-0"
      >
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5 p-4">
          {[
            { id: 'G1_AVAILABILITY', label: 'G1 Availability', source: 'discover_assets' },
            { id: 'G2_TECHNICAL', label: 'G2 Technical', source: 'assess_interoperability' },
            { id: 'G3_CONDITION', label: 'G3 Condition', source: 'assess_condition' },
            { id: 'G4_AUTHORIZATION', label: 'G4 Authorization', source: 'assess_transfer_authorization' },
            { id: 'C_COMMERCIAL', label: 'Commercial', source: 'analyse_procurement' },
          ].map((gate) => {
            const g = tech.gates?.[gate.id];
            const status = g?.status || '—';
            const evidence = g?.evidence_ids?.length || 0;
            const missing = g?.missing_items?.length || 0;
            return (
              <div key={gate.id} className="rounded-xl border border-slate-200 p-4">
                <div className="flex items-start justify-between gap-2 mb-1">
                  <p className="text-[10px] font-bold text-navy">{gate.label}</p>
                  <Badge
                    tone={status === 'PASS' ? 'success' : status === 'FAIL' ? 'danger' : 'warning'}
                  >
                    {status}
                  </Badge>
                </div>
                <p className="mt-0.5 text-[10px] text-slate-500">
                  Source: {gate.source}
                </p>
                <div className="mt-1.5 flex items-center gap-1 text-[10px] text-slate-600">
                  <span>{evidence} evidence</span>
                  {missing > 0 && <span className="text-amber-600">· {missing} missing</span>}
                </div>
              </div>
            );
          })}
        </div>
        {tech.validation_complete === false && (
          <div className="border-t border-slate-100 p-4 bg-amber-50/50">
            <InfoBanner tone="warning">
              Validation is not complete — some gates are unresolved or missing evidence. Financial savings do not override these gates.
            </InfoBanner>
          </div>
        )}
      </SectionCard>

      {/* Risk Intelligence */}
      <SectionCard
        title="Project Risk Intelligence"
        subtitle="Risk register entries with probability × impact scoring."
        bodyClassName="p-0"
      >
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4 p-4">
          <div className="card p-4">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Overall Risk Score</p>
            <p className="mt-1 text-lg font-extrabold text-navy">
              {(risk.overall_risk_score || 0).toFixed(2)}
            </p>
            <p className="mt-0.5 text-[10px] text-slate-400">0–1 scale</p>
          </div>
          <div className="card p-4">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Risk Categories</p>
            <p className="mt-1 text-lg font-extrabold text-navy">
              {Object.keys(risk.risk_by_category || {}).filter((k) => risk.risk_by_category[k] > 0).length}
            </p>
            <p className="mt-0.5 text-[10px] text-slate-400">With exposure</p>
          </div>
          <div className="card p-4">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Register Entries</p>
            <p className="mt-1 text-lg font-extrabold text-navy">{risk.risk_register?.length || 0}</p>
            <p className="mt-0.5 text-[10px] text-slate-400">Identified risks</p>
          </div>
          <div className="card p-4">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Top Risks</p>
            <p className="mt-1 text-lg font-extrabold text-navy">{risk.top_risks?.length || 0}</p>
            <p className="mt-0.5 text-[10px] text-slate-400">Highest priority</p>
          </div>
        </div>
        {risk.risk_register && risk.risk_register.length > 0 ? (
          <div className="border-t border-slate-100 p-4">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400 mb-3">Risk Register</p>
            <div className="space-y-2">
              {risk.risk_register.slice(0, 6).map((r) => (
                <div key={r.risk_id} className="rounded-lg border border-slate-100 p-3">
                  <div className="flex flex-wrap items-start justify-between gap-2 mb-1">
                    <span className={`chip bg-slate-100 text-slate-600 text-[10px] font-semibold`}>
                      {r.category || '—'}
                    </span>
                    <Badge tone={riskTone((r.score || 0) >= 0.66 ? 'high' : (r.score || 0) >= 0.33 ? 'medium' : 'low')}>
                      {(r.score || 0) >= 0.66 ? 'High' : (r.score || 0) >= 0.33 ? 'Medium' : 'Low'} risk
                    </Badge>
                  </div>
                  <p className="text-xs font-bold text-navy leading-snug">{r.description || 'No description'}</p>
                  <p className="mt-1 text-[10px] text-slate-500">
                    Score: {r.score} · Gate: {r.gate_id || '—'} · Project: {r.project_id || '—'}
                  </p>
                  {r.mitigation && (
                    <p className="mt-1 text-[10px] text-slate-500"><strong>Mitigation:</strong> {r.mitigation}</p>
                  )}
                </div>
              ))}
              {risk.risk_register.length > 6 && (
                <p className="mt-2 text-[10px] text-slate-400">
                  And {risk.risk_register.length - 6} more risk(s)…
                </p>
              )}
            </div>
          </div>
        ) : (
          <div className="border-t border-slate-100 p-4 text-center">
            <p className="text-xs text-slate-400">No risk register entries recorded.</p>
          </div>
        )}
      </SectionCard>

      {/* Agent Contributions */}
      {(() => {
        const completeness = agentCompleteness(rec);
        return (
          <SectionCard
            title="Agent Contributions (All 8 Agents)"
            subtitle={`${completeness.reported}/${completeness.total} reported · per-agent execution status, evidence traceability, and gate findings.`}
            bodyClassName="p-0"
          >
            {!completeness.isComplete && (
              <div className="px-4 pt-4">
                <InfoBanner tone="warning" title="Incomplete eight-agent analysis">
                  {completeness.missing.length > 0 && `Missing: ${completeness.missing.join(', ')}. `}
                  {completeness.nonComplete.length > 0 && `Non-COMPLETE: ${completeness.nonComplete.join(', ')}. `}
                  Do not treat missing or partial agents as cleared.
                </InfoBanner>
              </div>
            )}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-4 p-4">
              {AGENT_IDS.map((agentId) => {
                const c = completeness.byId[agentId] || null;
                const status = agentStatusLabel(c);
                return (
                  <div key={agentId} className="rounded-xl border border-slate-200 p-4">
                    <div className="flex items-start justify-between gap-2 mb-1">
                      <p className="text-[10px] font-bold text-navy">{agentId.replace(/_/g, ' ')}</p>
                      <Badge tone={agentStatusTone(status)}>
                        {status}
                      </Badge>
                    </div>
                    <div className="mt-1 flex flex-wrap gap-1.5 text-[10px] text-slate-600">
                      {c ? (
                        <>
                          <span>{c.evidence_count ?? 0} evidence</span>
                          <span>{c.gate_findings_count ?? 0} gates</span>
                          {c.has_errors && <span className="text-red-600">errors</span>}
                        </>
                      ) : (
                        <span className="text-slate-400">No contribution returned</span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </SectionCard>
        );
      })()}

      {/* Waste Intelligence */}
      {waste && (
        <SectionCard
          title="Waste Intelligence (Agent 6)"
          subtitle="Material waste, root causes, and verified financial impact."
          bodyClassName="p-0"
        >
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4 p-4">
            <div className="card p-4">
              <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Waste Records</p>
              <p className="mt-1 text-lg font-extrabold text-navy">{waste.waste_records_count || 0}</p>
              <p className="mt-0.5 text-[10px] text-slate-400">Classified records</p>
            </div>
            <div className="card p-4">
              <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Cost Impact (Verified)</p>
              <p className="mt-1 text-lg font-extrabold text-amber-600">{formatCurrency(waste.total_cost_impact_verified || 0)}</p>
              <p className="mt-0.5 text-[10px] text-slate-400">{waste.cost_impact_currency || 'USD'}</p>
            </div>
            <div className="card p-4">
              <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Reduction Potential (Estimated)</p>
              <p className="mt-1 text-lg font-extrabold text-emerald-600">{formatCurrency(waste.waste_reduction_potential_estimated || 0)}</p>
              <p className="mt-0.5 text-[10px] text-slate-400">From recommendations</p>
            </div>
            <div className="card p-4">
              <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Root Causes</p>
              <p className="mt-1 text-lg font-extrabold text-navy">
                {Object.keys(waste.root_cause_summary || {}).length}
              </p>
              <p className="mt-0.5 text-[10px] text-slate-400">Identified causes</p>
            </div>
          </div>
        </SectionCard>
      )}

      {/* Construction Memory */}
      {memory && (
        <SectionCard
          title="Construction Memory (Agent 8)"
          subtitle="Reuse opportunities and historical consumption insights."
          bodyClassName="p-0"
        >
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4 p-4">
            <div className="card p-4">
              <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Reuse Opportunities</p>
              <p className="mt-1 text-lg font-extrabold text-navy">{memory.reuse_opportunities_count || 0}</p>
              <p className="mt-0.5 text-[10px] text-slate-400">Cross-project matches</p>
            </div>
            <div className="card p-4">
              <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Estimated Savings</p>
              <p className="mt-1 text-lg font-extrabold text-emerald-600">{formatCurrency(memory.total_estimated_savings || 0)}</p>
              <p className="mt-0.5 text-[10px] text-slate-400">Not realized</p>
            </div>
            <div className="card p-4">
              <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Status</p>
              <p className="mt-1 text-lg font-extrabold text-amber-600">{memory.savings_status || 'ESTIMATED'}</p>
              <p className="mt-0.5 text-[10px] text-slate-400">Savings category</p>
            </div>
          </div>
        </SectionCard>
      )}

      {/* Human Approvals */}
      {approvals.length > 0 && (
        <SectionCard
          title="Required Human Approvals"
          subtitle="Approvals that must be recorded before any action is authorised."
          bodyClassName="p-0"
        >
          <div className="space-y-2 p-4">
            {approvals.map((a, i) => (
              <div key={i} className="rounded-xl border border-slate-200 p-3">
                <p className="text-xs font-bold text-navy">{a.role}</p>
                <p className="mt-0.5 text-[10px] text-slate-500">{a.authority || '—'}</p>
                <p className="mt-0.5 text-[10px] text-slate-500">
                  <strong>Document needed:</strong> {a.document_needed || '—'}
                </p>
                <p className="mt-0.5 text-[10px] text-amber-600">
                  <strong>Blocking gate:</strong> {a.blocking_gate || '—'}
                </p>
              </div>
            ))}
          </div>
        </SectionCard>
      )}

      {/* Outstanding Risks */}
      {outstandingRisks.length > 0 && (
        <SectionCard
          title="Outstanding Risks"
          subtitle="Risk items requiring attention before proceeding."
          bodyClassName="p-0"
        >
          <div className="space-y-2 p-4">
            {outstandingRisks.map((r, i) => (
              <div key={i} className="rounded-lg border border-slate-100 p-3">
                <p className="text-[10px] text-slate-600">{r}</p>
              </div>
            ))}
          </div>
        </SectionCard>
      )}

      {/* Evidence IDs */}
      {evidenceIds.length > 0 && (
        <SectionCard
          title="Evidence Traceability"
          subtitle="EV-* evidence IDs supporting this recommendation."
          bodyClassName="p-0"
        >
          <div className="flex flex-wrap gap-1 p-4">
            {evidenceIds.map((eid) => (
              <span key={eid} className="rounded bg-blue-50 px-2 py-1 text-[10px] font-semibold text-primary border border-blue-100">
                {eid}
              </span>
            ))}
          </div>
        </SectionCard>
      )}

      {/* Agent Runs */}
      <SectionCard
        title="Agent Execution Runs"
        subtitle={demoMode ? 'Simulated agent execution runs from this workflow.' : 'Backend-recorded agent runs from this workflow, including conditional skip reasons.'}
        bodyClassName="p-0"
      >
        <div className="p-4">
          {(agentRunDetails.length ? agentRunDetails : agentRuns.map((r) => ({ agentId: r.agent_id, status: r.status, reason: null }))).length > 0 ? (
            <div className="space-y-2">
              {(agentRunDetails.length ? agentRunDetails : agentRuns.map((r) => ({ agentId: r.agent_id, status: r.status, reason: null }))).map((run, i) => (
                <div key={`${run.runId || run.agentId}-${i}`} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-100 px-3 py-2">
                  <div className="min-w-0">
                    <span className="text-xs font-semibold text-slate-700">{run.agentId || run.agent_id || 'Unknown agent'}</span>
                    {run.reason && <p className="mt-0.5 text-[10px] text-slate-500">Skip reason: {run.reason}</p>}
                  </div>
                  <Badge
                    tone={run.status === 'COMPLETE' ? 'success' : run.status === 'SKIPPED' || run.status === 'PARTIAL' ? 'warning' : 'danger'}
                    dot
                  >
                    {run.status}
                  </Badge>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-400 text-center py-4">No agent runs recorded.</p>
          )}
        </div>
      </SectionCard>
    </div>
  );
}
