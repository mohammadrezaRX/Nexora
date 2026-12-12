CREATE TABLE IF NOT EXISTS runtime_offsets (
    bot_id TEXT PRIMARY KEY,
    next_offset_id TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS processed_runtime_updates (
    bot_id TEXT NOT NULL,
    update_key TEXT NOT NULL,
    processed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (bot_id, update_key)
);

CREATE INDEX IF NOT EXISTS idx_processed_runtime_updates_time
    ON processed_runtime_updates(processed_at);
