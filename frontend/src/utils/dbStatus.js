/**
 * Safe database status formatting for the Nexus Cycle AI frontend.
 * Never exposes connection strings, hostnames, usernames, or credentials.
 */

function sanitizeDbName(rawName, rawPath) {
  const pickSafeName = (value) => {
    const text = String(value || '').trim();
    if (
      !text ||
      text.includes('://') ||
      text.includes('@') ||
      ['unknown', 'none', 'null', 'undefined'].includes(text.toLowerCase())
    ) {
      return '';
    }
    return text.split('?')[0].split(/[/\\]/).pop() || '';
  };
  return pickSafeName(rawName) || pickSafeName(rawPath);
}

export function normalizeDbBackend(rawBackend, rawPath = '') {
  const text = String(rawBackend || '').trim().toLowerCase();
  if (text === 'postgresql' || text === 'postgres' || text === 'postgresql+psycopg') return 'PostgreSQL';
  if (text === 'sqlite') return 'SQLite';
  const pathText = String(rawPath || '').trim().toLowerCase();
  if (pathText.startsWith('postgres://') || pathText.startsWith('postgresql://') || pathText.startsWith('postgresql+')) {
    return 'PostgreSQL';
  }
  if (pathText.endsWith('.db') || pathText.endsWith('.sqlite') || pathText.endsWith('.sqlite3') || pathText === ':memory:') {
    return 'SQLite';
  }
  return '';
}

/**
 * Extract non-secret database metadata from either the bootstrap response
 * (camelCase) or the health response (snake_case). Never returns raw URLs.
 */
export function extractDbMetadata(payload = {}) {
  const source = payload || {};
  const rawPath = source.dbPath ?? source.db_path ?? '';
  const dbBackend = normalizeDbBackend(source.dbBackend ?? source.db_backend ?? source.backend, rawPath);
  const dbName = sanitizeDbName(source.dbName ?? source.db_name, rawPath);
  return { dbBackend, dbName, dbPath: dbName };
}

export function formatDbStatus({
  dbBackend = '',
  dbName = '',
  dbPath = '',
  backendConnected = false,
  loading = false,
} = {}) {
  const backend = backendConnected ? normalizeDbBackend(dbBackend, dbPath) : '';
  const name = backendConnected ? sanitizeDbName(dbName, dbPath) : '';

  const footerLabel = !backendConnected
    ? 'Backend disconnected'
    : backend
    ? `Connected to FastAPI + ${backend}${name ? ` (${name})` : ''}`
    : name
    ? `Connected to FastAPI (${name})`
    : 'Connected to FastAPI (database unknown)';

  const sidebarBadge = loading
    ? 'CONNECTING...'
    : !backendConnected
    ? 'BACKEND OFFLINE'
    : backend
    ? `FASTAPI + ${backend.toUpperCase()}`
    : 'FASTAPI LIVE';

  const liveTag = !backendConnected
    ? 'Backend disconnected'
    : backend
    ? `FastAPI · ${backend} Live`
    : 'FastAPI · Live';

  return {
    backend,
    name,
    dbLabel: backend || 'database',
    footerLabel,
    sidebarBadge,
    liveTag,
  };
}
