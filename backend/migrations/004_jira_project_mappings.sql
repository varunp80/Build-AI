-- Migration 004: Additive Jira Cloud site/project -> Nexus project mappings.
-- Preserves all existing workspace/project records. One active mapping per
-- (jira_site, jira_project_id); multiple Jira projects may target the same
-- Nexus project. Mappings are explicit records and never create Nexus projects.

CREATE TABLE IF NOT EXISTS jira_project_mappings (
  id TEXT PRIMARY KEY,
  jira_site TEXT NOT NULL,
  jira_project_id TEXT NOT NULL,
  jira_project_key TEXT,
  nexus_project_id TEXT NOT NULL,
  is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE (jira_site, jira_project_id)
);

CREATE INDEX IF NOT EXISTS idx_jira_project_mappings_active
  ON jira_project_mappings (jira_site, jira_project_id)
  WHERE is_active = 1;

CREATE INDEX IF NOT EXISTS idx_jira_project_mappings_nexus
  ON jira_project_mappings (nexus_project_id)
  WHERE is_active = 1;