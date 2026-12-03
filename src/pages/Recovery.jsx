import { useMemo, useState } from 'react';
import {
  ArrowDown,
  ArrowRight,
  Building2,
  CheckCircle2,
  Clock,
  MapPin,
  Recycle,
  Search,
  ShieldCheck,
  Sparkles,
  Truck,
  XCircle,
  Loader2,
  PackageCheck,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import Badge from '../components/Badge';
import Modal from '../components/Modal';
import { SectionCard, DemoTag, InfoBanner, LoadingState, EmptyState, ProgressBar } from '../components/Ui';
import { findMaterialMatches, delay } from '../services/mockService';
import { formatCurrency, formatNumber } from '../utils/format';

export default function Recovery() {
  const { availableRecovery, requiredRecovery, recoveryTransfers, decideRecoveryMatch, addToast, inventory } = useApp();
  const [matches, setMatches] = useState([]);
  const [finding, setFinding] = useState(false);
  const [hasSearched, setHasSearched] = useState(false);
  const [matchModal, setMatchModal] = useState(null);
  const [decisions, setDecisions] = useState({});

  const surplusValue = availableRecovery.reduce((sum, item) => {
    const rate = inventory.find((material) => material.name === item.material)?.rate || 0;
    return sum + item.quantity * rate;
  }, 0);
  const approvedTransfers = recoveryTransfers.filter((transfer) => transfer.status === 'approved');

  const totalAvailable = useMemo(
    () => availableRecovery.filter((item) => item.quantity > 0).length,
    [availableRecovery],
  );

  const findMatches = async () => {
    setFinding(true);
    setHasSearched(true);
    await delay(1700);
    const found = findMaterialMatches(
      availableRecovery.filter((item) => item.quantity > 0),
      requiredRecovery,
    );
    setMatches(found);
    setFinding(false);
    addToast(
      found.length ? 'success' : 'info',
      found.length ? `${found.length} recovery matches found` : 'No new matches found',
      found.length
        ? 'Matches are ranked by grade compatibility, condition, distance and confidence.'
        : 'Adjust surplus or requirement records to find feasible transfers.',
    );
  };

  const decisionKey = (match) => `${match.id}-${match.quantity}`;

  const decisionFor = (match) => {
    const key = decisionKey(match);
    if (decisions[key]) return decisions[key];
    return recoveryTransfers.find((transfer) => transfer.matchId === match.id && transfer.quantity === match.quantity)?.status || 'pending';
  };

  const decide = (match, decision) => {
    decideRecoveryMatch(match, decision);
    setDecisions((prev) => ({ ...prev, [decisionKey(match)]: decision }));
    setMatchModal(null);
  };

  return (
    <div className="fade-up">
      <PageHeader
        title="Material Recovery"
        subtitle="Match surplus materials between construction sites before buying new stock."
        badge={<DemoTag>Simulated matching engine</DemoTag>}
        actions={
          <button onClick={findMatches} disabled={finding} className="btn-primary">
            {finding ? <Loader2 size={15} className="animate-spin" /> : <Search size={15} />}
            {finding ? 'Finding matches…' : 'Find Matches'}
          </button>
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { label: 'Available Surplus', value: totalAvailable, sub: 'Sites with usable surplus', icon: PackageCheck, tone: 'bg-emerald-50 text-success' },
          { label: 'Surplus Value', value: formatCurrency(surplusValue, true), sub: 'At indicative reuse rates', icon: Recycle, tone: 'bg-blue-50 text-primary' },
          { label: 'Open Requirements', value: requiredRecovery.length, sub: 'Sites waiting for material', icon: Building2, tone: 'bg-amber-50 text-warning' },
          { label: 'Approved Transfers', value: approvedTransfers.length, sub: 'Recorded in this workspace', icon: Truck, tone: 'bg-violet-50 text-violet-600' },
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

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-2">
        <SectionCard
          title="Available Materials"
          subtitle="Surplus inventory recorded at construction sites"
          action={<Badge tone="success" dot>{totalAvailable} sources</Badge>}
          bodyClassName="pt-3"
        >
          <div className="space-y-2.5">
            {availableRecovery.map((item) => (
              <div key={item.id} className={`rounded-xl border p-3.5 transition-colors ${item.quantity > 0 ? 'border-emerald-100 bg-emerald-50/20' : 'border-slate-100 bg-slate-50/50 opacity-60'}`}>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-start gap-2.5">
                    <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-emerald-50 text-success"><Recycle size={14} /></span>
                    <div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <p className="text-xs font-bold text-navy">{item.site}</p>
                        <Badge tone={item.quantity > 0 ? 'success' : 'neutral'}>{item.quantity > 0 ? 'Available' : 'Fully allocated'}</Badge>
                        {item.verified && <Badge tone="info"><ShieldCheck size={9} /> Verified</Badge>}
                      </div>
                      <p className="mt-0.5 text-[10px] text-slate-500">{item.project} · {item.grade}</p>
                    </div>
                  </div>
                  <div className="text-right">
                    <p className="text-sm font-extrabold text-navy">{formatNumber(item.quantity)}</p>
                    <p className="text-[9px] uppercase tracking-wide text-slate-400">{item.unit}</p>
                  </div>
                </div>
                <div className="mt-2.5 flex flex-wrap gap-x-3 gap-y-1 text-[10px] text-slate-400">
                  <span className="inline-flex items-center gap-1"><PackageCheck size={10} /> {item.condition}</span>
                  <span className="inline-flex items-center gap-1"><MapPin size={10} /> {item.distanceKm} km</span>
                  <span className="inline-flex items-center gap-1"><Clock size={10} /> {item.ageDays} days stored</span>
                  <span>{item.storage}</span>
                </div>
              </div>
            ))}
          </div>
        </SectionCard>

        <SectionCard
          title="Required Materials"
          subtitle="Open site requirements that could be fulfilled by surplus"
          action={<Badge tone="warning" dot>{requiredRecovery.length} requirements</Badge>}
          bodyClassName="pt-3"
        >
          <div className="space-y-2.5">
            {requiredRecovery.map((item) => (
              <div key={item.id} className="rounded-xl border border-amber-100 bg-amber-50/20 p-3.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-start gap-2.5">
                    <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-amber-50 text-warning"><Building2 size={14} /></span>
                    <div>
                      <div className="flex items-center gap-1.5">
                        <p className="text-xs font-bold text-navy">{item.site}</p>
                        <Badge tone="warning">Required</Badge>
                      </div>
                      <p className="mt-0.5 text-[10px] text-slate-500">{item.project} · {item.grade}</p>
                    </div>
                  </div>
                  <div className="text-right">
                    <p className="text-sm font-extrabold text-navy">{formatNumber(item.quantity)}</p>
                    <p className="text-[9px] uppercase tracking-wide text-slate-400">{item.unit}</p>
                  </div>
                </div>
                <div className="mt-2.5 flex flex-wrap gap-x-3 gap-y-1 text-[10px] text-slate-400">
                  <span className="inline-flex items-center gap-1"><Clock size={10} /> Needed by {item.neededBy}</span>
                  <span>Max rate {formatCurrency(item.maxPrice)}</span>
                  <span>Contact {item.contact}</span>
                </div>
              </div>
            ))}
          </div>
          <div className="mt-4 flex items-center justify-center gap-2 rounded-xl bg-slate-50 py-3 text-[11px] text-slate-500">
            <Recycle size={14} className="text-primary" />
            The matching engine pairs surplus with requirements.
            <ArrowRight size={13} className="text-slate-400" />
          </div>
        </SectionCard>
      </div>

      <div className="mt-5">
        {finding && (
          <div className="card">
            <LoadingState label="Matching surplus with site requirements…" description="Checking material type, grade, quantity, condition, distance and transport cost." />
          </div>
        )}

        {!finding && !hasSearched && (
          <div className="card">
            <EmptyState
              icon={Sparkles}
              title="Find recovery matches"
              description="Run the simulated matching engine to compare surplus materials against open site requirements."
              action={<button onClick={findMatches} className="btn-primary text-xs"><Search size={14} /> Find Matches</button>}
            />
          </div>
        )}

        {!finding && hasSearched && matches.length === 0 && (
          <div className="card">
            <EmptyState
              icon={Recycle}
              title="No viable matches right now"
              description="Surplus may have been allocated or grades may not be compatible. Update inventory or requirements and run matching again."
              action={<button onClick={findMatches} className="btn-secondary text-xs">Re-run matching</button>}
            />
          </div>
        )}

        {!finding && matches.length > 0 && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-bold text-navy">AI Match Results</h2>
                <p className="text-[11px] text-slate-500">{matches.length} match{matches.length === 1 ? '' : 'es'} ranked by confidence and suitability.</p>
              </div>
              <div className="flex items-center gap-2">
                <DemoTag>Simulated matching</DemoTag>
                <button onClick={findMatches} className="btn-secondary py-2 text-xs"><Search size={13} /> Find Matches</button>
              </div>
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
              {matches.map((match) => {
                const decision = decisionFor(match);
                const decided = decision !== 'pending';
                return (
                  <article key={match.id} className={`card overflow-hidden transition-all ${decided ? 'opacity-80' : ''}`}>
                    <div className="border-b border-slate-100 bg-slate-50/50 px-4 py-2.5">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5">
                          <span className="grid h-6 w-6 place-items-center rounded-lg bg-emerald-50 text-success"><Sparkles size={12} /></span>
                          <p className="text-[11px] font-bold uppercase tracking-wide text-slate-600">AI match found</p>
                        </div>
                        <Badge tone={decision === 'approved' ? 'success' : decision === 'rejected' ? 'danger' : 'info'}>
                          {decision === 'pending' ? 'Awaiting decision' : decision}
                        </Badge>
                      </div>
                    </div>
                    <div className="p-4">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <p className="text-sm font-bold text-navy">{match.material}</p>
                          <p className="text-[11px] text-slate-500">{match.source.grade}</p>
                          <div className="mt-2 flex items-center gap-1.5 text-[11px]">
                            <span className="font-semibold text-slate-600">{match.source.site}</span>
                            <ArrowRight size={12} className="text-primary" />
                            <span className="font-semibold text-slate-600">{match.destination.site}</span>
                          </div>
                        </div>
                        <div className="flex items-center gap-2">
                          <div className="relative grid h-14 w-14 place-items-center rounded-full" style={{ background: `conic-gradient(#2563EB ${match.confidence}%, #E8EDF4 0)` }}>
                            <span className="grid h-11 w-11 place-items-center rounded-full bg-white text-xs font-extrabold text-navy">{match.confidence}%</span>
                          </div>
                        </div>
                      </div>

                      <div className="mt-3 grid grid-cols-2 gap-2 rounded-lg bg-slate-50 p-2.5 text-[10px] sm:grid-cols-4">
                        <div><p className="font-semibold uppercase tracking-wide text-slate-400">Available</p><p className="font-bold text-navy">{formatNumber(match.available)} {match.unit}</p></div>
                        <div><p className="font-semibold uppercase tracking-wide text-slate-400">Required</p><p className="font-bold text-navy">{formatNumber(match.required)} {match.unit}</p></div>
                        <div><p className="font-semibold uppercase tracking-wide text-slate-400">Transfer</p><p className="font-bold text-primary">{formatNumber(match.quantity)} {match.unit}</p></div>
                        <div><p className="font-semibold uppercase tracking-wide text-slate-400">Transport</p><p className="font-bold text-navy">{formatCurrency(match.transportCost)}</p></div>
                      </div>

                      <div className="mt-2 flex flex-wrap gap-1.5">
                        <Badge tone={match.suitability === 'Excellent' ? 'success' : match.suitability === 'Good' ? 'warning' : 'neutral'}>{match.suitability} suitability</Badge>
                        <Badge tone={match.gradeMatch ? 'success' : 'warning'}>{match.gradeMatch ? 'Grade match' : 'Grade differs'}</Badge>
                        <Badge tone="neutral">{match.source.distanceKm} km</Badge>
                        <Badge tone="info">Est. saving {formatCurrency(match.savings, true)}</Badge>
                      </div>

                      <p className="mt-3 rounded-lg border border-blue-100 bg-blue-50/50 p-2.5 text-[11px] leading-relaxed text-blue-800">
                        <strong>Recommendation:</strong> {match.recommendation}
                      </p>

                      <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-100 pt-3">
                        <button onClick={() => setMatchModal(match)} className="btn-secondary flex-1 py-2 text-xs"><Search size={13} /> View Match</button>
                        <button onClick={() => decide(match, 'approved')} disabled={decided} className="btn-primary flex-1 py-2 text-xs"><CheckCircle2 size={13} /> Approve Transfer</button>
                        <button onClick={() => decide(match, 'rejected')} disabled={decided} className="btn-ghost py-2 text-xs"><XCircle size={13} /> Reject</button>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          </div>
        )}
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-3">
        <SectionCard title="Matching Logic" subtitle="Demo scoring factors" className="lg:col-span-2">
          <div className="grid gap-2.5 sm:grid-cols-2">
            {[
              ['Material type', 'Exact material match is mandatory.'],
              ['Grade / specification', 'Compatible grades score higher; differing grades require review.'],
              ['Quantity', 'Coverage of the destination requirement increases confidence.'],
              ['Condition & storage', 'Sealed and unused material scores higher.'],
              ['Distance & transport', 'Lower distance and transport cost improve feasibility.'],
              ['Verification', 'Quality-verified surplus is prioritised.'],
            ].map(([label, detail]) => (
              <div key={label} className="rounded-lg border border-slate-100 p-2.5">
                <p className="text-[11px] font-bold text-navy">{label}</p>
                <p className="text-[10px] leading-relaxed text-slate-500">{detail}</p>
              </div>
            ))}
          </div>
          <InfoBanner tone="warning" title="Human verification required">
            All transfer recommendations require quality verification and human approval. Confidence scores are deterministic demo outputs, not live AI predictions.
          </InfoBanner>
        </SectionCard>

        <SectionCard title="Recent Transfer Decisions" subtitle="Recorded in this workspace">
          {recoveryTransfers.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-400">No transfer decisions recorded yet.</p>
          ) : (
            <div className="space-y-2.5">
              {recoveryTransfers.slice(0, 4).map((transfer) => (
                <div key={transfer.id} className="flex items-start gap-2.5 rounded-lg border border-slate-100 p-2.5">
                  <span className={`mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-lg ${transfer.status === 'approved' ? 'bg-emerald-50 text-success' : 'bg-red-50 text-danger'}`}>
                    {transfer.status === 'approved' ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-[11px] font-semibold text-navy">{transfer.material} · {formatNumber(transfer.quantity)} {transfer.unit}</p>
                    <p className="text-[10px] text-slate-400">{transfer.source} → {transfer.destination}</p>
                  </div>
                  <Badge tone={transfer.status === 'approved' ? 'success' : 'danger'}>{transfer.status}</Badge>
                </div>
              ))}
            </div>
          )}
        </SectionCard>
      </div>

      <Modal
        open={Boolean(matchModal)}
        onClose={() => setMatchModal(null)}
        title="Recovery Match Details"
        subtitle="Review evidence before approving a physical material transfer."
        size="lg"
        footer={
          matchModal ? (
            <>
              <button onClick={() => setMatchModal(null)} className="btn-secondary text-xs">Close</button>
              <button onClick={() => decide(matchModal, 'rejected')} className="btn-danger text-xs"><XCircle size={14} /> Reject Match</button>
              <button onClick={() => decide(matchModal, 'approved')} className="btn-primary text-xs"><CheckCircle2 size={14} /> Approve Transfer</button>
            </>
          ) : null
        }
      >
        {matchModal && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-slate-200 p-4">
              <div>
                <Badge tone="success">AI MATCH FOUND · {matchModal.confidence}% confidence</Badge>
                <p className="mt-2 text-base font-extrabold text-navy">{matchModal.material}</p>
                <p className="text-[11px] text-slate-500">{matchModal.source.grade}</p>
              </div>
              <div className="flex items-center gap-2 text-sm font-bold">
                <span className="rounded-lg bg-slate-100 px-3 py-2">{matchModal.source.site}</span>
                <ArrowRight size={16} className="text-primary" />
                <span className="rounded-lg bg-blue-50 px-3 py-2 text-primary">{matchModal.destination.site}</span>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                ['Available', `${formatNumber(matchModal.available)} ${matchModal.unit}`],
                ['Required', `${formatNumber(matchModal.required)} ${matchModal.unit}`],
                ['Recommended transfer', `${formatNumber(matchModal.quantity)} ${matchModal.unit}`],
                ['Coverage', `${matchModal.coverage}%`],
              ].map(([label, value]) => (
                <div key={label} className="rounded-lg bg-slate-50 p-3">
                  <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">{label}</p>
                  <p className="mt-0.5 text-xs font-bold text-navy">{value}</p>
                </div>
              ))}
            </div>

            <div className="rounded-xl border border-blue-100 bg-blue-50/50 p-4">
              <p className="text-xs font-bold text-navy">Recommendation</p>
              <p className="mt-1 text-[11px] leading-relaxed text-blue-800">{matchModal.recommendation}</p>
              <div className="mt-2 flex flex-wrap gap-1.5">
                <Badge tone="success">Estimated saving {formatCurrency(matchModal.savings)}</Badge>
                <Badge tone="info">Transport {formatCurrency(matchModal.transportCost)}</Badge>
                <Badge tone="neutral">Distance {matchModal.source.distanceKm} km</Badge>
              </div>
            </div>

            <div className="rounded-xl border border-amber-100 bg-amber-50/40 p-4">
              <p className="text-xs font-bold text-amber-800">Conditions and risks</p>
              <ul className="mt-2 space-y-1.5">
                {matchModal.risks.map((risk) => (
                  <li key={risk} className="flex gap-2 text-[11px] leading-relaxed text-amber-800/90">
                    <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-amber-500" />{risk}
                  </li>
                ))}
              </ul>
            </div>

            <div className="grid gap-2 sm:grid-cols-2">
              <div className="rounded-lg border border-slate-200 p-3">
                <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">Source details</p>
                <p className="mt-1 text-[11px] text-slate-600">{matchModal.source.condition}</p>
                <p className="text-[10px] text-slate-400">{matchModal.source.storage} · {matchModal.source.ageDays} days stored</p>
                <p className="text-[10px] text-slate-400">Contact: {matchModal.source.contact}</p>
              </div>
              <div className="rounded-lg border border-slate-200 p-3">
                <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">Destination details</p>
                <p className="mt-1 text-[11px] text-slate-600">Needed by {matchModal.destination.neededBy}</p>
                <p className="text-[10px] text-slate-400">Max acceptable rate: {formatCurrency(matchModal.destination.maxPrice)}</p>
                <p className="text-[10px] text-slate-400">Contact: {matchModal.destination.contact}</p>
              </div>
            </div>

            <InfoBanner tone="warning">
              Approval records intent only. Physical transfer and quality verification remain the responsibility of site teams.
            </InfoBanner>
          </div>
        )}
      </Modal>
    </div>
  );
}
