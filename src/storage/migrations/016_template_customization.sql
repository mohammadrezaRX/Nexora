CREATE TABLE IF NOT EXISTS bot_template_settings (
    bot_id TEXT PRIMARY KEY,
    schema_hash TEXT NOT NULL,
    values_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (bot_id) REFERENCES bots(bot_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS bot_template_setup_sessions (
    chat_id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL,
    bot_id TEXT NOT NULL,
    schema_hash TEXT NOT NULL,
    field_index INTEGER NOT NULL DEFAULT 0,
    values_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (bot_id) REFERENCES bots(bot_id) ON DELETE CASCADE
);
