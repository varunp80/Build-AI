export default function PageHeader({ title, subtitle, actions, badge }) {
  return (
    <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between mb-6">
      <div className="min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <h1 className="text-2xl sm:text-[28px] font-extrabold tracking-tight text-navy leading-tight">{title}</h1>
          {badge}
        </div>
        {subtitle && <p className="mt-1.5 text-sm text-slate-500 max-w-2xl leading-relaxed">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>}
    </div>
  );
}
