// ---------------------------------------------------------------------------
// Deterministic front-end calculation layer.
// In production these functions are replaced by calls to the FastAPI service.
// No network request is made here; every result is simulated for the demo.
// ---------------------------------------------------------------------------

import { formatNumber } from '../utils/format';

export const delay = (ms = 900) => new Promise((resolve) => setTimeout(resolve, ms));

const subtract = (a, b) => Math.max(0, Math.round((a - b) * 100) / 100);

/**
 * Historical analysis based on completed projects.
 * Preliminary area-based baseline — must be validated against BOQ/specs.
 */
export function analyseHistorical(area = 2500, options = {}) {
  const { constructionType = 'Residential', sample = 'residential' } = options;

  const sourceProjects = [
    { name: 'Project Alpha', area: 2000, type: 'Residential', weight: 0.45, rates: { Cement: 0.24, Steel: 0.9, Sand: 0.045, Aggregate: 0.077, Bricks: 8.6 }, accuracy: 96 },
    { name: 'Project Zeta', area: 2200, type: 'Commercial', weight: 0.3, rates: { Cement: 0.239, Steel: 0.868, Sand: 0.042, Aggregate: 0.062, Bricks: 7.2 }, accuracy: 89 },
    { name: 'Project Beta', area: 2500, type: 'Residential', weight: 0.25, rates: { Cement: 0.24, Steel: 0.84, Sand: 0.0416, Aggregate: 0.0684, Bricks: 7.52 }, accuracy: 92 },
  ];

  const filtered = sample === 'all'
    ? sourceProjects
    : sourceProjects.filter((p) => p.type === constructionType || constructionType === 'Mixed-use');

  // Institutional/Industrial have no completed comparables in the demo dataset.
  // Fall back to residential projects explicitly instead of silently mixing every type.
  const sampleFallback = filtered.length === 0;
  const projects = sampleFallback ? sourceProjects.filter((p) => p.type === 'Residential') : filtered;
  const totalWeight = projects.reduce((sum, p) => sum + p.weight, 0);

  const materials = [
    { name: 'Cement', unit: 'bags', marketRate: 350, historical: 0.24 },
    { name: 'Steel', unit: 'kg', marketRate: 64, historical: 0.9 },
    { name: 'Sand', unit: 'tons', marketRate: 1500, historical: 0.045 },
    { name: 'Aggregate', unit: 'tons', marketRate: 1100, historical: 0.077 },
    { name: 'Bricks', unit: 'nos', marketRate: 9, historical: 8.6 },
  ].map((material) => {
    const weightedRate = projects.reduce((sum, p) => sum + p.rates[material.name] * p.weight, 0) / totalWeight;
    const historicalBaseline = Math.round(material.historical * 2000);
    const estimate = Math.round(weightedRate * area * 10) / 10;
    return {
      ...material,
      rate: Math.round(weightedRate * 1000) / 1000,
      baseline: Math.round(estimate),
      adjusted: Math.round(estimate * 1.03), // 3% site & handling allowance
      historicalBaseline,
      rangeLow: Math.round(estimate * 0.94),
      rangeHigh: Math.round(estimate * 1.08),
      cost: Math.round(estimate * material.marketRate),
      example: `${formatNumber(historicalBaseline)} ${material.unit} / 2,000 sq. ft.`,
    };
  });

  const weightedAccuracy = projects.reduce((sum, p) => sum + p.accuracy * p.weight, 0) / totalWeight;
  const confidence = Math.min(96, Math.round(weightedAccuracy - (sample === 'all' ? 1 : sampleFallback ? 8 : 3)));

  const assumptions = [
    'Area-based rates are preliminary and must be checked against the approved BOQ.',
    'Consumption assumes a similar structural system and specification.',
    'A 3% handling and site allowance is applied to the base historical rate.',
    'Rates do not account for design changes, soil conditions or premium finishes.',
  ];
  if (sampleFallback) {
    assumptions.push(`No completed ${constructionType.toLowerCase()} comparables exist in this demo dataset; residential projects were used instead.`);
  }

  return {
    generatedAt: new Date().toISOString(),
    demoMode: true,
    area,
    constructionType,
    comparableProjects: projects.map((p) => ({
      name: p.name,
      area: p.area,
      type: p.type,
      accuracy: p.accuracy,
      weight: Math.round((p.weight / totalWeight) * 100),
    })),
    materials,
    confidence,
    sampleFallback,
    assumptions,
    recommendations: [
      'Validate the cement baseline against the structural drawings before placing an order.',
      'Reserve 10% of the steel requirement for cut-and-bend wastage until the bar-bending schedule is final.',
      'Check Site Alpha surplus cement (100 bags) before raising a fresh purchase request.',
      'Re-run this analysis after the BOQ is frozen for a tighter confidence band.',
    ],
    summary: {
      cementRate: materials[0].rate,
      cementBaseline: materials[0].baseline,
      steelRate: materials[1].rate,
      steelBaseline: materials[1].baseline,
      sandRate: materials[2].rate,
      sandBaseline: materials[2].baseline,
      confidence,
      comparableCount: projects.length,
    },
  };
}

export function calculateRequirements(materials, area = 2500, recommendations = []) {
  return materials.map((material) => {
    const hasEnteredRequirement = material.required !== null && material.required !== undefined && material.required !== '';
    const historical = material.historicalRate ? Math.round(material.historicalRate * area * 10) / 10 : 0;
    const estimate = hasEnteredRequirement ? Number(material.required) : historical;
    const shortage = Math.max(0, Math.round((estimate - material.available) * 10) / 10);
    const coveredByRecovery = recommendations
      .filter((r) => r.type === 'Recovery' && r.status !== 'rejected' && r.title.toLowerCase().includes(material.name.toLowerCase()))
      .reduce((sum, r) => {
        const match = r.title.match(/(\d+)\s*(bags|kg|tons)/i);
        return sum + (match ? Number(match[1]) : 0);
      }, 0);
    const netPurchase = Math.max(0, Math.round((shortage - coveredByRecovery) * 10) / 10);
    return {
      ...material,
      historicalEstimate: historical,
      estimate,
      shortage,
      coveredByRecovery,
      netPurchase,
      coverage: estimate > 0 ? Math.min(100, Math.round((material.available / estimate) * 100)) : 0,
      purchaseValue: Math.round(netPurchase * material.rate),
      confidence: material.name === 'Cement' ? 94 : material.name === 'Steel' ? 91 : 87,
    };
  });
}

export function buildEstimationAnalysis(material, area, historical) {
  const hasEnteredRequirement = material.required !== null && material.required !== undefined && material.required !== '';
  const baseQuantity = Math.round(material.historicalRate * area * 10) / 10;
  const estimate = hasEnteredRequirement
    ? Math.round(Number(material.required))
    : Math.round(baseQuantity * 1.03);
  const available = material.available;
  const additional = Math.max(0, estimate - available);
  const rate = material.historicalRate;
  const usedProjects = historical.comparableProjects.slice(0, 3);
  return {
    demoMode: true,
    material: material.name,
    unit: material.unit,
    area,
    estimate,
    available,
    additional,
    confidence: historical.confidence,
    historicalUsed: usedProjects,
    breakdown: [
      { label: 'Historical rate', value: `${rate} ${material.rateUnit}` },
      { label: 'Project area', value: `${formatNumber(area)} sq. ft.` },
      { label: 'Base quantity', value: `${formatNumber(baseQuantity)} ${material.unit}` },
      hasEnteredRequirement
        ? { label: 'Entered requirement', value: `${formatNumber(estimate)} ${material.unit}` }
        : { label: 'Site & handling allowance', value: '+3%' },
      { label: 'Estimated requirement', value: `${formatNumber(estimate)} ${material.unit}` },
      { label: 'Available inventory', value: `${formatNumber(available)} ${material.unit}` },
      { label: 'Additional purchase', value: `${formatNumber(additional)} ${material.unit}` },
    ],
    assumptions: [
      'Consumption rate is derived from completed projects of similar construction type.',
      'Current structural drawings and BOQ are assumed unchanged.',
      hasEnteredRequirement
        ? 'The entered requirement is treated as the final planned quantity; no extra handling allowance is added.'
        : 'A 3% site and handling allowance is included in the estimated requirement.',
      'Available inventory is assumed quality-approved and usable.',
    ],
    costImpact: Math.round(additional * material.rate),
  };
}

export function compareSuppliers(quotes, quantity, materialRateUnit = 'bags') {
  if (!quotes.length) return { ranked: [], recommended: null, cheapest: null, fastest: null, quantity: 0, unit: materialRateUnit, demoMode: true };
  const safeQuantity = Math.max(1, Number(quantity) || 1);

  const priced = quotes.map((quote) => {
    const goods = Math.round(quote.price * safeQuantity);
    const total = goods + quote.transportation;
    return { ...quote, quantity: safeQuantity, goodsCost: goods, totalCost: total, costPerUnit: Math.round(total / safeQuantity) };
  });

  const prices = priced.map((q) => q.price);
  const deliveries = priced.map((q) => q.deliveryDays);
  const minPrice = Math.min(...prices);
  const maxPrice = Math.max(...prices);
  const minDelivery = Math.min(...deliveries);
  const maxDelivery = Math.max(...deliveries);

  const ranked = priced
    .map((quote) => {
      const priceScore = maxPrice === minPrice ? 100 : ((maxPrice - quote.price) / (maxPrice - minPrice)) * 100;
      const deliveryScore = maxDelivery === minDelivery ? 100 : ((maxDelivery - quote.deliveryDays) / (maxDelivery - minDelivery)) * 100;
      const reliabilityScore = quote.reliability;
      const weighted = Math.round(priceScore * 0.45 + deliveryScore * 0.25 + reliabilityScore * 0.3);
      return {
        ...quote,
        priceScore: Math.round(priceScore),
        deliveryScore: Math.round(deliveryScore),
        weightedScore: weighted,
        recommended: false,
      };
    })
    .sort((a, b) => b.weightedScore - a.weightedScore)
    .map((quote, index) => ({ ...quote, recommended: index === 0 }));

  return {
    ranked,
    recommended: ranked[0],
    cheapest: priced.reduce((a, b) => (a.totalCost <= b.totalCost ? a : b)),
    fastest: priced.reduce((a, b) => (a.deliveryDays <= b.deliveryDays ? a : b)),
    quantity: safeQuantity,
    unit: materialRateUnit,
    demoMode: true,
  };
}

export function generatePurchaseOrder(result, material = 'Cement', supplier = result.recommended) {
  const stamp = Date.now().toString().slice(-6);
  return {
    poNumber: `PO-${stamp}`,
    date: new Date().toISOString(),
    supplier,
    material,
    quantity: result.quantity,
    status: 'Draft — awaiting approval',
    demoMode: true,
  };
}

const gradeFamily = (grade = '') => grade.toLowerCase().split(',')[0].replace(/\s+/g, ' ').trim();
const reuseRates = { Cement: 350, Steel: 64, Sand: 1500, Aggregate: 1100, Bricks: 9 };

export function findMaterialMatches(available, required) {
  const matches = [];
  const sourceRemaining = new Map(available.map((source) => [source.id, Math.max(0, Number(source.quantity) || 0)]));
  const needRemaining = new Map(required.map((need) => [need.id, Math.max(0, Number(need.quantity) || 0)]));
  available.forEach((source) => {
    if (sourceRemaining.get(source.id) <= 0) return;
    required.forEach((need) => {
      if (needRemaining.get(need.id) <= 0) return;
      if (source.material !== need.material) return;
      const sourceLeft = sourceRemaining.get(source.id);
      const needLeft = needRemaining.get(need.id);
      const gradeMatch = gradeFamily(source.grade) === gradeFamily(need.grade);
      const quantity = Math.round(Math.min(sourceLeft, needLeft) * 100) / 100;
      const coverage = need.quantity > 0 ? Math.min(100, Math.round((quantity / need.quantity) * 100)) : 0;
      let confidence = 62;
      if (gradeMatch) confidence += 16;
      if (source.condition.toLowerCase().includes('sealed') || source.condition.toLowerCase().includes('unused')) confidence += 8;
      if (source.distanceKm <= 50) confidence += 7;
      if (source.verified) confidence += 4;
      if (source.ageDays <= 30) confidence += 2;
      confidence = Math.min(98, confidence);
      const transportCost = source.quantity > 0
        ? Math.round(source.transportCost * (quantity / source.quantity))
        : 0;
      const unitPrice = reuseRates[source.material] || 0;
      const savings = Math.max(0, Math.round(quantity * unitPrice - transportCost));
      const suitability = confidence >= 90 ? 'Excellent' : confidence >= 80 ? 'Good' : 'Review required';
      const risks = [];
      if (!gradeMatch) risks.push('Grade/specification differs — verify before transfer');
      if (source.ageDays > 30) risks.push('Material has been in storage for over 30 days');
      if (source.distanceKm > 60) risks.push('Longer transport distance increases delivery variability');
      // Consume working quantities so the same stock cannot be promised twice.
      sourceRemaining.set(source.id, Math.round((sourceLeft - quantity) * 100) / 100);
      needRemaining.set(need.id, Math.round((needLeft - quantity) * 100) / 100);
      matches.push({
        id: `${source.id}-${need.id}`,
        source,
        destination: need,
        material: source.material,
        unit: source.unit,
        available: source.quantity,
        required: need.quantity,
        quantity,
        coverage,
        confidence,
        suitability,
        gradeMatch,
        transportCost,
        savings,
        risks: risks.length ? risks : ['No critical risks identified — standard quality check applies'],
        recommendation: `Transfer ${formatNumber(quantity)} ${source.unit} from ${source.site} to ${need.site} after quality verification.`,
        demoMode: true,
      });
    });
  });
  return matches.sort((a, b) => b.confidence - a.confidence);
}

export function analyseWaste(records) {
  const enriched = records.map((record) => {
    const difference = record.actual - record.planned;
    const variance = record.planned ? Math.round((difference / record.planned) * 1000) / 10 : 0;
    return {
      ...record,
      difference,
      variance,
      unexplainedValue: Math.round(record.unexplained * (record.costImpact / Math.max(1, record.unexplained + record.damaged))),
      severity: Math.abs(variance) >= 10 ? 'High' : Math.abs(variance) >= 5 ? 'Medium' : 'Low',
    };
  });
  const totalPlanned = enriched.reduce((sum, r) => sum + r.planned, 0);
  const totalActual = enriched.reduce((sum, r) => sum + r.actual, 0);
  const totalCost = enriched.reduce((sum, r) => sum + r.costImpact, 0);
  const totalUnexplained = enriched.reduce((sum, r) => sum + r.unexplained, 0);
  return {
    records: enriched,
    totalPlanned,
    totalActual,
    totalCost,
    totalUnexplained,
    overallVariance: totalPlanned > 0
      ? Math.round(((totalActual - totalPlanned) / totalPlanned) * 1000) / 10
      : 0,
    averageConfidence: 86,
    demoMode: true,
  };
}

export function buildRequirementFromBOQ(rows) {
  return rows.map((row, index) => ({
    id: `boq-${index + 1}`,
    name: row.name,
    unit: row.unit,
    quantity: Math.round(Number(row.quantity) * (1 + (row.wastage || 3) / 100)),
    source: 'BOQ upload',
    confidence: Math.max(0, 88 - index),
    status: 'Draft',
  }));
}

export const estimateCost = (quantity, rate) => Math.round(Number(quantity || 0) * Number(rate || 0));

export { subtract };
