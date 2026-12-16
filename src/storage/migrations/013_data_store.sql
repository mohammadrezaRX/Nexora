CREATE TABLE data_records (
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    scope_type TEXT NOT NULL CHECK(scope_type IN ('bot', 'chat', 'user')),
    scope_id TEXT NOT NULL,
    collection TEXT NOT NULL,
    record_id TEXT NOT NULL,
    fields_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (bot_id, scope_type, scope_id, collection, record_id)
);

CREATE INDEX idx_data_records_collection
    ON data_records(bot_id, scope_type, scope_id, collection, updated_at DESC);
