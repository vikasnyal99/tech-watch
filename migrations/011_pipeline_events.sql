CREATE TABLE IF NOT EXISTS pipeline_events (
 id TEXT PRIMARY KEY,
 revision_id TEXT,
 level TEXT NOT NULL,
 reason TEXT NOT NULL,
 created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pipeline_events_created ON pipeline_events(created_at);
