import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { defaultSettings, demoUser, notifications as initialNotifications } from '../data/mockData';
import { createDemoDataset, applyDemoAction, DEMO_DATA_ORIGIN } from '../data/demoDataset';
import { api, API_BASE_URL, IS_LOCALHOST_API_IN_PROD } from '../services/api';
import { normalizeActivities, normalizeEvidenceDetail } from '../utils/adapters';
import { extractDbMetadata, formatDbStatus } from '../utils/dbStatus';
import { SESSION_STATES, enterTransitionMode, performLogin } from '../utils/authSession';
import { agentCompleteness } from '../utils/agentStatus';

const PREFS_KEY = 'buildcycle.ui.prefs.v1';
const MODE_KEY = 'buildcycle.mode.v1';
const SESSION_TOKEN_KEY = 'buildcycle.sessionToken';
const DEMO_AUTH_MODE = 'demo-local';
const LIVE_AUTH_MODE = 'backend-session';

const AppContext = createContext(null);

function loadMode() {
  try {
    return localStorage.getItem(MODE_KEY) === 'demo' ? 'demo' : 'live';
  } catch {
    return 'live';
  }
}

function loadPrefs() {
  try {
    const raw = localStorage.getItem(PREFS_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object') return null;
    const mergeSection = (defaults, value) => ({
      ...defaults,
      ...(value && typeof value === 'object' && !Array.isArray(value) ? value : {}),
    });
    return {
      selectedProjectId: parsed.selectedProjectId || 'prj-beta',
      user: mergeSection(demoUser, parsed.user),
      notifications: Array.isArray(parsed.notifications) ? parsed.notifications : initialNotifications,
      settings: {
        ...defaultSettings,
        ...(parsed.settings || {}),
        profile: mergeSection(defaultSettings.profile, parsed.settings?.profile),
        company: mergeSection(defaultSettings.company, parsed.settings?.company),
        notifications: mergeSection(defaultSettings.notifications, parsed.settings?.notifications),
        preferences: mergeSection(defaultSettings.preferences, parsed.settings?.preferences),
      },
    };
  } catch {
    return null;
  }
}

const EMPTY_WORKSPACE = {
  projects: [],
  inventory: [],
  recommendations: [],
  availableRecovery: [],
  requiredRecovery: [],
  recoveryMatches: [],
  recoveryTransfers: [],
  suppliers: [],
  equipmentQuotations: [],
  wasteRecords: [],
  wasteIntelligence: null,
  projectRisk: null,
  constructionMemory: null,
  activities: [],
  agents: [],
  agentRuns: [],
  agentRunDetails: [],
  latestWorkflowResult: null,
  reports: null,
};

export function AppProvider({ children }) {
  const prefs = useMemo(() => loadPrefs(), []);
  const [mode, setMode] = useState(loadMode);
  const demoMode = mode === 'demo';

  const [projects, setProjects] = useState([]);
  const [inventory, setInventory] = useState([]);
  const [recommendations, setRecommendations] = useState([]);
  const [availableRecovery, setAvailableRecovery] = useState([]);
  const [requiredRecovery, setRequiredRecovery] = useState([]);
  const [recoveryMatches, setRecoveryMatches] = useState([]);
  const [recoveryTransfers, setRecoveryTransfers] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [equipmentQuotations, setEquipmentQuotations] = useState([]);
  const [wasteRecords, setWasteRecords] = useState([]);
  const [wasteIntelligence, setWasteIntelligence] = useState(null);
  const [projectRisk, setProjectRisk] = useState(null);
  const [constructionMemory, setConstructionMemory] = useState(null);
  const [activities, setActivities] = useState([]);
  const [agents, setAgents] = useState([]);
  const [agentRuns, setAgentRuns] = useState([]);
  const [agentRunDetails, setAgentRunDetails] = useState([]);
  const [latestWorkflowResult, setLatestWorkflowResult] = useState(null);
  const [reports, setReports] = useState(null);
  const [dbPath, setDbPath] = useState('');
  const [dbBackend, setDbBackend] = useState('');
  const [dbName, setDbName] = useState('');

  const [loading, setLoading] = useState(true);
  const [backendConnected, setBackendConnected] = useState(false);
  const [connectionState, setConnectionState] = useState('CONNECTING');
  const [apiError, setApiError] = useState(null);
  const [settingsOrigin, setSettingsOrigin] = useState('LOCAL');
  const [settingsPersisted, setSettingsPersisted] = useState(false);
  const [authenticationEnforced, setAuthenticationEnforced] = useState(null);

  const [notifications, setNotifications] = useState(prefs?.notifications || initialNotifications);
  const [settings, setSettings] = useState(prefs?.settings || defaultSettings);
  const [userState, setUserState] = useState(prefs?.user || demoUser);
  const [selectedProjectId, setSelectedProjectId] = useState(prefs?.selectedProjectId || 'prj-beta');
  const [toasts, setToasts] = useState([]);
  const [token, setToken] = useState(() => {
    try { return localStorage.getItem(SESSION_TOKEN_KEY) || null; } catch { return null; }
  });
  const [transitionSession, setTransitionSession] = useState(() => {
    try { return localStorage.getItem('buildcycle.transitionSession') === '1'; } catch { return false; }
  });
  const [isAuthenticated, setIsAuthenticated] = useState(() => {
    try {
      return Boolean(
        localStorage.getItem(SESSION_TOKEN_KEY) ||
        localStorage.getItem('buildcycle.demoSession') ||
        localStorage.getItem('buildcycle.transitionSession'),
      );
    } catch {
      return false;
    }
  });

  const demoStateRef = useRef(null);
  const actionSeqRef = useRef(0);

  useEffect(() => {
    try {
      localStorage.setItem(MODE_KEY, mode);
    } catch {
      // Ignore storage quota errors
    }
  }, [mode]);

  useEffect(() => {
    try {
      localStorage.setItem(
        PREFS_KEY,
        JSON.stringify({ selectedProjectId, settings, user: userState, notifications }),
      );
    } catch {
      // Ignore storage quota errors
    }
  }, [selectedProjectId, settings, userState, notifications]);

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const addToast = useCallback((type, title, message) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    setToasts((prev) => [...prev, { id, type, title, message }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id));
    }, 4500);
  }, []);

  const addActivity = useCallback((item) => {
    setActivities((prev) => [
      {
        id: `act-${Date.now()}`,
        time: 'Just now',
        tone: 'blue',
        ...item,
      },
      ...prev.slice(0, 24),
    ]);
  }, []);

  const clearWorkspace = useCallback(() => {
    setProjects(EMPTY_WORKSPACE.projects);
    setInventory(EMPTY_WORKSPACE.inventory);
    setRecommendations(EMPTY_WORKSPACE.recommendations);
    setAvailableRecovery(EMPTY_WORKSPACE.availableRecovery);
    setRequiredRecovery(EMPTY_WORKSPACE.requiredRecovery);
    setRecoveryMatches(EMPTY_WORKSPACE.recoveryMatches);
    setRecoveryTransfers(EMPTY_WORKSPACE.recoveryTransfers);
    setSuppliers(EMPTY_WORKSPACE.suppliers);
    setEquipmentQuotations(EMPTY_WORKSPACE.equipmentQuotations);
    setWasteRecords(EMPTY_WORKSPACE.wasteRecords);
    setWasteIntelligence(null);
    setProjectRisk(null);
    setConstructionMemory(null);
    setActivities(EMPTY_WORKSPACE.activities);
    setAgents(EMPTY_WORKSPACE.agents);
    setAgentRuns(EMPTY_WORKSPACE.agentRuns);
    setAgentRunDetails(EMPTY_WORKSPACE.agentRunDetails);
    setLatestWorkflowResult(null);
    setReports(null);
    setDbBackend('');
    setDbName('');
    setDbPath('');
    setApiError(null);
  }, []);

  const hydrateFromBootstrap = useCallback((data) => {
    setProjects(data.projects || []);
    setInventory(data.materials || []);
    setRecommendations(data.recommendations || []);
    setAvailableRecovery(data.availableRecovery || []);
    setRequiredRecovery(data.requiredRecovery || []);
    setRecoveryMatches(data.recoveryMatches || []);
    setRecoveryTransfers(data.recoveryTransfers || []);
    setSuppliers(data.suppliers || []);
    setActivities(normalizeActivities(data.activities));
    setAgents(data.agents || []);
    setAgentRuns(data.agentRuns || []);
    setAgentRunDetails([]);
    const dbMeta = extractDbMetadata(data);
    setDbBackend(dbMeta.dbBackend);
    setDbName(dbMeta.dbName);
    setDbPath(dbMeta.dbPath);
    setSelectedProjectId((curr) => {
      const ids = (data.projects || []).map((p) => p.id);
      if (curr && ids.includes(curr)) return curr;
      const active = (data.projects || []).find((p) => p.status === 'active');
      return active?.id || ids[0] || '';
    });
  }, []);

  const hydrateDemoState = useCallback((ds) => {
    setProjects(ds.projects || []);
    setInventory(ds.inventory || []);
    setRecommendations(ds.recommendations || []);
    setAvailableRecovery(ds.availableRecovery || []);
    setRequiredRecovery(ds.requiredRecovery || []);
    setRecoveryMatches(ds.recoveryMatches || []);
    setRecoveryTransfers(ds.recoveryTransfers || []);
    setSuppliers(ds.suppliers || []);
    setEquipmentQuotations(ds.equipmentQuotations || []);
    setWasteRecords(ds.wasteRecords || []);
    setWasteIntelligence(ds.wasteIntelligence || null);
    setProjectRisk(ds.projectRisk || null);
    setConstructionMemory(ds.constructionMemory || null);
    setActivities(ds.activities || []);
    setAgents(ds.agents || []);
    setAgentRuns(ds.agentRuns || []);
    setAgentRunDetails(ds.agentRunDetails || []);
    setLatestWorkflowResult(ds.latestWorkflowResult || null);
    setReports(ds.reports || null);
    setDbBackend(ds.dbBackend || '');
    setDbName(ds.dbName || '');
    setDbPath(ds.dbPath || '');
    setSettings(ds.settings || defaultSettings);
    setSettingsOrigin('DEMO_SYNTHETIC');
    setSettingsPersisted(false);
    setSelectedProjectId(ds.selectedProjectId || ds.projects?.[0]?.id || '');
  }, []);

  const loadDemoWorkspace = useCallback(({ announce = false } = {}) => {
    const ds = createDemoDataset();
    demoStateRef.current = ds;
    clearWorkspace();
    hydrateDemoState(ds);
    setBackendConnected(false);
    setConnectionState('DEMO');
    setApiError(null);
    setLoading(false);
    if (announce) {
      addToast('info', 'Demo Mode active', 'Offline synthetic dataset restored. No backend requests will be made.');
    }
    return ds;
  }, [addToast, clearWorkspace, hydrateDemoState]);

  const runDemoAction = useCallback((action, payload = {}, options = {}) => {
    const current = demoStateRef.current || createDemoDataset();
    const outcome = applyDemoAction(current, action, payload);
    if (outcome.error) {
      const err = new Error(outcome.error.message);
      err.status = outcome.error.status;
      if (options.toastOnError !== false) {
        addToast('error', options.errorTitle || 'Demo action blocked', outcome.error.message);
      }
      throw err;
    }
    demoStateRef.current = outcome.state;
    hydrateDemoState(outcome.state);
    return outcome.result;
  }, [addToast, hydrateDemoState]);

  const refreshWorkspace = useCallback(async ({ silent = false } = {}) => {
    if (demoMode) {
      const current = demoStateRef.current || createDemoDataset();
      const outcome = applyDemoAction(current, 'refreshRecoveryMatches');
      demoStateRef.current = outcome.state;
      hydrateDemoState(outcome.state);
      setBackendConnected(false);
      setConnectionState('DEMO');
      setApiError(null);
      setLoading(false);
      return outcome.state;
    }
    if (!silent) setLoading(true);
    setConnectionState('CONNECTING');
    try {
      const [bootRes, wasteRes, supRes] = await Promise.all([
        api.workspace.bootstrap(),
        api.waste.analyse().catch((err) => {
          console.error('[Nexus Cycle] Failed to load waste analysis:', err);
          return { data: { records: [] } };
        }),
        api.suppliers.list().catch((err) => {
          console.error('[Nexus Cycle] Failed to load suppliers:', err);
          return { data: { equipmentQuotations: [] } };
        }),
      ]);
      const bootstrapData = bootRes.data || {};
      let dbMeta = extractDbMetadata(bootstrapData);
      if (!dbMeta.dbBackend) {
        const healthRes = await api.health().catch((err) => {
          console.error('[Nexus Cycle] Failed to load backend health:', err);
          return null;
        });
        dbMeta = extractDbMetadata(healthRes?.data || {});
      }
      const mergedData = { ...bootstrapData, ...dbMeta };
      hydrateFromBootstrap(mergedData);
      setWasteRecords(wasteRes.data?.records || []);
      // Specialist results are derived from a specific workspace snapshot. Clear
      // them whenever the snapshot is refreshed so pages cannot show a stale
      // Project Risk or Construction Memory analysis against new backend data.
      setWasteIntelligence(null);
      setProjectRisk(null);
      setConstructionMemory(null);
      setEquipmentQuotations(supRes.data?.equipmentQuotations || []);
      const hasRecords = (mergedData.projects || []).length > 0
        || (mergedData.materials || []).length > 0
        || (mergedData.recommendations || []).length > 0;
      setBackendConnected(true);
      setConnectionState(hasRecords ? 'CONNECTED' : 'EMPTY_DATA');
      setApiError(null);
      api.reports.get()
        .then((res) => setReports(res.data))
        .catch((err) => { console.error('[Nexus Cycle] Failed to load reports:', err); setReports(null); });
      api.settings.get()
        .then((res) => {
          if (res.data?.settings) setSettings((prev) => ({ ...prev, ...res.data.settings }));
          setSettingsOrigin('LIVE_BACKEND');
          setSettingsPersisted(Boolean(res.data?.persisted));
          if (typeof res.data?.authenticationEnforced === 'boolean') {
            setAuthenticationEnforced(res.data.authenticationEnforced);
          }
        })
        .catch((err) => { console.error('[Nexus Cycle] Failed to load settings:', err); });
      return mergedData;
    } catch (err) {
      const configHint = IS_LOCALHOST_API_IN_PROD
        ? `Frontend is pointing to ${API_BASE_URL} in production. Set VITE_API_BASE_URL to your Render backend URL and redeploy.`
        : err.message || 'Unable to reach Nexus Cycle FastAPI backend';
      console.error('[Nexus Cycle] Workspace bootstrap failed:', configHint, err);
      setBackendConnected(false);
      setConnectionState('DISCONNECTED');
      setDbBackend('');
      setDbName('');
      setDbPath('');
      setReports(null);
      setApiError(configHint);
      if (!silent) {
        addToast('error', 'Backend connection failed', configHint);
      }
      throw err;
    } finally {
      if (!silent) setLoading(false);
    }
  }, [addToast, demoMode, hydrateFromBootstrap, hydrateDemoState]);

  useEffect(() => {
    if (demoMode) {
      loadDemoWorkspace();
    } else {
      refreshWorkspace().catch((err) => {
        console.error('[Nexus Cycle] Initial workspace connection failed:', err?.message || err);
      });
    }
  }, [demoMode, loadDemoWorkspace, refreshWorkspace]);

  const switchMode = useCallback((nextMode) => {
    const target = nextMode === 'demo' ? 'demo' : 'live';
    if (target === mode) return;
    // Clear all workspace state before switching so demo and live records never mix.
    demoStateRef.current = null;
    clearWorkspace();
    setMode(target);
    if (target === 'demo') {
      loadDemoWorkspace({ announce: true });
    } else {
      setConnectionState('CONNECTING');
      setLoading(true);
      refreshWorkspace().catch(() => {});
    }
  }, [clearWorkspace, loadDemoWorkspace, mode, refreshWorkspace]);

  const createProject = useCallback(async (payload) => {
    if (demoMode) {
      const res = await runDemoAction('createProject', payload);
      setSelectedProjectId(res.project.id);
      addToast('success', 'Simulated project created', `${res.project.name} (${res.project.code}) added to Demo Mode dataset.`);
      return res.project;
    }
    try {
      const res = await api.projects.create(payload);
      const project = res.data.project;
      await refreshWorkspace({ silent: true });
      setSelectedProjectId(project.id);
      addToast('success', 'Project saved to backend', `${project.name} (${project.code}) created.`);
      return project;
    } catch (err) {
      addToast('error', 'Failed to create project', err.message);
      throw err;
    }
  }, [addToast, demoMode, refreshWorkspace, runDemoAction]);

  const updateProject = useCallback(async (id, updates) => {
    if (demoMode) {
      const res = await runDemoAction('updateProject', { id, updates });
      addToast('success', 'Simulated project updated', `${res.project.name} changed in Demo Mode dataset.`);
      return res.project;
    }
    try {
      const res = await api.projects.update(id, updates);
      await refreshWorkspace({ silent: true });
      addToast('success', 'Project updated', `${res.data.project.name} saved in backend.`);
      return res.data.project;
    } catch (err) {
      addToast('error', 'Failed to update project', err.message);
      throw err;
    }
  }, [addToast, demoMode, refreshWorkspace, runDemoAction]);

  const recordProjectLeftover = useCallback(async (projectId, payload) => {
    if (demoMode) {
      const res = await runDemoAction('recordProjectLeftover', { projectId, payload });
      addToast('success', 'Simulated leftover recorded', `${res.lotIds.length} demo lot(s) added to recovery pool.`);
      return res;
    }
    try {
      const res = await api.projects.recordLeftover(projectId, payload);
      await refreshWorkspace({ silent: true });
      addToast(
        'success',
        'Leftover inventory recorded',
        `${res.data.lotIds?.length || 0} leftover lot(s) persisted & linked in backend.`,
      );
      return res.data;
    } catch (err) {
      addToast('error', 'Failed to record leftover', err.message);
      throw err;
    }
  }, [addToast, demoMode, refreshWorkspace, runDemoAction]);

  const recordProjectMaterial = useCallback(async (projectId, material) => {
    const normalized = {
      name: material.name,
      unit: material.unit || 'bags',
      grade: material.grade || 'Standard',
      required: Number(material.required) || 0,
      available: Number(material.available) || 0,
      purchased: Number(material.purchased) || 0,
      reserved: Number(material.reserved) || 0,
      incoming: Number(material.incoming) || 0,
      consumed: Number(material.consumed) || 0,
      leftover: Number(material.leftover) || 0,
      rate: Number(material.rate) || 0,
    };
    if (demoMode) {
      const res = await runDemoAction('recordProjectMaterial', { projectId, material: normalized });
      addToast('success', 'Simulated material linked', `${res.material.name} added to project in Demo Mode.`);
      return res.material;
    }
    const res = await api.materials.create({ projectId, ...normalized });
    await refreshWorkspace({ silent: true });
    return res.data.material;
  }, [demoMode, refreshWorkspace, runDemoAction, addToast]);

  const addInventoryMaterial = useCallback(async (material) => {
    const normalized = {
      projectId: material.projectId || selectedProjectId || null,
      name: material.name,
      category: material.category || 'General',
      unit: material.unit || 'bags',
      grade: material.grade || 'Standard',
      supplier: material.supplier || 'Direct Purchase',
      location: material.location || 'Central Store',
      purchased: Number(material.purchased ?? material.available ?? 0),
      available: Number(material.available) || 0,
      reserved: Number(material.reserved) || 0,
      incoming: Number(material.incoming) || 0,
      consumed: Number(material.consumed) || 0,
      leftover: Number(material.leftover) || 0,
      required: Number(material.required) || 0,
      rate: Number(material.rate) || 0,
    };
    if (demoMode) {
      const res = await runDemoAction('addInventoryMaterial', { material: normalized });
      addToast('success', 'Simulated material added', `${res.material.name} added to Demo Mode inventory.`);
      return res.material;
    }
    try {
      const res = await api.materials.create(normalized);
      await refreshWorkspace({ silent: true });
      addToast('success', 'Material added', `${res.data.material.name} persisted in backend.`);
      return res.data.material;
    } catch (err) {
      addToast('error', 'Failed to add material', err.message);
      throw err;
    }
  }, [addToast, demoMode, refreshWorkspace, runDemoAction, selectedProjectId]);

  const updateInventory = useCallback(async (id, updates, options = {}) => {
    if (demoMode) {
      const res = await runDemoAction('updateInventory', { id, updates });
      if (!options.silent) {
        addToast('success', 'Simulated inventory update', `${res.material.name} adjusted in Demo Mode.`);
      }
      return res.material;
    }
    try {
      const res = await api.materials.updateInventory(id, updates);
      await refreshWorkspace({ silent: true });
      if (!options.silent) {
        addToast('success', 'Inventory updated', `${res.data.material.name} adjusted in backend.`);
      }
      return res.data.material;
    } catch (err) {
      addToast('error', 'Inventory update failed', err.message);
      throw err;
    }
  }, [addToast, demoMode, refreshWorkspace, runDemoAction]);

  const calculateMaterials = useCallback(async (payload) => {
    if (demoMode) return runDemoAction('calculateMaterials', payload, { toastOnError: false });
    const res = await api.materials.calculate(payload);
    return res.data;
  }, [demoMode, runDemoAction]);

  const verifyRecoveryItem = useCallback(async (itemId, payload) => {
    if (demoMode) {
      const res = await runDemoAction('verifyRecoveryItem', { itemId, payload });
      addToast('success', 'Simulated verification stored', `Demo T1/T2 records for ${res.item.material}.`);
      return res;
    }
    try {
      const res = await api.recovery.verifyItem(itemId, payload);
      await refreshWorkspace({ silent: true });
      addToast(
        'success',
        'Verification evidence stored',
        `T1/T2 records persisted in backend for ${res.data.item.material}.`,
      );
      return res.data;
    } catch (err) {
      addToast('error', 'Verification failed', err.message);
      throw err;
    }
  }, [addToast, demoMode, refreshWorkspace, runDemoAction]);

  const decideRecoveryMatch = useCallback(async (match, decision, notify = true) => {
    if (demoMode) {
      const res = await runDemoAction('decideRecoveryMatch', { matchId: match.id, match, decision });
      if (notify) {
        addToast(
          decision === 'approved' ? 'success' : 'info',
          decision === 'approved' ? 'Simulated transfer approved' : 'Simulated match rejected',
          decision === 'approved'
            ? `${match.quantity} ${match.unit} ${match.material} transfer recorded in Demo Mode (${res.transferId}).`
            : 'Demo match marked rejected.',
        );
      }
      return res;
    }
    try {
      const res = await api.recovery.decideMatch(match.id, {
        decision,
        note: `${decision} from recovery workflow`,
      });
      await refreshWorkspace({ silent: true });
      if (notify) {
        addToast(
          decision === 'approved' ? 'success' : 'info',
          decision === 'approved' ? 'Surplus transfer approved' : 'Recovery match rejected',
          decision === 'approved'
            ? `${match.quantity} ${match.unit} ${match.material} transfer persisted (${res.data.transferId}).`
            : 'Match rejected in backend audit log.',
        );
      }
      return res.data;
    } catch (err) {
      if (err.status === 409) {
        addToast('error', 'Safety Gate Blocked (409)', err.message);
      } else {
        addToast('error', 'Transfer decision failed', err.message);
      }
      throw err;
    }
  }, [addToast, demoMode, refreshWorkspace, runDemoAction]);

  const compareSuppliers = useCallback(async (payload) => {
    if (demoMode) return runDemoAction('compareSuppliers', payload, { toastOnError: false });
    const res = await api.suppliers.compare(payload);
    return res.data;
  }, [demoMode, runDemoAction]);

  const addRecommendation = useCallback(async (recommendation) => {
    if (demoMode) {
      const res = await runDemoAction('addRecommendation', { recommendation });
      addToast('success', 'Simulated approval requested', `${res.recommendation.title} added to Demo Decision Center.`);
      return res.recommendation;
    }
    try {
      const res = await api.recommendations.create(recommendation);
      await refreshWorkspace({ silent: true });
      addToast('success', 'Approval requested', 'Recommendation stored in Decision Center.');
      return res.data.recommendation;
    } catch (err) {
      addToast('error', 'Failed to create recommendation', err.message);
      throw err;
    }
  }, [addToast, demoMode, refreshWorkspace, runDemoAction]);

  const decideRecommendation = useCallback(async (id, decision, note = '') => {
    if (demoMode) {
      const res = await runDemoAction('decideRecommendation', { id, decision, note });
      addToast(
        decision === 'approved' ? 'success' : 'info',
        `Demo recommendation ${decision}`,
        res.recommendation.title,
      );
      return res.recommendation;
    }
    try {
      const res = await api.recommendations.decide(id, { decision, note });
      await refreshWorkspace({ silent: true });
      addToast(
        decision === 'approved' ? 'success' : 'info',
        `Recommendation ${decision}`,
        res.data.recommendation.title,
      );
      return res.data.recommendation;
    } catch (err) {
      if (err.status === 409) {
        addToast('error', 'Safety Gate Blocked (409)', err.message);
      } else {
        addToast('error', 'Decision failed', err.message);
      }
      throw err;
    }
  }, [addToast, demoMode, refreshWorkspace, runDemoAction]);

  const runAgentWorkflow = useCallback(async (payload = {}) => {
    if (demoMode) {
      const result = await runDemoAction('runAgentWorkflow', payload);
      addToast(
        'info',
        'Simulated 8-agent workflow completed',
        'Offline Demo Mode dataset — no production action is authorised.',
      );
      return result;
    }
    try {
      const res = await api.workflows.run(payload);
      setLatestWorkflowResult(res.data);
      setAgentRunDetails(res.data.agentRunDetails || []);
      await refreshWorkspace({ silent: true });
      const rec = res.data.recommendation;
      const tier = rec?.option_assessments?.[0]?.tier || 'UNVERIFIED';
      const completeness = agentCompleteness(rec);
      const statusSummary = completeness.isComplete
        ? `${completeness.reported}/${completeness.total} agents COMPLETE`
        : `${completeness.reported}/${completeness.total} reported · ${completeness.missing.length} missing · ${completeness.nonComplete.length} non-COMPLETE`;
      addToast(
        completeness.isComplete && tier === 'CLEARED' ? 'success' : 'info',
        `8-Agent Workflow: ${rec?.decision || 'Completed'}`,
        `Tier: ${tier} · ${statusSummary} · ${res.data.agentRuns?.length || 0} run row(s) recorded.`,
      );
      return res.data;
    } catch (err) {
      addToast('error', 'Orchestrator run failed', err.message);
      throw err;
    }
  }, [addToast, demoMode, refreshWorkspace, runDemoAction]);

  const getEvidenceDetail = useCallback(async (evidenceId) => {
    if (demoMode) {
      return {
        evidence_id: evidenceId,
        evidence_tier: 'SYNTHETIC_DEMO',
        document_id: 'DEMO-DOCUMENT',
        excerpt: 'Simulated evidence record from the offline Demo Mode dataset. No production evidence was accessed.',
        simulated: true,
      };
    }
    const res = await api.evidence.get(evidenceId);
    return normalizeEvidenceDetail(res.data, evidenceId);
  }, [demoMode]);

  const getDocumentMeta = useCallback(async (documentId) => {
    if (demoMode) {
      return { document_id: documentId, simulated: true, note: 'Simulated Demo Mode document metadata' };
    }
    const res = await api.documents.get(documentId);
    return res.data.document;
  }, [demoMode]);

  const getHistoricalAnalysis = useCallback(async (payload) => {
    if (demoMode) return runDemoAction('getHistoricalAnalysis', payload, { toastOnError: false });
    const res = await api.historical.analyse(payload);
    return res.data;
  }, [demoMode, runDemoAction]);

  const getWasteAnalysis = useCallback(async (payload) => {
    if (demoMode) return runDemoAction('getWasteAnalysis', payload, { toastOnError: false });
    const res = await api.waste.analyse(payload);
    setWasteRecords(res.data.records || []);
    return res.data;
  }, [demoMode, runDemoAction]);

  const getWasteIntelligence = useCallback(async (projectIds) => {
    if (demoMode) {
      const res = await runDemoAction('getWasteIntelligence', { projectIds }, { toastOnError: false });
      setWasteIntelligence(res);
      return res;
    }
    const res = await api.waste.intelligence({ projectIds });
    const payload = res.data?.payload || {};
    const records = (payload.waste_records || []).map((r) => ({
      id: r.material_id,
      project: r.project_id,
      material: r.material_name,
      unit: r.unit,
      planned: r.planned_qty,
      actual: r.actual_qty,
      leftover: r.leftover_qty,
      variance: r.variance_pct,
      unexplained: r.unexplained_qty,
      costImpact: r.cost_impact,
      severity: r.severity,
      rootCause: r.root_cause,
      confidence: r.confidence,
      evidenceIds: r.evidence_ids,
    }));
    setWasteRecords(records);
    setWasteIntelligence(res.data);
    return res.data;
  }, [demoMode, runDemoAction]);

  const getProjectRisk = useCallback(async (projectIds, equipmentIds = []) => {
    if (demoMode) {
      const res = await runDemoAction('getProjectRisk', { projectIds, equipmentIds }, { toastOnError: false });
      setProjectRisk(res);
      return res;
    }
    const res = await api.risk.assess({ projectIds, equipmentIds });
    setProjectRisk(res.data);
    return res.data;
  }, [demoMode, runDemoAction]);

  const getConstructionMemory = useCallback(async (projectIds) => {
    if (demoMode) {
      const res = await runDemoAction('getConstructionMemory', { projectIds }, { toastOnError: false });
      setConstructionMemory(res);
      return res;
    }
    const res = await api.construction.memory({ projectIds });
    setConstructionMemory(res.data);
    return res.data;
  }, [demoMode, runDemoAction]);

  const getReports = useCallback(async () => {
    if (demoMode) return runDemoAction('getReports', {}, { toastOnError: false });
    const res = await api.reports.get();
    setReports(res.data);
    return res.data;
  }, [demoMode, runDemoAction]);

  const markNotificationRead = useCallback((id) => {
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, read: true } : n)));
  }, []);

  const markAllNotificationsRead = useCallback(() => {
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
  }, []);

  const updateSettings = useCallback(async (section, updates) => {
    const next = {
      ...settings,
      [section]: { ...settings[section], ...updates },
    };
    if (section === 'profile') {
      setUserState((prev) => ({ ...prev, ...updates }));
    }
    if (demoMode) {
      runDemoAction('saveSettings', { settings: next }, { toastOnError: false });
      setSettings(next);
      setSettingsOrigin('DEMO_SYNTHETIC');
      setSettingsPersisted(false);
      addToast('success', 'Demo settings saved', 'Preferences stored locally in the offline Demo Mode dataset.');
      return next;
    }
    try {
      const res = await api.settings.save(next);
      setSettings(res.data.settings || next);
      setSettingsOrigin('LIVE_BACKEND');
      setSettingsPersisted(true);
      addToast('success', 'Settings saved', 'Workspace preferences persisted to the live backend.');
      return res.data.settings;
    } catch (err) {
      addToast('error', 'Settings save failed', err.message);
      throw err;
    }
  }, [addToast, demoMode, runDemoAction, settings]);

  const login = useCallback(async (credentials) => {
    const result = await performLogin({
      demoMode,
      username: credentials?.username,
      password: credentials?.password,
      createSession: (payload) => api.auth.createSession(payload),
      onDemoSession: (cleanUser) => {
        try {
          localStorage.setItem('buildcycle.demoSession', '1');
          localStorage.removeItem('buildcycle.transitionSession');
        } catch { /* ignore */ }
        setToken(null);
        setTransitionSession(false);
        setIsAuthenticated(true);
        setUserState((prev) => ({ ...prev, name: cleanUser, role: 'Demo Workspace User' }));
        addToast('success', 'Demo session started', 'Offline Demo Mode session. No backend authentication is performed.');
      },
      onLiveSession: (cleanUser, newToken) => {
        try {
          localStorage.setItem(SESSION_TOKEN_KEY, newToken);
          localStorage.removeItem('buildcycle.demoSession');
          localStorage.removeItem('buildcycle.transitionSession');
        } catch { /* ignore */ }
        setToken(newToken);
        setTransitionSession(false);
        setIsAuthenticated(true);
        setUserState((prev) => ({ ...prev, name: cleanUser, role: 'Workspace Operator' }));
        addToast('success', 'Live session started', 'Authenticated with the FastAPI backend session endpoint.');
      },
    });
    if (!result.ok) {
      addToast('error', demoMode ? 'Demo login failed' : 'Live login failed', result.error);
    }
    return result;
  }, [addToast, demoMode]);

  const continueInTransitionMode = useCallback(() => {
    const result = enterTransitionMode({
      demoMode,
      authenticationEnforced,
      onEnterTransition: () => {
        try {
          localStorage.removeItem(SESSION_TOKEN_KEY);
          localStorage.removeItem('buildcycle.demoSession');
          localStorage.setItem('buildcycle.transitionSession', '1');
        } catch { /* ignore */ }
        setToken(null);
        setTransitionSession(true);
        setIsAuthenticated(true);
        setUserState((prev) => ({
          ...prev,
          name: 'Unauthenticated Viewer',
          role: 'Live Transition Mode (Unauthenticated)',
        }));
        addToast(
          'info',
          'Live Transition Mode',
          'Viewing live backend data without an authenticated operator session.',
        );
      },
    });
    if (!result.ok) {
      addToast('error', 'Transition mode unavailable', result.error);
    }
    return result;
  }, [addToast, authenticationEnforced, demoMode]);

  const logout = useCallback(() => {
    try {
      localStorage.removeItem(SESSION_TOKEN_KEY);
      localStorage.removeItem('buildcycle.demoSession');
      localStorage.removeItem('buildcycle.transitionSession');
    } catch { /* ignore */ }
    setToken(null);
    setTransitionSession(false);
    setIsAuthenticated(false);
    setUserState(demoUser);
    addToast('info', 'Session ended', 'The browser session credentials were removed.');
  }, [addToast]);

  const resetDemoData = useCallback(async () => {
    if (demoMode) {
      loadDemoWorkspace({ announce: true });
      return;
    }
    try {
      await api.workspace.resetDemo();
      setLatestWorkflowResult(null);
      await refreshWorkspace();
      addToast('success', 'Workspace baseline restored', 'Live workspace records reset to clean baseline.');
    } catch (err) {
      addToast('error', 'Reset blocked', err.message);
      throw err;
    }
  }, [addToast, demoMode, loadDemoWorkspace, refreshWorkspace]);

  const pendingRecommendations = useMemo(
    () => recommendations.filter((r) => r.status === 'pending'),
    [recommendations],
  );

  const stats = useMemo(() => {
    const active = projects.filter((p) => p.status === 'active').length;
    const completed = projects.filter((p) => p.status === 'completed').length;
    const materialLines = projects.reduce((sum, project) => sum + (project.materials?.length || 0), 0);
    const recoveryValue = availableRecovery.reduce((sum, item) => {
      const rate = item.rate || inventory.find((m) => m.name === item.material)?.rate || 0;
      return sum + item.quantity * rate;
    }, 0);
    const avoidedPurchases = recommendations
      .filter((rec) => rec.type === 'Recovery' && rec.status === 'approved')
      .reduce((sum, rec) => sum + (Number(rec.savings) || 0), 0);
    return {
      activeProjects: active,
      completedProjects: completed,
      materialsTracked: materialLines || inventory.length,
      potentialSavings: Math.round(recoveryValue + avoidedPurchases),
      recoveryOpportunities: availableRecovery.filter((item) => item.quantity > 0).length,
      pendingApprovals: pendingRecommendations.length,
      unreadNotifications: notifications.filter((n) => !n.read).length,
      inventoryValue: Math.round(inventory.reduce((sum, m) => sum + (Number(m.available) || 0) * (Number(m.rate) || 0), 0)),
      leftoverTotal: Math.round(availableRecovery.reduce((sum, item) => sum + (Number(item.quantity) || 0), 0)),
      agentRunsCount: agentRuns.length,
    };
  }, [projects, availableRecovery, recommendations, pendingRecommendations.length, notifications, inventory, agentRuns.length]);

  // formatDbStatus remains the single frontend DB status source. In Demo Mode
  // backendConnected is false so it honestly reports "Backend disconnected";
  // the mode/connection state UI adds the synthetic dataset label separately.
  const dbStatus = useMemo(
    () => formatDbStatus({ dbBackend, dbName, dbPath, backendConnected, loading }),
    [dbBackend, dbName, dbPath, backendConnected, loading],
  );

  const workspaceReady = demoMode || backendConnected;
  const dataOrigin = demoMode ? DEMO_DATA_ORIGIN : (backendConnected ? 'LIVE_WORKSPACE_RECORDS' : 'UNAVAILABLE');
  const modeLabel = demoMode
    ? 'DEMO MODE · SYNTHETIC DATA'
    : loading
    ? 'CONNECTING…'
    : connectionState === 'CONNECTED'
    ? `LIVE · ${dbStatus.sidebarBadge}`
    : connectionState === 'EMPTY_DATA'
    ? 'LIVE · EMPTY DATA'
    : 'LIVE · DISCONNECTED';

  const value = useMemo(() => ({
    mode,
    demoMode,
    modeLabel,
    connectionState,
    workspaceReady,
    dataOrigin,
    switchMode,
    projects,
    inventory,
    recommendations,
    availableRecovery,
    requiredRecovery,
    recoveryMatches,
    recoveryTransfers,
    suppliers,
    equipmentQuotations,
    wasteRecords,
    wasteIntelligence,
    projectRisk,
    constructionMemory,
    notifications,
    activities,
    agents,
    agentRuns,
    agentRunDetails,
    latestWorkflowResult,
    reports,
    dbPath,
    dbBackend,
    dbName,
    dbStatus,
    loading,
    backendConnected,
    apiError,
    token,
    isAuthenticated,
    authenticationEnforced,
    sessionState: demoMode
      ? (isAuthenticated ? SESSION_STATES.DEMO_OFFLINE : SESSION_STATES.UNAUTHENTICATED)
      : token
      ? SESSION_STATES.LIVE_AUTHENTICATED
      : transitionSession && isAuthenticated
      ? SESSION_STATES.LIVE_TRANSITION_UNAUTHENTICATED
      : SESSION_STATES.UNAUTHENTICATED,
    authenticationMode: demoMode
      ? DEMO_AUTH_MODE
      : token
      ? LIVE_AUTH_MODE
      : 'unauthenticated-transition',
    login,
    continueInTransitionMode,
    logout,
    settings,
    settingsOrigin,
    settingsPersisted,
    user: userState,
    selectedProjectId,
    setSelectedProjectId,
    stats,
    toasts,
    addToast,
    dismissToast,
    addActivity,
    refreshWorkspace,
    createProject,
    updateProject,
    recordProjectMaterial,
    recordProjectLeftover,
    addInventoryMaterial,
    updateInventory,
    calculateMaterials,
    verifyRecoveryItem,
    decideRecoveryMatch,
    compareSuppliers,
    addRecommendation,
    decideRecommendation,
    runAgentWorkflow,
    getEvidenceDetail,
    getDocumentMeta,
    getHistoricalAnalysis,
    getWasteAnalysis,
    getWasteIntelligence,
    getProjectRisk,
    getConstructionMemory,
    getReports,
    markNotificationRead,
    markAllNotificationsRead,
    updateSettings,
    resetDemoData,
    pendingRecommendations,
  }), [
    mode, demoMode, modeLabel, connectionState, workspaceReady, dataOrigin, switchMode,
    projects, inventory, recommendations, availableRecovery, requiredRecovery,
    recoveryMatches, recoveryTransfers, suppliers, equipmentQuotations, wasteRecords,
    wasteIntelligence, projectRisk, constructionMemory,
    notifications, activities, agents, agentRuns, agentRunDetails, latestWorkflowResult, reports,
    dbPath, dbBackend, dbName, dbStatus,
    loading, backendConnected, apiError, settings, settingsOrigin, settingsPersisted,
    userState, selectedProjectId, stats, toasts, addToast, dismissToast, addActivity, refreshWorkspace,
    createProject, updateProject, recordProjectMaterial, recordProjectLeftover,
    addInventoryMaterial, updateInventory, calculateMaterials, verifyRecoveryItem,
    decideRecoveryMatch, compareSuppliers, addRecommendation, decideRecommendation,
    runAgentWorkflow, getEvidenceDetail, getDocumentMeta, getHistoricalAnalysis,
    getWasteAnalysis, getWasteIntelligence, getProjectRisk, getConstructionMemory, getReports,
    markNotificationRead, markAllNotificationsRead, updateSettings,
    resetDemoData, pendingRecommendations,
    token, isAuthenticated, authenticationEnforced, transitionSession, login, continueInTransitionMode, logout,
  ]);

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp() {
  const context = useContext(AppContext);
  if (!context) throw new Error('useApp must be used within AppProvider');
  return context;
}
