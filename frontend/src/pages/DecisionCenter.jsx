import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Bot,
  CheckCircle2,
  ClipboardCheck,
  Eye,
  FileSearch,
  History,
  Search,
  ShieldCheck,
  Sparkles,
  XCircle,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import RecommendationCard from '../components/RecommendationCard';
import Modal from '../components/Modal';
import Badge from '../components/Badge';
import { SectionCard, DemoTag, InfoBanner, EmptyState, Tabs } from '../components/Ui';
import { formatNumber } from '../utils/format';
import { approvalBlockReason } from '../utils/recommendationSafety';

export default function DecisionCenter() {
  const { recommendations, decideRecommendation, getEvidenceDetail, demoMode, workspaceReady, modeLabel, stats, addToast } = useApp();
  const navigate = useNavigate();
  const [filter, setFilter] = useState('pending');
  const [search, setSearch] = useState('');
  const [decisionModal, setDecisionModal] = useState(null);
  const [note, setNote] = useState('');
  const [auditOpen, setAuditOpen] = useState(false);
  const [gateBlockMsg, setGateBlockMsg] = useState(null);
  const [evidenceModal, setEvidenceModal] = useState(null);

  const counts = useMemo(() => ({
    all: recommendations.length,
    pending: recommendations.filter((rec) => rec.status === 'pending').length,
    approved: recommendations.filter((rec) => rec.status === 'approved').length,
    rejected: recommendations.filter((rec) => rec.status === 'rejected').length,
    review: recommendations.filter((rec) => rec.status === 'review').length,
  }), [recommendations]);

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    return recommendations.filter((rec) => {
      const matchesFilter = filter === 'all' || rec.status === filter;
      const matchesSearch = !term || `${rec.title} ${rec.agent} ${rec.explanation}`.toLowerCase().includes(term);
      return matchesFilter && matchesSearch;
    });
  }, [recommendations, filter, search]);

  const pending = recommendations.filter((rec) => rec.status === 'pending');
  const averageConfidence = pending.length
    ? Math.round(pending.reduce((sum, rec) => sum + rec.confidence, 0) / pending.length)
    : 0;

  const beginDecision = (rec, decision) => {
    setGateBlockMsg(null);
    setDecisionModal({ rec, decision });
    setNote('');
  };

  const confirmDecision = async () => {
    if (!decisionModal) return;
    const blockReason = approvalBlockReason(decisionModal.rec);
    if (decisionModal.decision === 'approved' && blockReason) {
      setGateBlockMsg(blockReason);
      addToast('error', 'Safety gate blocked', blockReason);
      return;
    }
    const trimmed = note.trim();
    if (decisionModal.decision === 'review' && !trimmed) {
      addToast('error', 'Review note required', 'Explain what additional review is needed before submitting.');
      return;
    }
    try {
      await decideRecommendation(decisionModal.rec.id, decisionModal.decision, trimmed);
      setDecisionModal(null);
      setNote('');
      setGateBlockMsg(null);
    } catch (err) {
      if (err.status === 409) {
        setGateBlockMsg(err.message);
        setDecisionModal(null);
      } else {
        addToast('error', 'Decision failed', err.message);
      }
    }
  };

  const inspectEvidence = async (eid) => {
    try {
      const detail = await getEvidenceDetail(eid);
      setEvidenceModal(detail);
    } catch (err) {
      addToast('error', 'Evidence lookup failed', err.message);
    }
  };

  const auditEntries = recommendations
    .filter((rec) => rec.status !== 'pending')
    .map((rec) => ({
      id: rec.id,
      title: rec.title,
      agent: rec.agent,
      status: rec.status,
      decidedAt: rec.decidedAt,
      decidedBy: rec.decidedBy,
      note: rec.decisionNote,
      confidence: rec.confidence,
    }));

  const decisionCopy = {
    approved: { title: 'Approve recommendation', verb: 'Approve', tone: 'primary' },
    rejected: { title: 'Reject recommendation', verb: 'Reject', tone: 'danger' },
    review: { title: 'Request further review', verb: 'Request Review', tone: 'secondary' },
  };
  const decisionBlockReason = decisionModal ? approvalBlockReason(decisionModal.rec) : null;

  return (
    <div className="fade-up">
      <PageHeader
        title="Decision Center"
        subtitle={demoMode
          ? 'Review simulated 8-agent recommendations, inspect labelled demo evidence and enforce the same safety gates offline.'
          : 'Review 8-agent recommendations, inspect EV-* backend evidence and enforce safety gates before human approval.'}
        badge={<DemoTag tone={demoMode ? 'violet' : workspaceReady ? 'emerald' : 'danger'}>{demoMode ? 'Demo Mode · Simulated Approvals' : workspaceReady ? 'Gate-Enforced Approvals' : 'Offline'}</DemoTag>}
        actions={
          <>
            <button onClick={() => setAuditOpen(true)} className="btn-secondary"><History size={15} /> Decision Audit</button>
            <button onClick={() => setFilter('pending')} className="btn-primary"><ShieldCheck size={15} /> Review Pending ({counts.pending})</button>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { label: 'Pending Decisions', value: counts.pending, sub: 'Awaiting human review', icon: ClipboardCheck, tone: 'bg-amber-50 text-warning' },
          { label: 'Approved', value: counts.approved, sub: 'Recorded in this workspace', icon: CheckCircle2, tone: 'bg-emerald-50 text-success' },
          { label: 'Rejected / Review', value: counts.rejected + counts.review, sub: 'Closed or requiring follow-up', icon: XCircle, tone: 'bg-red-50 text-danger' },
          { label: 'Average Confidence', value: `${averageConfidence}%`, sub: 'Pending recommendation set', icon: Sparkles, tone: 'bg-blue-50 text-primary' },
        ].map((stat) => {
          const Icon = stat.icon;
          return (
            <div key={stat.label} className="card p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">{stat.label}</p>
                  <p className="mt-1 text-lg font-extrabold text-navy">{stat.value}</p>
                  <p className="text-[10px] text-slate-400">{stat.sub}</p>
                </div>
                <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-lg ${stat.tone}`}><Icon size={15} /></span>
              </div>
            </div>
          );
        })}
      </div>

      <div className="mt-5 rounded-xl border border-blue-100 bg-blue-50/50 p-4 flex items-start gap-3">
        <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-white text-primary ring-1 ring-blue-100"><ShieldCheck size={15} /></span>
        <div>
          <p className="text-xs font-bold text-navy">Agents recommend. People decide. Mandatory gates block unsafe approvals.</p>
          <p className="mt-0.5 text-[11px] leading-relaxed text-slate-600">
            {demoMode
              ? 'Unsafe approvals are blocked locally with an HTTP 409-equivalent gate error. All recommendations and evidence are synthetic Demo Mode records; no production action is authorised.'
              : 'Non-CLEARED or ungated recommendations (e.g., UNRESOLVED G1/G4 or FAIL G2/C) are rejected by FastAPI with HTTP 409 until verified evidence is stored. Positive gates require stored evidence IDs.'}
          </p>
        </div>
      </div>

      {gateBlockMsg && (
        <div className="mt-4 rounded-xl border border-red-300 bg-red-50 p-4 text-xs text-red-900">
          <div className="flex items-start justify-between gap-2">
            <div>
              <p className="font-bold text-red-800">Safety Gate Blocked Approval (HTTP 409)</p>
              <p className="mt-1">{gateBlockMsg}</p>
            </div>
            <button onClick={() => setGateBlockMsg(null)} className="text-xs font-semibold text-red-700 hover:underline">Dismiss</button>
          </div>
        </div>
      )}

      <div className="mt-5 card p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <Tabs
            value={filter}
            onChange={setFilter}
            tabs={[
              { value: 'pending', label: 'Pending', count: counts.pending },
              { value: 'approved', label: 'Approved', count: counts.approved },
              { value: 'rejected', label: 'Rejected', count: counts.rejected },
              { value: 'review', label: 'In review', count: counts.review },
              { value: 'all', label: 'All', count: counts.all },
            ]}
          />
          <div className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 sm:w-64">
            <Search size={14} className="text-slate-400" />
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search recommendations..." className="w-full bg-transparent text-xs focus:outline-none" />
          </div>
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="mt-5 card">
          <EmptyState
            icon={filter === 'pending' ? CheckCircle2 : FileSearch}
            title={filter === 'pending' ? 'No pending recommendations' : 'No recommendations in this view'}
            description={filter === 'pending' ? 'All recommendations have been reviewed. New agent output will appear here for approval.' : 'Try a different status filter or clear the search.'}
            action={<button onClick={() => { setFilter('all'); setSearch(''); }} className="btn-secondary text-xs">View all recommendations</button>}
          />
        </div>
      ) : (
        <div className="mt-5 grid gap-4 xl:grid-cols-2">
          {filtered.map((rec) => (
            <RecommendationCard
              key={rec.id}
              recommendation={rec}
              onApprove={(item) => beginDecision(item, 'approved')}
              onReject={(item) => beginDecision(item, 'rejected')}
              onReview={(item) => beginDecision(item, 'review')}
              onInspect={() => setAuditOpen(true)}
              onInspectEvidence={inspectEvidence}
            />
          ))}
        </div>
      )}

      <div className="mt-5 grid gap-5 lg:grid-cols-3">
        <SectionCard title="Decision Policy" subtitle="Human oversight rules for this workspace" className="lg:col-span-2">
          <div className="grid gap-3 sm:grid-cols-2">
            {[
              ['Evidence required', 'Every recommendation must expose supporting data and assumptions.'],
              ['Confidence is not certainty', 'Scores are deterministic estimates, not calibrated probabilities.'],
              ['No automatic execution', 'Purchases and transfers wait for explicit human approval.'],
              ['Auditability', 'Approved, rejected and review decisions are recorded with a note.'],
            ].map(([title, detail]) => (
              <div key={title} className="flex gap-2.5 rounded-lg border border-slate-100 p-3">
                <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-primary" />
                <div>
                  <p className="text-[11px] font-bold text-navy">{title}</p>
                  <p className="mt-0.5 text-[10px] leading-relaxed text-slate-500">{detail}</p>
                </div>
              </div>
            ))}
          </div>
          <InfoBanner tone={demoMode ? 'warning' : 'info'} title={demoMode ? 'Simulated Safety Gate Policy' : 'FastAPI Safety Gate Policy'}>
            {demoMode
              ? 'Demo Mode enforces the same gate checks against synthetic evidence records labelled with a SIM-DEMO prefix. No production evidence is accessed.'
              : 'Recommendations are backed by Dev 1 canonical evidence records and multi-agent gate findings (G1–G4 & Commercial).'}
          </InfoBanner>
        </SectionCard>

        <SectionCard title="Decision Snapshot" subtitle="Current recommendation portfolio">
          <div className="space-y-3">
            <div className="rounded-xl bg-navy p-4 text-white">
              <p className="text-[10px] uppercase tracking-wide text-slate-400">Pending review value</p>
              <p className="mt-1 text-xl font-extrabold">{stats.pendingApprovals} decisions</p>
              <p className="mt-0.5 text-[10px] text-slate-400">Across procurement, recovery and waste</p>
            </div>
            {[
              ['Procurement', recommendations.filter((r) => r.type === 'Procurement').length],
              ['Recovery', recommendations.filter((r) => r.type === 'Recovery').length],
              ['Waste', recommendations.filter((r) => r.type === 'Waste').length],
              ['Supplier', recommendations.filter((r) => r.type === 'Supplier').length],
            ].map(([label, value]) => (
              <div key={label} className="flex items-center justify-between border-b border-slate-50 pb-2 text-[11px] last:border-0">
                <span className="text-slate-500">{label}</span>
                <span className="font-bold text-navy">{formatNumber(value)}</span>
              </div>
            ))}
          </div>
          <button onClick={() => navigate('/agents')} className="btn-secondary mt-4 w-full py-2 text-xs"><Bot size={13} /> Open Agent Center</button>
        </SectionCard>
      </div>

      <Modal
        open={Boolean(decisionModal)}
        onClose={() => setDecisionModal(null)}
        title={decisionModal ? decisionCopy[decisionModal.decision].title : 'Decision'}
        subtitle={decisionModal?.rec.title}
        footer={
          <>
            <button onClick={() => setDecisionModal(null)} className="btn-secondary text-xs">Cancel</button>
            <button
              onClick={confirmDecision}
              disabled={decisionModal?.decision === 'approved' && Boolean(decisionBlockReason)}
              className={decisionModal?.decision === 'rejected' ? 'btn-danger text-xs' : decisionModal?.decision === 'review' ? 'btn-secondary text-xs' : 'btn-primary text-xs'}
            >
              {decisionModal && decisionCopy[decisionModal.decision].verb}
            </button>
          </>
        }
      >
        {decisionModal && (
          <div className="space-y-4">
            <div className="rounded-xl border border-slate-200 p-4">
              <div className="flex items-center gap-2">
                <Badge tone={decisionModal.rec.confidence >= 90 ? 'success' : 'warning'}>{decisionModal.rec.confidence}% confidence</Badge>
                <Badge tone={decisionModal.rec.risk === 'High' ? 'danger' : decisionModal.rec.risk === 'Medium' ? 'warning' : 'success'}>{decisionModal.rec.risk} risk</Badge>
                <span className="text-[10px] text-slate-400">{decisionModal.rec.agent}</span>
              </div>
              <p className="mt-2 text-[11px] leading-relaxed text-slate-600">{decisionModal.rec.explanation}</p>
              <p className="mt-2 text-[10px] text-slate-400">Impact: {decisionModal.rec.impact}</p>
            </div>
            <div>
              <label className="label" htmlFor="decision-note">Decision note {decisionModal.decision === 'review' ? '*' : '(optional)'}</label>
              <textarea id="decision-note" rows={3} value={note} onChange={(e) => setNote(e.target.value)} className="input resize-none" placeholder={decisionModal.decision === 'review' ? 'Explain what additional review is required...' : 'Reason, conditions or verification steps...'} />
            </div>
            {decisionModal.decision === 'approved' && decisionBlockReason && (
              <InfoBanner tone="danger" title="Approval blocked by safety gates">
                {decisionBlockReason} Request review or reject instead; the backend must still approve or block the decision.
              </InfoBanner>
            )}
            {decisionModal.decision === 'approved' && !decisionBlockReason && (
              <InfoBanner tone={demoMode ? 'warning' : 'success'} title={demoMode ? 'Simulated approval only' : 'Approval records intent only'}>
                {demoMode
                  ? 'This approval stays in the offline Demo Mode dataset. No purchase order is created and no production record is modified.'
                  : 'Approval records human intent only; it does not create a purchase order or move physical materials. Execution remains a separate operational step.'}
              </InfoBanner>
            )}
            {decisionModal.decision === 'rejected' && (
              <InfoBanner tone="danger" title="This recommendation will be closed">
                The recommendation remains visible in the audit history with your note.
              </InfoBanner>
            )}
            {decisionModal.decision === 'review' && (
              <InfoBanner tone="warning" title="Additional review">
                The recommendation moves to the “In review” queue. Add a clear note for the reviewer.
              </InfoBanner>
            )}
          </div>
        )}
      </Modal>

      <Modal
        open={auditOpen}
        onClose={() => setAuditOpen(false)}
        title="Decision Audit"
        subtitle={demoMode ? 'Simulated human decisions in the offline Demo Mode dataset' : 'Human decisions persisted in backend workspace_recommendations'}
        size="lg"
        footer={<button onClick={() => setAuditOpen(false)} className="btn-secondary text-xs">Close</button>}
      >
        {auditEntries.length === 0 ? (
          <EmptyState icon={History} title="No decisions recorded" description="Approved, rejected and review decisions will appear here." />
        ) : (
          <div className="space-y-2.5">
            {auditEntries.map((entry) => (
              <div key={entry.id} className="rounded-xl border border-slate-200 p-3.5">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <p className="text-xs font-bold text-navy">{entry.title}</p>
                    <p className="mt-0.5 text-[10px] text-slate-400">{entry.agent} · {entry.confidence}% confidence</p>
                  </div>
                  <Badge tone={entry.status === 'approved' ? 'success' : entry.status === 'rejected' ? 'danger' : 'warning'}>{entry.status}</Badge>
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-3 text-[10px] text-slate-400">
                  <span>By {entry.decidedBy || (demoMode ? 'Demo operator' : 'Workspace operator')}</span>
                  {entry.decidedAt && <span>{new Date(entry.decidedAt).toLocaleString('en-IN')}</span>}
                </div>
                {entry.note && <p className="mt-1.5 rounded-lg bg-slate-50 px-2.5 py-1.5 text-[10px] text-slate-600">Note: {entry.note}</p>}
              </div>
            ))}
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(evidenceModal)}
        onClose={() => setEvidenceModal(null)}
        title={evidenceModal ? `Evidence · ${evidenceModal.evidence_id}` : 'Evidence'}
        subtitle={demoMode ? 'Simulated evidence record from the offline Demo Mode dataset' : 'Verified record from Dev 1 canonical store'}
        size="md"
      >
        {evidenceModal && (
          <div className="space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-2 rounded-lg bg-slate-50 p-3">
              <div><p className="text-[10px] text-slate-400">Tier</p><Badge tone="info">{evidenceModal.evidence_tier}</Badge></div>
              <div><p className="text-[10px] text-slate-400">Document</p><p className="font-bold text-navy">{evidenceModal.document_id}</p></div>
            </div>
            <div className="rounded-xl border border-slate-200 p-3">
              <pre className="whitespace-pre-wrap font-sans text-xs text-slate-700">{evidenceModal.excerpt}</pre>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
