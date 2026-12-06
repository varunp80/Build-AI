const tones = {
  success: 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-100',
  warning: 'bg-amber-50 text-amber-700 ring-1 ring-amber-100',
  danger: 'bg-red-50 text-red-700 ring-1 ring-red-100',
  info: 'bg-blue-50 text-blue-700 ring-1 ring-blue-100',
  neutral: 'bg-slate-100 text-slate-600 ring-1 ring-slate-200',
  violet: 'bg-violet-50 text-violet-700 ring-1 ring-violet-100',
  teal: 'bg-teal-50 text-teal-700 ring-1 ring-teal-100',
};

export default function Badge({ children, tone = 'neutral', dot = false, className = '' }) {
  return (
    <span className={`chip ${tones[tone] || tones.neutral} ${className}`}>
      {dot && <span className="h-1.5 w-1.5 rounded-full bg-current opacity-80" />}
      {children}
    </span>
  );
}

export function statusTone(status = '') {
  const key = String(status).toLowerCase();
  if (['active', 'approved', 'completed', 'delivered', 'excellent', 'done', 'verified'].includes(key)) return 'success';
  if (['pending', 'partial', 'medium', 'review', 'monitoring', 'in transit'].includes(key)) return 'warning';
  if (['rejected', 'critical', 'high', 'failed'].includes(key)) return 'danger';
  if (['in progress', 'recommended', 'draft', 'low'].includes(key)) return 'info';
  return 'neutral';
}

export function riskTone(risk = '') {
  const key = String(risk).toLowerCase();
  if (key === 'high') return 'danger';
  if (key === 'medium') return 'warning';
  if (key === 'low') return 'success';
  return 'neutral';
}
