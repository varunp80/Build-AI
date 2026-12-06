import { ArrowDown, Check, ShieldCheck, Sparkles } from 'lucide-react';

export default function WorkflowDiagram({ steps, activeStep = 0, onSelect, compact = false }) {
  return (
    <div className={compact ? 'grid gap-2 sm:grid-cols-2 xl:grid-cols-4' : 'space-y-0'}>
      {steps.map((step, index) => {
        const isLast = index === steps.length - 1;
        const isDone = index < activeStep;
        const isActive = index === activeStep;
        const isHuman = isLast;
        return (
          <div key={step.id} className={compact ? 'relative' : 'relative flex gap-3 pb-5 last:pb-0'}>
            {!compact && !isLast && (
              <span className={`absolute left-[17px] top-9 h-[calc(100%-2.25rem)] w-px ${isDone ? 'bg-primary/40' : 'bg-slate-200'}`} />
            )}
            <button
              type="button"
              onClick={() => onSelect?.(index)}
              className={`group flex w-full items-start gap-3 rounded-xl border p-3 text-left transition-all duration-200
                ${isActive ? 'border-primary/30 bg-blue-50/60 shadow-sm' : 'border-slate-200 bg-white hover:border-slate-300'}
                ${compact ? 'h-full' : ''}`}
            >
              <span
                className={`grid h-8 w-8 shrink-0 place-items-center rounded-lg text-[11px] font-bold transition-colors
                  ${isHuman ? 'bg-navy text-white' : isDone ? 'bg-emerald-50 text-success ring-1 ring-emerald-100' : isActive ? 'bg-primary text-white' : 'bg-slate-100 text-slate-500'}`}
              >
                {isHuman ? <ShieldCheck size={15} /> : isDone ? <Check size={15} /> : isActive ? <Sparkles size={14} /> : step.id}
              </span>
              <span className="min-w-0 flex-1">
                <span className={`block text-xs font-bold ${isActive ? 'text-primary' : 'text-navy'}`}>{step.name}</span>
                {!compact && <span className="mt-0.5 block text-[11px] leading-relaxed text-slate-500">{step.description}</span>}
                {compact && <span className="mt-0.5 block text-[10px] text-slate-400">Step {step.id} of {steps.length}</span>}
              </span>
              {isActive && !compact && (
                <span className="mt-1 rounded-full bg-white px-2 py-0.5 text-[9px] font-bold uppercase tracking-wide text-primary ring-1 ring-primary/15">
                  Current
                </span>
              )}
            </button>
            {compact && index < steps.length - 1 && (
              <span className="absolute -right-1.5 top-1/2 z-10 hidden h-3 w-3 -translate-y-1/2 rotate-45 border-r border-t border-slate-300 bg-white xl:block" />
            )}
            {!compact && !isLast && (
              <ArrowDown size={12} className="absolute left-[11px] top-[34px] text-slate-300" />
            )}
          </div>
        );
      })}
    </div>
  );
}
