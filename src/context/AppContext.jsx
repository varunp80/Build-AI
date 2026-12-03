import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import {
  activityFeed,
  availableRecoveryMaterials,
  decisionRecommendations,
  defaultSettings,
  demoUser,
  inventory as initialInventory,
  notifications as initialNotifications,
  portfolioStats,
  projects as initialProjects,
  requiredRecoveryMaterials,
  suppliers,
  wasteRecords,
} from '../data/mockData';
import { delay } from '../services/mockService';

const STORAGE_KEY = 'buildcycle.ai.state.v1';

const AppContext = createContext(null);

function loadPersistedState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object') return null;
    const sanitized = { ...parsed };
    [
      'projects', 'inventory', 'recommendations', 'availableRecovery', 'requiredRecovery',
      'recoveryTransfers', 'notifications', 'activities',
    ].forEach((key) => {
      if (!Array.isArray(sanitized[key])) delete sanitized[key];
    });
    ['settings', 'user'].forEach((key) => {
      if (!sanitized[key] || typeof sanitized[key] !== 'object' || Array.isArray(sanitized[key])) {
        delete sanitized[key];
      }
    });
    const mergeSection = (defaults, value) => ({
      ...defaults,
      ...(value && typeof value === 'object' && !Array.isArray(value) ? value : {}),
    });
    sanitized.settings = {
      ...defaultSettings,
      ...(sanitized.settings || {}),
      profile: mergeSection(defaultSettings.profile, sanitized.settings?.profile),
      company: mergeSection(defaultSettings.company, sanitized.settings?.company),
      notifications: mergeSection(defaultSettings.notifications, sanitized.settings?.notifications),
      preferences: mergeSection(defaultSettings.preferences, sanitized.settings?.preferences),
    };
    sanitized.user = mergeSection(demoUser, sanitized.user);
    return sanitized;
  } catch {
    return null;
  }
}

export function AppProvider({ children }) {
  const persisted = useMemo(() => loadPersistedState(), []);

  const [projects, setProjects] = useState(persisted?.projects || initialProjects);
  const [inventory, setInventory] = useState(persisted?.inventory || initialInventory);
  const [recommendations, setRecommendations] = useState(
    persisted?.recommendations || decisionRecommendations,
  );
  const [availableRecovery, setAvailableRecovery] = useState(
    persisted?.availableRecovery || availableRecoveryMaterials,
  );
  const [requiredRecovery, setRequiredRecovery] = useState(
    persisted?.requiredRecovery || requiredRecoveryMaterials,
  );
  const [recoveryTransfers, setRecoveryTransfers] = useState(persisted?.recoveryTransfers || []);
  const [notifications, setNotifications] = useState(persisted?.notifications || initialNotifications);
  const [activities, setActivities] = useState(persisted?.activities || activityFeed);
  const [settings, setSettings] = useState(persisted?.settings || defaultSettings);
  const [demoUserState, setDemoUserState] = useState(persisted?.user || demoUser);
  const [selectedProjectId, setSelectedProjectId] = useState(persisted?.selectedProjectId || 'prj-beta');
  const [toasts, setToasts] = useState([]);

  useEffect(() => {
    const state = {
      projects,
      inventory,
      recommendations,
      availableRecovery,
      requiredRecovery,
      recoveryTransfers,
      notifications,
      activities,
      settings,
      user: demoUserState,
      selectedProjectId,
    };
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch {
      // Storage can be full or unavailable in private browsing; the app still works in-memory.
    }
  }, [projects, inventory, recommendations, availableRecovery, requiredRecovery, recoveryTransfers, notifications, activities, settings, demoUserState, selectedProjectId]);

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((toast) => toast.id !== id));
  }, []);

  const addToast = useCallback((type, message, description = '') => {
    const id = `${Date.now()}-${Math.random().toString(16).slice(2)}`;
    setToasts((prev) => [...prev.slice(-3), { id, type, message, description }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((toast) => toast.id !== id));
    }, 4800);
  }, []);

  const addActivity = useCallback((entry) => {
    setActivities((prev) => [
      {
        id: `${Date.now()}`,
        time: 'Just now',
        tone: 'blue',
        icon: 'activity',
        ...entry,
      },
      ...prev,
    ].slice(0, 20));
  }, []);

  const createProject = useCallback(async (projectData) => {
    await delay(700);
    const id = `prj-${Date.now()}`;
    const project = {
      ...projectData,
      id,
      code: `BC-${1001 + projects.length}`,
      status: projectData.status || 'active',
      progress: 0,
      manager: demoUserState.name,
      budget: Number(projectData.budget) || Math.round(Number(projectData.area || 0) * 1750),
      spent: 0,
      materials: projectData.materials || [],
      lastUpdated: new Date().toISOString().slice(0, 10),
      completedDate: null,
    };
    setProjects((prev) => [project, ...prev]);
    setSelectedProjectId(id);
    addActivity({
      icon: 'folder',
      title: `${project.name} created`,
      detail: `${project.location || 'Location pending'} · ${Number(project.area || 0).toLocaleString('en-IN')} sq. ft.`,
    });
    addToast('success', 'Project created', `${project.name} is now part of the active portfolio.`);
    return project;
  }, [addActivity, addToast, demoUserState.name, projects.length]);

  const updateProject = useCallback(async (id, updates) => {
    await delay(500);
    const existing = projects.find((project) => project.id === id);
    const updatedName = updates.name || existing?.name || 'Project';
    setProjects((prev) => prev.map((project) => (
      project.id === id
        ? { ...project, ...updates, lastUpdated: new Date().toISOString().slice(0, 10) }
        : project
    )));
    addActivity({
      icon: 'edit',
      title: `${updatedName} details updated`,
      detail: 'Project information saved from the project workspace.',
    });
    addToast('success', 'Project updated', 'Changes have been saved locally.');
  }, [addActivity, addToast, projects]);

  const recordProjectMaterial = useCallback((projectId, material) => {
    setProjects((prev) => prev.map((project) => {
      if (project.id !== projectId) return project;
      const exists = project.materials?.some((item) => item.name === material.name);
      const materials = exists
        ? project.materials.map((item) => (item.name === material.name ? { ...item, ...material } : item))
        : [...(project.materials || []), material];
      return { ...project, materials };
    }));
  }, []);

  const addInventoryMaterial = useCallback((material) => {
    const id = `mat-${Date.now()}`;
    const entry = {
      id,
      category: 'General',
      reorderLevel: 0,
      lastUpdated: new Date().toISOString().slice(0, 10),
      historicalRate: 0,
      rateUnit: 'per unit',
      grade: '—',
      supplier: '—',
      location: 'Central Store',
      ...material,
      available: Number(material.available) || 0,
      required: Number(material.required) || 0,
      rate: Number(material.rate) || 0,
    };
    setInventory((prev) => [entry, ...prev]);
    addActivity({
      icon: 'package',
      title: `${entry.name} added to inventory`,
      detail: `${entry.available} ${entry.unit} available at ${entry.location}`,
    });
    addToast('success', 'Material added', `${entry.name} is now tracked in inventory.`);
    return entry;
  }, [addActivity, addToast]);

  const updateInventory = useCallback((id, updates, options = {}) => {
    const material = inventory.find((item) => item.id === id);
    const nextAvailable = Math.max(0, Number(updates.available ?? material?.available ?? 0));
    setInventory((prev) => prev.map((item) => (
      item.id === id
        ? {
          ...item,
          ...updates,
          available: Math.max(0, Number(updates.available ?? item.available)),
          lastUpdated: new Date().toISOString().slice(0, 10),
        }
        : item
    )));
    if (options.silent) return;
    addActivity({
      icon: 'package',
      title: `${material?.name || 'Material'} inventory updated`,
      detail: `New available quantity: ${nextAvailable} ${updates.unit || material?.unit || ''}`.trim(),
    });
    addToast('success', 'Inventory updated', `${material?.name || 'Material'} stock has been adjusted.`);
  }, [addActivity, addToast, inventory]);

  const decideRecoveryMatch = useCallback((match, decision, notify = true) => {
    const sourceItem = availableRecovery.find((item) => item.id === match.source?.id);
    const destinationItem = requiredRecovery.find((item) => item.id === match.destination?.id);
    const transferQuantity = decision === 'approved'
      ? Math.round(Math.min(
        Number(match.quantity) || 0,
        sourceItem?.quantity ?? 0,
        destinationItem?.quantity ?? (Number(match.quantity) || 0),
      ) * 100) / 100
      : Number(match.quantity) || 0;
    if (decision === 'approved' && transferQuantity <= 0) {
      if (notify) addToast('error', 'Transfer unavailable', 'The source surplus or destination requirement has already been consumed.');
      return;
    }
    if (decision === 'approved') {
      setAvailableRecovery((prev) => prev.map((item) => (
        item.id === match.source.id
          ? { ...item, quantity: Math.max(0, Math.round((item.quantity - transferQuantity) * 100) / 100) }
          : item
      )));
      if (match.destination?.id) {
        setRequiredRecovery((prev) => prev.map((item) => (
          item.id === match.destination.id
            ? { ...item, quantity: Math.max(0, Math.round((item.quantity - transferQuantity) * 100) / 100) }
            : item
        )));
      }
    }
    setRecoveryTransfers((prev) => [{
      id: `${match.id}-${Date.now()}`,
      matchId: match.id,
      source: match.source.site,
      destination: match.destination.site,
      material: match.material,
      quantity: transferQuantity,
      unit: match.unit,
      confidence: match.confidence,
      transportCost: match.transportCost,
      status: decision,
      decidedAt: new Date().toISOString(),
    }, ...prev]);
    if (!notify) return;
    addActivity({
      icon: 'recycle',
      tone: decision === 'approved' ? 'green' : 'red',
      title: decision === 'approved' ? 'Material transfer approved' : 'Recovery match rejected',
      detail: `${match.material}: ${match.source.site} → ${match.destination.site} · ${transferQuantity} ${match.unit}`,
    });
    addToast(
      decision === 'approved' ? 'success' : 'info',
      decision === 'approved' ? 'Transfer approved' : 'Match rejected',
      decision === 'approved'
        ? `${transferQuantity} ${match.unit} of ${match.material} queued for transfer after quality verification.`
        : 'The recovery match has been removed from this review cycle.',
    );
  }, [addActivity, addToast, availableRecovery, requiredRecovery]);

  const addRecommendation = useCallback((recommendation) => {
    const id = recommendation.id || `rec-${Date.now()}`;
    const entry = {
      agent: 'Procurement Optimization Agent',
      type: 'Procurement',
      confidence: 88,
      risk: 'Medium',
      assumptions: [],
      impact: 'Pending evaluation',
      status: 'pending',
      created: new Date().toLocaleString('en-IN', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }),
      supportingData: [],
      explanation: '',
      ...recommendation,
      id,
    };
    setRecommendations((prev) => [entry, ...prev]);
    addActivity({
      icon: 'shield',
      tone: 'amber',
      title: 'Approval requested',
      detail: entry.title,
    });
    addToast('success', 'Approval requested', 'The recommendation is now waiting in the Decision Center.');
    return entry;
  }, [addActivity, addToast]);

  const decideRecommendation = useCallback((id, decision, note = '') => {
    const rec = recommendations.find((item) => item.id === id);
    if (!rec) {
      addToast('error', 'Recommendation not found', 'It may have been removed from this demo workspace.');
      return;
    }
    const recTitle = rec.title || 'Recommendation';
    setRecommendations((prev) => prev.map((item) => (
      item.id === id
        ? {
          ...item,
          status: decision,
          decisionNote: note,
          decidedAt: new Date().toISOString(),
          decidedBy: demoUserState.name,
        }
        : item
    )));

    if (decision === 'approved') {
      if (rec?.type === 'Recovery' && rec.recovery) {
        const alreadyTransferred = recoveryTransfers.some(
          (transfer) => transfer.matchId === rec.recovery.matchId && transfer.status === 'approved',
        );
        if (!alreadyTransferred) {
          decideRecoveryMatch({
            id: rec.recovery.matchId || rec.id,
            source: rec.recovery.source,
            destination: rec.recovery.destination,
            material: rec.recovery.material,
            unit: rec.recovery.unit,
            quantity: rec.recovery.quantity,
            confidence: rec.confidence,
            transportCost: rec.recovery.transportCost || 0,
          }, 'approved', false);
        }
      }
      addActivity({
        icon: 'check',
        tone: 'green',
        title: 'Recommendation approved',
        detail: `${recTitle} · approved by ${demoUserState.name}`,
      });
      addToast('success', 'Recommendation approved', 'The decision has been logged for execution.');
    } else if (decision === 'rejected') {
      addActivity({
        icon: 'x',
        tone: 'red',
        title: 'Recommendation rejected',
        detail: `${recTitle} · rejected by ${demoUserState.name}`,
      });
      addToast('info', 'Recommendation rejected', 'The recommendation has been closed.');
    } else if (decision === 'review') {
      addActivity({
        icon: 'eye',
        tone: 'amber',
        title: 'Review requested',
        detail: `${recTitle} · assigned for further review`,
      });
      addToast('warning', 'Review requested', 'The recommendation is awaiting a second opinion.');
    }
  }, [addActivity, addToast, decideRecoveryMatch, demoUserState.name, recommendations, recoveryTransfers]);

  const markNotificationRead = useCallback((id) => {
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, read: true } : n)));
  }, []);

  const markAllNotificationsRead = useCallback(() => {
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
    addToast('info', 'Notifications cleared', 'All notifications marked as read.');
  }, [addToast]);

  const updateSettings = useCallback((section, values) => {
    setSettings((prev) => ({ ...prev, [section]: { ...prev[section], ...values } }));
    if (section === 'profile') {
      setDemoUserState((prev) => ({ ...prev, ...values }));
    }
    addToast('success', 'Settings saved', 'Your preferences have been updated.');
  }, [addToast]);

  const resetDemoData = useCallback(() => {
    localStorage.removeItem(STORAGE_KEY);
    localStorage.removeItem('buildcycle.sidebar.collapsed');
    localStorage.removeItem('buildcycle.token');
    setProjects(initialProjects);
    setInventory(initialInventory);
    setRecommendations(decisionRecommendations);
    setAvailableRecovery(availableRecoveryMaterials);
    setRequiredRecovery(requiredRecoveryMaterials);
    setRecoveryTransfers([]);
    setNotifications(initialNotifications);
    setActivities(activityFeed);
    setSettings(defaultSettings);
    setDemoUserState(demoUser);
    setSelectedProjectId('prj-beta');
    addToast('success', 'Demo data restored', 'All local changes have been reset.');
  }, [addToast]);

  const pendingRecommendations = useMemo(
    () => recommendations.filter((r) => r.status === 'pending'),
    [recommendations],
  );

  const stats = useMemo(() => {
    const active = projects.filter((p) => p.status === 'active').length;
    const completed = projects.filter((p) => p.status === 'completed').length;
    const materialLines = projects.reduce((sum, project) => sum + (project.materials?.length || 0), 0);
    const recoveryValue = availableRecovery.reduce((sum, item) => {
      const rate = inventory.find((material) => material.name === item.material)?.rate || 0;
      return sum + item.quantity * rate;
    }, 0);
    const avoidedPurchases = recommendations
      .filter((rec) => rec.type === 'Recovery' && rec.status !== 'rejected')
      .reduce((sum, rec) => sum + (Number(rec.savings) || 0), 0);
    return {
      ...portfolioStats,
      activeProjects: active,
      completedProjects: completed,
      materialsTracked: materialLines || inventory.length,
      potentialSavings: Math.round(recoveryValue + avoidedPurchases),
      recoveryOpportunities: availableRecovery.filter((item) => item.quantity > 0).length,
      pendingApprovals: pendingRecommendations.length,
      unreadNotifications: notifications.filter((n) => !n.read).length,
      inventoryValue: inventory.reduce((sum, m) => sum + m.available * m.rate, 0),
    };
  }, [projects, availableRecovery, recommendations, pendingRecommendations.length, notifications, inventory]);

  const value = useMemo(() => ({
    projects,
    inventory,
    recommendations,
    availableRecovery,
    requiredRecovery,
    suppliers,
    wasteRecords,
    notifications,
    activities,
    settings,
    user: demoUserState,
    selectedProjectId,
    setSelectedProjectId,
    stats,
    toasts,
    addToast,
    dismissToast,
    addActivity,
    createProject,
    updateProject,
    recordProjectMaterial,
    addInventoryMaterial,
    updateInventory,
    decideRecoveryMatch,
    recoveryTransfers,
    addRecommendation,
    decideRecommendation,
    markNotificationRead,
    markAllNotificationsRead,
    updateSettings,
    resetDemoData,
    pendingRecommendations,
  }), [
    projects, inventory, recommendations, availableRecovery, requiredRecovery,
    notifications, activities, settings, demoUserState, selectedProjectId, stats,
    toasts, addToast, dismissToast, addActivity, createProject, updateProject,
    recordProjectMaterial, addInventoryMaterial, updateInventory, decideRecoveryMatch, recoveryTransfers,
    addRecommendation, decideRecommendation, markNotificationRead, markAllNotificationsRead, updateSettings, resetDemoData,
    pendingRecommendations,
  ]);

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp() {
  const context = useContext(AppContext);
  if (!context) throw new Error('useApp must be used within AppProvider');
  return context;
}
