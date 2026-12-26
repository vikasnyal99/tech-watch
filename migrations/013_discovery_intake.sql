ALTER TABLE ai_discovery_candidates ADD COLUMN intake_status TEXT NOT NULL DEFAULT 'pending';
ALTER TABLE ai_discovery_candidates ADD COLUMN intake_reason TEXT;
ALTER TABLE ai_discovery_candidates ADD COLUMN intake_updated_at TEXT;
CREATE INDEX IF NOT EXISTS idx_discovery_intake ON ai_discovery_candidates(intake_status, created_at);
