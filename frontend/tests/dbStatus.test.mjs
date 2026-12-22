import test from 'node:test';
import assert from 'node:assert/strict';
import { extractDbMetadata, formatDbStatus, normalizeDbBackend } from '../src/utils/dbStatus.js';

test('formatDbStatus displays PostgreSQL when backend reports PostgreSQL', () => {
  const status = formatDbStatus({
    dbBackend: 'PostgreSQL',
    dbName: 'neondb',
    dbPath: 'neondb',
    backendConnected: true,
    loading: false,
  });
  assert.equal(status.backend, 'PostgreSQL');
  assert.equal(status.name, 'neondb');
  assert.equal(status.footerLabel, 'Connected to FastAPI + PostgreSQL (neondb)');
  assert.equal(status.sidebarBadge, 'FASTAPI + POSTGRESQL');
  assert.equal(status.liveTag, 'FastAPI · PostgreSQL Live');
});

test('formatDbStatus displays SQLite only when backend reports SQLite', () => {
  const status = formatDbStatus({
    dbBackend: 'SQLite',
    dbName: 'buildcycle_app.db',
    dbPath: 'buildcycle_app.db',
    backendConnected: true,
    loading: false,
  });
  assert.equal(status.backend, 'SQLite');
  assert.equal(status.name, 'buildcycle_app.db');
  assert.equal(status.footerLabel, 'Connected to FastAPI + SQLite (buildcycle_app.db)');
  assert.equal(status.sidebarBadge, 'FASTAPI + SQLITE');
  assert.equal(status.liveTag, 'FastAPI · SQLite Live');
});

test('formatDbStatus handles disconnected, loading, and unknown states without leaking URLs', () => {
  const disconnected = formatDbStatus({
    dbBackend: 'PostgreSQL',
    dbName: 'neondb',
    backendConnected: false,
    loading: false,
  });
  assert.equal(disconnected.footerLabel, 'Backend disconnected');
  assert.equal(disconnected.sidebarBadge, 'BACKEND OFFLINE');

  const connecting = formatDbStatus({ backendConnected: false, loading: true });
  assert.equal(connecting.sidebarBadge, 'CONNECTING...');

  const leaked = formatDbStatus({
    dbBackend: 'PostgreSQL',
    dbName: '',
    dbPath: 'postgresql://user:secret@host.neon.tech/neondb?sslmode=require',
    backendConnected: true,
  });
  assert.equal(leaked.footerLabel, 'Connected to FastAPI + PostgreSQL');
  assert.ok(!leaked.footerLabel.includes('secret'));
  assert.ok(!leaked.footerLabel.includes('host.neon.tech'));

  const unknownConnected = formatDbStatus({ backendConnected: true });
  assert.equal(unknownConnected.backend, '');
  assert.equal(unknownConnected.dbLabel, 'database');
  assert.equal(unknownConnected.footerLabel, 'Connected to FastAPI (database unknown)');
  assert.equal(unknownConnected.sidebarBadge, 'FASTAPI LIVE');
  assert.equal(unknownConnected.liveTag, 'FastAPI · Live');
});

test('normalizeDbBackend detects PostgreSQL, SQLite, and unknown backends safely', () => {
  assert.equal(normalizeDbBackend('PostgreSQL'), 'PostgreSQL');
  assert.equal(normalizeDbBackend('postgres'), 'PostgreSQL');
  assert.equal(normalizeDbBackend('SQLite'), 'SQLite');
  assert.equal(normalizeDbBackend('', 'postgresql://user:secret@host.neon.tech/neondb'), 'PostgreSQL');
  assert.equal(normalizeDbBackend('', 'postgres://host/db'), 'PostgreSQL');
  assert.equal(normalizeDbBackend('', '/tmp/buildcycle_app.db'), 'SQLite');
  assert.equal(normalizeDbBackend('', 'postgresql.db'), 'SQLite');
  assert.equal(normalizeDbBackend('', ':memory:'), 'SQLite');
  assert.equal(normalizeDbBackend('', '/some/unknown/path'), '');
});

test('extractDbMetadata supports bootstrap (camelCase) and health (snake_case) responses', () => {
  assert.deepEqual(
    extractDbMetadata({ dbBackend: 'PostgreSQL', dbName: 'neondb', dbPath: 'neondb' }),
    { dbBackend: 'PostgreSQL', dbName: 'neondb', dbPath: 'neondb' },
  );
  assert.deepEqual(
    extractDbMetadata({ db_backend: 'SQLite', db_name: 'buildcycle_app.db', db_path: 'buildcycle_app.db' }),
    { dbBackend: 'SQLite', dbName: 'buildcycle_app.db', dbPath: 'buildcycle_app.db' },
  );

  // Never propagate credentials, hostnames, or placeholder names from backend payloads.
  const unsafe = extractDbMetadata({
    db_backend: 'PostgreSQL',
    db_name: 'unknown',
    db_path: 'postgresql://neondb_owner:secret@ep-example.neon.tech/neondb?sslmode=require',
  });
  assert.deepEqual(unsafe, { dbBackend: 'PostgreSQL', dbName: '', dbPath: '' });

  const inferred = extractDbMetadata({
    db_path: '/tmp/buildcycle_app.db',
  });
  assert.deepEqual(inferred, { dbBackend: 'SQLite', dbName: 'buildcycle_app.db', dbPath: 'buildcycle_app.db' });
});
