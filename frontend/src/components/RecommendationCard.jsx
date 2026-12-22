import { Bot, CheckCircle2, ChevronDown, ChevronUp, Eye, ShieldAlert, XCircle } from 'lucide-react';
import { useState } from 'react';
import Badge, { riskTone, statusTone } from './Badge';
import { approvalBlockReason } from '../utils/recommendationSafety';

export default function RecommendationCard({ recommendation, onApprove, onReject, onReview, onInspect, onInspectEvidence, compact = false }) {
  const [expanded, setExpanded] = useState(false);
  const rec = recommendation;
  const decided = !['pending', 'review'].includes(rec.status);
  const gateEntries = Object.entries(rec.gates || {});
  const blockReason = approvalBlockReason(rec);

  return (
    <article className="card overflow-hidden">
      <div className="p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3 min-w-0">
            <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-xl ${decided ? (rec.status === 'approved' ? 'bg-emerald-50 text-success' : rec.status === 'rejected' ? 'bg-red-50 text-danger' : 'bg-amber-50 text-warning') : 'bg-blue-50 text-primary'}`}>
              <Bot size={17} />
            </span>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone={statusTone(rec.status)} dot>{rec.status === 'review' ? 'In review' : rec.status.charAt(0).toUpperCase() + rec.status.slice(1)}</Badge>
                {rec.localOnly && (
                  <Badge tone="warning">{String(rec.id || '').startsWith('risk-') ? 'Derived alert (local)' : 'Local demo'}</Badge>
                )}
                {!rec.localOnly && String(rec.title || '').startsWith('Demo — ') && (
                  <Badge tone="warning">Demo draft (ungated)</Badge>
                )}
                {rec.optionTier && (
                  <Badge tone={rec.optionTier === 'CLEARED' ? 'success' : rec.optionTier === 'ELIMINATED' ? 'danger' : 'warning'}>
                    {rec.optionTier}
                  </Badge>
                )}
                <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">{rec.type}</span>
              </div>
              <h3 className="mt-1.5 text-sm sm:text-[15px] font-bold leading-snug text-navy">{rec.title}</h3>
              <p className="mt-0.5 text-[11px] text-slate-400">{rec.agent} · {rec.created}</p>
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <Badge tone={riskTone(rec.risk)}>
              <ShieldAlert size={11} /> {rec.risk} risk
            </Badge>
            <div className="rounded-lg bg-slate-50 px-2.5 py-1.5 text-center ring-1 ring-slate-100">
              <p className="text-[9px] font-semibold uppercase tracking-wide text-slate-400">Confidence</p>
              <p className={`text-sm font-extrabold ${rec.confidence >= 90 ? 'text-success' : 'text-warning'}`}>{rec.confidence}%</p>
            </div>
          </div>
        </div>

        <p className={`mt-4 text-xs leading-relaxed text-slate-600 ${compact ? 'line-clamp-2' : ''}`}>{rec.explanation}</p>

        {gateEntries.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {gateEntries.map(([gKey, gVal]) => {
              const gStatus = typeof gVal === 'string' ? gVal : gVal?.status;
              return (
                <Badge key={gKey} tone={gStatus === 'PASS' ? 'success' : gStatus === 'FAIL' ? 'danger' : 'warning'}>
                  {gKey.split('_')[0]}: {gStatus}
                </Badge>
              );
            })}
          </div>
        )}

        {blockReason && (
          <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[10px] font-semibold text-amber-800">
            <ShieldAlert size={12} className="mr-1 inline" /> {blockReason}
          </div>
        )}

        <div className="mt-3 flex flex-wrap gap-1.5">
          {(rec.supportingData || []).slice(0, expanded ? undefined : 3).map((item, index) => (
            <span key={`${item}-${index}`} className="rounded-md bg-slate-50 px-2 py-1 text-[10px] font-medium text-slate-500 ring-1 ring-slate-100">
              {item}
            </span>
          ))}
          {!expanded && (rec.supportingData || []).length > 3 && (
            <button onClick={() => setExpanded(true)} className="flex items-center gap-0.5 px-1 text-[10px] font-semibold text-primary">
              +{rec.supportingData.length - 3} more <ChevronDown size={11} />
            </button>
          )}
        </div>

        {rec.evidenceIds?.length > 0 && (
          <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
            <span className="text-[10px] font-semibold text-slate-400">Evidence:</span>
            {rec.evidenceIds.slice(0, 8).map((eid) => (
              <button
                key={eid}
                type="button"
                onClick={() => onInspectEvidence?.(eid)}
                className="rounded bg-blue-50 px-1.5 py-0.5 text-[10px] font-semibold text-primary hover:bg-blue-100"
              >
                {eid}
              </button>
            ))}
          </div>
        )}

        {(expanded || !compact) && (
          <div className="mt-3 rounded-lg border border-slate-100 bg-slate-50/60 p-3">
            <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">Assumptions</p>
            <ul className="mt-1.5 space-y-1">
              {rec.assumptions.map((assumption, index) => (
                <li key={`${assumption}-${index}`} className="flex gap-1.5 text-[11px] leading-relaxed text-slate-500">
                  <span className="mt-1 h-1 w-1 shrink-0 rounded-full bg-slate-400" />
                  {assumption}
                </li>
              ))}
            </ul>
            <p className="mt-2 text-[11px] font-semibold text-slate-600">Impact: {rec.impact}</p>
          </div>
        )}
        {expanded && (
          <button onClick={() => setExpanded(false)} className="mt-2 flex items-center gap-0.5 text-[10px] font-semibold text-primary">
            Show less <ChevronUp size={11} />
          </button>
        )}

        {rec.decisionNote && (
          <p className="mt-3 rounded-lg bg-blue-50/60 px-3 py-2 text-[11px] text-blue-700">
            Decision note: {rec.decisionNote}
          </p>
        )}

        <div className="mt-4 flex flex-wrap gap-2 border-t border-slate-100 pt-4">
          {!decided ? (
            <>
              <button
                type="button"
                onClick={() => onApprove?.(rec)}
                disabled={Boolean(blockReason)}
                title={blockReason || 'Approve recommendation'}
                className="btn-primary flex-1 py-2 text-xs sm:flex-none disabled:cursor-not-allowed disabled:opacity-50"
              >
                <CheckCircle2 size={14} /> {blockReason ? 'Approval blocked' : 'Approve'}
              </button>
              <button type="button" onClick={() => onReject?.(rec)} className="btn-secondary flex-1 py-2 text-xs sm:flex-none">
                <XCircle size={14} /> Reject
              </button>
              {rec.status === 'pending' && (
                <button type="button" onClick={() => onReview?.(rec)} className="btn-ghost flex-1 py-2 text-xs sm:flex-none">
                  <Eye size={14} /> Request Review
                </button>
              )}
            </>
          ) : (
            <div className="flex w-full items-center justify-between gap-2">
              <p className="text-[11px] text-slate-500">
                Decision recorded {rec.decidedAt ? new Date(rec.decidedAt).toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : ''}
              </p>
              <button type="button" onClick={() => onInspect?.(rec)} className="btn-secondary py-1.5 text-[11px]">
                View audit
              </button>
            </div>
          )}
        </div>
      </div>
    </article>
  );
}
