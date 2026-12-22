import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  Bot,
  Boxes,
  CheckCircle2,
  Clock,
  FileSearch,
  Link,
  Loader2,
  RefreshCw,
  Search,
  ShieldAlert,
  Sparkles,
  TrendingDown,
  Truck,
  Wallet,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import Modal from '../components/Modal';
import RecommendationCard from '../components/RecommendationCard';
import Badge from '../components/Badge';
import { SectionCard, DemoTag, InfoBanner, EmptyState } from '../components/Ui';
import { formatCurrency, formatNumber } from '../utils/format';
import { approvalBlockReason } from '../utils/recommendationSafety';

const categories = [
  { key: 'all', label: 'All recommendations', icon: Bot },
  { key: 'Material', label: 'Material recommendations', icon: Boxes },
  { key: 'Waste', label: 'Waste reduction', icon: TrendingDown },
  { key: 'Recovery', label: 'Surplus reuse', icon: Link },
  { key: 'Procurement', label: 'Procurement', icon: Truck },
  { key: 'Risk', label: 'Project risk alerts', icon: ShieldAlert },
];

const categoryTone = {
  Material: 'primary',
  Waste: 'warning',
  Recovery: 'success',
  Procurement: 'violet',
  Risk: 'danger',
};

export default function AIRecommendations() {
  const {
    recommendations,
    inventory,
    projects: portfolioProjects,
    addRecommendation,
    decideRecommendation,
    backendConnected,
    stats,
    addToast,
  } = useApp();
  const navigate = useNavigate();
  const [category, setCategory] = useState('all');
  const [search, setSearch] = useState('');
  const [demoRecommendations, setDemoRecommendations] = useState([]);
  const [decisionModal, setDecisionModal] = useState(null);
  const [note, setNote] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [gateBlockMsg, setGateBlockMsg] = useState(null);

  const allRecommendations = useMemo(() => {
    // Generate risk alerts from real inventory shortage data
    const inventoryRiskAlerts = (inventory || [])
      .filter((m) => (Number(m.required) || 0) > (Number(m.available) || 0))
      .map((m) => {
        const proj = portfolioProjects?.find((p) => p.id === m.projectId);
        const ratio = (Number(m.available) || 0) / Math.max(1, Number(m.required) || 1);
        const severity = ratio < 0.25 ? 'Critical' : ratio < 0.6 ? 'High' : 'Medium';
        const shortage = (Number(m.required) || 0) - (Number(m.available) || 0);
        return {
          id: `risk-${m.id}`,
          title: `Material shortage — ${m.name}`,
          agent: 'Material Intelligence Agent',
          type: 'Risk',
          explanation: `${proj?.name || 'Project'} requires ${formatNumber(Number(m.required))} ${m.unit} of ${m.name} but only ${formatNumber(Number(m.available))} are available (${severity.toLowerCase()} severity). Reorder ${formatNumber(shortage)} ${m.unit}.`,
          supportingData: [
            `Required: ${formatNumber(Number(m.required))} ${m.unit}`,
            `Available: ${formatNumber(Number(m.available))} ${m.unit}`,
            `Shortage: ${formatNumber(shortage)} ${m.unit}`,
            `Severity: ${severity}`,
          ],
          confidence: severity === 'Critical' ? 96 : severity === 'High' ? 88 : 80,
          risk: severity === 'Critical' ? 'High' : 'Medium',
          assumptions: ['Shortage figures reflect current inventory records', 'No inbound deliveries are scheduled'],
          impact: 'Project delay risk if not procured',
          status: 'pending',
          // Locally derived alerts are review-only: they have no backend gate evidence.
          gates: { G1_AVAILABILITY: 'UNRESOLVED' },
          localOnly: true,
          created: new Date().toISOString(),
        };
      });
    return [...recommendations, ...inventoryRiskAlerts, ...demoRecommendations.map((r) => ({ ...r, type: r.type || 'Demo', agent: `${r.agent} (Demo)`, localOnly: true }))];
  }, [recommendations, inventory, portfolioProjects, demoRecommendations]);

  const counts = useMemo(() => {
    const tally = {};
    categories.slice(1).forEach((c) => {
      tally[c.key] = allRecommendations.filter((r) => r.type === c.key).length;
    });
    const localCount = allRecommendations.filter((r) => r.localOnly).length;
    return {
      all: allRecommendations.length,
      pending: allRecommendations.filter((r) => r.status === 'pending').length,
      backend: recommendations.length,
      local: localCount,
      ...tally,
    };
  }, [allRecommendations, recommendations.length]);

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    return allRecommendations.filter((rec) => {
      const matchesCategory = category === 'all' || rec.type === category;
      const matchesSearch = !term || `${rec.title} ${rec.agent} ${rec.explanation}`.toLowerCase().includes(term);
      return matchesCategory && matchesSearch;
    });
  }, [allRecommendations, category, search]);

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
    if (decisionModal.decision === 'review' && !note.trim()) {
      addToast('error', 'Review note required', 'Explain what additional review is needed before submitting.');
      return;
    }
    if (decisionModal.rec.localOnly) {
      if (decisionModal.decision === 'approved') {
        const msg = 'Approval blocked: locally derived or demo-only recommendations cannot be approved.';
        setGateBlockMsg(msg);
        addToast('error', 'Safety gate blocked', msg);
        return;
      }
      if (decisionModal.decision === 'review' && !note.trim()) {
        addToast('error', 'Review note required', 'Explain what additional review is needed before submitting.');
        return;
      }
      if (String(decisionModal.rec.id || '').startsWith('demo-')) {
        setDemoRecommendations((prev) => prev.map((item) => (
          item.id === decisionModal.rec.id
            ? { ...item, status: decisionModal.decision, decisionNote: note.trim() }
            : item
        )));
      }
      setDecisionModal(null);
      setNote('');
      addToast('info', `Local recommendation ${decisionModal.decision}`, 'Updated locally only; no backend record exists for this entry.');
      return;
    }
    setSubmitting(true);
    setGateBlockMsg(null);
    try {
      await decideRecommendation(decisionModal.rec.id, decisionModal.decision, note.trim());
      setDecisionModal(null);
      setNote('');
    } catch (err) {
      if (err.status === 409) {
        setGateBlockMsg(err.message);
        setDecisionModal(null);
        addToast('error', 'Safety gate blocked', err.message);
      } else {
        addToast('error', 'Decision failed', err.message);
      }
    } finally {
      setSubmitting(false);
    }
  };

  const createDemoRecommendation = async (type) => {
    const now = new Date().toISOString();
    const drafts = {
      Material: {
        title: 'Add 580 bags of cement to Project Beta procurement',
        agent: 'Material Estimation Agent',
        explanation: 'Project Beta requires 600 bags of cement and only 20 bags are available in inventory. A purchase of 580 bags closes the gap before the next pour.',
        supportingData: ['Required: 600 bags', 'Available: 20 bags', 'Shortfall: 580 bags', 'Confidence: 94%'],
        confidence: 94,
        risk: 'Medium',
        assumptions: ['Inventory records are current', 'No recovery match is available'],
        impact: '₹2.03 L estimated purchase value',
      },
      Waste: {
        title: 'Investigate 12% cement variance at Project Beta',
        agent: 'Waste Intelligence Agent',
        explanation: 'Actual cement consumption (560 bags) exceeds the plan (500 bags) by 12%. The cause is unconfirmed and requires site reconciliation before the next cycle.',
        supportingData: ['Planned: 500 bags', 'Actual: 560 bags', 'Variance: +12%', 'Damaged: 14 bags', 'Unexplained: 46 bags'],
        confidence: 81,
        risk: 'High',
        assumptions: ['Issue slips are complete', 'Damage register is current'],
        impact: 'Potentially ₹21,000 cost exposure',
      },
      Recovery: {
        title: 'Transfer 80 bags of cement from Site Alpha to Site Delta',
        agent: 'Material Recovery Agent',
        explanation: 'Site Alpha holds 100 surplus sealed cement bags. Site Delta needs 80 bags within 10 days. Transfer avoids a fresh purchase.',
        supportingData: ['Available: 100 bags', 'Required: 80 bags', 'Match confidence: 94%', 'Transport: ₹1,200'],
        confidence: 94,
        risk: 'Low',
        assumptions: ['Cement is sealed and dry', 'Quality verification passes before dispatch'],
        impact: 'Avoids ₹28,000 of new purchase',
      },
      Procurement: {
        title: 'Select Supplier C for urgent cement replenishment',
        agent: 'Procurement Optimization Agent',
        explanation: 'Supplier C scores highest on price, delivery (2 days) and reliability (98%) once transport cost is included. Recommended for urgent replenishment.',
        supportingData: ['Price: ₹360/bag', 'Delivery: 2 days', 'Reliability: 98%', 'Weighted score: 91/100'],
        confidence: 88,
        risk: 'Medium',
        assumptions: ['Stock is available at quoted price', '2-day delivery is achievable'],
        impact: '₹2.09 L total estimated cost',
      },
      Risk: {
        title: 'Cement shortage may delay Project Beta pour',
        agent: 'Material Intelligence Agent',
        explanation: 'Project Beta is projected to run out of cement within 4 days at the current consumption rate. Raise a purchase order or approve a recovery transfer immediately.',
        supportingData: ['Available: 20 bags', 'Daily burn: ~5 bags', 'Days of cover: 4', 'Severity: Critical'],
        confidence: 96,
        risk: 'High',
        assumptions: ['Consumption rate remains constant', 'No inbound stock expected'],
        impact: 'Pour delay risk',
      },
    };
    const base = drafts[type];
    const rec = {
      id: `demo-${type}-${Date.now()}`,
      created: now,
      status: 'pending',
      ...base,
      title: `Demo — ${base.title}`,
      // Demo drafts never claim verified gates; FastAPI must still block approval.
      gates: { DEMO_REVIEW: 'UNRESOLVED' },
      evidenceIds: [],
      type,
    };
    try {
      await addRecommendation(rec);
      addToast('success', 'Recommendation created', `${base.title} is pending review.`);
    } catch (err) {
      if (!backendConnected || err.isNetworkError) {
        setDemoRecommendations((prev) => [{ ...rec, localOnly: true }, ...prev]);
        addToast('info', 'Recommendation saved locally (demo)', `${base.title} is stored locally only and cannot be approved until backed by verified gates.`);
      } else {
        addToast('error', 'Failed to create recommendation', err.message);
      }
    }
    navigate(`/recommendations`);
  };

  const decisionCopy = {
    approved: { title: 'Approve recommendation', verb: 'Approve', tone: 'primary' },
    rejected: { title: 'Reject recommendation', verb: 'Reject', tone: 'danger' },
    review: { title: 'Request further review', verb: 'Request Review', tone: 'secondary' },
  };
  const decisionBlockReason = decisionModal ? approvalBlockReason(decisionModal.rec) : null;

  return (
    <div className="fade-up">
      <PageHeader
        title="AI Recommendations"
        subtitle="Agent-generated material, waste, surplus, procurement and risk recommendations awaiting your decision."
        badge={<DemoTag tone={backendConnected ? 'emerald' : 'danger'}>{backendConnected ? 'Agent Recommendations' : 'Offline'}</DemoTag>}
        actions={
          <>
            <button
              onClick={() => createDemoRecommendation('Material')}
              className="btn-secondary"
              title="Add a demo material recommendation"
            >
              <Boxes size={15} /> Material
            </button>
            <button
              onClick={() => createDemoRecommendation('Waste')}
              className="btn-secondary"
              title="Add a demo waste recommendation"
            >
              <TrendingDown size={15} /> Waste
            </button>
            <button
              onClick={() => createDemoRecommendation('Procurement')}
              className="btn-primary"
              title="Add a demo procurement recommendation"
            >
              <Sparkles size={15} /> Add Recommendation
            </button>
          </>
        }
      />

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

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-6">
        {categories.map((cat) => {
          const active = category === cat.key;
          const value = cat.key === 'all' ? counts.all : cat.key === 'pending' ? counts.pending : counts[cat.key];
          const Icon = cat.icon;
          return (
            <button
              key={cat.key}
              onClick={() => setCategory(cat.key)}
              className={`card p-3 text-left transition-colors ${active ? 'border-primary bg-blue-50/40' : 'border-slate-100 hover:border-slate-200'}`}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">{cat.label}</p>
                  <p className="mt-0.5 text-lg font-extrabold text-navy">{value}</p>
                </div>
                <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-slate-100 text-slate-500`}><Icon size={15} /></span>
              </div>
            </button>
          );
        })}
      </div>

      <div className="mt-5 card p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            {categories.slice(1).map((cat) => (
              <button
                key={cat.key}
                onClick={() => setCategory(cat.key)}
                className={`text-[11px] font-semibold transition-colors rounded px-2 py-1 ${category === cat.key ? 'bg-blue-50 text-primary' : 'text-slate-500 hover:text-slate-700'}`}
              >
                {cat.label}
              </button>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="info">Backend: {counts.backend}</Badge>
            <Badge tone="warning">Local demo / derived: {counts.local}</Badge>
          </div>
          <div className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 sm:w-64">
            <Search size={14} className="text-slate-400" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search recommendations..."
              className="w-full bg-transparent text-xs focus:outline-none"
            />
          </div>
          <button
            onClick={() => navigate('/decisions')}
            className="btn-secondary py-2 text-xs"
            title="Open Decision Center"
          >
            <ShieldAlert size={14} /> Decision Center
          </button>
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="mt-5 card">
          <EmptyState
            icon={category === 'all' ? CheckCircle2 : FileSearch}
            title={category === 'all' ? 'No recommendations' : `No ${category.toLowerCase()} recommendations`}
            description={category === 'all' ? 'All recommendations have been reviewed.' : 'Try a different category or clear the search.'}
            action={<button onClick={() => { setCategory('all'); setSearch(''); }} className="btn-secondary text-xs">View all recommendations</button>}
          />
        </div>
      ) : (
        <div className="mt-5 grid gap-5 xl:grid-cols-3">
          {filtered.map((rec) => (
            <RecommendationCard
              key={rec.id}
              recommendation={rec}
              onApprove={(item) => beginDecision(item, 'approved')}
              onReject={(item) => beginDecision(item, 'rejected')}
              onReview={(item) => beginDecision(item, 'review')}
              compact
            />
          ))}
        </div>
      )}
      <div className="mt-5 grid gap-5 lg:grid-cols-3">
        <SectionCard
          title="How recommendations are generated"
          subtitle="Deterministic agent output, ready for human review"
        >
          <div className="space-y-3">
            {[
              ['Asset Discovery & Availability (discover_assets)', 'Identifies candidate surplus assets and checks physical availability evidence (G1).'],
              ['Technical Interoperability (assess_interoperability)', 'Compares specifications with unit normalization and T1/T2 precedence (G2).'],
              ['Condition & Reuse Readiness (assess_condition)', 'Evaluates inspection, maintenance, test, and storage records (G3).'],
              ['Ownership & Authorization (assess_transfer_authorization)', 'Checks title, contract clauses, and signed transfer consent (G4).'],
              ['Procurement & Bid Intelligence (analyse_procurement)', 'Normalizes supplier quotes and evaluates commercial cost/schedule risks (C).'],
              ['Waste Intelligence (waste_intelligence)', 'Flags planned-vs-actual consumption variance, root causes, and cost impact.'],
              ['Project Risk (project_risk)', 'Builds a probability x impact risk register across schedule, cost, safety, compliance, and technical areas.'],
              ['Construction Memory (construction_memory)', 'Matches verified surplus from completed projects and records consumption feedback.'],
            ].map(([agent, detail]) => (
              <div key={agent} className="flex gap-2.5 rounded-lg border border-slate-100 p-2.5">
                <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-primary" />
                <div>
                  <p className="text-[11px] font-bold text-navy">{agent}</p>
                  <p className="mt-0.5 text-[10px] leading-relaxed text-slate-500">{detail}</p>
                </div>
              </div>
            ))}
          </div>
        </SectionCard>

        <SectionCard title="Recommendation categories" subtitle="What each recommendation type covers">
          <div className="space-y-2.5">
            {categories.slice(1).map((cat) => (
              <div key={cat.key} className="flex items-center justify-between gap-3 rounded-lg border border-slate-100 p-3">
                <div>
                  <p className="text-xs font-bold text-navy">{cat.label}</p>
                  <p className="mt-0.5 text-[10px] text-slate-500">{cat.key === 'Material' ? 'Quantity gaps, estimates and purchase needs.' : cat.key === 'Waste' ? 'Variance investigation and reduction actions.' : cat.key === 'Recovery' ? 'Surplus reuse and inter-site transfers.' : cat.key === 'Procurement' ? 'Supplier quotes and purchase approvals.' : 'Shortages, delays and execution risks.'}</p>
                </div>
                 <Badge tone={categoryTone[cat.key]} dot>
                  {counts[cat.key]}
                </Badge>
              </div>
            ))}
          </div>
        </SectionCard>

        <InfoBanner tone="info" title="AI recommends, people decide">
          No purchase, transfer or correction is executed without explicit human approval in the Decision Center. Backend recommendations come from the FastAPI orchestrator; demo and locally derived entries are labelled and cannot be approved until gates pass.
        </InfoBanner>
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
              disabled={submitting || (decisionModal?.decision === 'approved' && Boolean(decisionBlockReason))}
              className={
                decisionModal?.decision === 'rejected'
                  ? 'btn-danger text-xs'
                  : decisionModal?.decision === 'review'
                  ? 'btn-secondary text-xs'
                  : 'btn-primary text-xs'
              }
            >
              {submitting ? 'Saving…' : decisionModal && decisionCopy[decisionModal.decision].verb}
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
              <label className="label" htmlFor="ai-decision-note">
                Decision note {decisionModal.decision === 'review' ? '*' : '(optional)'}
              </label>
              <textarea
                id="ai-decision-note"
                rows={3}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                className="input resize-none"
                placeholder={decisionModal.decision === 'review' ? 'Explain what additional review is required…' : 'Reason, conditions or verification steps…'}
              />
            </div>
            {decisionModal.decision === 'approved' && decisionBlockReason && (
              <InfoBanner tone="danger" title="Approval blocked by safety gates">
                {decisionBlockReason} Request review or reject instead; do not bypass the backend gate check.
              </InfoBanner>
            )}
            {decisionModal.decision === 'approved' && !decisionBlockReason && (
              <InfoBanner tone="success" title="Approval records intent only">
                This demo does not create a purchase order or move physical materials. Execution remains a separate operational step.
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
    </div>
  );
}
