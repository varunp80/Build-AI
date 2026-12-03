export const formatCurrency = (value, compact = false) => {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
  if (compact) {
    if (Math.abs(value) >= 10000000) return `₹${(value / 10000000).toFixed(2)} Cr`;
    if (Math.abs(value) >= 100000) return `₹${(value / 100000).toFixed(2)} L`;
    if (Math.abs(value) >= 1000) return `₹${(value / 1000).toFixed(1)}K`;
  }
  return `₹${Number(value).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;
};

export const formatNumber = (value, maximumFractionDigits = 0) => {
  if (value === null || value === undefined || value === '') return '—';
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return '—';
  return numeric.toLocaleString('en-IN', { maximumFractionDigits });
};

export const formatDate = (value, options = { day: '2-digit', month: 'short', year: 'numeric' }) => {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString('en-IN', options);
};

export const formatShortDate = (value) => formatDate(value, { day: '2-digit', month: 'short' });

export const titleCase = (value = '') =>
  value.replace(/-/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());

export const initials = (name = '') =>
  name.split(' ').filter(Boolean).slice(0, 2).map((part) => part[0]).join('').toUpperCase();

export const progressPercent = (part, total) => {
  if (!total) return 0;
  return Math.min(100, Math.round((part / total) * 100));
};
