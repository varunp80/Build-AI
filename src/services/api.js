// ---------------------------------------------------------------------------
// Future backend integration layer.
// The UI currently reads from the local mock data / calculation services.
// Flip USE_MOCK to false (or set VITE_USE_MOCK=false) once the FastAPI
// backend at VITE_API_BASE_URL is available.
// ---------------------------------------------------------------------------

import axios from 'axios';

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
export const USE_MOCK = (import.meta.env.VITE_USE_MOCK ?? 'true') === 'true';

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 20000,
  headers: { 'Content-Type': 'application/json' },
});

// Attach the auth token when authentication is added to the backend.
apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('buildcycle.token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Normalise backend errors into a predictable shape for the UI.
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const message =
      error.response?.data?.detail ||
      error.response?.data?.message ||
      error.message ||
      'Something went wrong';
    return Promise.reject(new Error(message));
  },
);

/**
 * Contract for the future Python FastAPI service.
 * These functions are intentionally unused by the demo UI, but are the
 * integration points for day-2 backend work.
 */
export const api = {
  health: () => apiClient.get('/health'),

  projects: {
    list: (params) => apiClient.get('/api/projects', { params }),
    get: (id) => apiClient.get(`/api/projects/${id}`),
    create: (payload) => apiClient.post('/api/projects', payload),
    update: (id, payload) => apiClient.put(`/api/projects/${id}`, payload),
    remove: (id) => apiClient.delete(`/api/projects/${id}`),
  },

  historical: {
    list: () => apiClient.get('/api/historical-projects'),
    analyse: (payload) => apiClient.post('/api/historical/analyse', payload),
  },

  materials: {
    list: (params) => apiClient.get('/api/materials', { params }),
    updateInventory: (id, payload) => apiClient.patch(`/api/materials/${id}/inventory`, payload),
    analyse: (payload) => apiClient.post('/api/materials/analyse', payload),
    uploadBOQ: (formData) =>
      apiClient.post('/api/materials/boq', formData, { headers: { 'Content-Type': 'multipart/form-data' } }),
  },

  suppliers: {
    list: (params) => apiClient.get('/api/suppliers', { params }),
    compare: (payload) => apiClient.post('/api/suppliers/compare', payload),
    createPO: (payload) => apiClient.post('/api/purchase-orders', payload),
  },

  recovery: {
    available: () => apiClient.get('/api/recovery/available'),
    required: () => apiClient.get('/api/recovery/required'),
    matches: (payload) => apiClient.post('/api/recovery/matches', payload),
    approve: (id) => apiClient.post(`/api/recovery/matches/${id}/approve`),
  },

  waste: {
    list: () => apiClient.get('/api/waste'),
    analyse: (payload) => apiClient.post('/api/waste/analyse', payload),
  },

  recommendations: {
    list: (params) => apiClient.get('/api/recommendations', { params }),
    decide: (id, payload) => apiClient.post(`/api/recommendations/${id}/decision`, payload),
  },

  agents: {
    list: () => apiClient.get('/api/agents'),
    run: (id) => apiClient.post(`/api/agents/${id}/run`),
    activity: () => apiClient.get('/api/agents/activity'),
  },

  reports: {
    summary: (params) => apiClient.get('/api/reports/summary', { params }),
  },
};

export default apiClient;
