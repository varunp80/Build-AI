-- Migration 003: Additive intelligence tables for Waste Intelligence, Project Risk, Construction Memory
-- Preserves all Dev 1 and Dev 2 tables intact.

CREATE TABLE IF NOT EXISTS waste_records (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  material_name TEXT NOT NULL,
  unit TEXT NOT NULL,
  planned_qty REAL NOT NULL DEFAULT 0,
  actual_qty REAL NOT NULL DEFAULT 0,
  leftover_qty REAL NOT NULL DEFAULT 0,
  variance_pct REAL NOT NULL DEFAULT 0,
  unexplained_qty REAL NOT NULL DEFAULT 0,
  cost_impact REAL NOT NULL DEFAULT 0,
  root_cause TEXT NOT NULL CHECK (root_cause IN ('OVER_ORDERING', 'DAMAGE', 'DELIVERY_ERROR', 'THEFT', 'MEASUREMENT_ERROR', 'UNKNOWN')),
  severity TEXT NOT NULL CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH')),
  evidence_ids_json TEXT NOT NULL DEFAULT '[]',
  confidence REAL NOT NULL DEFAULT 0,
  assessed_at TEXT NOT NULL,
  data_origin TEXT NOT NULL DEFAULT 'SYNTHETIC'
);

CREATE INDEX IF NOT EXISTS idx_waste_records_project ON waste_records (project_id);
CREATE INDEX IF NOT EXISTS idx_waste_records_root_cause ON waste_records (root_cause);

CREATE TABLE IF NOT EXISTS risk_assessments (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  category TEXT NOT NULL CHECK (category IN ('SCHEDULE', 'COST', 'SAFETY', 'COMPLIANCE', 'TECHNICAL')),
  gate_id TEXT,
  probability TEXT NOT NULL CHECK (probability IN ('LOW', 'MEDIUM', 'HIGH')),
  impact TEXT NOT NULL CHECK (impact IN ('LOW', 'MEDIUM', 'HIGH')),
  score REAL NOT NULL DEFAULT 0,
  description TEXT NOT NULL,
  mitigation TEXT NOT NULL DEFAULT '',
  evidence_ids_json TEXT NOT NULL DEFAULT '[]',
  assessed_at TEXT NOT NULL,
  data_origin TEXT NOT NULL DEFAULT 'SYNTHETIC'
);

CREATE INDEX IF NOT EXISTS idx_risk_assessments_project ON risk_assessments (project_id);
CREATE INDEX IF NOT EXISTS idx_risk_assessments_category ON risk_assessments (category);

CREATE TABLE IF NOT EXISTS reuse_opportunities (
  id TEXT PRIMARY KEY,
  source_project_id TEXT NOT NULL,
  dest_project_id TEXT NOT NULL,
  material_name TEXT NOT NULL,
  unit TEXT NOT NULL,
  available_qty REAL NOT NULL DEFAULT 0,
  needed_qty REAL NOT NULL DEFAULT 0,
  match_qty REAL NOT NULL DEFAULT 0,
  estimated_savings REAL NOT NULL DEFAULT 0,
  confidence REAL NOT NULL DEFAULT 0,
  evidence_ids_json TEXT NOT NULL DEFAULT '[]',
  identified_at TEXT NOT NULL,
  data_origin TEXT NOT NULL DEFAULT 'SYNTHETIC'
);

CREATE INDEX IF NOT EXISTS idx_reuse_opportunities_source ON reuse_opportunities (source_project_id);
CREATE INDEX IF NOT EXISTS idx_reuse_opportunities_dest ON reuse_opportunities (dest_project_id);

CREATE TABLE IF NOT EXISTS consumption_feedback (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  material_name TEXT NOT NULL,
  estimated_rate REAL NOT NULL DEFAULT 0,
  actual_rate REAL NOT NULL DEFAULT 0,
  variance_pct REAL NOT NULL DEFAULT 0,
  evidence_ids_json TEXT NOT NULL DEFAULT '[]',
  recorded_at TEXT NOT NULL,
  data_origin TEXT NOT NULL DEFAULT 'SYNTHETIC'
);

CREATE INDEX IF NOT EXISTS idx_consumption_feedback_project ON consumption_feedback (project_id);

INSERT OR IGNORE INTO schema_migrations (version, applied_at, description) VALUES ('003', datetime('now'), 'Add intelligence tables: waste_records, risk_assessments, reuse_opportunities, consumption_feedback');
