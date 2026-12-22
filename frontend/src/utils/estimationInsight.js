/**
 * Pure helper for ProjectDetails AI Estimation Insight.
 * Never invents fallback quantities (0 bags) or fallback rates (0.24).
 */
export function getCementEstimationState({ historical = null, loading = false, error = '' } = {}) {
  if (loading) {
    return {
      status: 'loading',
      baseline: null,
      rate: null,
      reason: 'Calculating historical cement baseline from completed projects…',
    };
  }

  if (error || !historical || !Array.isArray(historical.materials)) {
    return {
      status: 'unavailable',
      baseline: null,
      rate: null,
      reason: error || 'Historical cement baseline is currently unavailable.',
    };
  }

  const cementHist = historical.materials.find((m) => m?.name === 'Cement');
  const baseline = Number(cementHist?.baseline);
  const rate = Number(cementHist?.rate);

  if (
    !cementHist ||
    !Number.isFinite(baseline) ||
    baseline <= 0 ||
    !Number.isFinite(rate) ||
    rate <= 0
  ) {
    return {
      status: 'unavailable',
      baseline: null,
      rate: null,
      reason: 'No completed-project cement consumption baseline is available for this project.',
    };
  }

  return {
    status: 'ready',
    baseline,
    rate,
    reason: '',
  };
}
