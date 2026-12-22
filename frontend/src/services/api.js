import axios from 'axios';

const rawApiUrl = (import.meta.env.VITE_API_BASE_URL || '').trim();
export const API_BASE_URL = (rawApiUrl || 'http://localhost:8000').replace(/\/+$/, '');
export const USE_MOCK = (import.meta.env.VITE_USE_MOCK ?? 'false') === 'true';

const isBrowserNonLocalhost =
  typeof window !== 'undefined' &&
  !['localhost', '127.0.0.1', ''].includes(window.location.hostname);
export const IS_LOCALHOST_API_IN_PROD =
  isBrowserNonLocalhost && /^https?:\/\/(localhost|127\.0\.0\.1)(:|\/|$)/i.test(API_BASE_URL);

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60000,
  headers: { 'Content-Type': 'application/json' },
});

apiClient.interceptors.request.use((config) => {
  // Only a real backend-issued session token is sent as a Bearer credential.
  // Demo/local UI sessions never produce a Bearer header.
  const token = localStorage.getItem('buildcycle.sessionToken');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const rawDetail = error.response?.data?.detail;
    const detailMessage =
      typeof rawDetail === 'object' && rawDetail !== null
        ? rawDetail.message || JSON.stringify(rawDetail)
        : rawDetail;
    const message =
      detailMessage ||
      error.response?.data?.message ||
      (error.code === 'ECONNABORTED'
        ? `Request timed out waiting for FastAPI backend (${API_BASE_URL})`
        : !error.response
        ? `Network/CORS error reaching FastAPI backend (${API_BASE_URL})`
        : error.message) ||
      'Backend request failed';
    console.error('[Nexus Cycle API]', error.config?.method?.toUpperCase(), error.config?.url, message, error);
    const normalized = new Error(message);
    normalized.status = error.response?.status ?? null;
    normalized.detail = rawDetail ?? null;
    normalized.isNetworkError = !error.response;
    return Promise.reject(normalized);
  },
);

export const api = {
  health: () => apiClient.get('/api/v1/health'),

  auth: {
    createSession: (payload) => apiClient.post('/api/v1/auth/session', payload),
  },

  reports: {
    get: () => apiClient.get('/api/v1/reports'),
  },

  settings: {
    get: () => apiClient.get('/api/v1/settings'),
    save: (payload) => apiClient.put('/api/v1/settings', payload),
  },

  workspace: {
    bootstrap: () => apiClient.get('/api/v1/workspace/bootstrap'),
    resetDemo: () => apiClient.post('/api/v1/workspace/reset-demo'),
  },

  projects: {
    list: (params) => apiClient.get('/api/v1/projects', { params }),
    get: (id) => apiClient.get(`/api/v1/projects/${encodeURIComponent(id)}`),
    create: (payload) => apiClient.post('/api/v1/projects', payload),
    update: (id, payload) => apiClient.put(`/api/v1/projects/${encodeURIComponent(id)}`, payload),
    recordLeftover: (id, payload) =>
      apiClient.post(`/api/v1/projects/${encodeURIComponent(id)}/leftover`, payload),
    requirements: (id) =>
      apiClient.get(`/api/v1/projects/${encodeURIComponent(id)}/requirements`),
  },

  materials: {
    list: (params) => apiClient.get('/api/v1/materials', { params }),
    create: (payload) => apiClient.post('/api/v1/materials', payload),
    updateInventory: (id, payload) =>
      apiClient.patch(`/api/v1/materials/${encodeURIComponent(id)}`, payload),
    calculate: (payload) => apiClient.post('/api/v1/materials/calculate', payload),
  },

  recovery: {
    matches: () => apiClient.get('/api/v1/recovery/matches'),
    verifyItem: (itemId, payload) =>
      apiClient.post(`/api/v1/recovery/items/${encodeURIComponent(itemId)}/verify`, payload),
    decideMatch: (matchId, payload) =>
      apiClient.post(`/api/v1/recovery/matches/${encodeURIComponent(matchId)}/decide`, payload),
  },

  suppliers: {
    list: () => apiClient.get('/api/v1/suppliers'),
    compare: (payload) => apiClient.post('/api/v1/suppliers/compare', payload),
  },

  recommendations: {
    list: () => apiClient.get('/api/v1/recommendations'),
    create: (payload) => apiClient.post('/api/v1/recommendations', payload),
    decide: (id, payload) =>
      apiClient.post(`/api/v1/recommendations/${encodeURIComponent(id)}/decision`, payload),
  },

  agents: {
    summary: () => apiClient.get('/api/v1/agents/summary'),
  },

  workflows: {
    run: (payload = {}) => apiClient.post('/api/v1/workflows/run', payload),
  },

  equipment: {
    decide: (payload) => apiClient.post('/api/v1/equipment/decide', payload),
    get: (id) => apiClient.get(`/api/v1/equipment/${encodeURIComponent(id)}`),
  },

  evidence: {
    get: (id) => apiClient.get(`/api/v1/evidence/${encodeURIComponent(id)}`),
    search: (params) => apiClient.get('/api/v1/evidence', { params }),
  },

  documents: {
    get: (id) => apiClient.get(`/api/v1/documents/${encodeURIComponent(id)}`),
  },

  historical: {
    analyse: (payload) => apiClient.post('/api/v1/historical/analyse', payload),
  },

  waste: {
    analyse: () => apiClient.get('/api/v1/waste/analyse'),
    intelligence: (payload) => apiClient.post('/api/v1/waste/intelligence', payload),
  },

  risk: {
    assess: (payload) => apiClient.post('/api/v1/risk/assess', payload),
  },

  construction: {
    memory: (payload) => apiClient.post('/api/v1/construction/memory', payload),
  },
};
