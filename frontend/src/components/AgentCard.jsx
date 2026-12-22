import {
  Activity,
  Calculator,
  Clock,
  History,
  Recycle,
  ScanLine,
  ShieldAlert,
  Truck,
} from 'lucide-react';
import Badge from './Badge';

const icons = {
  history: History,
  calculator: Calculator,
  truck: Truck,
  recycle: Recycle,
  scan: ScanLine,
  shield: ShieldAlert,
};

const tones = {
  blue: 'bg-blue-50 text-primary ring-blue-100',
  indigo: 'bg-indigo-50 text-indigo-600 ring-indigo-100',
  amber: 'bg-amber-50 text-warning ring-amber-100',
  green: 'bg-emerald-50 text-success ring-emerald-100',
  red: 'bg-red-50 text-danger ring-red-100',
};

export default function AgentCard({ agent, onView, selected = false }) {
  const Icon = icons[agent.icon] || Activity;
  const tone = tones[agent.tone] || tones.blue;
  const registered = agent.status === 'Active' || agent.status === 'Registered';
  const hasRuns = Number(agent.runs) > 0;
  return (
    <article
      className={`card relative overflow-hidden p-5 transition-all duration-200 hover:-translate-y-0.5 hover:shadow-lift ${selected ? 'ring-2 ring-primary/30 border-primary/30' : ''}`}
    >
      <span className={`absolute inset-x-0 top-0 h-0.5 ${registered ? 'bg-primary' : 'bg-warning'}`} />
      <div className="flex items-start justify-between gap-3">
        <span className={`grid h-11 w-11 place-items-center rounded-xl ring-1 ${tone}`}>
          <Icon size={20} strokeWidth={2} />
        </span>
        <Badge tone={registered ? 'success' : 'warning'} dot>
          {agent.status}
        </Badge>
      </div>
      <h3 className="mt-4 text-sm font-bold leading-snug text-navy">{agent.name}</h3>
      <p className="mt-1.5 min-h-[52px] text-xs leading-relaxed text-slate-500">{agent.description}</p>

      <div className="mt-4 grid grid-cols-2 gap-2 rounded-lg bg-slate-50 p-3">
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Success rate</p>
          <p className="mt-0.5 text-sm font-bold text-navy">{hasRuns && agent.successRate !== null && agent.successRate !== undefined ? `${agent.successRate}%` : '—'}</p>
        </div>
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Executions</p>
          <p className="mt-0.5 text-sm font-bold text-navy">{agent.runs}</p>
        </div>
      </div>

      <div className="mt-3 flex items-center gap-1.5 text-[10px] text-slate-400">
        <Clock size={11} />
        Last execution: <span className="font-medium text-slate-500">{agent.lastExecution || 'No runs recorded'}</span>
      </div>

      <button type="button" onClick={() => onView?.(agent)} className="btn-secondary mt-4 w-full py-2 text-xs">
        View Details
      </button>
    </article>
  );
}
