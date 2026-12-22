// Shapes backend /api/v1/waste/analyse records for WasteTrendChart.
// WasteTrendChart reads `month`, `waste` (%), and optional `damaged` (%).

export function toWasteTrendData(wasteRecords = []) {
  return (wasteRecords || []).slice(0, 12).map((record) => {
    const planned = Number(record?.planned);
    const hasDamaged =
      record?.damaged !== undefined &&
      record?.damaged !== null &&
      Number.isFinite(Number(record.damaged)) &&
      Number.isFinite(planned) &&
      planned > 0;
    const rawVariance = Number(record?.variance);

    return {
      month: record?.material || 'Material',
      waste: Number.isFinite(rawVariance) ? Math.round(rawVariance * 10) / 10 : 0,
      damaged: hasDamaged ? Math.round((Number(record.damaged) / planned) * 1000) / 10 : null,
    };
  });
}
