-- Migration 002: Additive workspace persistence tables for frontend-backend workflows
-- Preserves all Dev 1 append-only evidence/entity tables intact.

CREATE TABLE IF NOT EXISTS workspace_projects (
  id TEXT PRIMARY KEY,
  code TEXT NOT NULL,
  name TEXT NOT NULL,
  location TEXT NOT NULL,
  area REAL NOT NULL DEFAULT 0,
  floors INTEGER NOT NULL DEFAULT 1,
  construction_type TEXT NOT NULL DEFAULT 'Residential',
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'completed', 'planned')),
  progress INTEGER NOT NULL DEFAULT 0,
  manager TEXT NOT NULL DEFAULT 'Aarav Mehta',
  budget REAL NOT NULL DEFAULT 0,
  spent REAL NOT NULL DEFAULT 0,
  start_date TEXT,
  expected_completion TEXT,
  completed_date TEXT,
  foundation_type TEXT,
  structural_system TEXT,
  activities_json TEXT NOT NULL DEFAULT '[]',
  material_specifications TEXT,
  description TEXT,
  data_origin TEXT NOT NULL DEFAULT 'SYNTHETIC',
  last_updated TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workspace_materials (
  id TEXT PRIMARY KEY,
  project_id TEXT REFERENCES workspace_projects(id),
  name TEXT NOT NULL,
  category TEXT NOT NULL DEFAULT 'General',
  unit TEXT NOT NULL DEFAULT 'bags',
  grade TEXT,
  supplier TEXT,
  location TEXT NOT NULL DEFAULT 'Central Store',
  purchased_qty REAL NOT NULL DEFAULT 0,
  available_qty REAL NOT NULL DEFAULT 0,
  reserved_qty REAL NOT NULL DEFAULT 0,
  incoming_qty REAL NOT NULL DEFAULT 0,
  consumed_qty REAL NOT NULL DEFAULT 0,
  leftover_qty REAL NOT NULL DEFAULT 0,
  required_qty REAL NOT NULL DEFAULT 0,
  rate REAL NOT NULL DEFAULT 0,
  reorder_level REAL NOT NULL DEFAULT 0,
  historical_rate REAL NOT NULL DEFAULT 0,
  rate_unit TEXT NOT NULL DEFAULT 'per unit',
  data_origin TEXT NOT NULL DEFAULT 'SYNTHETIC',
  last_updated TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workspace_recovery_items (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL CHECK (kind IN ('AVAILABLE', 'REQUIRED')),
  project_id TEXT,
  project_name TEXT NOT NULL,
  material_name TEXT NOT NULL,
  unit TEXT NOT NULL,
  grade TEXT,
  quantity REAL NOT NULL DEFAULT 0,
  rate REAL NOT NULL DEFAULT 0,
  condition_status TEXT NOT NULL DEFAULT 'INSPECTION_REQUIRED',
  physical_verified INTEGER NOT NULL DEFAULT 0,
  authorization_granted INTEGER NOT NULL DEFAULT 0,
  verification_event_id TEXT,
  authorization_doc_id TEXT,
  evidence_ids_json TEXT NOT NULL DEFAULT '[]',
  location TEXT,
  data_origin TEXT NOT NULL DEFAULT 'SYNTHETIC',
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workspace_recovery_transfers (
  id TEXT PRIMARY KEY,
  match_id TEXT NOT NULL,
  source_id TEXT NOT NULL,
  destination_id TEXT NOT NULL,
  source_site TEXT NOT NULL,
  destination_site TEXT NOT NULL,
  material_name TEXT NOT NULL,
  quantity REAL NOT NULL,
  unit TEXT NOT NULL,
  transport_cost REAL NOT NULL DEFAULT 0,
  status TEXT NOT NULL CHECK (status IN ('approved', 'rejected')),
  gate_status TEXT NOT NULL,
  decided_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workspace_recommendations (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  rec_type TEXT NOT NULL,
  agent TEXT NOT NULL,
  confidence REAL NOT NULL DEFAULT 0,
  risk TEXT NOT NULL DEFAULT 'Medium',
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected', 'review')),
  explanation TEXT NOT NULL DEFAULT '',
  impact TEXT NOT NULL DEFAULT '',
  assumptions_json TEXT NOT NULL DEFAULT '[]',
  supporting_data_json TEXT NOT NULL DEFAULT '[]',
  evidence_ids_json TEXT NOT NULL DEFAULT '[]',
  gates_json TEXT NOT NULL DEFAULT '{}',
  option_tier TEXT,
  decision_code TEXT,
  raw_recommendation_json TEXT,
  recovery_json TEXT,
  decision_note TEXT,
  decided_by TEXT,
  decided_at TEXT,
  created_label TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workspace_activities (
  id TEXT PRIMARY KEY,
  icon TEXT NOT NULL DEFAULT 'activity',
  tone TEXT NOT NULL DEFAULT 'blue',
  title TEXT NOT NULL,
  detail TEXT NOT NULL,
  created_at TEXT NOT NULL
);
