const tones = {
  blue: { bg: 'bg-blue-50', text: 'text-primary', ring: 'ring-blue-100' },
  green: { bg: 'bg-emerald-50', text: 'text-success', ring: 'ring-emerald-100' },
  amber: { bg: 'bg-amber-50', text: 'text-warning', ring: 'ring-amber-100' },
  red: { bg: 'bg-red-50', text: 'text-danger', ring: 'ring-red-100' },
  violet: { bg: 'bg-violet-50', text: 'text-violet-600', ring: 'ring-violet-100' },
  slate: { bg: 'bg-slate-100', text: 'text-slate-600', ring: 'ring-slate-200' },
};

export default function StatCard({ icon: Icon, label, value, sub, trend, trendLabel, tone = 'blue', onClick }) {
  const style = tones[tone] || tones.blue;
  const Wrapper = onClick ? 'button' : 'div';
  return (
    <Wrapper
      onClick={onClick}
      className={`card p-5 text-left w-full transition-all duration-200 ${onClick ? 'hover:-translate-y-0.5 hover:shadow-lift' : ''}`}
    >
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
          <p className="mt-2 text-2xl font-extrabold tracking-tight text-navy">{value}</p>
          {sub && <p className="mt-1.5 text-xs text-slate-500 leading-relaxed">{sub}</p>}
        </div>
        {Icon && (
          <span className={`h-10 w-10 shrink-0 rounded-xl grid place-items-center ring-1 ${style.bg} ${style.ring}`}>
            <Icon size={19} className={style.text} strokeWidth={2} />
          </span>
        )}
      </div>
      {(trend !== undefined || trendLabel) && (
        <div className="mt-4 flex items-center gap-2 text-xs">
          {trend !== undefined && (
            <span className={`font-bold ${trend >= 0 ? 'text-success' : 'text-danger'}`}>
              {trend >= 0 ? '▲' : '▼'} {Math.abs(trend)}%
            </span>
          )}
          {trendLabel && <span className="text-slate-500">{trendLabel}</span>}
        </div>
      )}
    </Wrapper>
  );
}
