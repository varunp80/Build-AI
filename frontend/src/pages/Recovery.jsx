import { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Building2,
  CheckCircle2,
  Clock,
  Loader2,
  MapPin,
  PackageCheck,
  Recycle,
  Search,
  ShieldCheck,
  Sparkles,
  Truck,
  XCircle,
} from 'lucide-react';
import { useApp } from '../context/AppContext';
import PageHeader from '../components/PageHeader';
import Badge from '../components/Badge';
import Modal from '../components/Modal';
import { SectionCard, DemoTag, InfoBanner, EmptyState } from '../components/Ui';
import { formatCurrency, formatNumber } from '../utils/format';

const gateBadgeTone = (status) =>
  status === 'PASS' ? 'success' : status === 'FAIL' ? 'danger' : 'warning';

export default function Recovery() {
  const {
    availableRecovery,
    requiredRecovery,
    recoveryMatches,
    recoveryTransfers,
    verifyRecoveryItem,
    decideRecoveryMatch,
    refreshWorkspace,
    demoMode,
    workspaceReady,
    modeLabel,
    inventory,
    addToast,
  } = useApp();

  const [refreshing, setRefreshing] = useState(false);
  const [matchModal, setMatchModal] = useState(null);
  const [verifyTarget, setVerifyTarget] = useState(null);
  const [verifyForm, setVerifyForm] = useState({
    verifierName: 'Site Engineer',
    conditionStatus: 'READY_FOR_REUSE',
    physicalVerified: true,
    grantAuthorization: true,
    authorizationIssuer: 'Project Director',
    note: 'Physical count & quality verified in site yard',
  });
  const [submitting, setSubmitting] = useState(false);
  const [gateBlockError, setGateBlockError] = useState(null);

  const surplusValue = availableRecovery.reduce((sum, item) => {
    const rate = item.rate || inventory.find((material) => material.name === item.material)?.rate || 0;
    return sum + item.quantity * rate;
  }, 0);
  const approvedTransfers = recoveryTransfers.filter((transfer) => transfer.status === 'approved');
  const totalAvailable = useMemo(
    () => availableRecovery.filter((item) => item.quantity > 0).length,
    [availableRecovery],
  );

  const runMatchScan = async () => {
    setRefreshing(true);
    setGateBlockError(null);
    try {
      const data = await refreshWorkspace({ silent: true });
      addToast(
        data?.recoveryMatches?.length ? 'success' : 'info',
        demoMode
          ? `${data?.recoveryMatches?.length || 0} simulated recovery match(es) refreshed`
          : `${data?.recoveryMatches?.length || 0} recovery match(es) computed by backend`,
        demoMode
          ? 'Locally recomputed from the offline synthetic Demo Mode dataset.'
          : 'Evaluated G1 physical verification, G3 condition, and G4 authorization gates.',
      );
    } catch (err) {
      addToast('error', 'Match scan failed', err.message);
    } finally {
      setRefreshing(false);
    }
  };

  const openVerify = (item) => {
    setVerifyTarget(item);
    setGateBlockError(null);
    setVerifyForm((prev) => ({
      ...prev,
      conditionStatus: item.condition || 'READY_FOR_REUSE',
      physicalVerified: true,
      grantAuthorization: true,
    }));
  };

  const submitVerify = async (event) => {
    event.preventDefault();
    if (!verifyTarget) return;
    setSubmitting(true);
    try {
      await verifyRecoveryItem(verifyTarget.id, verifyForm);
      setVerifyTarget(null);
      setGateBlockError(null);
    } finally {
      setSubmitting(false);
    }
  };

  const handleDecide = async (match, decision) => {
    setGateBlockError(null);
    try {
      await decideRecoveryMatch(match, decision);
      setMatchModal(null);
    } catch (err) {
      if (err.status === 409) {
        setGateBlockError({
          matchId: match.id,
          material: match.material,
          message: err.message,
          blockers: err.detail?.blockers || match.blockers || [],
        });
      }
    }
  };

  return (
    <div className="fade-up">
      <PageHeader
        title="Material Recovery"
        subtitle={demoMode
          ? 'Simulated surplus-to-requirement matching with T1/T2 gate enforcement in the offline Demo Mode dataset.'
          : 'Backend surplus-to-requirement matching with T1 physical verification and T2 transfer gate enforcement.'}
        badge={<DemoTag tone={demoMode ? 'violet' : workspaceReady ? 'emerald' : 'danger'}>{demoMode ? 'Demo Mode · Simulated Recovery' : workspaceReady ? 'Gate-Enforced Recovery' : 'Offline'}</DemoTag>}
        actions={
          <button onClick={runMatchScan} disabled={refreshing || !workspaceReady} className="btn-primary">
            {refreshing ? <Loader2 size={15} className="animate-spin" /> : <Search size={15} />}
            {refreshing ? 'Refreshing matches…' : demoMode ? 'Refresh Demo Matches' : 'Refresh Backend Matches'}
          </button>
        }
      />

      {demoMode && (
        <div className="mb-5">
          <InfoBanner tone="warning" title="Demo Mode · Simulated Recovery">
            Surplus lots, requirements, T1/T2 verification and transfers are synthetic offline records. No backend evidence or production inventory is modified.
          </InfoBanner>
        </div>
      )}

      {gateBlockError && (
        <div className="mb-5 rounded-xl border border-red-300 bg-red-50 p-4 text-xs text-red-900">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="flex items-center gap-1.5 font-bold text-red-800">
                <AlertTriangle size={15} /> Safety Gate Blocked Transfer ({gateBlockError.material}) — {demoMode ? 'Simulated 409' : 'HTTP 409'}
              </p>
              <p className="mt-1">{gateBlockError.message}</p>
              {gateBlockError.blockers?.length > 0 && (
                <ul className="mt-1.5 list-disc pl-5 text-[11px] text-red-800">
                  {gateBlockError.blockers.map((b) => <li key={b}>{b}</li>)}
                </ul>
              )}
            </div>
            <button onClick={() => setGateBlockError(null)} className="text-xs font-semibold text-red-700 hover:underline">Dismiss</button>
          </div>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { label: 'Available Surplus', value: totalAvailable, sub: 'Sites with reusable surplus', icon: PackageCheck, tone: 'bg-emerald-50 text-success' },
          { label: 'Surplus Value', value: formatCurrency(surplusValue, true), sub: demoMode ? 'Synthetic demo valuation' : 'Tracked in backend', icon: Recycle, tone: 'bg-blue-50 text-primary' },
          { label: 'Open Requirements', value: requiredRecovery.filter((i) => i.quantity > 0).length, sub: 'Sites requesting material', icon: Building2, tone: 'bg-amber-50 text-warning' },
          { label: 'Recorded Transfers', value: approvedTransfers.length, sub: demoMode ? 'Simulated demo transfer log' : 'Audited in workspace_recovery_transfers', icon: Truck, tone: 'bg-violet-50 text-violet-600' },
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
          title="Available Surplus Lots"
          subtitle={demoMode ? 'Click Verify T1/T2 to record simulated physical verification & transfer consent' : 'Click Verify T1/T2 to ingest physical verification & transfer consent in Dev 1 canonical'}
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
                        <p className="text-xs font-bold text-navy">{item.material} · {item.project}</p>
                        <Badge tone={item.physicalVerified && item.authorizationGranted ? 'success' : 'warning'}>
                          {item.physicalVerified && item.authorizationGranted ? 'T1 + T2 Verified' : 'Unverified / Blocked'}
                        </Badge>
                      </div>
                      <p className="mt-0.5 text-[10px] text-slate-500">{item.grade} · {item.location || item.site}</p>
                    </div>
                  </div>
                  <div className="text-right">
                    <p className="text-sm font-extrabold text-navy">{formatNumber(item.quantity)}</p>
                    <p className="text-[9px] uppercase tracking-wide text-slate-400">{item.unit}</p>
                  </div>
                </div>
                <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[10px] text-slate-500">
                  <div className="flex flex-wrap gap-2">
                    <Badge tone={item.condition === 'READY_FOR_REUSE' ? 'success' : 'warning'}>{item.condition}</Badge>
                    {item.evidenceIds?.length > 0 && <span className="text-slate-400">EVs: {item.evidenceIds.join(', ')}</span>}
                  </div>
                  {item.quantity > 0 && (
                    <button onClick={() => openVerify(item)} className="btn-secondary py-1 px-2.5 text-[10px]">
                      <ShieldCheck size={11} /> {item.physicalVerified && item.authorizationGranted ? 'Update T1/T2 Evidence' : 'Verify T1 & Authorize T2'}
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </SectionCard>

        <SectionCard
          title="Open Destination Requirements"
          subtitle="Active site material demands matched against verified surplus"
          action={<Badge tone="warning" dot>{requiredRecovery.filter((i) => i.quantity > 0).length} requirements</Badge>}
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
                        <p className="text-xs font-bold text-navy">{item.material} · {item.project}</p>
                        <Badge tone={item.quantity > 0 ? 'warning' : 'success'}>
                          {item.quantity > 0 ? 'Required' : 'Fulfilled'}
                        </Badge>
                      </div>
                      <p className="mt-0.5 text-[10px] text-slate-500">{item.grade} · {item.location || item.site}</p>
                    </div>
                  </div>
                  <div className="text-right">
                    <p className="text-sm font-extrabold text-navy">{formatNumber(item.quantity)}</p>
                    <p className="text-[9px] uppercase tracking-wide text-slate-400">{item.unit}</p>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </SectionCard>
      </div>

      <div className="mt-5">
        {recoveryMatches.length === 0 ? (
          <div className="card">
            <EmptyState
              icon={Recycle}
              title="No active recovery matches"
              description="Record leftover materials from a completed project or add open project requirements."
              action={<button onClick={runMatchScan} className="btn-secondary text-xs">Refresh Matches</button>}
            />
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-bold text-navy">{demoMode ? 'Demo Recovery Matches & Safety Gates' : 'Backend Recovery Matches & Safety Gates'}</h2>
                <p className="text-[11px] text-slate-500">{recoveryMatches.length} match(es) computed from {demoMode ? 'the offline synthetic Demo Mode dataset' : 'backend recovery records'}.</p>
              </div>
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
              {recoveryMatches.map((match) => {
                const blocked = match.tier !== 'CLEARED';
                return (
                  <article key={match.id} className="card overflow-hidden">
                    <div className="border-b border-slate-100 bg-slate-50/50 px-4 py-2.5">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5">
                          <span className={`grid h-6 w-6 place-items-center rounded-lg ${blocked ? 'bg-amber-50 text-warning' : 'bg-emerald-50 text-success'}`}>
                            <Sparkles size={12} />
                          </span>
                          <p className="text-[11px] font-bold uppercase tracking-wide text-slate-600">{match.material}</p>
                        </div>
                        <Badge tone={blocked ? 'warning' : 'success'} dot>
                          {blocked ? `${match.tier} · GATE BLOCKED` : 'CLEARED FOR TRANSFER'}
                        </Badge>
                      </div>
                    </div>
                    <div className="p-4">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <div className="flex items-center gap-1.5 text-xs font-bold text-navy">
                            <span>{match.source.site}</span>
                            <ArrowRight size={12} className="text-primary" />
                            <span>{match.destination.site}</span>
                          </div>
                          <p className="mt-1 text-[11px] text-slate-500">Transfer qty: <strong>{formatNumber(match.quantity)} {match.unit}</strong> · Net saving {formatCurrency(match.netSavings, true)}</p>
                        </div>
                        <span className="rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-extrabold text-navy">{match.confidence}%</span>
                      </div>

                      <div className="mt-3 flex flex-wrap gap-1.5">
                        {Object.entries(match.gates || {}).map(([gkey, gval]) => (
                          <Badge key={gkey} tone={gateBadgeTone(gval)}>{gkey.split('_')[0]}: {gval}</Badge>
                        ))}
                      </div>

                      {match.blockers?.length > 0 && (
                        <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50/60 p-2.5 text-[11px] text-amber-900">
                          {match.blockers.map((b) => <p key={b}>• {b}</p>)}
                        </div>
                      )}

                      <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-100 pt-3">
                        <button onClick={() => setMatchModal(match)} className="btn-secondary flex-1 py-2 text-xs">
                          <Search size={13} /> Inspect
                        </button>
                        {blocked && (
                          <button onClick={() => openVerify(match.source)} className="btn-secondary py-2 text-xs">
                            <ShieldCheck size={13} /> Verify T1/T2
                          </button>
                        )}
                        <button onClick={() => handleDecide(match, 'approved')} className="btn-primary flex-1 py-2 text-xs">
                          <CheckCircle2 size={13} /> Approve Transfer
                        </button>
                        <button onClick={() => handleDecide(match, 'rejected')} className="btn-ghost py-2 text-xs">
                          <XCircle size={13} /> Reject
                        </button>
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
        <SectionCard title="Recent Transfer Audit Log" subtitle={demoMode ? 'Simulated demo transfer records' : 'Persisted in workspace_recovery_transfers'} className="lg:col-span-3">
          {recoveryTransfers.length === 0 ? (
            <p className="py-4 text-center text-xs text-slate-400">No transfer decisions recorded yet.</p>
          ) : (
            <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
              {recoveryTransfers.slice(0, 6).map((transfer) => (
                <div key={transfer.id} className="flex items-start gap-2.5 rounded-lg border border-slate-100 p-2.5">
                  <span className={`mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-lg ${transfer.status === 'approved' ? 'bg-emerald-50 text-success' : 'bg-red-50 text-danger'}`}>
                    {transfer.status === 'approved' ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-[11px] font-semibold text-navy">{transfer.material_name || transfer.material} · {formatNumber(transfer.quantity)} {transfer.unit}</p>
                    <p className="text-[10px] text-slate-400">{transfer.source_site || transfer.source} → {transfer.destination_site || transfer.destination}</p>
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
        title="Recovery Match & Gate Inspection"
        subtitle="G1_AVAILABILITY, G3_CONDITION, and G4_AUTHORIZATION must PASS before transfer."
        size="lg"
        footer={
          matchModal ? (
            <>
              <button onClick={() => setMatchModal(null)} className="btn-secondary text-xs">Close</button>
              <button onClick={() => handleDecide(matchModal, 'rejected')} className="btn-danger text-xs"><XCircle size={14} /> Reject</button>
              <button onClick={() => handleDecide(matchModal, 'approved')} className="btn-primary text-xs"><CheckCircle2 size={14} /> Approve Transfer</button>
            </>
          ) : null
        }
      >
        {matchModal && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                ['Transfer Qty', `${formatNumber(matchModal.quantity)} ${matchModal.unit}`],
                ['Transport Cost', formatCurrency(matchModal.transportCost)],
                ['Net Savings', formatCurrency(matchModal.netSavings)],
                ['Gate Tier', matchModal.tier],
              ].map(([label, val]) => (
                <div key={label} className="rounded-lg bg-slate-50 p-3">
                  <p className="text-[9px] font-semibold uppercase text-slate-400">{label}</p>
                  <p className="mt-0.5 text-xs font-bold text-navy">{val}</p>
                </div>
              ))}
            </div>
            <InfoBanner tone={matchModal.tier === 'CLEARED' ? 'success' : 'warning'} title={`Gate Status: ${matchModal.tier}`}>
              {matchModal.blockers?.length
                ? matchModal.blockers.join(' | ')
                : 'All required safety gates PASS with stored T1/T2 evidence.'}
            </InfoBanner>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(verifyTarget)}
        onClose={() => setVerifyTarget(null)}
        title={`Verify T1 & Authorize T2 · ${verifyTarget?.material}`}
        subtitle={demoMode ? 'Stores simulated T1/T2 verification evidence in the offline Demo Mode dataset.' : 'Writes immutable PHYSICAL_VERIFICATION_RECORD & AUTHORIZATION_OR_CONSENT documents to Dev 1 canonical.'}
        size="md"
      >
        {verifyTarget && (
          <form onSubmit={submitVerify} className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="label">Site Verifier Name (T1)</label>
                <input className="input" value={verifyForm.verifierName} onChange={(e) => setVerifyForm((p) => ({ ...p, verifierName: e.target.value }))} required />
              </div>
              <div>
                <label className="label">Condition Status (G3)</label>
                <select className="input" value={verifyForm.conditionStatus} onChange={(e) => setVerifyForm((p) => ({ ...p, conditionStatus: e.target.value }))}>
                  <option value="READY_FOR_REUSE">READY_FOR_REUSE</option>
                  <option value="INSPECTION_REQUIRED">INSPECTION_REQUIRED</option>
                  <option value="NOT_RECOMMENDED">NOT_RECOMMENDED</option>
                </select>
              </div>
              <div className="sm:col-span-2">
                <label className="label">Transfer Authorization Issuer (T2)</label>
                <input className="input" value={verifyForm.authorizationIssuer} onChange={(e) => setVerifyForm((p) => ({ ...p, authorizationIssuer: e.target.value }))} required />
              </div>
            </div>
            <div className="space-y-2 rounded-lg bg-slate-50 p-3 text-xs">
              <label className="flex items-center gap-2 font-medium text-slate-700">
                <input type="checkbox" checked={verifyForm.physicalVerified} onChange={(e) => setVerifyForm((p) => ({ ...p, physicalVerified: e.target.checked }))} />
                Physical serial & quantity verified in person (G1_AVAILABILITY)
              </label>
              <label className="flex items-center gap-2 font-medium text-slate-700">
                <input type="checkbox" checked={verifyForm.grantAuthorization} onChange={(e) => setVerifyForm((p) => ({ ...p, grantAuthorization: e.target.checked }))} />
                Signed inter-project transfer consent obtained (G4_AUTHORIZATION)
              </label>
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setVerifyTarget(null)} className="btn-secondary text-xs">Cancel</button>
              <button type="submit" disabled={submitting} className="btn-primary text-xs">
                {submitting ? 'Persisting Evidence…' : 'Store Evidence & Unlock Gate'}
              </button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
