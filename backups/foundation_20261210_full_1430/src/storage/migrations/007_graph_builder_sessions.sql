CREATE TABLE IF NOT EXISTS graph_builder_sessions (
    chat_id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL,
    bot_id TEXT NOT NULL REFERENCES bots(bot_id) ON DELETE CASCADE,
    step TEXT NOT NULL CHECK (step IN (
        'menu', 'awaiting_reply', 'awaiting_delay',
        'awaiting_variable_name', 'awaiting_variable_value',
        'awaiting_condition_match', 'awaiting_condition_true',
        'awaiting_condition_false'
    )),
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_graph_builder_sessions_owner
    ON graph_builder_sessions(owner_user_id);

CREATE UNIQUE INDEX IF NOT EXISTS idx_graph_builder_sessions_bot
    ON graph_builder_sessions(bot_id);
