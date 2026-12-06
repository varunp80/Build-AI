import axios from 'axios';

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
export const USE_MOCK = (import.meta.env.VITE_USE_MOCK ?? 'false') === 'true';

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
});

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('buildcycle.token');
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
        ? 'Request timed out waiting for FastAPI backend'
        : error.message) ||
      'Backend request failed';
    const normalized = new Error(message);
    normalized.status = error.response?.status ?? null;
    normalized.detail = rawDetail ?? null;
    normalized.isNetworkError = !error.response;
    return Promise.reject(normalized);
  },
);

export const api = {
  health: () => apiClient.get('/api/v1/health'),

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
  },
};
