import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

export const CHART_COLORS = ['#2563EB', '#0EA5E9', '#F59E0B', '#16A34A', '#8B5CF6', '#64748B'];
const axisStyle = { fontSize: 11, fill: '#94A3B8' };
const tooltipStyle = {
  borderRadius: 10,
  border: '1px solid #E2E8F0',
  boxShadow: '0 8px 24px rgba(20,36,58,.1)',
  fontSize: 12,
  padding: '8px 12px',
};
const legendStyle = { fontSize: 11, paddingTop: 10, color: '#64748B' };

function Axis({ dataKey, ...props }) {
  return <XAxis dataKey={dataKey} tick={axisStyle} axisLine={false} tickLine={false} dy={6} {...props} />;
}

function YAxisDefault(props) {
  return <YAxis tick={axisStyle} axisLine={false} tickLine={false} width={38} {...props} />;
}

function Grid() {
  return <CartesianGrid strokeDasharray="3 3" stroke="#E9EEF5" vertical={false} />;
}

export function ConsumptionChart({ data, height = 250 }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 6, right: 6, left: -10, bottom: 0 }}>
        <defs>
          <linearGradient id="cementFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#2563EB" stopOpacity={0.18} />
            <stop offset="95%" stopColor="#2563EB" stopOpacity={0} />
          </linearGradient>
          <linearGradient id="steelFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#0EA5E9" stopOpacity={0.14} />
            <stop offset="95%" stopColor="#0EA5E9" stopOpacity={0} />
          </linearGradient>
        </defs>
        <Grid />
        <Axis dataKey="month" />
        <YAxisDefault />
        <Tooltip contentStyle={tooltipStyle} formatter={(value, name) => [value, name]} />
        <Legend iconType="circle" iconSize={7} wrapperStyle={legendStyle} />
        <Area type="monotone" dataKey="cement" name="Cement" stroke="#2563EB" strokeWidth={2} fill="url(#cementFill)" />
        <Area type="monotone" dataKey="steel" name="Steel" stroke="#0EA5E9" strokeWidth={2} fill="url(#steelFill)" />
        <Line type="monotone" dataKey="sand" name="Sand" stroke="#F59E0B" strokeWidth={2} dot={false} />
        <Line type="monotone" dataKey="aggregate" name="Aggregate" stroke="#16A34A" strokeWidth={1.8} dot={false} strokeDasharray="4 3" />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function PlannedVsActualChart({ data, height = 250 }) {
  const normalized = data.map((item) => ({
    ...item,
    actualPct: Math.round((item.actual / item.planned) * 100),
  }));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={normalized} layout="vertical" margin={{ top: 4, right: 22, left: 4, bottom: 0 }} barGap={2}>
        <Grid />
        <XAxis type="number" tick={axisStyle} axisLine={false} tickLine={false} domain={[0, 125]} unit="%" />
        <YAxis type="category" dataKey="material" tick={axisStyle} axisLine={false} tickLine={false} width={64} />
        <Tooltip
          contentStyle={tooltipStyle}
          formatter={(value, name, props) => name === 'Actual' ? [`${value}% (${props.payload.actual} ${props.payload.material})`, name] : [`${value}%`, name]}
        />
        <Legend iconType="circle" iconSize={7} wrapperStyle={legendStyle} />
        <ReferenceLine x={100} stroke="#94A3B8" strokeDasharray="3 3" />
        <Bar dataKey={() => 100} name="Planned" fill="#CBD5E1" radius={[0, 4, 4, 0]} barSize={9} />
        <Bar dataKey="actualPct" name="Actual" fill="#2563EB" radius={[0, 4, 4, 0]} barSize={9} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function WasteTrendChart({ data, height = 240, showTarget = false }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <ComposedChart data={data} margin={{ top: 6, right: 8, left: -12, bottom: 0 }}>
        <Grid />
        <Axis dataKey="month" />
        <YAxisDefault unit="%" />
        <Tooltip contentStyle={tooltipStyle} formatter={(value, name) => [`${value}%`, name]} />
        <Legend iconType="circle" iconSize={7} wrapperStyle={legendStyle} />
        <Bar dataKey="waste" name="Waste" fill="#F59E0B" radius={[4, 4, 0, 0]} barSize={20} opacity={0.85} />
        {showTarget && <Line type="monotone" dataKey="target" name="Target" stroke="#16A34A" strokeWidth={2} strokeDasharray="4 3" dot={false} />}
        {!showTarget && <Line type="monotone" dataKey="damaged" name="Damaged" stroke="#DC2626" strokeWidth={2} dot={{ r: 2.5 }} />}
      </ComposedChart>
    </ResponsiveContainer>
  );
}

export function ProjectDistributionChart({ data, height = 240 }) {
  const spend = data.map((item) => ({
    ...item,
    value: Math.round((item.cement * 350 + item.steel * 64 + item.sand * 1500 + item.masonry * 9) / 1000),
  }));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={spend} margin={{ top: 6, right: 8, left: -16, bottom: 0 }}>
        <Grid />
        <Axis dataKey="name" />
        <YAxisDefault unit="K" />
        <Tooltip contentStyle={tooltipStyle} formatter={(value) => [`₹${value}K`, 'Material value']} />
        <Bar dataKey="value" name="Material value" fill="#14243A" radius={[5, 5, 0, 0]} barSize={22}>
          {spend.map((entry, index) => (
            <Cell key={entry.name} fill={index === 1 ? '#2563EB' : '#14243A'} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function ConsumptionRateChart({ data, height = 240 }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 6, right: 8, left: -16, bottom: 0 }}>
        <Grid />
        <Axis dataKey="material" />
        <YAxisDefault />
        <Tooltip contentStyle={tooltipStyle} formatter={(value) => [value, 'Rate']} />
        <Bar dataKey="rate" fill="#2563EB" radius={[5, 5, 0, 0]} barSize={26} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function HistoricalComparisonChart({ data, height = 260 }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 6, right: 8, left: -12, bottom: 0 }}>
        <Grid />
        <Axis dataKey="name" />
        <YAxisDefault />
        <Tooltip contentStyle={tooltipStyle} />
        <Legend iconType="circle" iconSize={7} wrapperStyle={legendStyle} />
        <Bar dataKey="planned" name="Planned" fill="#CBD5E1" radius={[4, 4, 0, 0]} barSize={18} />
        <Bar dataKey="actual" name="Actual" fill="#2563EB" radius={[4, 4, 0, 0]} barSize={18} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function AccuracyChart({ data, height = 230 }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 6, right: 8, left: -20, bottom: 0 }}>
        <Grid />
        <Axis dataKey="name" />
        <YAxisDefault domain={[70, 100]} unit="%" />
        <Tooltip contentStyle={tooltipStyle} formatter={(value) => [`${value}%`, 'Accuracy']} />
        <Bar dataKey="accuracy" fill="#16A34A" radius={[5, 5, 0, 0]} barSize={24} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function LeftoverTrendChart({ data, height = 220 }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 6, right: 8, left: -20, bottom: 0 }}>
        <defs>
          <linearGradient id="leftoverFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#8B5CF6" stopOpacity={0.18} />
            <stop offset="95%" stopColor="#8B5CF6" stopOpacity={0} />
          </linearGradient>
        </defs>
        <Grid />
        <Axis dataKey="month" />
        <YAxisDefault unit="K" />
        <Tooltip contentStyle={tooltipStyle} formatter={(value) => [`₹${value}K`, 'Surplus value']} />
        <Area type="monotone" dataKey="value" stroke="#8B5CF6" strokeWidth={2} fill="url(#leftoverFill)" />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function SupplierScoreChart({ data, height = 230 }) {
  const mapped = data.map((supplier) => ({
    name: supplier.name,
    Score: supplier.weightedScore,
    Reliability: supplier.reliability,
  }));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={mapped} margin={{ top: 6, right: 8, left: -20, bottom: 0 }}>
        <Grid />
        <Axis dataKey="name" />
        <YAxisDefault domain={[0, 100]} />
        <Tooltip contentStyle={tooltipStyle} />
        <Legend iconType="circle" iconSize={7} wrapperStyle={legendStyle} />
        <Bar dataKey="Score" fill="#2563EB" radius={[5, 5, 0, 0]} barSize={20} />
        <Bar dataKey="Reliability" fill="#93C5FD" radius={[5, 5, 0, 0]} barSize={20} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function VarianceChart({ data, height = 240 }) {
  const mapped = data.map((record) => ({
    name: record.material,
    variance: record.variance,
    fill: record.variance > 5 ? '#DC2626' : record.variance > 0 ? '#F59E0B' : '#16A34A',
  }));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={mapped} margin={{ top: 6, right: 8, left: -14, bottom: 0 }}>
        <Grid />
        <Axis dataKey="name" />
        <YAxisDefault unit="%" />
        <Tooltip contentStyle={tooltipStyle} formatter={(value) => [`${value}%`, 'Variance']} />
        <ReferenceLine y={0} stroke="#94A3B8" />
        <Bar dataKey="variance" radius={[4, 4, 0, 0]} barSize={26}>
          {mapped.map((entry) => <Cell key={entry.name} fill={entry.fill} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function SavingsChart({ data, height = 300 }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 6, right: 8, left: -12, bottom: 0 }}>
        <defs>
          <linearGradient id="savingsFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#16A34A" stopOpacity={0.2} />
            <stop offset="95%" stopColor="#16A34A" stopOpacity={0} />
          </linearGradient>
        </defs>
        <Grid />
        <Axis dataKey="month" />
        <YAxisDefault unit="K" />
        <Tooltip contentStyle={tooltipStyle} formatter={(value, name) => [`₹${value}K`, name]} />
        <Legend iconType="circle" iconSize={7} wrapperStyle={legendStyle} />
        <Area type="monotone" dataKey="savings" name="Total savings" stroke="#16A34A" strokeWidth={2} fill="url(#savingsFill)" />
        <Line type="monotone" dataKey="avoided" name="Purchase avoided" stroke="#2563EB" strokeWidth={2} dot={{ r: 2.5 }} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function RecoveryChart({ data, height = 260 }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 6, right: 8, left: -16, bottom: 0 }}>
        <Grid />
        <Axis dataKey="month" />
        <YAxisDefault />
        <Tooltip contentStyle={tooltipStyle} formatter={(value, name) => [name === 'value' ? `₹${value}K` : value, name === 'value' ? 'Value recovered' : name]} />
        <Legend iconType="circle" iconSize={7} wrapperStyle={legendStyle} />
        <Bar dataKey="transfers" name="Transfers" fill="#0EA5E9" radius={[5, 5, 0, 0]} barSize={18} />
        <Line type="monotone" dataKey="value" name="Value recovered (₹K)" stroke="#16A34A" strokeWidth={2} dot={{ r: 2.5 }} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function ProjectPerformanceChart({ data, height = 260 }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 6, right: 8, left: -20, bottom: 0 }}>
        <Grid />
        <Axis dataKey="name" />
        <YAxisDefault domain={[70, 105]} unit="%" />
        <Tooltip contentStyle={tooltipStyle} formatter={(value, name) => [`${value}%`, name]} />
        <Legend iconType="circle" iconSize={7} wrapperStyle={legendStyle} />
        <ReferenceLine y={100} stroke="#94A3B8" strokeDasharray="3 3" />
        <Line type="monotone" dataKey="planned" name="Planned baseline" stroke="#CBD5E1" strokeWidth={2} dot={false} />
        <Line type="monotone" dataKey="actual" name="Actual accuracy" stroke="#2563EB" strokeWidth={2.5} dot={{ r: 3 }} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function DonutChart({ data, height = 230, unit = '', centerLabel, centerValue }) {
  return (
    <div className="relative" style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie data={data} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={58} outerRadius={82} paddingAngle={2} strokeWidth={0}>
            {data.map((entry, index) => (
              <Cell key={entry.name} fill={entry.color || CHART_COLORS[index % CHART_COLORS.length]} />
            ))}
          </Pie>
          <Tooltip contentStyle={tooltipStyle} formatter={(value, name) => [`${value}${unit}`, name]} />
        </PieChart>
      </ResponsiveContainer>
      {(centerLabel || centerValue) && (
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-lg font-extrabold text-navy">{centerValue}</span>
          <span className="text-[10px] font-medium uppercase tracking-wide text-slate-400">{centerLabel}</span>
        </div>
      )}
    </div>
  );
}

export function DonutLegend({ data, unit = '' }) {
  return (
    <div className="mt-2 space-y-2">
      {data.map((entry, index) => (
        <div key={entry.name} className="flex items-center justify-between gap-3 text-xs">
          <span className="flex items-center gap-2 text-slate-600">
            <span className="h-2 w-2 rounded-sm" style={{ background: entry.color || CHART_COLORS[index % CHART_COLORS.length] }} />
            {entry.name}
          </span>
          <span className="font-semibold text-slate-700">{entry.value}{unit}</span>
        </div>
      ))}
    </div>
  );
}

export function MiniSparkline({ data, dataKey = 'value', color = '#2563EB', height = 40 }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data}>
        <Line type="monotone" dataKey={dataKey} stroke={color} strokeWidth={1.8} dot={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}
