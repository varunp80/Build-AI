// ---------------------------------------------------------------------------
// Nexus Cycle AI — synthetic demo data layer
// All numbers in this file are realistic but deliberately simulated.
// Replace with API responses when the FastAPI backend is available.
// ---------------------------------------------------------------------------

export const company = {
  name: 'Nexus Cycle AI',
  tagline: 'Plan Smarter. Purchase Better. Waste Less.',
  legalName: 'Nexus Cycle Intelligence Pvt. Ltd.',
  email: 'operations@nexuscycle.ai',
  phone: '+91 98765 43210',
  address: 'Scheme 54, Vijay Nagar, Indore, Madhya Pradesh 452010',
  gst: '23AABCB1234F1Z5',
  currency: 'INR',
  demoMode: true,
};

export const demoUser = {
  id: 'usr-001',
  name: 'Aarav Mehta',
  role: 'Project Director',
  email: 'aarav.mehta@nexuscycle.ai',
  phone: '+91 98260 11223',
  initials: 'AM',
  location: 'Indore, MP',
};

export const portfolioStats = {
  activeProjects: 12,
  completedProjects: 28,
  materialsTracked: 4500,
  potentialSavings: 240000,
  recoveryOpportunities: 8,
};

const citySeeds = [
  ['Indore', 'Madhya Pradesh'],
  ['Bhopal', 'Madhya Pradesh'],
  ['Ujjain', 'Madhya Pradesh'],
  ['Dewas', 'Madhya Pradesh'],
  ['Jabalpur', 'Madhya Pradesh'],
  ['Gwalior', 'Madhya Pradesh'],
  ['Sagar', 'Madhya Pradesh'],
  ['Rewa', 'Madhya Pradesh'],
  ['Satna', 'Madhya Pradesh'],
  ['Ratlam', 'Madhya Pradesh'],
];

const greekNames = [
  'Alpha', 'Beta', 'Gamma', 'Delta', 'Epsilon', 'Zeta', 'Eta', 'Theta',
  'Iota', 'Kappa', 'Lambda', 'Mu', 'Nu', 'Xi', 'Omicron', 'Pi', 'Rho',
  'Sigma', 'Tau', 'Upsilon', 'Phi', 'Chi', 'Psi', 'Omega',
];

const projectTypes = ['Residential', 'Commercial', 'Institutional', 'Industrial', 'Mixed-use'];
const foundationTypes = ['Raft Foundation', 'Isolated Footing', 'Pile Foundation', 'Strip Foundation'];
const structuralSystems = ['RCC Frame', 'Steel Frame', 'Load Bearing', 'Composite Structure'];

const materialRatesByName = { Cement: 350, Steel: 64, Sand: 1500, Aggregate: 1100, Bricks: 9 };

function makeMaterials(scale) {
  return [
    { name: 'Cement', unit: 'bags', qty: Math.round(600 * scale) },
    { name: 'Steel', unit: 'kg', qty: Math.round(2250 * scale) },
    { name: 'Sand', unit: 'tons', qty: Math.round(112 * scale * 10) / 10 },
    { name: 'Aggregate', unit: 'tons', qty: Math.round(180 * scale) },
    { name: 'Bricks', unit: 'nos', qty: Math.round(18000 * scale) },
  ].map((material) => {
    const required = material.qty;
    return {
      name: material.name,
      unit: material.unit,
      required,
      available: Math.round(required * 0.08),
      consumed: Math.round(required * 0.86),
      purchased: Math.round(required * 0.95),
      rate: materialRatesByName[material.name] || 0,
    };
  });
}

const baseProjects = [
  {
    name: 'Project Alpha', location: 'Indore, Madhya Pradesh', area: 2000, floors: 2,
    constructionType: 'Residential', status: 'completed', progress: 100,
    startDate: '2025-01-12', expectedCompletion: '2025-10-30', completedDate: '2025-10-24',
    foundationType: 'Raft Foundation', structuralSystem: 'RCC Frame',
    activities: ['Excavation', 'Foundation', 'RCC Structure', 'Brickwork', 'Plastering', 'Finishing'],
    description: 'G+1 residential duplex with a covered parking bay and terrace garden.',
  },
  {
    name: 'Project Beta', location: 'Bhopal, Madhya Pradesh', area: 2500, floors: 3,
    constructionType: 'Residential', status: 'active', progress: 68,
    startDate: '2026-02-03', expectedCompletion: '2026-12-18', completedDate: null,
    foundationType: 'Raft Foundation', structuralSystem: 'RCC Frame',
    activities: ['Foundation', 'RCC Structure', 'Brickwork', 'Plastering', 'MEP'],
    description: 'G+2 residential apartment block with 6 dwelling units.',
  },
  {
    name: 'Project Gamma', location: 'Ujjain, Madhya Pradesh', area: 3000, floors: 4,
    constructionType: 'Commercial', status: 'active', progress: 54,
    startDate: '2026-03-21', expectedCompletion: '2027-02-28', completedDate: null,
    foundationType: 'Pile Foundation', structuralSystem: 'Composite Structure',
    activities: ['Piling', 'RCC Structure', 'Facade', 'MEP', 'Interior Fit-out'],
    description: 'Four-storey retail and office complex near the ring road corridor.',
  },
  {
    name: 'Project Delta', location: 'Dewas, Madhya Pradesh', area: 1800, floors: 2,
    constructionType: 'Residential', status: 'active', progress: 81,
    startDate: '2026-04-10', expectedCompletion: '2026-11-30', completedDate: null,
    foundationType: 'Isolated Footing', structuralSystem: 'RCC Frame',
    activities: ['Foundation', 'RCC Structure', 'Brickwork', 'Plastering'],
    description: 'Twin-row residential units with shared amenity block.',
  },
  {
    name: 'Project Epsilon', location: 'Jabalpur, Madhya Pradesh', area: 4200, floors: 3,
    constructionType: 'Institutional', status: 'active', progress: 37,
    startDate: '2026-06-15', expectedCompletion: '2027-06-30', completedDate: null,
    foundationType: 'Raft Foundation', structuralSystem: 'Steel Frame',
    activities: ['Foundation', 'Steel Erection', 'Roofing', 'Masonry', 'MEP'],
    description: 'Vocational training campus with workshop and administration wings.',
  },
  {
    name: 'Project Zeta', location: 'Gwalior, Madhya Pradesh', area: 2200, floors: 2,
    constructionType: 'Commercial', status: 'completed', progress: 100,
    startDate: '2024-11-05', expectedCompletion: '2025-07-20', completedDate: '2025-07-12',
    foundationType: 'Isolated Footing', structuralSystem: 'RCC Frame',
    activities: ['Foundation', 'RCC Structure', 'Facade', 'MEP'],
    description: 'Retail showroom with basement storage and rooftop services.',
  },
];

const generatedProjects = Array.from({ length: 34 }, (_, i) => {
  const index = i + 6; // Alpha..Zeta already used
  const name = `Project ${greekNames[index] || `Aurora ${index - greekNames.length + 1}`}`;
  const [city, state] = citySeeds[index % citySeeds.length];
  const isActive = i < 8;
  const area = 1400 + ((i * 317) % 3600);
  const floors = 1 + ((i * 3) % 5);
  const month = String(((i * 2) % 12) + 1).padStart(2, '0');
  const startYear = isActive ? 2026 : 2024 + (i % 2);
  return {
    name,
    location: `${city}, ${state}`,
    area,
    floors,
    constructionType: projectTypes[i % projectTypes.length],
    status: isActive ? 'active' : 'completed',
    progress: isActive ? 18 + ((i * 11) % 70) : 100,
    startDate: `${startYear}-${month}-${String(4 + (i % 20)).padStart(2, '0')}`,
    expectedCompletion: isActive
      ? `${2027}-${month}-${String(10 + (i % 15)).padStart(2, '0')}`
      : `${startYear + 1}-${month}-28`,
    completedDate: isActive ? null : `${startYear + 1}-${month}-20`,
    foundationType: foundationTypes[i % foundationTypes.length],
    structuralSystem: structuralSystems[i % structuralSystems.length],
    activities: ['Foundation', 'RCC Structure', 'Brickwork', 'Plastering', 'MEP', 'Finishing'].slice(0, 3 + (i % 4)),
    description: `${projectTypes[i % projectTypes.length]} project with ${floors} floors in ${city}.`,
  };
});

const materialOverrides = {
  'Project Alpha': [
    { name: 'Cement', unit: 'bags', required: 500, available: 20, consumed: 480, purchased: 500, rate: 350 },
    { name: 'Steel', unit: 'kg', required: 2000, available: 200, consumed: 1800, purchased: 2000, rate: 64 },
    { name: 'Sand', unit: 'tons', required: 100, available: 10, consumed: 90, purchased: 100, rate: 1500 },
    { name: 'Aggregate', unit: 'tons', required: 160, available: 6, consumed: 154, purchased: 160, rate: 1100 },
    { name: 'Bricks', unit: 'nos', required: 18000, available: 800, consumed: 17200, purchased: 18000, rate: 9 },
  ],
  'Project Beta': [
    { name: 'Cement', unit: 'bags', required: 600, available: 20, consumed: 600, purchased: 620, rate: 350 },
    { name: 'Steel', unit: 'kg', required: 2200, available: 200, consumed: 2100, purchased: 2300, rate: 64 },
    { name: 'Sand', unit: 'tons', required: 110, available: 10, consumed: 104, purchased: 114, rate: 1500 },
    { name: 'Aggregate', unit: 'tons', required: 175, available: 4, consumed: 171, purchased: 175, rate: 1100 },
    { name: 'Bricks', unit: 'nos', required: 20000, available: 1200, consumed: 18800, purchased: 20000, rate: 9 },
  ],
};

export const projects = [...baseProjects, ...generatedProjects].map((project, index) => {
  const budget = Math.round(project.area * (project.constructionType === 'Commercial' ? 2100 : 1750));
  const spentRatio = project.status === 'completed' ? 0.94 + (index % 5) / 100 : project.progress / 100;
  return {
    ...project,
    id: index < baseProjects.length
      ? ['prj-alpha', 'prj-beta', 'prj-gamma', 'prj-delta', 'prj-epsilon', 'prj-zeta'][index]
      : `prj-${String(index + 1).padStart(3, '0')}`,
    code: `BC-${String(1001 + index)}`,
    manager: ['Aarav Mehta', 'Riya Sharma', 'Kabir Nair', 'Neha Verma', 'Rohan Patel'][index % 5],
    budget,
    spent: Math.round(budget * spentRatio),
    materials: materialOverrides[project.name] || makeMaterials(project.area / 2500),
    lastUpdated: `2026-11-${String(20 + (index % 9)).padStart(2, '0')}`,
  };
});

export const recentProjects = projects.slice(0, 5);

export const historicalProjects = [
  {
    id: 'hist-alpha',
    name: 'Project Alpha',
    location: 'Indore',
    area: 2000,
    floors: 2,
    constructionType: 'Residential',
    completedOn: '2025-10-24',
    durationDays: 291,
    accuracy: 96,
    materials: [
      { name: 'Cement', unit: 'bags', purchased: 500, planned: 500, actual: 480, remaining: 20, rate: 350 },
      { name: 'Steel', unit: 'kg', purchased: 2000, planned: 2000, actual: 1800, remaining: 200, rate: 64 },
      { name: 'Sand', unit: 'tons', purchased: 100, planned: 100, actual: 90, remaining: 10, rate: 1500 },
      { name: 'Aggregate', unit: 'tons', purchased: 160, planned: 160, actual: 154, remaining: 6, rate: 1100 },
      { name: 'Bricks', unit: 'nos', purchased: 18000, planned: 18000, actual: 17200, remaining: 800, rate: 9 },
    ],
  },
  {
    id: 'hist-beta',
    name: 'Project Beta',
    location: 'Bhopal',
    area: 2500,
    floors: 3,
    constructionType: 'Residential',
    completedOn: '2026-09-30',
    durationDays: 340,
    accuracy: 92,
    materials: [
      { name: 'Cement', unit: 'bags', purchased: 620, planned: 600, actual: 600, remaining: 20, rate: 350 },
      { name: 'Steel', unit: 'kg', purchased: 2300, planned: 2200, actual: 2100, remaining: 200, rate: 64 },
      { name: 'Sand', unit: 'tons', purchased: 114, planned: 110, actual: 104, remaining: 10, rate: 1500 },
      { name: 'Aggregate', unit: 'tons', purchased: 175, planned: 175, actual: 171, remaining: 4, rate: 1100 },
      { name: 'Bricks', unit: 'nos', purchased: 20000, planned: 20000, actual: 18800, remaining: 1200, rate: 9 },
    ],
  },
  {
    id: 'hist-zeta',
    name: 'Project Zeta',
    location: 'Gwalior',
    area: 2200,
    floors: 2,
    constructionType: 'Commercial',
    completedOn: '2025-07-12',
    durationDays: 249,
    accuracy: 89,
    materials: [
      { name: 'Cement', unit: 'bags', purchased: 540, planned: 530, actual: 526, remaining: 14, rate: 350 },
      { name: 'Steel', unit: 'kg', purchased: 1980, planned: 1950, actual: 1910, remaining: 70, rate: 64 },
      { name: 'Sand', unit: 'tons', purchased: 96, planned: 96, actual: 92, remaining: 4, rate: 1500 },
      { name: 'Aggregate', unit: 'tons', purchased: 140, planned: 140, actual: 136, remaining: 4, rate: 1100 },
      { name: 'Bricks', unit: 'nos', purchased: 16200, planned: 16000, actual: 15840, remaining: 360, rate: 9 },
    ],
  },
];

// Global inventory used by Material Intelligence
export const inventory = [
  {
    id: 'mat-cement', name: 'Cement', category: 'Binder', unit: 'bags', required: 600,
    available: 20, rate: 350, grade: 'OPC 53 Grade', supplier: 'UltraTech', location: 'Central Store, Indore',
    reorderLevel: 80, lastUpdated: '2026-11-28', historicalRate: 0.24, rateUnit: 'bags / sq. ft.',
  },
  {
    id: 'mat-steel', name: 'Steel', category: 'Reinforcement', unit: 'kg', required: 2200,
    available: 200, rate: 64, grade: 'TMT Fe500D', supplier: 'Tata Tiscon', location: 'Site Yard, Bhopal',
    reorderLevel: 500, lastUpdated: '2026-11-27', historicalRate: 0.9, rateUnit: 'kg / sq. ft.',
  },
  {
    id: 'mat-sand', name: 'Sand', category: 'Aggregate', unit: 'tons', required: 110,
    available: 10, rate: 1500, grade: 'River Sand, Zone II', supplier: 'Narmada Minerals', location: 'Site Yard, Bhopal',
    reorderLevel: 20, lastUpdated: '2026-11-26', historicalRate: 0.045, rateUnit: 'tons / sq. ft.',
  },
  {
    id: 'mat-aggregate', name: 'Aggregate', category: 'Aggregate', unit: 'tons', required: 175,
    available: 4, rate: 1100, grade: '20mm Crushed Stone', supplier: 'Malwa Quarry', location: 'Site Yard, Bhopal',
    reorderLevel: 25, lastUpdated: '2026-11-25', historicalRate: 0.08, rateUnit: 'tons / sq. ft.',
  },
  {
    id: 'mat-bricks', name: 'Bricks', category: 'Masonry', unit: 'nos', required: 20000,
    available: 1200, rate: 9, grade: 'First Class Red Brick', supplier: 'Bhopal Brick Works', location: 'Site Yard, Bhopal',
    reorderLevel: 2500, lastUpdated: '2026-11-24', historicalRate: 9, rateUnit: 'nos / sq. ft.',
  },
];

export const dashboardCharts = {
  monthlyConsumption: [
    { month: 'Jan', cement: 38, steel: 42, sand: 26, aggregate: 31 },
    { month: 'Feb', cement: 46, steel: 51, sand: 30, aggregate: 38 },
    { month: 'Mar', cement: 41, steel: 47, sand: 28, aggregate: 35 },
    { month: 'Apr', cement: 55, steel: 61, sand: 36, aggregate: 44 },
    { month: 'May', cement: 62, steel: 68, sand: 40, aggregate: 49 },
    { month: 'Jun', cement: 58, steel: 64, sand: 38, aggregate: 47 },
    { month: 'Jul', cement: 67, steel: 72, sand: 44, aggregate: 52 },
    { month: 'Aug', cement: 71, steel: 78, sand: 47, aggregate: 56 },
    { month: 'Sep', cement: 64, steel: 70, sand: 42, aggregate: 51 },
    { month: 'Oct', cement: 59, steel: 66, sand: 39, aggregate: 48 },
    { month: 'Nov', cement: 52, steel: 58, sand: 35, aggregate: 43 },
    { month: 'Dec', cement: 45, steel: 49, sand: 31, aggregate: 38 },
  ],
  plannedVsActual: [
    { material: 'Cement', planned: 500, actual: 560 },
    { material: 'Steel', planned: 2000, actual: 1900 },
    { material: 'Sand', planned: 100, actual: 96 },
    { material: 'Aggregate', planned: 160, actual: 168 },
    { material: 'Bricks', planned: 18000, actual: 17600 },
  ],
  wasteTrend: [
    { month: 'Jun', waste: 7.4, damaged: 2.1 },
    { month: 'Jul', waste: 6.8, damaged: 1.8 },
    { month: 'Aug', waste: 7.9, damaged: 2.4 },
    { month: 'Sep', waste: 6.1, damaged: 1.6 },
    { month: 'Oct', waste: 5.4, damaged: 1.2 },
    { month: 'Nov', waste: 4.6, damaged: 1.0 },
  ],
  projectDistribution: [
    { name: 'Alpha', cement: 480, steel: 1800, sand: 90, masonry: 17200 },
    { name: 'Beta', cement: 600, steel: 2100, sand: 104, masonry: 18800 },
    { name: 'Gamma', cement: 720, steel: 2800, sand: 132, masonry: 24000 },
    { name: 'Delta', cement: 430, steel: 1620, sand: 79, masonry: 14400 },
    { name: 'Epsilon', cement: 980, steel: 3600, sand: 176, masonry: 30600 },
    { name: 'Zeta', cement: 526, steel: 1910, sand: 92, masonry: 15840 },
  ],
  accuracyByProject: [
    { name: 'Alpha', accuracy: 96 },
    { name: 'Beta', accuracy: 92 },
    { name: 'Zeta', accuracy: 89 },
    { name: 'Gamma', accuracy: 87 },
    { name: 'Delta', accuracy: 93 },
  ],
};

export const materialChartData = {
  consumptionPerSqft: [
    { material: 'Cement', rate: 0.24, unit: 'bags/sq.ft.' },
    { material: 'Steel', rate: 0.9, unit: 'kg/sq.ft.' },
    { material: 'Sand', rate: 0.045, unit: 'tons/sq.ft.' },
    { material: 'Aggregate', rate: 0.08, unit: 'tons/sq.ft.' },
    { material: 'Bricks', rate: 9, unit: 'nos/sq.ft.' },
  ],
  leftoverTrend: [
    { month: 'Jul', value: 18 },
    { month: 'Aug', value: 26 },
    { month: 'Sep', value: 22 },
    { month: 'Oct', value: 31 },
    { month: 'Nov', value: 24 },
    { month: 'Dec', value: 28 },
  ],
};

export const suppliers = [
  {
    id: 'sup-a', name: 'Supplier A', company: 'Shree Cement Traders', material: 'cement',
    price: 350, deliveryDays: 3, reliability: 95, transportation: 1400, minOrder: 100,
    stock: 900, rating: 4.5, location: 'Indore', paymentTerms: '30 days credit', tag: 'Balanced',
  },
  {
    id: 'sup-b', name: 'Supplier B', company: 'Malwa Building Materials', material: 'cement',
    price: 340, deliveryDays: 7, reliability: 90, transportation: 900, minOrder: 200,
    stock: 1400, rating: 4.1, location: 'Bhopal', paymentTerms: 'Advance', tag: 'Lowest price',
  },
  {
    id: 'sup-c', name: 'Supplier C', company: 'Narmada Infra Supplies', material: 'cement',
    price: 360, deliveryDays: 2, reliability: 98, transportation: 2000, minOrder: 50,
    stock: 620, rating: 4.8, location: 'Ujjain', paymentTerms: '15 days credit', tag: 'Fastest',
  },
  {
    id: 'sup-d', name: 'Supplier D', company: 'Vindhya Steel House', material: 'steel',
    price: 62, deliveryDays: 4, reliability: 93, transportation: 2600, minOrder: 500,
    stock: 8000, rating: 4.4, location: 'Indore', paymentTerms: '30 days credit', tag: 'Balanced',
  },
  {
    id: 'sup-e', name: 'Supplier E', company: 'Satna Metal Depot', material: 'steel',
    price: 60, deliveryDays: 7, reliability: 88, transportation: 1800, minOrder: 1000,
    stock: 12000, rating: 4.0, location: 'Satna', paymentTerms: 'Advance', tag: 'Lowest price',
  },
  {
    id: 'sup-f', name: 'Supplier F', company: 'MP TMT Distributors', material: 'steel',
    price: 65, deliveryDays: 2, reliability: 97, transportation: 3200, minOrder: 500,
    stock: 4500, rating: 4.7, location: 'Bhopal', paymentTerms: '15 days credit', tag: 'Fastest',
  },
];

export const availableRecoveryMaterials = [
  {
    id: 'rec-a1', site: 'Site Alpha', project: 'Project Alpha', material: 'Cement', unit: 'bags',
    quantity: 100, grade: 'OPC 53 Grade', condition: 'Sealed bags', storage: 'Covered, dry store',
    ageDays: 34, distanceKm: 42, transportCost: 1200, contact: 'Ramesh Yadav', verified: true,
  },
  {
    id: 'rec-b1', site: 'Site Beta', project: 'Project Beta', material: 'Steel', unit: 'kg',
    quantity: 500, grade: 'TMT Fe500D, 12mm', condition: 'Unused, surface rust-free', storage: 'Raised yard, covered',
    ageDays: 21, distanceKm: 68, transportCost: 1900, contact: 'Imran Khan', verified: true,
  },
  {
    id: 'rec-g1', site: 'Site Gamma', project: 'Project Gamma', material: 'Sand', unit: 'tons',
    quantity: 10, grade: 'River Sand, Zone II', condition: 'Clean, dry', storage: 'Open yard with tarpaulin',
    ageDays: 12, distanceKm: 57, transportCost: 1500, contact: 'Sanjay Rao', verified: false,
  },
];

export const requiredRecoveryMaterials = [
  {
    id: 'req-d1', site: 'Site Delta', project: 'Project Delta', material: 'Cement', unit: 'bags',
    quantity: 80, grade: 'OPC 53 Grade', neededBy: '2026-12-12', maxPrice: 340, contact: 'Neha Verma',
  },
  {
    id: 'req-e1', site: 'Site Epsilon', project: 'Project Epsilon', material: 'Steel', unit: 'kg',
    quantity: 300, grade: 'TMT Fe500D, 12mm', neededBy: '2026-12-18', maxPrice: 63, contact: 'Rohan Patel',
  },
];

export const wasteRecords = [
  {
    id: 'wst-1', material: 'Cement', unit: 'bags', planned: 500, actual: 560, damaged: 14,
    unexplained: 46, costImpact: 21000, project: 'Project Beta',
    hypotheses: [
      { label: 'Estimation error', likelihood: 'Medium', note: 'Early-stage area rates may have under-estimated structural volume.' },
      { label: 'Storage damage', likelihood: 'Low', note: '14 bags recorded as moisture-damaged at the central store.' },
      { label: 'Excess usage', likelihood: 'Medium', note: 'Plaster thickness at two units exceeded the specified average.' },
      { label: 'Incorrect inventory records', likelihood: 'Low', note: 'Two inward entries were reconciled manually.' },
    ],
  },
  {
    id: 'wst-2', material: 'Steel', unit: 'kg', planned: 2000, actual: 1900, damaged: 0,
    unexplained: 30, costImpact: 1920, project: 'Project Beta',
    hypotheses: [
      { label: 'Cutting optimisation', likelihood: 'High', note: 'Bar-bending schedule reuse may have reduced offcuts.' },
      { label: 'Incorrect inventory records', likelihood: 'Medium', note: 'Opening stock at site was not fully tagged.' },
    ],
  },
  {
    id: 'wst-3', material: 'Sand', unit: 'tons', planned: 100, actual: 96, damaged: 1,
    unexplained: 3, costImpact: 4500, project: 'Project Beta',
    hypotheses: [
      { label: 'Moisture variation', likelihood: 'High', note: 'Volume-to-weight conversion changed with monsoon moisture.' },
      { label: 'Measurement variance', likelihood: 'Medium', note: 'Truck receipts used rounded tonnage.' },
    ],
  },
  {
    id: 'wst-4', material: 'Aggregate', unit: 'tons', planned: 160, actual: 168, damaged: 2,
    unexplained: 6, costImpact: 6600, project: 'Project Alpha',
    hypotheses: [
      { label: 'Excess usage', likelihood: 'Medium', note: 'Base consolidation required additional material at two pockets.' },
      { label: 'Incorrect inventory records', likelihood: 'Low', note: 'Stockpile volume measured by eye during peak activity.' },
    ],
  },
  {
    id: 'wst-5', material: 'Bricks', unit: 'nos', planned: 20000, actual: 18800, damaged: 400,
    unexplained: 800, costImpact: 7200, project: 'Project Alpha',
    hypotheses: [
      { label: 'Breakage in handling', likelihood: 'High', note: 'Chute unloading caused edge breakage in one consignment.' },
      { label: 'Incorrect inventory records', likelihood: 'Medium', note: 'Site-level issue slips were incomplete for four days.' },
    ],
  },
];

export const decisionRecommendations = [
  {
    id: 'rec-001',
    title: 'Purchase 580 bags of cement',
    agent: 'Material Estimation Agent',
    type: 'Procurement',
    explanation:
      'Project Beta requires 600 bags at the current work stage and only 20 bags are available. The estimated shortfall is 580 bags after accounting for committed allocations.',
    supportingData: ['Required: 600 bags', 'Available: 20 bags', 'Historical baseline: 0.24 bags/sq. ft.', 'Comparable projects: Alpha, Zeta'],
    confidence: 94,
    risk: 'Medium',
    assumptions: ['Area-based rate is preliminary', 'No new BOQ revision before approval', 'Site storage acceptance is available'],
    impact: '₹2.03 L estimated purchase value',
    status: 'pending',
    created: '2026-12-02 10:35',
  },
  {
    id: 'rec-002',
    title: 'Transfer 80 bags of cement from Site Alpha to Site Delta',
    agent: 'Material Recovery Agent',
    type: 'Recovery',
    explanation:
      'Site Alpha holds 100 surplus sealed cement bags. Site Delta needs 80 bags within 10 days. Distance is 42 km and the quality profile is compatible.',
    supportingData: ['Available: 100 bags', 'Required: 80 bags', 'Match confidence: 94%', 'Transport cost: ₹1,200'],
    confidence: 94,
    risk: 'Low',
    assumptions: ['Cement is stored dry and sealed', 'Quality verification passes before dispatch', 'Site Delta can accept delivery within 48 hours'],
    impact: 'Avoids ₹28,000 of new purchase',
    savings: 28000,
    recovery: {
      matchId: 'rec-a1-req-d1',
      source: { id: 'rec-a1', site: 'Site Alpha', material: 'Cement' },
      destination: { id: 'req-d1', site: 'Site Delta' },
      material: 'Cement',
      unit: 'bags',
      quantity: 80,
      transportCost: 1200,
    },
    status: 'pending',
    created: '2026-12-02 10:34',
  },
  {
    id: 'rec-003',
    title: 'Investigate unusual cement consumption at Project Beta',
    agent: 'Waste Intelligence Agent',
    type: 'Waste',
    explanation:
      'Actual cement consumption is 560 bags against a planned 500 bags, a 12% variance. The cause is currently unknown and requires site-level verification.',
    supportingData: ['Planned: 500 bags', 'Actual: 560 bags', 'Difference: 60 bags', 'Damaged: 14 bags', 'Unexplained: 46 bags'],
    confidence: 81,
    risk: 'High',
    assumptions: ['Inventory issue records are complete', 'Damage register is up to date', 'No unauthorised transfer has occurred'],
    impact: 'Potentially ₹21,000 cost exposure',
    status: 'pending',
    created: '2026-12-01 16:10',
  },
  {
    id: 'rec-004',
    title: 'Select Supplier C for urgent cement replenishment',
    agent: 'Procurement Optimization Agent',
    type: 'Supplier',
    explanation:
      'Supplier C scores highest on the weighted decision model once delivery risk and reliability are considered, despite a ₹20/bag premium over the cheapest offer.',
    supportingData: ['Price: ₹360/bag', 'Delivery: 2 days', 'Reliability: 98%', 'Weighted score: 91/100'],
    confidence: 88,
    risk: 'Medium',
    assumptions: ['Delivery within 2 days is achievable', 'Required quantity is within available stock', 'Transport cost estimate is valid for the route'],
    impact: '₹2.09 L total estimated cost',
    status: 'pending',
    created: '2026-12-01 11:45',
  },
  {
    id: 'rec-005',
    title: 'Reuse 500 kg surplus steel from Site Beta',
    agent: 'Material Recovery Agent',
    type: 'Recovery',
    explanation:
      'Site Beta has 500 kg of unused Fe500D steel. Site Epsilon requires 300 kg. A partial transfer preserves 200 kg for future demand.',
    supportingData: ['Available: 500 kg', 'Required: 300 kg', 'Match confidence: 88%', 'Distance: 68 km'],
    confidence: 88,
    risk: 'Low',
    assumptions: ['Steel has no surface corrosion', 'Cut lengths meet Site Epsilon requirements', 'Transport can be pooled with an existing trip'],
    impact: 'Avoids ₹19,200 of new purchase',
    savings: 19200,
    recovery: {
      matchId: 'rec-b1-req-e1',
      source: { id: 'rec-b1', site: 'Site Beta', material: 'Steel' },
      destination: { id: 'req-e1', site: 'Site Epsilon' },
      material: 'Steel',
      unit: 'kg',
      quantity: 300,
      transportCost: 1900,
    },
    status: 'pending',
    created: '2026-11-30 09:20',
  },
];

export const agents = [
  {
    id: 'agent-historical', name: 'Historical Intelligence Agent',
    short: 'Historical Intelligence',
    description: 'Mines completed project records to establish material consumption baselines by area, structure and activity.',
    status: 'Active', lastExecution: 'Today, 10:31', runs: 48, successRate: 96, icon: 'history', tone: 'blue',
  },
  {
    id: 'agent-estimation', name: 'Material Estimation Agent',
    short: 'Material Estimation',
    description: 'Combines historical rates with BOQ and project dimensions to forecast material requirements.',
    status: 'Active', lastExecution: 'Today, 10:32', runs: 63, successRate: 94, icon: 'calculator', tone: 'indigo',
  },
  {
    id: 'agent-procurement', name: 'Procurement Optimization Agent',
    short: 'Procurement Optimization',
    description: 'Compares supplier price, delivery reliability and logistics to recommend purchase strategies.',
    status: 'Active', lastExecution: 'Today, 10:33', runs: 39, successRate: 91, icon: 'truck', tone: 'amber',
  },
  {
    id: 'agent-recovery', name: 'Material Recovery Agent',
    short: 'Material Recovery',
    description: 'Matches surplus materials between sites using grade, condition, distance and urgency.',
    status: 'Active', lastExecution: 'Today, 10:34', runs: 31, successRate: 93, icon: 'recycle', tone: 'green',
  },
  {
    id: 'agent-waste', name: 'Waste Intelligence Agent',
    short: 'Waste Intelligence',
    description: 'Detects variance between planned and actual consumption and ranks possible explanations for review.',
    status: 'Monitoring', lastExecution: 'Today, 10:35', runs: 44, successRate: 89, icon: 'scan', tone: 'red',
  },
];

export const workflowSteps = [
  { id: 1, name: 'Historical Intelligence', description: 'Analyse completed projects and consumption rates' },
  { id: 2, name: 'Material Estimation', description: 'Generate requirement forecast from dimensions and BOQ' },
  { id: 3, name: 'Inventory Analysis', description: 'Compare requirement with available stock' },
  { id: 4, name: 'Procurement Optimization', description: 'Recommend supplier and purchase quantity' },
  { id: 5, name: 'Material Recovery', description: 'Match surplus inventory across sites' },
  { id: 6, name: 'Waste Intelligence', description: 'Flag unusual consumption and possible loss' },
  { id: 7, name: 'Human Decision', description: 'Review evidence and approve, reject or request review' },
];

export const agentTimeline = [
  { time: '10:30', title: 'Historical Intelligence Agent activated', detail: '3 completed projects loaded · 2,200 sq. ft. weighted sample', status: 'done' },
  { time: '10:31', title: 'Previous projects analysed', detail: 'Consumption rates derived for cement, steel, sand and masonry', status: 'done' },
  { time: '10:32', title: 'Material estimation generated', detail: 'Project Beta baseline: 600 cement bags · 2,250 kg steel', status: 'done' },
  { time: '10:33', title: 'Inventory checked', detail: '20 bags cement · 200 kg steel · 10 tons sand available', status: 'done' },
  { time: '10:34', title: 'Recovery opportunities identified', detail: '1 cement match and 1 steel match found across sites', status: 'done' },
  { time: '10:35', title: 'Recommendation generated', detail: 'Purchase 580 bags · transfer 80 bags · investigate variance', status: 'active' },
];

export const activityFeed = [
  { id: 1, icon: 'folder', tone: 'blue', title: 'Project Beta material plan updated', detail: 'Riya Sharma revised the cement requirement to 600 bags', time: '28 min ago' },
  { id: 2, icon: 'sparkles', tone: 'violet', title: 'AI recommendation generated', detail: 'Transfer 80 cement bags from Site Alpha to Site Delta', time: '1 hr ago' },
  { id: 3, icon: 'shield', tone: 'green', title: 'Recommendation approved', detail: '500 kg steel reuse approved by Aarav Mehta', time: '3 hrs ago' },
  { id: 4, icon: 'alert', tone: 'amber', title: 'Stock below reorder level', detail: 'Cement at Central Store is at 25% of reorder threshold', time: '5 hrs ago' },
  { id: 5, icon: 'upload', tone: 'blue', title: 'BOQ uploaded', detail: 'Project Gamma BOQ v2 processed · 42 line items', time: 'Yesterday' },
];

export const notifications = [
  { id: 1, title: 'Cement shortage predicted', detail: 'Project Beta may fall short by 580 bags this cycle.', time: '20 min ago', read: false, tone: 'danger' },
  { id: 2, title: 'New recovery match', detail: 'Site Alpha cement is a 94% match for Site Delta.', time: '1 hr ago', read: false, tone: 'success' },
  { id: 3, title: 'Approval pending', detail: '3 AI recommendations are waiting for human review.', time: '2 hrs ago', read: false, tone: 'warning' },
  { id: 4, title: 'Supplier quote received', detail: 'Narmada Infra Supplies updated its delivery window.', time: 'Yesterday', read: true, tone: 'info' },
];

export const shortageAlerts = [
  { material: 'Cement', project: 'Project Beta', needed: 600, available: 20, unit: 'bags', severity: 'Critical', eta: '4 days' },
  { material: 'Steel', project: 'Project Epsilon', needed: 2200, available: 200, unit: 'kg', severity: 'High', eta: '7 days' },
  { material: 'Sand', project: 'Project Gamma', needed: 110, available: 10, unit: 'tons', severity: 'Medium', eta: '9 days' },
];

export const pendingApprovals = decisionRecommendations
  .filter((r) => r.status === 'pending')
  .slice(0, 3)
  .map((r) => ({ id: r.id, title: r.title, agent: r.agent, risk: r.risk, confidence: r.confidence }));

export const reportData = {
  savingsByMonth: [
    { month: 'Jul', savings: 22, avoided: 12 },
    { month: 'Aug', savings: 28, avoided: 15 },
    { month: 'Sep', savings: 34, avoided: 19 },
    { month: 'Oct', savings: 31, avoided: 17 },
    { month: 'Nov', savings: 42, avoided: 24 },
    { month: 'Dec', savings: 48, avoided: 27 },
  ],
  purchaseHistory: [
    { id: 'PO-2041', date: '2026-11-24', supplier: 'Shree Cement Traders', material: 'Cement', quantity: '240 bags', amount: 85400, status: 'Delivered' },
    { id: 'PO-2038', date: '2026-11-18', supplier: 'Vindhya Steel House', material: 'Steel', quantity: '1,500 kg', amount: 93000, status: 'Delivered' },
    { id: 'PO-2033', date: '2026-11-09', supplier: 'Narmada Infra Supplies', material: 'Cement', quantity: '180 bags', amount: 64800, status: 'Partial' },
    { id: 'PO-2029', date: '2026-10-30', supplier: 'Malwa Quarry', material: 'Aggregate', quantity: '60 tons', amount: 66000, status: 'Delivered' },
    { id: 'PO-2022', date: '2026-10-14', supplier: 'Bhopal Brick Works', material: 'Bricks', quantity: '8,000 nos', amount: 72000, status: 'Delivered' },
  ],
  consumptionByMaterial: [
    { name: 'Cement', value: 38, color: '#2563EB' },
    { name: 'Steel', value: 27, color: '#0EA5E9' },
    { name: 'Sand', value: 16, color: '#F59E0B' },
    { name: 'Aggregate', value: 12, color: '#16A34A' },
    { name: 'Bricks', value: 7, color: '#8B5CF6' },
  ],
  recoverySummary: [
    { month: 'Jul', transfers: 2, value: 18 },
    { month: 'Aug', transfers: 3, value: 26 },
    { month: 'Sep', transfers: 4, value: 31 },
    { month: 'Oct', transfers: 3, value: 23 },
    { month: 'Nov', transfers: 5, value: 39 },
    { month: 'Dec', transfers: 4, value: 34 },
  ],
  projectPerformance: [
    { name: 'Alpha', planned: 100, actual: 96 },
    { name: 'Zeta', planned: 100, actual: 89 },
    { name: 'Beta', planned: 100, actual: 92 },
    { name: 'Gamma', planned: 100, actual: 87 },
    { name: 'Delta', planned: 100, actual: 93 },
    { name: 'Epsilon', planned: 100, actual: 85 },
  ],
  wasteTrend: [
    { month: 'Jul', waste: 7.4, target: 6 },
    { month: 'Aug', waste: 6.8, target: 6 },
    { month: 'Sep', waste: 7.9, target: 6 },
    { month: 'Oct', waste: 6.1, target: 6 },
    { month: 'Nov', waste: 5.4, target: 6 },
    { month: 'Dec', waste: 4.6, target: 6 },
  ],
  purchaseStatus: [
    { name: 'Delivered', value: 18, color: '#16A34A' },
    { name: 'In transit', value: 5, color: '#2563EB' },
    { name: 'Partial', value: 3, color: '#F59E0B' },
    { name: 'Pending', value: 4, color: '#94A3B8' },
  ],
};

export const defaultSettings = {
  profile: {
    name: demoUser.name,
    email: demoUser.email,
    phone: demoUser.phone,
    role: demoUser.role,
  },
  company: {
    name: company.legalName,
    gst: company.gst,
    address: company.address,
    website: 'www.buildcycle.ai',
  },
  notifications: {
    emailAlerts: true,
    shortageAlerts: true,
    recoveryMatches: true,
    approvalRequests: true,
    weeklyDigest: false,
    smsAlerts: false,
  },
  preferences: {
    currency: 'INR',
    units: 'metric',
    theme: 'light',
    compactTables: false,
    defaultProject: 'Project Beta',
    autoRefresh: true,
  },
};

export const notify = {
  success: 'success',
  error: 'error',
  info: 'info',
  warning: 'warning',
};
