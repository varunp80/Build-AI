import { AlertCircle, Info, Loader2 } from 'lucide-react';

export function SectionCard({ id, title, subtitle, action, children, className = '', bodyClassName = '' }) {
  return (
    <section id={id} className={`card ${className}`}>
      {(title || action) && (
        <div className="flex flex-wrap items-start justify-between gap-3 px-5 sm:px-6 pt-5 pb-1">
          <div>
            {title && <h2 className="text-sm font-bold text-navy">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>}
          </div>
          {action}
        </div>
      )}
      <div className={`p-5 sm:p-6 ${bodyClassName}`}>{children}</div>
    </section>
  );
}

export function ProgressBar({ value, tone = 'blue', label, right }) {
  const colors = { blue: '#2563EB', green: '#16A34A', amber: '#F59E0B', red: '#DC2626', navy: '#14243A', violet: '#8B5CF6' };
  return (
    <div>
      {(label || right) && (
        <div className="mb-1.5 flex items-center justify-between gap-2 text-[11px]">
          <span className="font-medium text-slate-500">{label}</span>
          <span className="font-bold text-slate-600">{right}</span>
        </div>
      )}
      <div className="progress-track">
        <div className="progress-fill" style={{ width: `${Math.min(100, Math.max(0, value))}%`, background: colors[tone] || colors.blue }} />
      </div>
    </div>
  );
}

export function InfoBanner({ children, tone = 'info', title, icon: Icon }) {
  const styles = {
    info: 'bg-blue-50/70 border-blue-100 text-blue-800',
    warning: 'bg-amber-50/70 border-amber-100 text-amber-800',
    success: 'bg-emerald-50/70 border-emerald-100 text-emerald-800',
    danger: 'bg-red-50/70 border-red-100 text-red-800',
    neutral: 'bg-slate-50 border-slate-200 text-slate-600',
  };
  const DefaultIcon = tone === 'warning' ? AlertCircle : Info;
  const Component = Icon || DefaultIcon;
  return (
    <div className={`flex gap-2.5 rounded-xl border p-3.5 text-xs leading-relaxed ${styles[tone] || styles.info}`}>
      <Component size={15} className="mt-0.5 shrink-0" />
      <div>
        {title && <p className="font-bold">{title}</p>}
        <div className={title ? 'mt-0.5 opacity-90' : ''}>{children}</div>
      </div>
    </div>
  );
}

export function EmptyState({ title, description, action, icon: Icon }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-14 text-center">
      {Icon && <Icon size={30} className="text-slate-300" strokeWidth={1.5} />}
      <p className="text-sm font-bold text-slate-600">{title}</p>
      {description && <p className="max-w-sm text-xs text-slate-400">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function LoadingState({ label = 'Analysing…', description }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 py-12 text-center">
      <span className="grid h-11 w-11 place-items-center rounded-full bg-blue-50 text-primary">
        <Loader2 size={22} className="animate-spin" />
      </span>
      <div>
        <p className="text-sm font-bold text-navy">{label}</p>
        {description && <p className="mt-1 text-xs text-slate-500">{description}</p>}
      </div>
      <div className="flex gap-1">
        {[0, 1, 2].map((i) => (
          <span key={i} className="h-1.5 w-1.5 animate-pulse rounded-full bg-primary" style={{ animationDelay: `${i * 150}ms` }} />
        ))}
      </div>
    </div>
  );
}

export function SkeletonLine({ className = '' }) {
  return <div className={`h-3 rounded bg-slate-100 ${className}`} />;
}

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="flex flex-wrap gap-1 rounded-xl border border-slate-200 bg-white p-1">
      {tabs.map((tab) => (
        <button
          key={tab.value}
          type="button"
          onClick={() => onChange(tab.value)}
          className={`rounded-lg px-3 py-1.5 text-[11px] font-semibold transition-colors ${value === tab.value ? 'bg-navy text-white' : 'text-slate-500 hover:bg-slate-100'}`}
        >
          {tab.label}
          {tab.count !== undefined && (
            <span className={`ml-1.5 rounded-full px-1.5 text-[10px] ${value === tab.value ? 'bg-white/20' : 'bg-slate-100'}`}>
              {tab.count}
            </span>
          )}
        </button>
      ))}
    </div>
  );
}

export function DemoTag({ children = 'FastAPI · SQLite Live', tone = 'emerald' }) {
  const styles =
    tone === 'warning' || tone === 'danger'
      ? 'bg-red-50 text-danger ring-1 ring-red-200'
      : tone === 'violet'
      ? 'bg-violet-50 text-violet-700 ring-1 ring-violet-100'
      : 'bg-emerald-50 text-success ring-1 ring-emerald-200';
  const dot =
    tone === 'warning' || tone === 'danger'
      ? 'bg-danger'
      : tone === 'violet'
      ? 'bg-violet-500'
      : 'bg-success';
  return (
    <span className={`chip ${styles}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
      {children}
    </span>
  );
}
