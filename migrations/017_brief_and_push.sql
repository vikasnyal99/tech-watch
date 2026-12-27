CREATE TABLE IF NOT EXISTS morning_briefs (
 installation_id TEXT NOT NULL, day TEXT NOT NULL, stories TEXT NOT NULL, created_at TEXT NOT NULL,
 PRIMARY KEY (installation_id, day)
);
CREATE INDEX IF NOT EXISTS idx_morning_briefs_day ON morning_briefs(day);
CREATE TABLE IF NOT EXISTS push_subscriptions (
 endpoint TEXT PRIMARY KEY, installation_id TEXT NOT NULL,
 p256dh TEXT NOT NULL, auth TEXT NOT NULL, timezone TEXT NOT NULL,
 brief_hour INTEGER NOT NULL DEFAULT 7, launches INTEGER NOT NULL DEFAULT 0,
 last_brief_day TEXT, failures INTEGER NOT NULL DEFAULT 0,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_push_installation ON push_subscriptions(installation_id);
CREATE TABLE IF NOT EXISTS push_alerts (
 endpoint TEXT NOT NULL, release_id TEXT NOT NULL, day TEXT NOT NULL, sent_at TEXT NOT NULL,
 PRIMARY KEY (endpoint, release_id)
)
