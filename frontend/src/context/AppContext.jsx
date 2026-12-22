import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { defaultSettings, demoUser, notifications as initialNotifications } from '../data/mockData';
import { api, API_BASE_URL, IS_LOCALHOST_API_IN_PROD } from '../services/api';
import { normalizeActivities, normalizeEvidenceDetail } from '../utils/adapters';
import { extractDbMetadata, formatDbStatus } from '../utils/dbStatus';
import { agentCompleteness } from '../utils/agentStatus';

const PREFS_KEY = 'buildcycle.ui.prefs.v1';
const DEMO_AUTH_MODE = 'demo-local';

const AppContext = createContext(null);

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

export function AppProvider({ children }) {
  const prefs = useMemo(() => loadPrefs(), []);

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
  const [latestWorkflowResult, setLatestWorkflowResult] = useState(null);
  const [dbPath, setDbPath] = useState('');
  const [dbBackend, setDbBackend] = useState('');
  const [dbName, setDbName] = useState('');

  const [loading, setLoading] = useState(true);
  const [backendConnected, setBackendConnected] = useState(false);
  const [apiError, setApiError] = useState(null);

  const [notifications, setNotifications] = useState(prefs?.notifications || initialNotifications);
  const [settings, setSettings] = useState(prefs?.settings || defaultSettings);
  const [userState, setUserState] = useState(prefs?.user || demoUser);
  const [selectedProjectId, setSelectedProjectId] = useState(prefs?.selectedProjectId || 'prj-beta');
  const [toasts, setToasts] = useState([]);
  const [token, setToken] = useState(localStorage.getItem('buildcycle.token') || null);
  const [isAuthenticated, setIsAuthenticated] = useState(Boolean(localStorage.getItem('buildcycle.token')));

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

  const refreshWorkspace = useCallback(async ({ silent = false } = {}) => {
    if (!silent) setLoading(true);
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
        // Older bootstrap responses may omit database metadata; fall back to
        // the health endpoint which reports safe db_backend / db_name values.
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
      setBackendConnected(true);
      setApiError(null);
      return mergedData;
    } catch (err) {
      const configHint = IS_LOCALHOST_API_IN_PROD
        ? `Frontend is pointing to ${API_BASE_URL} in production. Set VITE_API_BASE_URL to your Render backend URL and redeploy.`
        : err.message || 'Unable to reach Nexus Cycle FastAPI backend';
      console.error('[Nexus Cycle] Workspace bootstrap failed:', configHint, err);
      setBackendConnected(false);
      setDbBackend('');
      setDbName('');
      setDbPath('');
      setApiError(configHint);
      if (!silent) {
        addToast('error', 'Backend connection failed', configHint);
      }
      throw err;
    } finally {
      if (!silent) setLoading(false);
    }
  }, [addToast, hydrateFromBootstrap]);

  useEffect(() => {
    refreshWorkspace().catch((err) => {
      console.error('[Nexus Cycle] Initial workspace connection failed:', err?.message || err);
    });
  }, [refreshWorkspace]);

  const createProject = useCallback(async (payload) => {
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
  }, [addToast, refreshWorkspace]);

  const updateProject = useCallback(async (id, updates) => {
    try {
      const res = await api.projects.update(id, updates);
      await refreshWorkspace({ silent: true });
      addToast('success', 'Project updated', `${res.data.project.name} saved in backend.`);
      return res.data.project;
    } catch (err) {
      addToast('error', 'Failed to update project', err.message);
      throw err;
    }
  }, [addToast, refreshWorkspace]);

  const recordProjectLeftover = useCallback(async (projectId, payload) => {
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
  }, [addToast, refreshWorkspace]);

  const recordProjectMaterial = useCallback(async (projectId, material) => {
    const res = await api.materials.create({
      projectId,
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
    });
    await refreshWorkspace({ silent: true });
    return res.data.material;
  }, [refreshWorkspace]);

  const addInventoryMaterial = useCallback(async (material) => {
    try {
      const res = await api.materials.create({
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
      });
      await refreshWorkspace({ silent: true });
      addToast('success', 'Material added', `${res.data.material.name} persisted in backend.`);
      return res.data.material;
    } catch (err) {
      addToast('error', 'Failed to add material', err.message);
      throw err;
    }
  }, [addToast, refreshWorkspace, selectedProjectId]);

  const updateInventory = useCallback(async (id, updates, options = {}) => {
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
  }, [addToast, refreshWorkspace]);

  const calculateMaterials = useCallback(async (payload) => {
    const res = await api.materials.calculate(payload);
    return res.data;
  }, []);

  const verifyRecoveryItem = useCallback(async (itemId, payload) => {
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
  }, [addToast, refreshWorkspace]);

  const decideRecoveryMatch = useCallback(async (match, decision, notify = true) => {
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
  }, [addToast, refreshWorkspace]);

  const compareSuppliers = useCallback(async (payload) => {
    const res = await api.suppliers.compare(payload);
    return res.data;
  }, []);

  const addRecommendation = useCallback(async (recommendation) => {
    try {
      const res = await api.recommendations.create(recommendation);
      await refreshWorkspace({ silent: true });
      addToast('success', 'Approval requested', 'Recommendation stored in Decision Center.');
      return res.data.recommendation;
    } catch (err) {
      addToast('error', 'Failed to create recommendation', err.message);
      throw err;
    }
  }, [addToast, refreshWorkspace]);

  const decideRecommendation = useCallback(async (id, decision, note = '') => {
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
  }, [addToast, refreshWorkspace]);

  const runAgentWorkflow = useCallback(async (payload = {}) => {
    try {
      const res = await api.workflows.run(payload);
      setLatestWorkflowResult(res.data);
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
  }, [addToast, refreshWorkspace]);

  const getEvidenceDetail = useCallback(async (evidenceId) => {
    const res = await api.evidence.get(evidenceId);
    return normalizeEvidenceDetail(res.data, evidenceId);
  }, []);

  const getDocumentMeta = useCallback(async (documentId) => {
    const res = await api.documents.get(documentId);
    return res.data.document;
  }, []);

  const getHistoricalAnalysis = useCallback(async (payload) => {
    const res = await api.historical.analyse(payload);
    return res.data;
  }, []);

  const getWasteAnalysis = useCallback(async () => {
    const res = await api.waste.analyse();
    setWasteRecords(res.data.records || []);
    return res.data;
  }, []);

  const getWasteIntelligence = useCallback(async (projectIds) => {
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
  }, []);

  const getProjectRisk = useCallback(async (projectIds, equipmentIds = []) => {
    const res = await api.risk.assess({ projectIds, equipmentIds });
    setProjectRisk(res.data);
    return res.data;
  }, []);

  const getConstructionMemory = useCallback(async (projectIds) => {
    const res = await api.construction.memory({ projectIds });
    setConstructionMemory(res.data);
    return res.data;
  }, []);

  const markNotificationRead = useCallback((id) => {
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, read: true } : n)));
  }, []);

  const markAllNotificationsRead = useCallback(() => {
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
  }, []);

  const updateSettings = useCallback((section, updates) => {
    setSettings((prev) => ({
      ...prev,
      [section]: { ...prev[section], ...updates },
    }));
    if (section === 'profile') {
      setUserState((prev) => ({ ...prev, ...updates }));
    }
    addToast('success', 'Settings saved', 'Workspace preferences have been updated.');
  }, [addToast]);

  const login = useCallback((credentials) => {
    const { username, password } = credentials || {};
    if (!username || !password) {
      addToast('error', 'Login failed', 'Username and password are required.');
      return false;
    }
    const newToken = `nc-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    localStorage.setItem('buildcycle.token', newToken);
    setToken(newToken);
    setIsAuthenticated(true);
    setUserState((prev) => ({ ...prev, name: username, role: 'Demo Workspace User' }));
    addToast('success', 'Demo session started', `Welcome, ${username}. Local UI session only; no backend authentication is performed.`);
    return true;
  }, [addToast]);

  const logout = useCallback(() => {
    localStorage.removeItem('buildcycle.token');
    setToken(null);
    setIsAuthenticated(false);
    setUserState(demoUser);
    addToast('info', 'Demo session ended', 'The local demo session token was removed from this browser.');
  }, [addToast]);

  const resetDemoData = useCallback(async () => {
    try {
      await api.workspace.resetDemo();
      setLatestWorkflowResult(null);
      await refreshWorkspace();
      addToast('success', 'workspace baseline restored', 'Workspace records reset to clean baseline.');
    } catch (err) {
      addToast('error', 'Reset failed', err.message);
    }
  }, [addToast, refreshWorkspace]);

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

  const dbStatus = useMemo(
    () => formatDbStatus({ dbBackend, dbName, dbPath, backendConnected, loading }),
    [dbBackend, dbName, dbPath, backendConnected, loading],
  );

  const value = useMemo(() => ({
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
    latestWorkflowResult,
    dbPath,
    dbBackend,
    dbName,
    dbStatus,
    loading,
    backendConnected,
    apiError,
    token,
    isAuthenticated,
    authenticationMode: DEMO_AUTH_MODE,
    login,
    logout,
    settings,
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
    markNotificationRead,
    markAllNotificationsRead,
    updateSettings,
    resetDemoData,
    pendingRecommendations,
  }), [
    projects, inventory, recommendations, availableRecovery, requiredRecovery,
    recoveryMatches, recoveryTransfers, suppliers, equipmentQuotations, wasteRecords,
    wasteIntelligence, projectRisk, constructionMemory,
    notifications, activities, agents, agentRuns, latestWorkflowResult, dbPath, dbBackend, dbName, dbStatus,
    loading, backendConnected, apiError, settings, userState, selectedProjectId,
    stats, toasts, addToast, dismissToast, addActivity, refreshWorkspace,
    createProject, updateProject, recordProjectMaterial, recordProjectLeftover,
    addInventoryMaterial, updateInventory, calculateMaterials, verifyRecoveryItem,
    decideRecoveryMatch, compareSuppliers, addRecommendation, decideRecommendation,
    runAgentWorkflow, getEvidenceDetail, getDocumentMeta, getHistoricalAnalysis,
    getWasteAnalysis, getWasteIntelligence, getProjectRisk, getConstructionMemory,
    markNotificationRead, markAllNotificationsRead, updateSettings,
    resetDemoData, pendingRecommendations,
    token, isAuthenticated, login, logout,
  ]);

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp() {
  const context = useContext(AppContext);
  if (!context) throw new Error('useApp must be used within AppProvider');
  return context;
}
