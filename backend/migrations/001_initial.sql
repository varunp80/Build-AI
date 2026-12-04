-- Migration 001: Initial BuildCycle MVP Schema (Part 7 H4 + Document Versions + Sequences)

CREATE TABLE IF NOT EXISTS schema_migrations (
  version TEXT PRIMARY KEY,
  applied_at TEXT NOT NULL,
  description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS id_sequences (
  prefix TEXT PRIMARY KEY,
  next_seq INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
  document_id TEXT PRIMARY KEY,
  doc_type TEXT NOT NULL,
  tier TEXT NOT NULL CHECK (tier IN ('T1', 'T2', 'T3', 'T4')),
  reliability TEXT NOT NULL CHECK (reliability IN ('HIGH', 'MEDIUM', 'LOW')),
  data_origin TEXT NOT NULL CHECK (data_origin IN ('SYNTHETIC', 'PUBLIC', 'CLIENT')),
  issuer TEXT,
  issued_at TEXT,
  document_version TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  signed INTEGER,
  observed_in_person INTEGER,
  verifier_json TEXT,
  uri TEXT,
  registered_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_versions (
  document_id TEXT NOT NULL REFERENCES documents(document_id),
  document_version TEXT NOT NULL,
  doc_type TEXT NOT NULL,
  tier TEXT NOT NULL CHECK (tier IN ('T1', 'T2', 'T3', 'T4')),
  reliability TEXT NOT NULL CHECK (reliability IN ('HIGH', 'MEDIUM', 'LOW')),
  data_origin TEXT NOT NULL CHECK (data_origin IN ('SYNTHETIC', 'PUBLIC', 'CLIENT')),
  issuer TEXT,
  issued_at TEXT,
  content_hash TEXT NOT NULL,
  signed INTEGER,
  observed_in_person INTEGER,
  verifier_json TEXT,
  uri TEXT,
  registered_at TEXT NOT NULL,
  PRIMARY KEY (document_id, document_version)
);

CREATE TRIGGER IF NOT EXISTS document_versions_no_update
BEFORE UPDATE ON document_versions
BEGIN
  SELECT RAISE(ABORT, 'append-only');
END;

CREATE TRIGGER IF NOT EXISTS document_versions_no_delete
BEFORE DELETE ON document_versions
BEGIN
  SELECT RAISE(ABORT, 'append-only');
END;

CREATE TABLE IF NOT EXISTS passages (
  passage_id INTEGER PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES documents(document_id),
  document_version TEXT NOT NULL DEFAULT '1',
  location_json TEXT NOT NULL,
  location_hash TEXT NOT NULL,
  text TEXT NOT NULL,
  UNIQUE (document_id, document_version, location_hash)
);

CREATE INDEX IF NOT EXISTS idx_passages_doc ON passages (document_id, document_version);

CREATE VIRTUAL TABLE IF NOT EXISTS passages_fts USING fts5(
  text,
  content='passages',
  content_rowid='passage_id'
);

CREATE TRIGGER IF NOT EXISTS passages_ai AFTER INSERT ON passages BEGIN
  INSERT INTO passages_fts(rowid, text) VALUES (new.passage_id, new.text);
END;

CREATE TRIGGER IF NOT EXISTS passages_ad AFTER DELETE ON passages BEGIN
  INSERT INTO passages_fts(passages_fts, rowid, text) VALUES ('delete', old.passage_id, old.text);
END;

CREATE TRIGGER IF NOT EXISTS passages_au AFTER UPDATE ON passages BEGIN
  INSERT INTO passages_fts(passages_fts, rowid, text) VALUES ('delete', old.passage_id, old.text);
  INSERT INTO passages_fts(rowid, text) VALUES (new.passage_id, new.text);
END;

CREATE TABLE IF NOT EXISTS evidence (
  evidence_id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES documents(document_id),
  document_version TEXT NOT NULL,
  location_hash TEXT NOT NULL,
  body_json TEXT NOT NULL,
  supersedes_evidence_id TEXT REFERENCES evidence(evidence_id),
  created_at TEXT NOT NULL,
  UNIQUE (document_id, document_version, location_hash)
);

CREATE INDEX IF NOT EXISTS idx_evidence_doc ON evidence (document_id, document_version);

CREATE TRIGGER IF NOT EXISTS evidence_no_update
BEFORE UPDATE ON evidence
BEGIN
  SELECT RAISE(ABORT, 'append-only');
END;

CREATE TRIGGER IF NOT EXISTS evidence_no_delete
BEFORE DELETE ON evidence
BEGIN
  SELECT RAISE(ABORT, 'append-only');
END;

CREATE TABLE IF NOT EXISTS entities (
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  record_version INTEGER NOT NULL,
  body_json TEXT NOT NULL,
  data_origin TEXT NOT NULL CHECK (data_origin IN ('SYNTHETIC', 'PUBLIC', 'CLIENT')),
  created_at TEXT NOT NULL,
  supersedes_version INTEGER,
  PRIMARY KEY (entity_type, entity_id, record_version)
);

CREATE INDEX IF NOT EXISTS idx_entities_type_id ON entities (entity_type, entity_id, record_version);

CREATE VIEW IF NOT EXISTS entities_current AS
  SELECT e.*
  FROM entities e
  JOIN (
    SELECT entity_type, entity_id, MAX(record_version) AS v
    FROM entities
    GROUP BY entity_type, entity_id
  ) m
  ON e.entity_type = m.entity_type
 AND e.entity_id = m.entity_id
 AND e.record_version = m.v;

CREATE TRIGGER IF NOT EXISTS entities_no_update
BEFORE UPDATE ON entities
BEGIN
  SELECT RAISE(ABORT, 'append-only');
END;

CREATE TRIGGER IF NOT EXISTS entities_no_delete
BEFORE DELETE ON entities
BEGIN
  SELECT RAISE(ABORT, 'append-only');
END;

CREATE TABLE IF NOT EXISTS verification_events (
  verification_event_id TEXT PRIMARY KEY,
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  field TEXT NOT NULL,
  body_json TEXT NOT NULL,
  occurred_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_verification_entity ON verification_events (entity_type, entity_id);

CREATE TRIGGER IF NOT EXISTS verification_events_no_update
BEFORE UPDATE ON verification_events
BEGIN
  SELECT RAISE(ABORT, 'append-only');
END;

CREATE TRIGGER IF NOT EXISTS verification_events_no_delete
BEFORE DELETE ON verification_events
BEGIN
  SELECT RAISE(ABORT, 'append-only');
END;

CREATE TABLE IF NOT EXISTS proposed_updates (
  update_id TEXT PRIMARY KEY,
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  field TEXT NOT NULL,
  body_json TEXT NOT NULL,
  disposition TEXT NOT NULL CHECK (disposition IN ('PROPOSED', 'ACCEPTED_UNVERIFIED', 'REPLACED_LOWER_TIER', 'CONFLICT_RECORDED', 'REJECTED')),
  decided_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_proposed_updates_entity ON proposed_updates (entity_type, entity_id);

CREATE TABLE IF NOT EXISTS handoffs (
  handoff_id TEXT PRIMARY KEY,
  dedupe_key TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('OPEN', 'IN_PROGRESS', 'RESOLVED', 'DECLINED')),
  body_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS handoffs_open_dedupe
ON handoffs (dedupe_key)
WHERE status IN ('OPEN', 'IN_PROGRESS');

CREATE TABLE IF NOT EXISTS agent_runs (
  run_id TEXT PRIMARY KEY,
  orchestration_run_id TEXT,
  task_id TEXT NOT NULL,
  correlation_id TEXT NOT NULL,
  agent_id TEXT NOT NULL,
  idempotency_key TEXT NOT NULL,
  args_hash TEXT NOT NULL,
  prompt_hash TEXT NOT NULL,
  model_id TEXT NOT NULL,
  request_json TEXT NOT NULL,
  result_json TEXT,
  status TEXT NOT NULL,
  error_json TEXT,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  input_tokens INTEGER,
  output_tokens INTEGER,
  UNIQUE (agent_id, idempotency_key)
);

CREATE INDEX IF NOT EXISTS idx_agent_runs_orch ON agent_runs (orchestration_run_id);

CREATE TABLE IF NOT EXISTS computations (
  computation_id TEXT PRIMARY KEY,
  option_id TEXT NOT NULL,
  mode TEXT NOT NULL,
  body_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tool_calls (
  call_id INTEGER PRIMARY KEY AUTOINCREMENT,
  orchestration_run_id TEXT,
  caller TEXT NOT NULL,
  tool TEXT NOT NULL,
  args_hash TEXT NOT NULL,
  status TEXT NOT NULL,
  duration_ms INTEGER,
  started_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tool_calls_caller_tool ON tool_calls (caller, tool);
CREATE INDEX IF NOT EXISTS idx_tool_calls_orch ON tool_calls (orchestration_run_id);

CREATE TABLE IF NOT EXISTS orchestration_runs (
  orchestration_run_id TEXT PRIMARY KEY,
  request_json TEXT NOT NULL,
  kernel_version TEXT NOT NULL,
  policy_version TEXT NOT NULL,
  status TEXT NOT NULL,
  recommendation_json TEXT,
  started_at TEXT NOT NULL,
  finished_at TEXT
);
