CREATE TABLE IF NOT EXISTS ai_discovery_runs (
 id TEXT PRIMARY KEY, slot TEXT NOT NULL UNIQUE, month TEXT NOT NULL,
 status TEXT NOT NULL, reserved_microusd INTEGER NOT NULL, spent_microusd INTEGER NOT NULL DEFAULT 0,
 input_tokens INTEGER, output_tokens INTEGER, search_calls INTEGER, error TEXT,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_discovery_runs_month ON ai_discovery_runs(month, created_at);
CREATE TABLE IF NOT EXISTS ai_discovery_candidates (
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES ai_discovery_runs(id),
 title TEXT NOT NULL, technology TEXT NOT NULL, category TEXT NOT NULL,
 event_date TEXT NOT NULL, source_published_at TEXT NOT NULL, source_url TEXT NOT NULL,
 publisher TEXT NOT NULL, why_it_matters TEXT NOT NULL, matched_release_id TEXT,
 created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_discovery_candidates_run ON ai_discovery_candidates(run_id);
