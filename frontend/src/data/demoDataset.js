// ---------------------------------------------------------------------------
// Nexus Cycle AI — self-contained Demo Mode dataset and state machine.
// Every record produced here is explicitly synthetic and never sent to, or
// mixed with, the live PostgreSQL backend. Demo mode runs entirely offline.
// ---------------------------------------------------------------------------
import {
  activityFeed,
  availableRecoveryMaterials,
  defaultSettings,
  demoUser,
  historicalProjects,
  inventory as baseInventory,
  notifications as baseNotifications,
  projects as baseProjects,
  reportData,
  requiredRecoveryMaterials,
  suppliers as baseSuppliers,
  wasteRecords as baseWasteRecords,
  decisionRecommendations,
} from './mockData.js';

export const DEMO_DATA_ORIGIN = 'SYNTHETIC_DEMO_DATASET';
export const DEMO_EVIDENCE_PREFIX = 'DEMO-EV-';

export const CANONICAL_AGENTS = [
  { id: 'discover_assets', name: 'Discover Assets', short: 'Discover Assets', description: 'Identifies reusable equipment and material candidates from records.', icon: 'recycle', tone: 'green' },
  { id: 'assess_interoperability', name: 'Assess Interoperability', short: 'Interoperability', description: 'Compares mandatory technical specifications against T1/T2 evidence.', icon: 'scan', tone: 'blue' },
  { id: 'assess_condition', name: 'Assess Condition', short: 'Condition', description: 'Classifies physical readiness and inspection requirements.', icon: 'shield', tone: 'indigo' },
  { id: 'assess_transfer_authorization', name: 'Assess Transfer Authorization', short: 'Authorization', description: 'Checks ownership, contract conditions and approvals.', icon: 'check', tone: 'amber' },
  { id: 'analyse_procurement', name: 'Analyse Procurement', short: 'Procurement', description: 'Evaluates supplier quotations, cost and lead time.', icon: 'truck', tone: 'amber' },
  { id: 'waste_intelligence', name: 'Waste Intelligence', short: 'Waste Intelligence', description: 'Detects consumption variance and evidence-linked root causes.', icon: 'scan', tone: 'red' },
  { id: 'project_risk', name: 'Project Risk', short: 'Project Risk', description: 'Builds a risk register and mitigation handoffs.', icon: 'alert', tone: 'red' },
  { id: 'construction_memory', name: 'Construction Memory', short: 'Construction Memory', description: 'Surfaces verified surplus for cross-site reuse.', icon: 'history', tone: 'blue' },
];

const clone = (value) => JSON.parse(JSON.stringify(value));
const nowLabel = () => new Date().toISOString().slice(0, 16).replace('T', ' ');

function demoRecommendations() {
  return decisionRecommendations.map((rec) => ({
    ...clone(rec),
    simulated: true,
    dataOrigin: DEMO_DATA_ORIGIN,
    optionTier: rec.type === 'Recovery' ? 'CLEARED' : 'UNVERIFIED',
    decisionCode: 'DEMO_SIMULATED',
    rawRecommendationJson: null,
    evidenceIds: rec.type === 'Recovery' ? [`${DEMO_EVIDENCE_PREFIX}RECOVERY-${rec.id}`] : [],
    gates: rec.type === 'Recovery'
      ? {
          G1_AVAILABILITY: { status: 'PASS', evidence_ids: [`${DEMO_EVIDENCE_PREFIX}RECOVERY-${rec.id}`] },
          G2_TECHNICAL: { status: 'PASS', evidence_ids: [`${DEMO_EVIDENCE_PREFIX}RECOVERY-${rec.id}`] },
          G3_CONDITION: { status: 'PASS', evidence_ids: [`${DEMO_EVIDENCE_PREFIX}RECOVERY-${rec.id}`] },
          G4_AUTHORIZATION: { status: 'PASS', evidence_ids: [`${DEMO_EVIDENCE_PREFIX}RECOVERY-${rec.id}`] },
          C_COMMERCIAL: { status: 'PASS', evidence_ids: [`${DEMO_EVIDENCE_PREFIX}RECOVERY-${rec.id}`] },
        }
      : { G1_AVAILABILITY: { status: 'UNRESOLVED', evidence_ids: [] } },
  }));
}

function demoAgents() {
  return CANONICAL_AGENTS.map((agent, index) => ({
    ...agent,
    status: 'Active',
    lastExecution: 'Simulated · Demo dataset',
    runs: 12 + index * 3,
    successRate: 92 + (index % 6),
    simulated: true,
  }));
}

function demoAgentRuns() {
  return CANONICAL_AGENTS.map((agent, index) => ({
    runId: `DEMO-RUN-${String(index + 1).padStart(3, '0')}`,
    agentId: agent.id,
    status: 'COMPLETE',
    reason: null,
    simulated: true,
  }));
}

function demoRecoveryMatches(available, required) {
  const matches = [];
  for (const req of required) {
    const source = available.find(
      (a) =>
        a.material.toLowerCase() === req.material.toLowerCase() &&
        a.unit.toLowerCase() === req.unit.toLowerCase() &&
        Number(a.quantity) > 0,
    );
    if (!source) continue;
    const qty = Math.min(Number(source.quantity), Number(req.quantity));
    const gates = {
      G1_AVAILABILITY: source.verified ? 'PASS' : 'UNRESOLVED',
      G2_TECHNICAL: source.grade === req.grade ? 'PASS' : 'UNRESOLVED',
      G3_CONDITION: source.condition ? 'PASS' : 'UNRESOLVED',
      G4_AUTHORIZATION: 'UNRESOLVED',
      C_COMMERCIAL: 'PASS',
    };
    const allPass = Object.values(gates).every((v) => v === 'PASS');
    matches.push({
      id: `${source.id}--${req.id}`,
      sourceId: source.id,
      requiredId: req.id,
      source,
      destination: req,
      material: req.material,
      unit: req.unit,
      quantity: qty,
      transportCost: Number(source.transportCost) || 0,
      distanceKm: Number(source.distanceKm) || 0,
      confidence: allPass ? 92 : 68,
      tier: allPass ? 'CLEARED' : 'CONDITIONAL',
      gates,
      simulated: true,
    });
  }
  return matches;
}

function computeDemoReports(state) {
  const materialCost = state.inventory.reduce((s, m) => s + Number(m.available || 0) * Number(m.rate || 0), 0);
  const consumption = {};
  for (const m of state.inventory) {
    consumption[m.name] = (consumption[m.name] || 0) + Number(m.consumed || 0);
  }
  const total = Object.values(consumption).reduce((a, b) => a + b, 0) || 1;
  const palette = ['#2563EB', '#0EA5E9', '#F59E0B', '#16A34A', '#8B5CF6', '#EC4899'];
  const approvedRecovery = state.recommendations.filter((r) => r.status === 'approved' && r.type === 'Recovery');
  const transferValue = state.recoveryTransfers.reduce(
    (s, t) => s + Number(t.quantity || 0) * (Number(t.rate) || state.inventory.find((m) => m.name === t.material)?.rate || 0),
    0,
  );
  const statusCounts = {};
  for (const r of state.recommendations) {
    const key = String(r.status || 'pending').charAt(0).toUpperCase() + String(r.status || 'pending').slice(1);
    statusCounts[key] = (statusCounts[key] || 0) + 1;
  }
  const months = reportData.savingsByMonth.map((row) => row.month);
  const latestSavings = approvedRecovery.reduce((s, r) => s + Number(r.savings || 0), 0) + transferValue;
  const plannedWaste = state.wasteRecords.reduce((s, r) => s + Number(r.planned || 0), 0);
  const unexplainedWaste = state.wasteRecords.reduce((s, r) => s + Number(r.unexplained || 0), 0);
  const latestWaste = plannedWaste > 0 ? Math.round((unexplainedWaste / plannedWaste) * 1000) / 10 : 0;
  return {
    generatedAt: new Date().toISOString(),
    dataOrigin: DEMO_DATA_ORIGIN,
    synthetic: true,
    savingsByMonth: reportData.savingsByMonth.map((row, i) => ({
      month: row.month,
      savings: i === months.length - 1 ? Math.round(latestSavings) : Math.round(row.savings * 1000),
      avoided: i === months.length - 1 ? Math.round(transferValue) : Math.round(row.avoided * 1000),
    })),
    purchaseHistory: reportData.purchaseHistory,
    consumptionByMaterial: Object.entries(consumption).map(([name, qty], i) => ({
      name,
      value: Math.round((qty / total) * 1000) / 10,
      quantity: qty,
      color: palette[i % palette.length],
    })),
    recoverySummary: reportData.recoverySummary.map((row, i) => ({
      month: row.month,
      transfers: i === months.length - 1 ? state.recoveryTransfers.length : row.transfers,
      value: i === months.length - 1 ? Math.round(transferValue) : Math.round(row.value * 1000),
    })),
    projectPerformance: state.projects.slice(0, 6).map((p) => {
      const ratios = (p.materials || [])
        .filter((m) => Number(m.required) > 0)
        .map((m) => Math.abs(Number(m.consumed || 0) - Number(m.required)) / Number(m.required));
      const accuracy = ratios.length ? Math.round((1 - ratios.reduce((a, b) => a + b, 0) / ratios.length) * 100) : 0;
      return { name: p.name.replace('Project ', ''), planned: 100, actual: Math.max(0, Math.min(100, accuracy)) };
    }),
    wasteTrend: reportData.wasteTrend.map((row, i) => ({
      month: row.month,
      waste: i === months.length - 1 ? latestWaste : row.waste,
      target: row.target,
    })),
    purchaseStatus: Object.entries(statusCounts).map(([name, value]) => ({ name, value, color: '#94A3B8' })),
    totals: {
      projects: state.projects.length,
      materialLines: state.inventory.length,
      transfers: state.recoveryTransfers.length,
      recommendations: state.recommendations.length,
      approvedRecommendations: approvedRecovery.length,
      inventoryValue: Math.round(materialCost),
    },
  };
}

export function createDemoDataset() {
  const state = {
    projects: clone(baseProjects),
    inventory: clone(baseInventory),
    recommendations: demoRecommendations(),
    availableRecovery: clone(availableRecoveryMaterials),
    requiredRecovery: clone(requiredRecoveryMaterials),
    recoveryMatches: [],
    recoveryTransfers: [],
    suppliers: clone(baseSuppliers),
    equipmentQuotations: [],
    wasteRecords: clone(baseWasteRecords),
    wasteIntelligence: null,
    projectRisk: null,
    constructionMemory: null,
    activities: clone(activityFeed).map((a) => ({
      id: `demo-act-${a.id}`,
      title: a.title,
      detail: a.detail,
      time: a.time,
      tone: a.tone,
      simulated: true,
    })),
    notifications: clone(baseNotifications),
    agents: demoAgents(),
    agentRuns: demoAgentRuns(),
    agentRunDetails: [],
    latestWorkflowResult: null,
    reports: null,
    settings: clone(defaultSettings),
    dbBackend: 'DEMO',
    dbName: 'SYNTHETIC_DATASET',
    dbPath: '',
    selectedProjectId: 'prj-beta',
    dataOrigin: DEMO_DATA_ORIGIN,
    simulated: true,
  };
  state.recoveryMatches = demoRecoveryMatches(state.availableRecovery, state.requiredRecovery);
  state.reports = computeDemoReports(state);
  return state;
}

const ok = (state, result) => ({ state, result, error: null });
const fail = (state, status, message) => ({ state, result: null, error: { status, message } });

function appendDemoActivity(state, title, detail, tone = 'blue') {
  return [
    { id: `demo-act-${Date.now()}-${Math.random().toString(36).slice(2, 5)}`, title, detail, time: 'Just now', tone, simulated: true },
    ...state.activities.slice(0, 24),
  ];
}

function gateTier(gates = {}) {
  const entries = Object.entries(gates || {});
  if (!entries.length) return null;
  const statuses = entries.map(([, v]) => (typeof v === 'string' ? v : v?.status));
  if (statuses.some((s) => s === 'FAIL')) return 'ELIMINATED';
  if (statuses.some((s) => s !== 'PASS')) return 'CONDITIONAL';
  return 'CLEARED';
}

function extractGateEntries(gates = {}) {
  return Object.entries(gates || {}).map(([key, val]) => [
    key,
    typeof val === 'string' ? val : val?.status,
    typeof val === 'string' ? [] : val?.evidence_ids || [],
  ]);
}

function unprovenDemoPassGates(state, entries) {
  const known = new Set(state.recommendations.flatMap((r) => r.evidenceIds || []));
  known.add(`${DEMO_EVIDENCE_PREFIX}CLEARED-WORKFLOW`);
  return entries
    .filter(([, status, ids]) => status === 'PASS' && (!ids.length || ids.some((id) => !known.has(id))))
    .map(([key]) => key);
}

export function applyDemoAction(state, action, payload = {}) {
  const s = clone(state);
  switch (action) {
    case 'restoreDemo':
      return ok(createDemoDataset(), createDemoDataset());

    case 'refreshRecoveryMatches': {
      s.recoveryMatches = demoRecoveryMatches(s.availableRecovery, s.requiredRecovery);
      s.activities = appendDemoActivity(s, 'Demo recovery matches refreshed', `${s.recoveryMatches.length} simulated match(es) computed locally.`);
      return ok(s, s.recoveryMatches);
    }

    case 'createProject': {
      const id = `demo-prj-${Date.now().toString(36)}`;
      const area = Number(payload.area) || 1000;
      const project = {
        ...payload,
        id,
        code: `BC-DEMO-${s.projects.length + 1}`,
        status: 'active',
        progress: Number(payload.progress) || 0,
        budget: Number(payload.budget) || Math.round(area * 1750),
        spent: Number(payload.spent) || 0,
        materials: Array.isArray(payload.materials) ? payload.materials : [],
        lastUpdated: nowLabel().slice(0, 10),
        simulated: true,
      };
      s.projects = [project, ...s.projects];
      s.activities = appendDemoActivity(s, `${project.name} created`, 'Simulated project added to Demo Mode dataset.');
      s.reports = computeDemoReports(s);
      return ok(s, { project });
    }

    case 'updateProject': {
      const idx = s.projects.findIndex((p) => p.id === payload.id);
      if (idx < 0) return fail(s, 404, `Demo project '${payload.id}' not found`);
      s.projects[idx] = { ...s.projects[idx], ...payload.updates, lastUpdated: nowLabel().slice(0, 10) };
      s.activities = appendDemoActivity(s, `${s.projects[idx].name} updated`, 'Simulated project edit saved in Demo Mode.');
      s.reports = computeDemoReports(s);
      return ok(s, { project: s.projects[idx] });
    }

    case 'recordProjectMaterial': {
      const material = {
        ...payload.material,
        id: `demo-mat-${Date.now().toString(36)}`,
        projectId: payload.projectId,
        lastUpdated: nowLabel().slice(0, 10),
        simulated: true,
      };
      s.inventory = [material, ...s.inventory];
      const p = s.projects.find((item) => item.id === payload.projectId);
      if (p) p.materials = [...(p.materials || []), material];
      s.reports = computeDemoReports(s);
      return ok(s, { material });
    }

    case 'addInventoryMaterial': {
      const material = {
        ...payload.material,
        id: `demo-mat-${Date.now().toString(36)}`,
        lastUpdated: nowLabel().slice(0, 10),
        simulated: true,
      };
      s.inventory = [material, ...s.inventory];
      s.activities = appendDemoActivity(s, `${material.name} added`, 'Simulated inventory line added in Demo Mode.');
      s.reports = computeDemoReports(s);
      return ok(s, { material });
    }

    case 'updateInventory': {
      const idx = s.inventory.findIndex((m) => m.id === payload.id);
      if (idx < 0) return fail(s, 404, `Demo material '${payload.id}' not found`);
      s.inventory[idx] = { ...s.inventory[idx], ...payload.updates, lastUpdated: nowLabel().slice(0, 10) };
      s.reports = computeDemoReports(s);
      return ok(s, { material: s.inventory[idx] });
    }

    case 'recordProjectLeftover': {
      const project = s.projects.find((p) => p.id === payload.projectId);
      if (!project) return fail(s, 404, `Demo project '${payload.projectId}' not found`);
      const lotIds = [];
      for (const item of payload.items || []) {
        const lotId = `demo-lot-${Date.now().toString(36)}-${lotIds.length}`;
        lotIds.push(lotId);
        const inv = s.inventory.find((m) => m.name.toLowerCase() === item.name.toLowerCase());
        s.availableRecovery.push({
          id: lotId,
          site: `Site ${project.name.replace('Project ', '')}`,
          project: project.name,
          material: item.name,
          unit: item.unit || inv?.unit || 'units',
          quantity: Number(item.leftoverQty) || 0,
          grade: inv?.grade || 'Standard',
          condition: 'Simulated surplus',
          storage: 'Site store',
          ageDays: 0,
          distanceKm: 0,
          transportCost: 0,
          contact: project.manager || 'Site Engineer',
          verified: false,
          simulated: true,
        });
        const pm = (project.materials || []).find((m) => m.name.toLowerCase() === item.name.toLowerCase());
        if (pm) pm.leftover = Number(item.leftoverQty) || 0;
        if (inv) inv.available = Number(item.leftoverQty) || 0;
      }
      s.recoveryMatches = demoRecoveryMatches(s.availableRecovery, s.requiredRecovery);
      s.activities = appendDemoActivity(s, 'Leftover recorded', `${lotIds.length} simulated lot(s) added to Demo Mode.`);
      s.reports = computeDemoReports(s);
      return ok(s, { lotIds });
    }

    case 'calculateMaterials': {
      const area = Number(payload.area) || 0;
      const useStock = Boolean(payload.useStoreStock);
      const rates = {};
      for (const hp of historicalProjects) {
        for (const m of hp.materials) {
          (rates[m.name] ||= []).push({ rate: m.actual / hp.area, unit: m.unit, rateUnit: `${m.unit} / sq. ft.` });
        }
      }
      const items = (payload.items || []).map((item) => {
        const hist = rates[item.name]?.[0] || { rate: 0, unit: item.unit || 'units', rateUnit: 'per unit' };
        const required = Number(item.required) || Math.round(hist.rate * area);
        const usableLeftover = useStock ? Math.min(required, Number(item.available) || 0) : 0;
        const recommendedNewPurchase = Math.max(0, required - usableLeftover);
        const rate = Number(item.rate) || 0;
        return {
          name: item.name,
          unit: hist.unit,
          required,
          usableLeftover,
          availableLeftover: usableLeftover,
          verifiedLeftover: 0,
          recommendedNewPurchase,
          estimatedPurchaseCost: Math.round(recommendedNewPurchase * rate),
          estimatedSavings: Math.round(usableLeftover * rate),
          gateWarnings: usableLeftover > 0 ? ['Simulated leftover: quality verification required before reuse'] : [],
          rateUnit: hist.rateUnit,
        };
      });
      return ok(s, { items, simulated: true, dataOrigin: DEMO_DATA_ORIGIN });
    }

    case 'getHistoricalAnalysis': {
      const area = Number(payload.area) || 0;
      const type = (payload.constructionType || '').toLowerCase();
      const sample = Boolean(payload.sample);
      const matched = historicalProjects.filter(
        (p) => !type || p.constructionType.toLowerCase() === type,
      );
      const comparable = (sample && type ? matched : matched.length ? matched : historicalProjects).map((p, i, arr) => ({
        name: p.name,
        area: p.area,
        type: p.constructionType,
        accuracy: p.accuracy,
        weight: Math.round(1000 / arr.length) / 10,
      }));
      const basis = sample && type ? matched : historicalProjects;
      const materials = ['Cement', 'Steel', 'Sand', 'Aggregate', 'Bricks'].map((name) => {
        const rs = basis
          .filter((p) => Number(p.area) > 0)
          .map((p) => ({ m: p.materials.find((m) => m.name === name), area: Number(p.area) }))
          .filter((item) => item.m && Number(item.m.actual) > 0)
          .map((item) => ({ rate: Number(item.m.actual) / item.area, unit: item.m.unit, marketRate: Number(item.m.rate) || 0 }));
        const rate = rs.length ? rs.reduce((a, r) => a + r.rate, 0) / rs.length : 0;
        const unit = rs[0]?.unit || 'units';
        const rateUnit = `${unit} / sq. ft.`;
        const marketRate = rs[0]?.marketRate || 0;
        const est = Math.round(rate * area);
        return {
          name,
          unit,
          rate: Math.round(rate * 10000) / 10000,
          rateUnit,
          baseline: est,
          adjusted: Math.round(est * 1.03),
          marketRate,
          cost: Math.round(est * marketRate),
          rangeLow: Math.round(est * 0.94),
          rangeHigh: Math.round(est * 1.08),
          evidenceBacked: rs.length > 0,
        };
      });
      return ok(s, {
        generatedAt: new Date().toISOString(),
        area,
        constructionType: payload.constructionType || 'All',
        sample,
        comparableProjects: comparable,
        materials,
        confidence: comparable.length ? Math.min(95, 50 + comparable.length * 8 + 15) : 45,
        dataOrigin: DEMO_DATA_ORIGIN,
        synthetic: true,
      });
    }

    case 'getWasteAnalysis':
      return ok(s, {
        records: s.wasteRecords,
        totalCostImpact: s.wasteRecords.reduce((a, r) => a + Number(r.costImpact || 0), 0),
        synthetic: true,
      });

    case 'getWasteIntelligence': {
      const ids = (payload.projectIds || []).map(String);
      const records = s.wasteRecords.filter((r) => !ids.length || ids.includes(String(r.project)) || ids.includes(String(r.id)));
      s.wasteIntelligence = {
        payload: {
          waste_records: records.map((r) => ({
            material_id: r.id,
            project_id: r.project,
            material_name: r.material,
            unit: r.unit,
            planned_qty: r.planned,
            actual_qty: r.actual,
            leftover_qty: r.leftover ?? 0,
            variance_pct: r.variance ?? (r.planned ? Math.round(((r.actual - r.planned) / r.planned) * 1000) / 10 : 0),
            unexplained_qty: r.unexplained,
            cost_impact: r.costImpact,
            severity: r.severity || 'Medium',
            root_cause: r.hypotheses?.[0]?.label || 'Not established',
            confidence: 0.72,
            evidence_ids: [`${DEMO_EVIDENCE_PREFIX}WASTE-${r.id}`],
          })),
          root_cause_summary: 'Simulated variance summary derived from demo waste records.',
          total_cost_impact: records.reduce((a, r) => a + Number(r.costImpact || 0), 0),
          recommendations: records.map((r) => `Verify ${r.material} consumption variance at ${r.project}`),
        },
        synthetic: true,
      };
      return ok(s, s.wasteIntelligence);
    }

    case 'getProjectRisk': {
      s.projectRisk = {
        payload: {
          risks: s.projects.slice(0, 5).map((p) => ({
            project_id: p.id,
            project_name: p.name,
            risk_level: Number(p.progress) > 75 ? 'Medium' : 'High',
            summary: 'Simulated schedule and material-availability risk from demo dataset.',
            mitigations: ['Verify site inventory', 'Confirm supplier lead time'],
          })),
          synthetic: true,
        },
        synthetic: true,
      };
      return ok(s, s.projectRisk);
    }

    case 'getConstructionMemory': {
      const surplus = s.availableRecovery.filter((a) => Number(a.quantity) > 0);
      s.constructionMemory = {
        payload: {
          reusable_surplus: surplus.map((a) => ({
            material_id: a.id,
            material_name: a.material,
            project_id: a.project,
            quantity: a.quantity,
            unit: a.unit,
            confidence: 0.8,
            evidence_ids: [`${DEMO_EVIDENCE_PREFIX}SURPLUS-${a.id}`],
          })),
          exclusions: [],
          synthetic: true,
        },
        synthetic: true,
      };
      return ok(s, s.constructionMemory);
    }

    case 'compareSuppliers': {
      const material = String(payload.material || 'cement').toLowerCase();
      const quotes = s.suppliers.filter((q) => q.material.toLowerCase() === material);
      if (!quotes.length) return ok(s, { computationId: 'DEMO-CS-EMPTY', ranked: [], recommended: null, cheapest: null, fastest: null, quantity: payload.quantity, synthetic: true });
      const qty = Number(payload.quantity) || 0;
      const priced = quotes.map((q) => {
        const goods = Math.round(q.price * qty);
        const total = goods + Number(q.transportation || 0);
        return { ...q, goodsTotal: goods, total, deliveryDays: q.deliveryDays, leadTimeDays: q.deliveryDays, score: 0, simulated: true };
      });
      const minTotal = Math.min(...priced.map((p) => p.total));
      const minDays = Math.min(...priced.map((p) => p.leadTimeDays));
      const maxRel = Math.max(...priced.map((p) => p.reliability));
      for (const p of priced) {
        p.score = Math.round((45 * (minTotal / Math.max(1, p.total)) + 30 * (minDays / Math.max(1, p.leadTimeDays)) + 25 * (p.reliability / maxRel)) * 10) / 10;
      }
      const ranked = priced.sort((a, b) => b.score - a.score || a.total - b.total);
      return ok(s, {
        computationId: `DEMO-CS-${Date.now().toString(36).toUpperCase()}`,
        quantity: qty,
        material: payload.material,
        ranked,
        recommended: ranked[0],
        cheapest: [...ranked].sort((a, b) => a.total - b.total)[0],
        fastest: [...ranked].sort((a, b) => a.leadTimeDays - b.leadTimeDays)[0],
        synthetic: true,
      });
    }

    case 'verifyRecoveryItem': {
      const item = s.availableRecovery.find((a) => a.id === payload.itemId);
      if (!item) return fail(s, 404, `Demo recovery item '${payload.itemId}' not found`);
      item.verified = true;
      item.evidenceIds = [`${DEMO_EVIDENCE_PREFIX}T1-${item.id}`, `${DEMO_EVIDENCE_PREFIX}T2-${item.id}`];
      s.recoveryMatches = demoRecoveryMatches(s.availableRecovery, s.requiredRecovery);
      s.activities = appendDemoActivity(s, 'Verification evidence stored', `Simulated T1/T2 records for ${item.material}.`, 'green');
      return ok(s, { item, simulated: true });
    }

    case 'decideRecoveryMatch': {
      const match = s.recoveryMatches.find((m) => m.id === payload.matchId) || payload.match;
      if (!match) return fail(s, 404, 'Demo recovery match not found');
      if (payload.decision === 'approved') {
        if (match.tier !== 'CLEARED') {
          return fail(s, 409, `Safety Gate Blocked (409): simulated match tier is ${match.tier}; verification and authorization evidence are incomplete.`);
        }
        const source = s.availableRecovery.find((a) => a.id === match.sourceId);
        if (source && Number(source.quantity) >= Number(match.quantity)) {
          source.quantity = Number(source.quantity) - Number(match.quantity);
          const dest = s.requiredRecovery.find((r) => r.id === match.requiredId);
          if (dest) dest.quantity = Math.max(0, Number(dest.quantity) - Number(match.quantity));
        }
        s.recoveryTransfers.unshift({
          id: `DEMO-XFER-${Date.now().toString(36)}`,
          matchId: match.id,
          material: match.material,
          unit: match.unit,
          quantity: match.quantity,
          rate: source?.rate || s.inventory.find((m) => m.name === match.material)?.rate || 0,
          status: 'approved',
          decidedAt: nowLabel(),
          simulated: true,
        });
      }
      s.recoveryMatches = demoRecoveryMatches(s.availableRecovery, s.requiredRecovery);
      s.reports = computeDemoReports(s);
      return ok(s, { transferId: s.recoveryTransfers[0]?.id || null, simulated: true });
    }

    case 'addRecommendation': {
      const rec = {
        ...payload.recommendation,
        id: `demo-rec-${Date.now().toString(36)}`,
        status: 'pending',
        simulated: true,
        dataOrigin: DEMO_DATA_ORIGIN,
        optionTier: gateTier(payload.recommendation.gates),
        decisionCode: 'DEMO_SIMULATED',
        rawRecommendationJson: null,
        created: nowLabel(),
      };
      s.recommendations = [rec, ...s.recommendations];
      s.activities = appendDemoActivity(s, 'Simulated approval requested', rec.title, 'amber');
      s.reports = computeDemoReports(s);
      return ok(s, { recommendation: rec });
    }

    case 'decideRecommendation': {
      const rec = s.recommendations.find((r) => r.id === payload.id);
      if (!rec) return fail(s, 404, `Demo recommendation '${payload.id}' not found`);
      const decision = String(payload.decision || '').toLowerCase();
      if (decision === 'review' && !String(payload.note || '').trim()) {
        return fail(s, 422, 'Review note is required when requesting further review');
      }
      if (decision === 'approved') {
        const entries = extractGateEntries(rec.gates);
        if (!entries.length) return fail(s, 409, 'Safety gate block: recommendation has no recorded gate evidence');
        const nonPass = entries.filter(([, status]) => status !== 'PASS').map(([key]) => key);
        if (nonPass.length) return fail(s, 409, `Safety gate block: non-PASS gates ${nonPass.join(', ')}`);
        if (rec.optionTier !== 'CLEARED') return fail(s, 409, `Safety gate block: tier=${rec.optionTier || 'UNVERIFIED'}; option tier must be CLEARED`);
        if (!rec.rawRecommendationJson) return fail(s, 409, 'Safety gate block: recommendation has no orchestrator evaluation provenance');
        const unproven = unprovenDemoPassGates(s, entries);
        if (unproven.length) {
          return fail(s, 409, `Safety gate block: PASS gates lack valid stored demo evidence provenance — ${unproven.join(', ')}`);
        }
      }
      rec.status = decision;
      rec.decisionNote = payload.note || '';
      s.activities = appendDemoActivity(s, `Demo recommendation ${decision}`, rec.title, decision === 'approved' ? 'green' : 'amber');
      s.reports = computeDemoReports(s);
      return ok(s, { recommendation: rec });
    }

    case 'runAgentWorkflow': {
      const hasCandidate = s.availableRecovery.some((a) => Number(a.quantity) > 0) || s.projects.length > 0;
      const hasQuotes = s.suppliers.length > 0;
      const details = [
        { agentId: 'discover_assets', status: 'COMPLETE', reason: null },
        { agentId: 'analyse_procurement', status: hasQuotes ? 'COMPLETE' : 'SKIPPED', reason: hasQuotes ? null : 'No supplier quotations in demo dataset' },
        { agentId: 'waste_intelligence', status: 'COMPLETE', reason: null },
        { agentId: 'project_risk', status: 'COMPLETE', reason: null },
        { agentId: 'construction_memory', status: 'COMPLETE', reason: null },
        { agentId: 'assess_interoperability', status: hasCandidate ? 'COMPLETE' : 'SKIPPED', reason: hasCandidate ? null : 'No qualifying discovered candidate with equipment_id' },
        { agentId: 'assess_condition', status: hasCandidate ? 'COMPLETE' : 'SKIPPED', reason: hasCandidate ? null : 'No qualifying discovered candidate with equipment_id' },
        { agentId: 'assess_transfer_authorization', status: hasCandidate ? 'COMPLETE' : 'SKIPPED', reason: hasCandidate ? null : 'No qualifying discovered candidate with equipment_id' },
      ];
      const evidenceIds = [`${DEMO_EVIDENCE_PREFIX}CLEARED-WORKFLOW`];
      const gatesSummary = {
        G1_AVAILABILITY: { status: 'PASS', band: 'HIGH', score: 0.91, evidence_ids: evidenceIds, key_findings: ['Simulated availability check'], missing_items: [] },
        G2_TECHNICAL: { status: 'PASS', band: 'HIGH', score: 0.89, evidence_ids: evidenceIds, key_findings: ['Simulated specification match'], missing_items: [] },
        G3_CONDITION: { status: 'PASS', band: 'HIGH', score: 0.88, evidence_ids: evidenceIds, key_findings: ['Simulated condition check'], missing_items: [] },
        G4_AUTHORIZATION: { status: 'PASS', band: 'HIGH', score: 0.87, evidence_ids: evidenceIds, key_findings: ['Simulated authorization check'], missing_items: [] },
        C_COMMERCIAL: { status: 'PASS', band: 'HIGH', score: 0.9, evidence_ids: evidenceIds, key_findings: ['Simulated commercial comparison'], missing_items: [] },
      };
      const rec = {
        recommendation_id: `DEMO-WF-${Date.now().toString(36).toUpperCase()}`,
        decision: 'RECOMMEND_REUSE',
        decision_code: 'DEMO_SIMULATED',
        decision_confidence: { score: 0.87, band: 'HIGH' },
        option_tier: 'CLEARED',
        no_action_authorised: true,
        simulated: true,
        data_origin: DEMO_DATA_ORIGIN,
        synthetic_data_notice: 'SIMULATED DEMO RECOMMENDATION — no production action is authorised until required human approvals are recorded.',
        rationale: 'Simulated 8-agent evaluation completed on the Demo Mode dataset. All findings are synthetic.',
        assumption: [],
        assumptions: [{ statement: 'All demo records are synthetic and do not represent live inventory' }],
        evidence_ids: evidenceIds,
        required_approvals: ['Demo Project Director', 'Demo Engineer Sign-off'],
        outstanding_risks: ['Demo dataset only — verify against live PostgreSQL before operational use'],
        option_assessments: [{ option_id: 'DEMO-OPT-REUSE', tier: 'CLEARED', dimensions: gatesSummary }],
        technical_validation_summary: { gates: gatesSummary },
        financial_intelligence: { summary: 'Simulated savings estimate from demo recovery opportunities', verified_savings: 0, estimated_savings: 47200 },
        waste_intelligence_summary: { records: s.wasteRecords.length, total_cost_impact: s.wasteRecords.reduce((a, r) => a + Number(r.costImpact || 0), 0), synthetic: true },
        construction_memory_summary: { surplus_lots: s.availableRecovery.length, synthetic: true },
        project_risk_summary: { projects_evaluated: Math.min(5, s.projects.length), synthetic: true },
        agent_contributions: details.map((d) => ({
          agent_id: d.agentId,
          status: d.status,
          reason: d.reason,
          summary: d.status === 'COMPLETE' ? 'Simulated execution on demo dataset' : `Skipped: ${d.reason}`,
          evidence_ids: d.status === 'COMPLETE' ? evidenceIds : [],
          errors_count: 0,
          simulated: true,
        })),
      };
      const wsRec = {
        id: rec.recommendation_id,
        title: `${rec.decision} — DEMO-OPT-REUSE`,
        agent: 'Demo 8-Agent Orchestrator (SIMULATED)',
        type: 'Recovery',
        confidence: 87,
        risk: 'Low',
        status: 'pending',
        explanation: rec.rationale,
        impact: 'Simulated recovery opportunity',
        assumptions: ['Demo dataset only'],
        supportingData: ['SIMULATED DEMO WORKFLOW'],
        evidenceIds: evidenceIds,
        gates: gatesSummary,
        optionTier: 'CLEARED',
        decisionCode: rec.decision,
        rawRecommendationJson: JSON.stringify(rec),
        simulated: true,
        created: nowLabel(),
      };
      s.recommendations = [wsRec, ...s.recommendations];
      s.agentRuns = details.map((d, i) => ({ runId: `DEMO-WF-RUN-${i + 1}`, agentId: d.agentId, status: d.status, reason: d.reason, simulated: true }));
      s.agentRunDetails = details.map((d, i) => ({ runId: `DEMO-WF-RUN-${i + 1}`, ...d, simulated: true }));
      s.latestWorkflowResult = { recommendation: rec, workspaceRecommendation: wsRec, agentRuns: s.agentRuns, agentRunDetails: s.agentRunDetails, agents: s.agents, resolvedEvidence: [], simulated: true };
      s.activities = appendDemoActivity(s, 'Demo 8-agent workflow completed', `${details.filter((d) => d.status === 'COMPLETE').length}/8 simulated agents executed.`, 'violet');
      s.reports = computeDemoReports(s);
      return ok(s, s.latestWorkflowResult);
    }

    case 'getReports':
      return ok(s, computeDemoReports(s));

    case 'saveSettings':
      s.settings = { ...s.settings, ...payload.settings };
      s.activities = appendDemoActivity(s, 'Demo settings updated', 'Preferences stored locally in Demo Mode.');
      return ok(s, { settings: s.settings, persisted: false, simulated: true });

    default:
      return fail(s, 400, `Unsupported Demo Mode action: ${action}`);
  }
}
