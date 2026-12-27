CREATE TABLE IF NOT EXISTS community_signals (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL,
 points INTEGER NOT NULL, comments INTEGER NOT NULL DEFAULT 0,
 posted_at TEXT NOT NULL, first_seen_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 intake_status TEXT NOT NULL DEFAULT 'pending', intake_reason TEXT
);
CREATE INDEX IF NOT EXISTS idx_community_signals_posted ON community_signals(posted_at);
CREATE INDEX IF NOT EXISTS idx_community_signals_url ON community_signals(url)
